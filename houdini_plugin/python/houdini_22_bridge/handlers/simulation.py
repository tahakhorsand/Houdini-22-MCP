"""Simulation domain handlers (DOPs, Vellum, Pyro, RBD, Axiom, MOPS, FileCache)."""

from __future__ import annotations

from typing import Any

from ..dispatcher import RpcError, register_handler
from ..protocol import INVALID_PARAMS


def _hou() -> Any:
    import hou  # type: ignore

    return hou


def _require_node(path: str) -> Any:
    hou = _hou()
    node = hou.node(path)
    if node is None:
        raise RpcError(INVALID_PARAMS, f"Node not found: {path}")
    return node


@register_handler(
    "sim.inspect_dop",
    mutating=False,
    domain="simulation",
    description="Inspect a DOP network or DOP node: objects, solvers, subdata, and cook status.",
)
def inspect_dop(node_path: str) -> dict[str, Any]:
    node = _require_node(node_path)
    sim = node.simulation() if hasattr(node, "simulation") else None
    if sim is None and node.parent() is not None and hasattr(node.parent(), "simulation"):
        sim = node.parent().simulation()
    if sim is None:
        raise RpcError(
            INVALID_PARAMS, f"Node {node_path} is not associated with a DOP simulation"
        )
    objects: list[dict[str, Any]] = []
    for obj in sim.objects():
        subdata = list(obj.subData().keys()) if hasattr(obj, "subData") else []
        objects.append(
            {
                "name": obj.name(),
                "objid": obj.objid() if hasattr(obj, "objid") else None,
                "subdata": subdata[:50],
            }
        )
    return {
        "node": node.path(),
        "time": sim.time() if hasattr(sim, "time") else None,
        "memory_usage": sim.memoryUsage() if hasattr(sim, "memoryUsage") else None,
        "objects": objects,
    }


@register_handler(
    "sim.configure_solver",
    mutating=True,
    domain="simulation",
    description="Configure common simulation solver parameters (substeps, timescale, startframe, cache_memory) on DOP/Vellum/Pyro/Axiom solvers.",
)
def configure_solver(
    node_path: str,
    substeps: int | None = None,
    time_scale: float | None = None,
    start_frame: float | None = None,
    cache_memory_mb: int | None = None,
    extra_parms: dict[str, Any] | None = None,
) -> dict[str, Any]:
    node = _require_node(node_path)
    applied: dict[str, Any] = {}

    def _try_set(candidates: tuple[str, ...], value: Any, label: str) -> None:
        for pname in candidates:
            p = node.parm(pname)
            if p is not None:
                p.set(value)
                applied[label] = {pname: p.eval()}
                return

    if substeps is not None:
        _try_set(("substep", "substeps", "minsubsteps", "maxsubsteps"), int(substeps), "substeps")
    if time_scale is not None:
        _try_set(("timescale", "scale_time"), float(time_scale), "time_scale")
    if start_frame is not None:
        _try_set(("startframe",), float(start_frame), "start_frame")
    if cache_memory_mb is not None:
        _try_set(("cachemaxsize", "maxmemory"), int(cache_memory_mb), "cache_memory_mb")

    if extra_parms:
        for k, v in extra_parms.items():
            p = node.parm(k)
            if p is not None:
                p.set(v)
                applied[k] = p.eval()
            else:
                pt = node.parmTuple(k)
                if pt is not None:
                    pt.set(v)
                    applied[k] = list(pt.eval())
                else:
                    raise RpcError(INVALID_PARAMS, f"Solver parameter '{k}' not found on {node_path}")

    return {"node": node.path(), "applied": applied}


@register_handler(
    "sim.step_and_cook",
    mutating=True,
    domain="simulation",
    description="Advance timeline across a frame or frame range and cook a simulation/SOP node, returning errors and timing.",
)
def step_and_cook(
    node_path: str,
    start_frame: int | None = None,
    end_frame: int | None = None,
) -> dict[str, Any]:
    hou = _hou()
    node = _require_node(node_path)
    cur = int(hou.frame())
    sf = int(start_frame) if start_frame is not None else cur
    ef = int(end_frame) if end_frame is not None else sf
    if ef < sf:
        raise RpcError(INVALID_PARAMS, "end_frame must be >= start_frame")

    cooked_frames: list[int] = []
    for f in range(sf, ef + 1):
        hou.setFrame(f)
        if hasattr(node, "cook"):
            node.cook(force=True)
        cooked_frames.append(f)

    return {
        "node": node.path(),
        "cooked_frames": cooked_frames,
        "current_frame": int(hou.frame()),
        "errors": list(node.errors()) if hasattr(node, "errors") else [],
        "warnings": list(node.warnings()) if hasattr(node, "warnings") else [],
    }


