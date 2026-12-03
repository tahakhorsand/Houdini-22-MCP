"""VOP network builder and KineFX / APEX Rigging handlers."""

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
    "vop.build_network",
    mutating=True,
    domain="geometry",
    description="Create VOP nodes (in attribvop / materialbuilder / vopnet) with $alias support and wire by connector name or index.",
)
def vop_build_network(
    parent_path: str,
    nodes: list[dict[str, Any]],
    connections: list[dict[str, Any]] | None = None,
    auto_layout: bool = True,
) -> dict[str, Any]:
    if not isinstance(nodes, list) or not nodes:
        raise RpcError(INVALID_PARAMS, "'nodes' must be a non-empty list")
    parent = _require_node(parent_path)
    aliases: dict[str, str] = {}
    created: list[str] = []

    for spec in nodes:
        ntype = spec["node_type"]
        nname = spec.get("name")
        node = parent.createNode(ntype, node_name=nname)
        if spec.get("parms"):
            for k, v in spec["parms"].items():
                p = node.parm(k)
                if p is not None:
                    p.set(v)
                else:
                    pt = node.parmTuple(k)
                    if pt is not None:
                        pt.set(tuple(v) if isinstance(v, list) else v)
        created.append(node.path())
        alias = spec.get("alias")
        if alias:
            aliases[alias] = node.path()

    wired: list[dict[str, Any]] = []
    for conn in connections or []:
        raw_src = conn["source"]
        raw_dst = conn["target"]
        src_path = aliases[raw_src[1:]] if isinstance(raw_src, str) and raw_src.startswith("$") and raw_src[1:] in aliases else raw_src
        dst_path = aliases[raw_dst[1:]] if isinstance(raw_dst, str) and raw_dst.startswith("$") and raw_dst[1:] in aliases else raw_dst
        src = _require_node(src_path)
        dst = _require_node(dst_path)

        out_ref = conn.get("output", 0)
        if isinstance(out_ref, str) and hasattr(src, "outputIndex"):
            out_idx = src.outputIndex(out_ref)
            if out_idx < 0:
                raise RpcError(INVALID_PARAMS, f"Output connector '{out_ref}' not found on {src.path()}")
        else:
            out_idx = int(out_ref)

        in_ref = conn.get("input", 0)
        if isinstance(in_ref, str) and hasattr(dst, "inputIndex"):
            in_idx = dst.inputIndex(in_ref)
            if in_idx < 0:
                raise RpcError(INVALID_PARAMS, f"Input connector '{in_ref}' not found on {dst.path()}")
        else:
            in_idx = int(in_ref)

        dst.setInput(in_idx, src, out_idx)
        wired.append({"source": src.path(), "output_index": out_idx, "target": dst.path(), "input_index": in_idx})

    if auto_layout and hasattr(parent, "layoutChildren"):
        parent.layoutChildren()

    return {
        "parent": parent.path(),
        "created": created,
        "aliases": aliases,
        "connections": wired,
    }


@register_handler(
    "rig.inspect_skeleton",
    mutating=False,
    domain="animation",
    description="Inspect a KineFX SOP skeleton: joint count, joint names, and positions.",
)
def inspect_skeleton(node_path: str, limit: int = 100) -> dict[str, Any]:
    node = _require_node(node_path)
    geo = node.geometry() if hasattr(node, "geometry") else None
    if geo is None:
        raise RpcError(INVALID_PARAMS, f"Node {node_path} has no cooked SOP geometry")

    points = list(geo.points())
    has_name = any(a.name() == "name" for a in geo.pointAttribs())
    joints: list[dict[str, Any]] = []
    for pt in points[: int(limit)]:
        entry: dict[str, Any] = {"point": pt.number()}
        if has_name:
            entry["name"] = pt.attribValue("name")
        p_val = pt.attribValue("P")
        if p_val is not None:
            entry["position"] = list(p_val)
        joints.append(entry)

    return {
        "node": node.path(),
        "joint_count": len(points),
        "bone_prims": len(geo.prims()),
        "joints": joints,
    }


@register_handler(
    "rig.create_kinefx_chain",
    mutating=True,
    domain="animation",
    description="Create a KineFX skeleton SOP (and optional rigpose SOP) inside a geo network.",
)
def create_kinefx_chain(
    parent_path: str,
    joints: int = 3,
    name: str = "skeleton1",
    add_rigpose: bool = True,
    input_node_path: str | None = None,
) -> dict[str, Any]:
    parent = _require_node(parent_path)
    skel = parent.createNode("skeleton", node_name=name)
    if input_node_path:
        skel.setInput(0, _require_node(input_node_path), 0)
    if skel.parm("numjoints") is not None:
        skel.parm("numjoints").set(int(joints))

    pose_path = None
    if add_rigpose:
        pose = parent.createNode("rigpose", node_name=f"{name}_pose")
        pose.setInput(0, skel, 0)
        pose_path = pose.path()

    if hasattr(parent, "layoutChildren"):
        parent.layoutChildren()

    return {
        "skeleton": skel.path(),
        "rigpose": pose_path,
        "joints": int(joints),
    }


@register_handler(
    "rig.inspect_apex_graph",
    mutating=False,
    domain="animation",
    description="Inspect a Houdini 22 APEX graph SOP or packed APEX rig geometry (nodes, callbacks, properties).",
)
def inspect_apex_graph(node_path: str, limit: int = 100) -> dict[str, Any]:
    node = _require_node(node_path)
    geo = node.geometry() if hasattr(node, "geometry") else None
    if geo is None:
        raise RpcError(INVALID_PARAMS, f"Node {node_path} has no cooked SOP geometry")

    point_attribs = [a.name() for a in geo.pointAttribs()]
    prim_attribs = [a.name() for a in geo.primAttribs()]
    has_name = "name" in point_attribs
    has_cb = "callback" in point_attribs

    apex_nodes: list[dict[str, Any]] = []
    for pt in list(geo.points())[: int(limit)]:
        item: dict[str, Any] = {"index": pt.number()}
        if has_name:
            item["name"] = pt.attribValue("name")
        if has_cb:
            item["callback"] = pt.attribValue("callback")
        apex_nodes.append(item)

    return {
        "node": node.path(),
        "apex_node_count": len(geo.points()),
        "apex_wire_count": len(geo.prims()),
        "point_attribs": point_attribs,
        "prim_attribs": prim_attribs,
        "apex_nodes": apex_nodes,
    }
