"""Copernicus (COPs GPU) and TOPs / PDG domain handlers."""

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
    "cops.list_and_inspect",
    mutating=False,
    domain="cops_tops",
    description="Inspect a Copernicus /img or SOP copnet network: child nodes, planes/layers, resolution, and cook errors.",
)
def cops_list_and_inspect(network_path: str = "/img") -> dict[str, Any]:
    net = _require_node(network_path)
    nodes_info: list[dict[str, Any]] = []
    for child in net.children():
        info: dict[str, Any] = {
            "path": child.path(),
            "name": child.name(),
            "type": child.type().name(),
            "errors": list(child.errors()) if hasattr(child, "errors") else [],
        }
        if hasattr(child, "xRes") and hasattr(child, "yRes"):
            try:
                info["resolution"] = [int(child.xRes()), int(child.yRes())]
            except Exception:
                pass
        if hasattr(child, "planes"):
            try:
                info["planes"] = list(child.planes())
            except Exception:
                pass
        nodes_info.append(info)
    return {
        "network": net.path(),
        "count": len(nodes_info),
        "nodes": nodes_info,
    }


@register_handler(
    "cops.create_graph_and_export",
    mutating=True,
    domain="cops_tops",
    description="Create/wire Copernicus nodes inside /img or a copnet and optionally export an image via rop_image.",
)
def cops_create_graph_and_export(
    network_path: str = "/img",
    node_type: str = "noise",
    node_name: str | None = None,
    parms: dict[str, Any] | None = None,
    input_node_path: str | None = None,
    export_file_path: str | None = None,
) -> dict[str, Any]:
    net = _require_node(network_path)
    # Create a copnet if user targeted /img directly and wants a Copernicus subnet
    node = net.createNode(node_type, node_name=node_name)
    if input_node_path:
        node.setInput(0, _require_node(input_node_path), 0)
    if parms:
        for k, v in parms.items():
            p = node.parm(k)
            if p is not None:
                p.set(v)
            else:
                pt = node.parmTuple(k)
                if pt is not None:
                    pt.set(v)
                else:
                    raise RpcError(INVALID_PARAMS, f"Parameter '{k}' not found on {node.path()}")

    rop_path = None
    if export_file_path:
        rop = net.createNode("rop_image", node_name=f"{node.name()}_rop")
        rop.setInput(0, node, 0)
        for pname in ("copoutput", "output", "filename"):
            p = rop.parm(pname)
            if p is not None:
                p.set(export_file_path)
                break
        if hasattr(rop, "render"):
            rop.render()
        rop_path = rop.path()

    return {
        "node": node.path(),
        "type": node.type().name(),
        "rop": rop_path,
        "exported_to": export_file_path,
        "errors": list(node.errors()) if hasattr(node, "errors") else [],
    }


@register_handler(
    "tops.inspect_graph",
    mutating=False,
    domain="cops_tops",
    description="Inspect a TOP / PDG network: TOP nodes and PDG work item states (waiting, cooking, cooked, failed).",
)
def tops_inspect_graph(network_path: str = "/tasks") -> dict[str, Any]:
    net = _require_node(network_path)
    items: list[dict[str, Any]] = []
    for child in net.children():
        entry: dict[str, Any] = {
            "path": child.path(),
            "name": child.name(),
            "type": child.type().name(),
            "errors": list(child.errors()) if hasattr(child, "errors") else [],
        }
        if hasattr(child, "getPDGNode"):
            try:
                pdg_node = child.getPDGNode()
                if pdg_node is not None and hasattr(pdg_node, "workItems"):
                    wis = pdg_node.workItems
                    counts: dict[str, int] = {}
                    for wi in wis:
                        st = str(wi.state).split(".")[-1]
                        counts[st] = counts.get(st, 0) + 1
                    entry["work_item_counts"] = counts
                    entry["total_work_items"] = len(wis)
            except Exception:
                pass
        items.append(entry)
    return {"network": net.path(), "count": len(items), "nodes": items}


@register_handler(
    "tops.cook_or_dirty",
    mutating=True,
    domain="cops_tops",
    description="Cook, dirty, or cancel a TOP/PDG node or network and return work item status and errors.",
)
def tops_cook_or_dirty(
    node_path: str,
    action: str = "cook",
    block: bool = True,
) -> dict[str, Any]:
    node = _require_node(node_path)
    act = action.lower()
    if act == "cook":
        if hasattr(node, "cookWorkItems"):
            node.cookWorkItems(block=bool(block))
        elif hasattr(node, "cook"):
            node.cook(force=True)
    elif act == "dirty":
        if hasattr(node, "dirtyAllTasks"):
            node.dirtyAllTasks(False)
        elif hasattr(node, "dirtyWorkItems"):
            node.dirtyWorkItems(False)
    elif act == "cancel":
        if hasattr(node, "cancelCook"):
            node.cancelCook()
    else:
        raise RpcError(
            INVALID_PARAMS, f"Unknown TOP action '{action}'. Use cook, dirty, or cancel."
        )

    return {
        "node": node.path(),
        "action": act,
        "errors": list(node.errors()) if hasattr(node, "errors") else [],
        "warnings": list(node.warnings()) if hasattr(node, "warnings") else [],
    }
