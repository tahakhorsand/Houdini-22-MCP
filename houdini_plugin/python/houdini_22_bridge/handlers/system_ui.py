"""System, Scene, Environment/HScript, Viewport, Desktop/UI, and Python Execution handlers."""

from __future__ import annotations

import base64
import contextlib
import io
import os
import re
import sys
import tempfile
from typing import Any

from ..dispatcher import RpcError, register_handler
from ..protocol import INVALID_PARAMS


def _hou() -> Any:
    import hou  # type: ignore

    return hou


@register_handler(
    "sys.info",
    mutating=False,
    domain="system_ui",
    description="Get Houdini version, Python version, HIP file, UI availability, frame/FPS, and active packages.",
)
def sys_info() -> dict[str, Any]:
    hou = _hou()
    ui_ok = bool(hou.isUIAvailable()) if hasattr(hou, "isUIAvailable") else False
    return {
        "houdini_version": hou.applicationVersionString()
        if hasattr(hou, "applicationVersionString")
        else "unknown",
        "python_version": sys.version.split()[0],
        "hip_file": hou.hipFile.path() if hasattr(hou, "hipFile") else "",
        "hip_name": hou.hipFile.basename() if hasattr(hou, "hipFile") else "",
        "has_unsaved_changes": bool(hou.hipFile.hasUnsavedChanges())
        if hasattr(hou, "hipFile") and hasattr(hou.hipFile, "hasUnsavedChanges")
        else False,
        "ui_available": ui_ok,
        "frame": float(hou.frame()) if hasattr(hou, "frame") else 1.0,
        "fps": float(hou.fps()) if hasattr(hou, "fps") else 24.0,
        "license": str(hou.licenseCategory())
        if hasattr(hou, "licenseCategory")
        else "unknown",
    }


@register_handler(
    "sys.active_context",
    mutating=False,
    domain="system_ui",
    description="Detect the currently open Houdini 22 project (.hip file, HIP dir, frame/FPS, active network editor path, selected nodes, and top-level /obj /stage /img /tasks contents).",
)
def active_context() -> dict[str, Any]:
    hou = _hou()
    ui_ok = bool(hou.isUIAvailable()) if hasattr(hou, "isUIAvailable") else False
    hip_file = hou.hipFile.path() if hasattr(hou, "hipFile") else ""
    hip_name = hou.hipFile.basename() if hasattr(hou, "hipFile") else ""
    hip_dir = hou.getenv("HIP") if hasattr(hou, "getenv") else ""
    is_untitled = (not hip_name) or (hip_name.lower() == "untitled.hip")

    fstart, fend = (1.0, 240.0)
    pstart, pend = (1.0, 240.0)
    if hasattr(hou, "playbar"):
        try:
            fstart, fend = hou.playbar.frameRange()
            pstart, pend = hou.playbar.playbackRange()
        except Exception:
            pass

    selected_nodes: list[dict[str, str]] = []
    if hasattr(hou, "selectedNodes"):
        try:
            for n in hou.selectedNodes()[:50]:
                selected_nodes.append(
                    {"path": n.path(), "type": n.type().name()}
                )
        except Exception:
            pass

    current_network_path: str | None = None
    active_desktop: str | None = None
    if ui_ok and hasattr(hou, "ui"):
        try:
            cur_desktop = hou.ui.curDesktop()
            if cur_desktop is not None:
                active_desktop = cur_desktop.name()
                ne = cur_desktop.paneTabOfType(hou.paneTabType.NetworkEditor)
                if ne is not None and hasattr(ne, "pwd") and ne.pwd() is not None:
                    current_network_path = ne.pwd().path()
        except Exception:
            pass

    networks: dict[str, list[dict[str, str]]] = {}
    for net_path in ("/obj", "/stage", "/img", "/tasks"):
        net_node = hou.node(net_path) if hasattr(hou, "node") else None
        if net_node is not None:
            networks[net_path] = [
                {"path": c.path(), "type": c.type().name()}
                for c in list(net_node.children())[:50]
            ]

    return {
        "houdini_version": hou.applicationVersionString()
        if hasattr(hou, "applicationVersionString")
        else "unknown",
        "ui_available": ui_ok,
        "hip_file": hip_file,
        "hip_name": hip_name,
        "hip_dir": hip_dir,
        "is_untitled": is_untitled,
        "has_unsaved_changes": bool(hou.hipFile.hasUnsavedChanges())
        if hasattr(hou, "hipFile") and hasattr(hou.hipFile, "hasUnsavedChanges")
        else False,
        "frame": float(hou.frame()) if hasattr(hou, "frame") else 1.0,
        "fps": float(hou.fps()) if hasattr(hou, "fps") else 24.0,
        "frame_range": [float(fstart), float(fend)],
        "playback_range": [float(pstart), float(pend)],
        "active_desktop": active_desktop,
        "current_network_path": current_network_path,
        "selected_nodes": selected_nodes,
        "networks": networks,
    }


