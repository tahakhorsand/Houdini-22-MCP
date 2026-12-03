"""Solaris / LOPs / USD, MaterialX, Karma XPU, and Hydra viewport domain handlers."""

from __future__ import annotations

from typing import Any

from ..dispatcher import RpcError, register_handler
from ..protocol import INVALID_PARAMS


def _hou() -> Any:
    import hou  # type: ignore

    return hou


def _require_lop_stage(node_path: str) -> tuple[Any, Any]:
    hou = _hou()
    node = hou.node(node_path)
    if node is None:
        raise RpcError(INVALID_PARAMS, f"LOP node not found: {node_path}")
    stage = node.stage() if hasattr(node, "stage") else None
    if stage is None:
        raise RpcError(
            INVALID_PARAMS, f"LOP node {node_path} did not yield a USD stage"
        )
    return node, stage


@register_handler(
    "solaris.stage_tree",
    mutating=False,
    domain="solaris",
    description="Traverse the USD stage scene graph of a LOP node with depth and type filters.",
)
def stage_tree(
    node_path: str,
    root_prim: str = "/",
    max_depth: int = 4,
    type_filter: str | None = None,
    limit: int = 300,
) -> dict[str, Any]:
    node, stage = _require_lop_stage(node_path)
    start_prim = stage.GetPrimAtPath(root_prim)
    if not start_prim or not start_prim.IsValid():
        raise RpcError(INVALID_PARAMS, f"USD prim not found: {root_prim}")

    prims: list[dict[str, Any]] = []

    def _walk(prim: Any, depth: int) -> None:
        if len(prims) >= limit:
            return
        ptype = prim.GetTypeName()
        if prim.GetPath().pathString != "/" and (
            not type_filter or ptype == type_filter
        ):
            prims.append(
                {
                    "path": prim.GetPath().pathString,
                    "name": prim.GetName(),
                    "type": ptype,
                    "active": bool(prim.IsActive()),
                    "kind": str(prim.GetMetadata("kind") or ""),
                    "depth": depth,
                }
            )
        if depth < max_depth:
            for child in prim.GetChildren():
                _walk(child, depth + 1)

    _walk(start_prim, 0)
    return {
        "node": node.path(),
        "root_prim": root_prim,
        "count": len(prims),
        "truncated": len(prims) >= limit,
        "prims": prims,
    }


@register_handler(
    "solaris.inspect_prim",
    mutating=False,
    domain="solaris",
    description="Inspect a USD prim's attributes, relationships, variants, and metadata on a LOP stage.",
)
def inspect_prim(node_path: str, prim_path: str) -> dict[str, Any]:
    node, stage = _require_lop_stage(node_path)
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        raise RpcError(INVALID_PARAMS, f"USD prim not found: {prim_path}")

    attrs: dict[str, Any] = {}
    for attr in prim.GetAttributes():
        try:
            val = attr.Get()
            if val is None:
                val_repr = None
            else:
                val_str = str(val)
                val_repr = (
                    val_str[:300] + "...(truncated)"
                    if len(val_str) > 300
                    else val_str
                )
            attrs[attr.GetName()] = {
                "type": str(attr.GetTypeName()),
                "value": val_repr,
            }
        except Exception:
            attrs[attr.GetName()] = {"type": str(attr.GetTypeName()), "value": "<unreadable>"}

    rels: dict[str, list[str]] = {}
    for rel in prim.GetRelationships():
        try:
            rels[rel.GetName()] = [str(t) for t in rel.GetTargets()]
        except Exception:
            rels[rel.GetName()] = []

    vsets: dict[str, dict[str, Any]] = {}
    if hasattr(prim, "GetVariantSets"):
        vs_mgr = prim.GetVariantSets()
        for name in vs_mgr.GetNames():
            vs = vs_mgr.GetVariantSet(name)
            vsets[name] = {
                "selection": vs.GetVariantSelection(),
                "options": list(vs.GetVariantNames()),
            }

    return {
        "node": node.path(),
        "prim_path": prim.GetPath().pathString,
        "type": prim.GetTypeName(),
        "active": bool(prim.IsActive()),
        "attributes": attrs,
        "relationships": rels,
        "variant_sets": vsets,
    }