@register_handler(
    "sim.reset_sim",
    mutating=True,
    domain="simulation",
    description="Reset simulation cache on a DOP network or solver node.",
)
def reset_sim(node_path: str) -> dict[str, Any]:
    node = _require_node(node_path)
    for btn in ("resetsim", "reset", "clear"):
        p = node.parm(btn)
        if p is not None and hasattr(p, "pressButton"):
            p.pressButton()
            return {"node": node.path(), "reset_button": btn}
    if hasattr(node, "cook"):
        node.cook(force=True)
    return {"node": node.path(), "reset": "recooked"}


@register_handler(
    "sim.cache_manage",
    mutating=True,
    domain="simulation",
    description="Create, configure, or execute a File Cache / Geometry ROP node for simulation caching.",
)
def cache_manage(
    action: str = "create",
    node_path: str | None = None,
    parent_path: str | None = None,
    input_node_path: str | None = None,
    file_path: str | None = None,
    frame_range: list[int] | None = None,
    node_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    act = action.lower()
    if act == "create":
        if not parent_path:
            raise RpcError(INVALID_PARAMS, "'parent_path' is required for action='create'")
        parent = _require_node(parent_path)
        try:
            node = parent.createNode("filecache::2.0", node_name=node_name)
        except Exception:
            node = parent.createNode("filecache", node_name=node_name)
        if input_node_path:
            node.setInput(0, _require_node(input_node_path), 0)
    else:
        if not node_path:
            raise RpcError(INVALID_PARAMS, "'node_path' is required")
        node = _require_node(node_path)

    if file_path:
        for pname in ("file", "sopoutput", "basedir"):
            p = node.parm(pname)
            if p is not None:
                p.set(file_path)
                break
    if frame_range and len(frame_range) >= 2:
        if node.parm("trange") is not None:
            node.parm("trange").set(1)
        pt = node.parmTuple("f")
        if pt is not None:
            pt.set((int(frame_range[0]), int(frame_range[1]), int(frame_range[2]) if len(frame_range) > 2 else 1))

    if act == "cook":
        if node.parm("execute") is not None:
            node.parm("execute").pressButton()
        elif hasattr(node, "render"):
            node.render()

    return {
        "node": node.path(),
        "type": node.type().name(),
        "action": act,
        "errors": list(node.errors()) if hasattr(node, "errors") else [],
    }


@register_handler(
    "sim.list_installed_toolkits",
    mutating=False,
    domain="simulation",
    description="Detect installed third-party / ecosystem Houdini toolkits (Axiom, MOPS, qLib, Modeler, Labs) and list their node types.",
)
def list_installed_toolkits(filter_prefix: str = "") -> dict[str, Any]:
    hou = _hou()
    known_prefixes = {
        "axiom": ("axiom",),
        "mops": ("mops", "MOPS"),
        "qlib": ("qLib", "ql_"),
        "modeler": ("modeler", "dm_"),
        "labs": ("labs::",),
    }
    found: dict[str, list[str]] = {k: [] for k in known_prefixes}
    cats = hou.nodeTypeCategories()
    for cat_name in ("Sop", "Dop", "Object", "Lop"):
        cat = cats.get(cat_name)
        if cat is None:
            continue
        for tname in cat.nodeTypes().keys():
            if filter_prefix and filter_prefix.lower() not in tname.lower():
                continue
            for kit, prefixes in known_prefixes.items():
                if any(p.lower() in tname.lower() for p in prefixes):
                    found[kit].append(f"{cat_name}:{tname}")
    return {
        "toolkits": {k: sorted(v)[:100] for k, v in found.items() if v},
    }