@register_handler(
    "sys.scene_manage",
    mutating=True,
    destructive_predicate=lambda a: str(a.get("action", "save")).lower() in ("new", "load"),
    domain="system_ui",
    description="Manage Houdini HIP scene files: new, load, save, save_as, or merge.",
)
def scene_manage(
    action: str = "save",
    file_path: str | None = None,
    suppress_save_prompt: bool = True,
) -> dict[str, Any]:
    hou = _hou()
    act = action.lower()
    if act == "new":
        hou.hipFile.clear(suppress_save_prompt=bool(suppress_save_prompt))
    elif act == "save":
        hou.hipFile.save(file_name=file_path)
    elif act == "save_as":
        if not file_path:
            raise RpcError(INVALID_PARAMS, "'file_path' is required for save_as")
        hou.hipFile.save(file_name=file_path)
    elif act == "load":
        if not file_path:
            raise RpcError(INVALID_PARAMS, "'file_path' is required for load")
        hou.hipFile.load(
            file_path, suppress_save_prompt=bool(suppress_save_prompt)
        )
    elif act == "merge":
        if not file_path:
            raise RpcError(INVALID_PARAMS, "'file_path' is required for merge")
        hou.hipFile.merge(file_path)
    else:
        raise RpcError(
            INVALID_PARAMS,
            f"Unknown scene action '{action}'. Use new, load, save, save_as, merge.",
        )
    return {
        "action": act,
        "hip_file": hou.hipFile.path(),
    }