@register_handler(
    "solaris.set_variant",
    mutating=True,
    domain="solaris",
    description="Create a Set Variant LOP node to select a USD variant on a prim.",
)
def set_variant(
    parent_path: str = "/stage",
    prim_pattern: str = "/world/*",
    variant_set: str = "modelingVariant",
    variant_name: str = "default",
    input_node_path: str | None = None,
    node_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = hou.node(parent_path)
    if parent is None:
        raise RpcError(INVALID_PARAMS, f"Parent LOP network not found: {parent_path}")
    node = parent.createNode("setvariant", node_name=node_name)
    if input_node_path:
        src = hou.node(input_node_path)
        if src is None:
            raise RpcError(INVALID_PARAMS, f"Input node not found: {input_node_path}")
        node.setInput(0, src, 0)
    if node.parm("primpattern1") is not None:
        node.parm("primpattern1").set(prim_pattern)
    if node.parm("variantset1") is not None:
        node.parm("variantset1").set(variant_set)
    if node.parm("variantname1") is not None:
        node.parm("variantname1").set(variant_name)
    return {
        "node": node.path(),
        "prim_pattern": prim_pattern,
        "variant_set": variant_set,
        "variant_name": variant_name,
    }


@register_handler(
    "solaris.create_light",
    mutating=True,
    domain="solaris",
    description="Create and configure a Solaris USD Light (distant, dome, sphere, rect, disk) in /stage.",
)
def create_light(
    parent_path: str = "/stage",
    light_type: str = "dome",
    prim_path: str = "/lights/light1",
    intensity: float = 1.0,
    exposure: float = 0.0,
    color: list[float] | None = None,
    texture_file: str | None = None,
    input_node_path: str | None = None,
    node_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = hou.node(parent_path)
    if parent is None:
        raise RpcError(INVALID_PARAMS, f"Parent LOP network not found: {parent_path}")

    ltype = light_type.lower()
    if ltype == "dome":
        try:
            node = parent.createNode("domelight::2.0", node_name=node_name)
        except Exception:
            node = parent.createNode("domelight", node_name=node_name)
    else:
        try:
            node = parent.createNode("light::2.0", node_name=node_name)
        except Exception:
            node = parent.createNode("light", node_name=node_name)
        type_map = {
            "point": "point",
            "sphere": "sphere",
            "distant": "distant",
            "rect": "rect",
            "grid": "rect",
            "disk": "disk",
            "cylinder": "cylinder",
        }
        if node.parm("lighttype") is not None and ltype in type_map:
            node.parm("lighttype").set(type_map[ltype])

    if input_node_path:
        src = hou.node(input_node_path)
        if src is not None:
            node.setInput(0, src, 0)

    if node.parm("primpath") is not None:
        node.parm("primpath").set(prim_path)
    if node.parm("xn__inputsintensity_i0a") is not None:
        node.parm("xn__inputsintensity_i0a").set(float(intensity))
    elif node.parm("intensity") is not None:
        node.parm("intensity").set(float(intensity))
    if node.parm("xn__inputsexposure_vya") is not None:
        node.parm("xn__inputsexposure_vya").set(float(exposure))
    elif node.parm("exposure") is not None:
        node.parm("exposure").set(float(exposure))
    if color and len(color) >= 3:
        for pname in ("xn__inputscolor_zta", "color"):
            pt = node.parmTuple(pname)
            if pt is not None:
                pt.set((float(color[0]), float(color[1]), float(color[2])))
                break
    if texture_file:
        for pname in ("xn__inputstexturefile_r3a", "texturefile"):
            p = node.parm(pname)
            if p is not None:
                p.set(texture_file)
                break

    return {"node": node.path(), "light_type": ltype, "prim_path": prim_path}


@register_handler(
    "solaris.light_link",
    mutating=True,
    domain="solaris",
    description="Create a Light Linker LOP node to include or exclude geometry prims from a light.",
)
def light_link(
    parent_path: str = "/stage",
    light_pattern: str = "/lights/*",
    geometry_pattern: str = "/world/*",
    rule: str = "include",
    input_node_path: str | None = None,
    node_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = hou.node(parent_path)
    if parent is None:
        raise RpcError(INVALID_PARAMS, f"Parent LOP network not found: {parent_path}")
    node = parent.createNode("lightlinker", node_name=node_name)
    if input_node_path:
        src = hou.node(input_node_path)
        if src is not None:
            node.setInput(0, src, 0)
    if node.parm("lightprimpattern1") is not None:
        node.parm("lightprimpattern1").set(light_pattern)
    if node.parm("primpattern1") is not None:
        node.parm("primpattern1").set(geometry_pattern)
    if node.parm("rule1") is not None:
        node.parm("rule1").set(0 if rule.lower() == "include" else 1)
    return {
        "node": node.path(),
        "light_pattern": light_pattern,
        "geometry_pattern": geometry_pattern,
        "rule": rule.lower(),
    }


@register_handler(
    "solaris.create_materialx_graph",
    mutating=True,
    domain="solaris",
    description="Create a Material Library LOP with a MaterialX Standard Surface shader and optionally assign it to a USD prim pattern.",
)
def create_materialx_graph(
    parent_path: str = "/stage",
    material_name: str = "mtlx_surface",
    base_color: list[float] | None = None,
    roughness: float = 0.35,
    metallic: float = 0.0,
    assign_to_prim_pattern: str | None = None,
    input_node_path: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = hou.node(parent_path)
    if parent is None:
        raise RpcError(INVALID_PARAMS, f"Parent LOP network not found: {parent_path}")

    mat_lib = parent.createNode("materiallibrary", node_name=f"{material_name}_lib")
    if input_node_path:
        src = hou.node(input_node_path)
        if src is not None:
            mat_lib.setInput(0, src, 0)

    shader = mat_lib.createNode("mtlxstandard_surface", node_name=material_name)
    if base_color and len(base_color) >= 3:
        pt = shader.parmTuple("base_color")
        if pt is not None:
            pt.set((float(base_color[0]), float(base_color[1]), float(base_color[2])))
    if shader.parm("specular_roughness") is not None:
        shader.parm("specular_roughness").set(float(roughness))
    if shader.parm("metalness") is not None:
        shader.parm("metalness").set(float(metallic))

    mat_path = f"/materials/{material_name}"
    assign_node = None
    if assign_to_prim_pattern:
        assign_node = parent.createNode("assignmaterial", node_name=f"assign_{material_name}")
        assign_node.setInput(0, mat_lib, 0)
        if assign_node.parm("primpattern1") is not None:
            assign_node.parm("primpattern1").set(assign_to_prim_pattern)
        if assign_node.parm("matspecpath1") is not None:
            assign_node.parm("matspecpath1").set(mat_path)

    return {
        "material_library": mat_lib.path(),
        "shader": shader.path(),
        "material_prim": mat_path,
        "assign_node": assign_node.path() if assign_node else None,
    }


@register_handler(
    "solaris.karma_setup",
    mutating=True,
    domain="solaris",
    description="Create and configure Karma Render Settings (XPU/CPU, samples, resolution, camera) + USD Render ROP.",
)
def karma_setup(
    parent_path: str = "/stage",
    engine: str = "xpu",
    samples: int = 64,
    resolution: list[int] | None = None,
    camera_prim: str = "/cameras/camera1",
    output_picture: str = "$HIP/render/karma.$F4.exr",
    input_node_path: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = hou.node(parent_path)
    if parent is None:
        raise RpcError(INVALID_PARAMS, f"Parent LOP network not found: {parent_path}")

    krs = parent.createNode("karmarendersettings", node_name="karma_settings")
    if input_node_path:
        src = hou.node(input_node_path)
        if src is not None:
            krs.setInput(0, src, 0)

    if krs.parm("engine") is not None:
        krs.parm("engine").set("xpu" if engine.lower() == "xpu" else "cpu")
    if krs.parm("pathtracedsamples") is not None:
        krs.parm("pathtracedsamples").set(int(samples))
    if krs.parm("camera") is not None:
        krs.parm("camera").set(camera_prim)
    if resolution and len(resolution) >= 2:
        pt = krs.parmTuple("resolution")
        if pt is not None:
            pt.set((int(resolution[0]), int(resolution[1])))
    if krs.parm("picture") is not None:
        krs.parm("picture").set(output_picture)

    rop = parent.createNode("usdrender_rop", node_name="karma_rop")
    rop.setInput(0, krs, 0)
    if rop.parm("renderer") is not None:
        rop.parm("renderer").set("BRAY_HdKarmaXPU" if engine.lower() == "xpu" else "BRAY_HdKarma")
    if rop.parm("outputimage") is not None:
        rop.parm("outputimage").set(output_picture)

    return {
        "render_settings": krs.path(),
        "render_rop": rop.path(),
        "engine": engine.lower(),
        "samples": int(samples),
        "camera": camera_prim,
        "output_picture": output_picture,
    }


@register_handler(
    "solaris.set_hydra_delegate",
    mutating=True,
    domain="solaris",
    description="Switch the active Scene Viewer Hydra render delegate (e.g. Houdini GL, Karma CPU, Karma XPU).",
)
def set_hydra_delegate(delegate_name: str = "BRAY_HdKarmaXPU") -> dict[str, Any]:
    hou = _hou()
    if not hou.isUIAvailable():
        raise RpcError(INVALID_PARAMS, "UI is not available in headless session")
    desktop = hou.ui.curDesktop()
    viewer = desktop.paneTabOfType(hou.paneTabType.SceneViewer)
    if viewer is None:
        raise RpcError(INVALID_PARAMS, "No active SceneViewer pane found")
    vp = viewer.curViewport()
    if hasattr(vp, "settings") and hasattr(vp.settings(), "setRenderer"):
        vp.settings().setRenderer(delegate_name)
    elif hasattr(viewer, "setHydraRenderer"):
        viewer.setHydraRenderer(delegate_name)
    return {"viewport": vp.name(), "delegate": delegate_name}


@register_handler(
    "solaris.inspect_layers",
    mutating=False,
    domain="solaris",
    description="Inspect USD stage layers (root layer, sublayers, session layer, muted layers) and composition info on a LOP node.",
)
def inspect_layers(node_path: str) -> dict[str, Any]:
    node, stage = _require_lop_stage(node_path)
    root_layer = stage.GetRootLayer() if hasattr(stage, "GetRootLayer") else None
    session_layer = stage.GetSessionLayer() if hasattr(stage, "GetSessionLayer") else None
    muted = list(stage.GetMutedLayers()) if hasattr(stage, "GetMutedLayers") else []

    used_layers: list[str] = []
    if hasattr(stage, "GetUsedLayers"):
        for lyr in stage.GetUsedLayers():
            used_layers.append(getattr(lyr, "identifier", str(lyr)))

    sublayers: list[str] = []
    if root_layer is not None and hasattr(root_layer, "subLayerPaths"):
        sublayers = list(root_layer.subLayerPaths)

    return {
        "node": node.path(),
        "root_layer": getattr(root_layer, "identifier", None) if root_layer else None,
        "session_layer": getattr(session_layer, "identifier", None) if session_layer else None,
        "sublayers": sublayers,
        "muted_layers": muted,
        "used_layers": used_layers[:100],
    }