@register_handler(
    "sys.env_and_prefs",
    mutating=True,
    domain="system_ui",
    description="Get/set Houdini environment variables, run HScript commands, or get/set Houdini preferences.",
)
def env_and_prefs(
    action: str = "getenv",
    key: str | None = None,
    value: Any = None,
    hscript_command: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    act = action.lower()
    if act == "getenv":
        if not key:
            raise RpcError(INVALID_PARAMS, "'key' is required for getenv")
        return {"key": key, "value": hou.getenv(key)}
    if act == "setenv":
        if not key or value is None:
            raise RpcError(INVALID_PARAMS, "'key' and 'value' are required for setenv")
        hou.putenv(key, str(value))
        return {"key": key, "value": hou.getenv(key)}
    if act == "hscript":
        if not hscript_command:
            raise RpcError(INVALID_PARAMS, "'hscript_command' is required for hscript")
        out, err = hou.hscript(hscript_command)
        return {"command": hscript_command, "stdout": out, "stderr": err}
    if act == "get_pref":
        if not key:
            raise RpcError(INVALID_PARAMS, "'key' is required for get_pref")
        return {"key": key, "value": hou.getPreference(key)}
    if act == "set_pref":
        if not key or value is None:
            raise RpcError(INVALID_PARAMS, "'key' and 'value' are required for set_pref")
        hou.setPreference(key, str(value))
        return {"key": key, "value": hou.getPreference(key)}
    raise RpcError(
        INVALID_PARAMS,
        f"Unknown action '{action}'. Use getenv, setenv, hscript, get_pref, set_pref.",
    )


@register_handler(
    "sys.viewport_control",
    mutating=True,
    domain="system_ui",
    description="Control Scene Viewer viewport (camera, frame selection/all, shading mode, guides) or capture a PNG screenshot.",
)
def viewport_control(
    action: str = "inspect",
    camera_path: str | None = None,
    shading_mode: str | None = None,
    frame_target: str | None = None,
    node_path: str | None = None,
    output_path: str | None = None,
    width: int = 1280,
    height: int = 720,
    return_base64: bool = True,
) -> dict[str, Any]:
    hou = _hou()
    if not hou.isUIAvailable():
        raise RpcError(INVALID_PARAMS, "UI is not available in headless session")

    desktop = hou.ui.curDesktop()
    viewer = desktop.paneTabOfType(hou.paneTabType.SceneViewer)
    if viewer is None:
        raise RpcError(INVALID_PARAMS, "No active SceneViewer pane tab found")
    vp = viewer.curViewport()
    settings = vp.settings()
    act = action.lower()

    if act == "inspect":
        cam = vp.camera()
        return {
            "viewport": vp.name(),
            "camera": cam.path() if cam is not None else None,
            "type": str(vp.type()).split(".")[-1] if hasattr(vp, "type") else "Perspective",
        }

    if act == "set_camera":
        if not camera_path:
            vp.setCamera(None)
            return {"viewport": vp.name(), "camera": None}
        cam_node = hou.node(camera_path)
        if cam_node is None:
            raise RpcError(INVALID_PARAMS, f"Camera node not found: {camera_path}")
        vp.setCamera(cam_node)
        return {"viewport": vp.name(), "camera": cam_node.path()}

    if act == "frame":
        target = (frame_target or "all").lower()
        if target == "selected":
            vp.frameSelected()
        else:
            vp.frameAll()
        return {"viewport": vp.name(), "framed": target}

    if act == "set_shading":
        if not shading_mode:
            raise RpcError(INVALID_PARAMS, "'shading_mode' is required")
        sm_map = {
            "wireframe": hou.glShadingType.Wireframe,
            "hidden_line": hou.glShadingType.HiddenLineInvisible,
            "flat": hou.glShadingType.Flat,
            "flat_wire": hou.glShadingType.FlatWire,
            "smooth": hou.glShadingType.Smooth,
            "smooth_wire": hou.glShadingType.SmoothWire,
        }
        key = shading_mode.lower()
        if key not in sm_map:
            raise RpcError(
                INVALID_PARAMS,
                f"Unknown shading_mode '{shading_mode}'. Options: {sorted(sm_map.keys())}",
            )
        ds = settings.displaySet(hou.displaySetType.SceneObject)
        ds.setShadedMode(sm_map[key])
        return {"viewport": vp.name(), "shading_mode": key}

    if act == "screenshot":
        if node_path:
            n = hou.node(node_path)
            if n is not None and hasattr(n, "setSelected"):
                n.setSelected(True, clear_all_selected=True)
        out_file = output_path or os.path.join(
            tempfile.gettempdir(), "houdini_22_mcp_viewport.png"
        )
        flip = viewer.flipbookSettings().stash()
        if hasattr(flip, "outputToMPlay"):
            flip.outputToMPlay(False)
        flip.output(out_file)
        flip.frameRange((hou.frame(), hou.frame()))
        flip.useResolution(True)
        flip.resolution((int(width), int(height)))
        viewer.flipbook(vp, flip)

        result: dict[str, Any] = {
            "viewport": vp.name(),
            "file_path": out_file,
            "width": int(width),
            "height": int(height),
        }
        if return_base64 and os.path.isfile(out_file):
            with open(out_file, "rb") as fh:
                result["image_base64"] = base64.b64encode(fh.read()).decode("ascii")
            result["mime_type"] = "image/png"
        return result

    raise RpcError(
        INVALID_PARAMS,
        f"Unknown viewport action '{action}'. Use inspect, set_camera, frame, set_shading, screenshot.",
    )


@register_handler(
    "sys.desktop_control",
    mutating=True,
    domain="system_ui",
    description="Manage Houdini desktops, pane tabs, node selection, and network editor focus.",
)
def desktop_control(
    action: str = "list_desktops",
    desktop_name: str | None = None,
    node_path: str | None = None,
    panel_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    if not hou.isUIAvailable():
        raise RpcError(INVALID_PARAMS, "UI is not available in headless session")

    act = action.lower()
    if act == "list_desktops":
        cur = hou.ui.curDesktop()
        return {
            "current": cur.name(),
            "desktops": [d.name() for d in hou.ui.desktops()],
            "panes": [str(p.type()).split(".")[-1] for p in cur.paneTabs()],
        }

    if act == "switch_desktop":
        if not desktop_name:
            raise RpcError(INVALID_PARAMS, "'desktop_name' is required")
        d = hou.ui.desktop(desktop_name)
        if d is None:
            raise RpcError(INVALID_PARAMS, f"Desktop not found: {desktop_name}")
        d.setAsCurrent()
        return {"current": d.name()}

    if act == "focus_node":
        if not node_path:
            raise RpcError(INVALID_PARAMS, "'node_path' is required")
        node = hou.node(node_path)
        if node is None:
            raise RpcError(INVALID_PARAMS, f"Node not found: {node_path}")
        node.setSelected(True, clear_all_selected=True)
        cur = hou.ui.curDesktop()
        ne = cur.paneTabOfType(hou.paneTabType.NetworkEditor)
        if ne is not None:
            ne.setPwd(node.parent())
            ne.homeToSelection()
        return {"focused": node.path()}

    if act == "open_python_panel":
        name = panel_name or "houdini_22_mcp_panel"
        cur = hou.ui.curDesktop()
        pane = cur.createFloatingPaneTab(hou.paneTabType.PythonPanel)
        if hasattr(pane, "setActiveInterface"):
            iface = hou.pypanel.interfaceByName(name)
            if iface is not None:
                pane.setActiveInterface(iface)
        return {"opened_panel": name}

    raise RpcError(
        INVALID_PARAMS,
        f"Unknown desktop action '{action}'. Use list_desktops, switch_desktop, focus_node, open_python_panel.",
    )


@register_handler(
    "sys.execute_python",
    mutating=True,
    destructive=True,
    domain="system_ui",
    description="Execute arbitrary Python code inside Houdini's main thread with hou available, capturing stdout/stderr and optional `result` variable.",
)
def execute_python(code: str) -> dict[str, Any]:
    if not isinstance(code, str) or not code.strip():
        raise RpcError(INVALID_PARAMS, "'code' must be a non-empty Python snippet")
    hou = _hou()
    namespace: dict[str, Any] = {"hou": hou, "__name__": "__houdini_22_mcp__"}
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
        exec(compile(code, "<houdini_22_mcp_exec>", "exec"), namespace, namespace)

    raw_result = namespace.get("result")
    if isinstance(raw_result, (str, int, float, bool, list, dict)) or raw_result is None:
        safe_result = raw_result
    else:
        safe_result = repr(raw_result)

    return {
        "stdout": stdout_buf.getvalue(),
        "stderr": stderr_buf.getvalue(),
        "result": safe_result,
    }


@register_handler(
    "sys.capture_pane_screenshot",
    mutating=False,
    domain="system_ui",
    description="Capture a PNG screenshot of a specific Houdini pane tab (NetworkEditor, SceneViewer, Parm, GeoSpreadsheet, PythonPanel).",
)
def capture_pane_screenshot(
    pane_type: str = "NetworkEditor",
    output_path: str | None = None,
    return_base64: bool = True,
) -> dict[str, Any]:
    hou = _hou()
    if not hou.isUIAvailable():
        raise RpcError(INVALID_PARAMS, "UI is not available in headless session")

    desktop = hou.ui.curDesktop()
    pt_enum = getattr(hou.paneTabType, pane_type, None)
    if pt_enum is None:
        raise RpcError(INVALID_PARAMS, f"Unknown pane_type '{pane_type}'")

    pane = desktop.paneTabOfType(pt_enum)
    if pane is None:
        raise RpcError(INVALID_PARAMS, f"No active pane of type '{pane_type}' found")

    out_file = output_path or os.path.join(
        tempfile.gettempdir(), f"houdini_22_mcp_pane_{pane_type.lower()}.png"
    )

    from ..ui.qt_compat import QtWidgets

    widget = None
    if hasattr(pane, "qtParentWindow"):
        widget = pane.qtParentWindow()
    if widget is None and hasattr(hou.qt, "mainWindow"):
        widget = hou.qt.mainWindow()
    if widget is None:
        app = QtWidgets.QApplication.instance()
        widget = app.activeWindow() if app is not None else None
    if widget is None:
        raise RpcError(INVALID_PARAMS, "Could not locate Qt widget for pane screenshot")

    pixmap = widget.grab()
    if not pixmap.save(out_file, "PNG"):
        raise RpcError(INVALID_PARAMS, f"Failed to save screenshot to {out_file}")

    result: dict[str, Any] = {
        "pane_type": pane_type,
        "file_path": out_file,
        "width": int(pixmap.width()),
        "height": int(pixmap.height()),
    }
    if return_base64 and os.path.isfile(out_file):
        with open(out_file, "rb") as fh:
            result["image_base64"] = base64.b64encode(fh.read()).decode("ascii")
        result["mime_type"] = "image/png"
    return result


@register_handler(
    "sys.render_quad_view",
    mutating=False,
    domain="system_ui",
    description="Capture 4-angle Quad-View PNG screenshots (Perspective, Top, Front, Right) from SceneViewer.",
)
def render_quad_view(
    output_dir: str | None = None,
    width: int = 800,
    height: int = 600,
    return_base64: bool = True,
) -> dict[str, Any]:
    hou = _hou()
    if not hou.isUIAvailable():
        raise RpcError(INVALID_PARAMS, "UI is not available in headless session")

    desktop = hou.ui.curDesktop()
    viewer = desktop.paneTabOfType(hou.paneTabType.SceneViewer)
    if viewer is None:
        raise RpcError(INVALID_PARAMS, "No active SceneViewer pane found")

    vp = viewer.curViewport()
    orig_type = vp.type() if hasattr(vp, "type") else None
    base_dir = output_dir or tempfile.gettempdir()
    os.makedirs(base_dir, exist_ok=True)

    view_specs = [
        ("Perspective", getattr(hou.geometryViewportType, "Perspective", None)),
        ("Top", getattr(hou.geometryViewportType, "Top", None)),
        ("Front", getattr(hou.geometryViewportType, "Front", None)),
        ("Right", getattr(hou.geometryViewportType, "Right", None)),
    ]

    views: list[dict[str, Any]] = []
    images_base64: list[dict[str, str]] = []
    try:
        for label, vtype in view_specs:
            if vtype is not None and hasattr(vp, "changeType"):
                vp.changeType(vtype)
            if hasattr(vp, "frameAll"):
                vp.frameAll()
            out_file = os.path.join(base_dir, f"houdini_22_mcp_quad_{label.lower()}.png")
            flip = viewer.flipbookSettings().stash()
            if hasattr(flip, "outputToMPlay"):
                flip.outputToMPlay(False)
            flip.output(out_file)
            flip.frameRange((hou.frame(), hou.frame()))
            flip.useResolution(True)
            flip.resolution((int(width), int(height)))
            viewer.flipbook(vp, flip)

            views.append({"label": label, "file_path": out_file})
            if return_base64 and os.path.isfile(out_file):
                with open(out_file, "rb") as fh:
                    images_base64.append(
                        {
                            "label": label,
                            "data": base64.b64encode(fh.read()).decode("ascii"),
                            "mime_type": "image/png",
                        }
                    )
    finally:
        if orig_type is not None and hasattr(vp, "changeType"):
            try:
                vp.changeType(orig_type)
            except Exception:
                pass

    return {
        "width": int(width),
        "height": int(height),
        "views": views,
        "images_base64": images_base64,
    }


@register_handler(
    "sys.houdini_help",
    mutating=False,
    domain="system_ui",
    description="Look up built-in Houdini 22 documentation for a node type (description, help URL, parameters) or HScript/expression topic.",
)
def houdini_help(
    topic: str,
    category: str = "Sop",
    max_chars: int = 4000,
) -> dict[str, Any]:
    hou = _hou()
    if not topic or not isinstance(topic, str):
        raise RpcError(INVALID_PARAMS, "'topic' must be a non-empty string")
    if not re.fullmatch(r"[A-Za-z0-9_:\-\./]+", topic):
        raise RpcError(
            INVALID_PARAMS,
            "Invalid 'topic' characters; only alphanumeric, '_', ':', '-', '.', '/' are allowed.",
        )

    result: dict[str, Any] = {"topic": topic, "category": category}
    cats = hou.nodeTypeCategories() if hasattr(hou, "nodeTypeCategories") else {}
    cat = cats.get(category)
    if cat is not None:
        nt = cat.nodeTypes().get(topic)
        if nt is None and hasattr(hou, "nodeType"):
            try:
                nt = hou.nodeType(cat, topic)
            except Exception:
                nt = None
        if nt is not None:
            result["found_node_type"] = nt.name()
            result["description"] = nt.description() if hasattr(nt, "description") else ""
            if hasattr(nt, "helpUrl"):
                try:
                    result["help_url"] = nt.helpUrl()
                except Exception:
                    pass
            if hasattr(nt, "parmTemplateGroup"):
                try:
                    ptg = nt.parmTemplateGroup()
                    result["sample_parms"] = [
                        {"name": t.name(), "label": t.label()}
                        for t in list(ptg.entries())[:40]
                    ]
                except Exception:
                    pass

    # Also query Houdini built-in text help via HScript exhelp / help
    hscript_help = ""
    if hasattr(hou, "hscript"):
        for cmd in (f"exhelp {topic}", f"help {topic}"):
            try:
                out, _err = hou.hscript(cmd)
                if out and out.strip():
                    hscript_help = out.strip()
                    break
            except Exception:
                pass
    if hscript_help:
        result["hscript_help"] = hscript_help[: int(max_chars)]

    if "found_node_type" not in result and not hscript_help:
        result["found"] = False
    else:
        result["found"] = True
    return result


@register_handler(
    "sys.compare_images",
    mutating=False,
    domain="system_ui",
    description="Compare a candidate render/viewport image against a reference image using Qt QImage (MAE, RMSE, PSNR, and optional diff PNG).",
)
def compare_images(
    candidate_path: str,
    reference_path: str,
    diff_output_path: str | None = None,
    return_base64: bool = True,
) -> dict[str, Any]:
    import math

    if not os.path.isfile(candidate_path):
        raise RpcError(INVALID_PARAMS, f"Candidate image not found: {candidate_path}")
    if not os.path.isfile(reference_path):
        raise RpcError(INVALID_PARAMS, f"Reference image not found: {reference_path}")

    from ..ui.qt_compat import QtCore, QtGui

    img_a = QtGui.QImage(candidate_path).convertToFormat(QtGui.QImage.Format_RGBA8888)
    img_b = QtGui.QImage(reference_path).convertToFormat(QtGui.QImage.Format_RGBA8888)
    if img_a.isNull() or img_b.isNull():
        raise RpcError(INVALID_PARAMS, "Could not decode candidate or reference image")

    if img_a.size() != img_b.size():
        img_b = img_b.scaled(
            img_a.size(),
            QtCore.Qt.IgnoreAspectRatio,
            QtCore.Qt.SmoothTransformation,
        )

    w, h = img_a.width(), img_a.height()
    buf_a = bytes(img_a.constBits())
    buf_b = bytes(img_b.constBits())
    total_channels = w * h * 3

    abs_sum = 0
    sq_sum = 0
    diff_bytes = bytearray(w * h * 4) if diff_output_path or return_base64 else None

    for i in range(0, w * h * 4, 4):
        dr = abs(buf_a[i] - buf_b[i])
        dg = abs(buf_a[i + 1] - buf_b[i + 1])
        db = abs(buf_a[i + 2] - buf_b[i + 2])
        abs_sum += dr + dg + db
        sq_sum += dr * dr + dg * dg + db * db
        if diff_bytes is not None:
            diff_bytes[i] = min(255, dr * 2)
            diff_bytes[i + 1] = min(255, dg * 2)
            diff_bytes[i + 2] = min(255, db * 2)
            diff_bytes[i + 3] = 255

    mae = (abs_sum / total_channels) / 255.0 if total_channels else 0.0
    rmse = math.sqrt(sq_sum / total_channels) / 255.0 if total_channels else 0.0
    psnr = 20.0 * math.log10(1.0 / rmse) if rmse > 1e-9 else 100.0

    out: dict[str, Any] = {
        "width": w,
        "height": h,
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
        "psnr_db": round(psnr, 2),
        "similarity_pct": round(max(0.0, (1.0 - rmse) * 100.0), 2),
    }

    if diff_bytes is not None:
        diff_img = QtGui.QImage(
            bytes(diff_bytes), w, h, w * 4, QtGui.QImage.Format_RGBA8888
        )
        out_file = diff_output_path or os.path.join(
            tempfile.gettempdir(), "houdini_22_mcp_diff.png"
        )
        diff_img.save(out_file, "PNG")
        out["diff_file_path"] = out_file
        if return_base64 and os.path.isfile(out_file):
            with open(out_file, "rb") as fh:
                out["image_base64"] = base64.b64encode(fh.read()).decode("ascii")
            out["mime_type"] = "image/png"
    return out


@register_handler(
    "sys.capture_turntable",
    mutating=False,
    domain="system_ui",
    description="Capture a multi-angle turntable contact sheet from SceneViewer by orbiting the view around the target.",
)
def capture_turntable(
    steps: int = 4,
    width: int = 512,
    height: int = 512,
    output_path: str | None = None,
    return_base64: bool = True,
) -> dict[str, Any]:
    hou = _hou()
    if not hou.isUIAvailable():
        raise RpcError(INVALID_PARAMS, "UI is not available in headless session")

    steps = max(2, min(int(steps), 12))
    desktop = hou.ui.curDesktop()
    viewer = desktop.paneTabOfType(hou.paneTabType.SceneViewer)
    if viewer is None:
        raise RpcError(INVALID_PARAMS, "No active SceneViewer pane found")

    vp = viewer.curViewport()
    vp.frameAll()
    orig_view = vp.defaultCamera() if hasattr(vp, "defaultCamera") else None
    tmp_dir = tempfile.gettempdir()
    frame_files: list[str] = []

    for idx in range(steps):
        if orig_view is not None and hasattr(orig_view, "setRotation"):
            yaw = (360.0 / steps) * idx
            rot = orig_view.rotation()
            orig_view.setRotation(hou.Matrix3(hou.hmath.buildRotateAboutAxis((0, 1, 0), yaw)) * rot)
        out_file = os.path.join(tmp_dir, f"houdini_22_mcp_turn_{idx}.png")
        flip = viewer.flipbookSettings().stash()
        if hasattr(flip, "outputToMPlay"):
            flip.outputToMPlay(False)
        flip.output(out_file)
        flip.frameRange((hou.frame(), hou.frame()))
        flip.useResolution(True)
        flip.resolution((int(width), int(height)))
        viewer.flipbook(vp, flip)
        frame_files.append(out_file)

    from ..ui.qt_compat import QtGui

    cols = min(4, steps)
    rows = (steps + cols - 1) // cols
    sheet = QtGui.QImage(cols * int(width), rows * int(height), QtGui.QImage.Format_RGBA8888)
    sheet.fill(QtGui.QColor(24, 24, 24))
    painter = QtGui.QPainter(sheet)
    for idx, fpath in enumerate(frame_files):
        if os.path.isfile(fpath):
            img = QtGui.QImage(fpath)
            c = idx % cols
            r = idx // cols
            painter.drawImage(c * int(width), r * int(height), img)
    painter.end()

    sheet_path = output_path or os.path.join(tmp_dir, "houdini_22_mcp_turntable.png")
    sheet.save(sheet_path, "PNG")
    res: dict[str, Any] = {
        "steps": steps,
        "sheet_path": sheet_path,
        "frames": frame_files,
    }
    if return_base64 and os.path.isfile(sheet_path):
        with open(sheet_path, "rb") as fh:
            res["image_base64"] = base64.b64encode(fh.read()).decode("ascii")
        res["mime_type"] = "image/png"
    return res


@register_handler(
    "sys.profile_network",
    mutating=False,
    domain="system_ui",
    description="Profile node cook times under a network path and rank the slowest bottleneck nodes in milliseconds.",
)
def profile_network(
    network_path: str = "/obj",
    recursive: bool = True,
    force_recook: bool = False,
    limit: int = 30,
) -> dict[str, Any]:
    import time

    hou = _hou()
    root = hou.node(network_path)
    if root is None:
        raise RpcError(INVALID_PARAMS, f"Network not found: {network_path}")

    timings: list[dict[str, Any]] = []

    def _walk(node: Any) -> None:
        for child in node.children():
            t0 = time.perf_counter()
            err = None
            if hasattr(child, "cook"):
                try:
                    child.cook(force=bool(force_recook))
                except Exception as exc:
                    err = str(exc)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            timings.append(
                {
                    "path": child.path(),
                    "type": child.type().name(),
                    "cook_ms": round(dt_ms, 3),
                    "error": err,
                }
            )
            if recursive and child.children():
                _walk(child)

    _walk(root)
    timings.sort(key=lambda x: x["cook_ms"], reverse=True)
    total_ms = sum(t["cook_ms"] for t in timings)
    return {
        "network": root.path(),
        "node_count": len(timings),
        "total_ms": round(total_ms, 3),
        "slowest_nodes": timings[: int(limit)],
    }


_JOBS: dict[str, dict[str, Any]] = {}


@register_handler(
    "sys.job_manage",
    mutating=True,
    domain="system_ui",
    description="Track or run long-running background cook/render jobs (list, start, status, cancel) without blocking MCP timeouts.",
)
def job_manage(
    action: str = "list",
    job_id: str | None = None,
    node_path: str | None = None,
    job_type: str = "cook",
) -> dict[str, Any]:
    import threading
    import time
    import uuid

    hou = _hou()
    act = action.lower()
    if act == "list":
        return {"count": len(_JOBS), "jobs": list(_JOBS.values())}

    if act == "status":
        if not job_id or job_id not in _JOBS:
            raise RpcError(INVALID_PARAMS, f"Job not found: {job_id}")
        return dict(_JOBS[job_id])

    if act == "cancel":
        if not job_id or job_id not in _JOBS:
            raise RpcError(INVALID_PARAMS, f"Job not found: {job_id}")
        _JOBS[job_id]["cancelled"] = True
        _JOBS[job_id]["status"] = "cancelled"
        return dict(_JOBS[job_id])

    if act == "start":
        if not node_path:
            raise RpcError(INVALID_PARAMS, "'node_path' is required for action='start'")
        node = hou.node(node_path)
        if node is None:
            raise RpcError(INVALID_PARAMS, f"Node not found: {node_path}")
        jid = uuid.uuid4().hex[:10]
        _JOBS[jid] = {
            "job_id": jid,
            "node_path": node_path,
            "job_type": job_type,
            "status": "running",
            "started_at": time.time(),
            "finished_at": None,
            "error": None,
            "cancelled": False,
        }

        def _worker() -> None:
            try:
                if job_type == "render" and hasattr(node, "render"):
                    node.render()
                elif hasattr(node, "cookWorkItems"):
                    node.cookWorkItems(block=True)
                elif hasattr(node, "cook"):
                    node.cook(force=True)
                if not _JOBS[jid]["cancelled"]:
                    _JOBS[jid]["status"] = "completed"
            except Exception as exc:
                _JOBS[jid]["status"] = "failed"
                _JOBS[jid]["error"] = str(exc)
            finally:
                _JOBS[jid]["finished_at"] = time.time()

        t = threading.Thread(target=_worker, name=f"H22Job-{jid}", daemon=True)
        t.start()
        return dict(_JOBS[jid])

    raise RpcError(
        INVALID_PARAMS,
        f"Unknown job action '{action}'. Use list, start, status, cancel.",
    )
