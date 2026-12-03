"""Graph & Node Network domain handlers (nodes, wiring, flags, batch atomic ops, layout)."""

from __future__ import annotations

import fnmatch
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


def _node_summary(node: Any, include_connections: bool = False) -> dict[str, Any]:
    hou = _hou()
    pos = node.position()
    info: dict[str, Any] = {
        "path": node.path(),
        "name": node.name(),
        "type": node.type().name(),
        "category": node.type().category().name(),
        "position": [round(pos[0], 3), round(pos[1], 3)],
        "errors": list(node.errors()) if hasattr(node, "errors") else [],
        "warnings": list(node.warnings()) if hasattr(node, "warnings") else [],
    }
    flags: dict[str, bool] = {}
    for flag_name, getter in (
        ("display", "isDisplayFlagSet"),
        ("render", "isRenderFlagSet"),
        ("bypass", "isBypassed"),
        ("template", "isTemplateFlagSet"),
    ):
        if hasattr(node, getter):
            try:
                flags[flag_name] = bool(getattr(node, getter)())
            except Exception:
                pass
    if flags:
        info["flags"] = flags

    if include_connections:
        inputs = []
        for idx, inp in enumerate(node.inputs() if hasattr(node, "inputs") else []):
            inputs.append(
                {"index": idx, "path": inp.path() if inp is not None else None}
            )
        outputs = [
            out.path() for out in (node.outputs() if hasattr(node, "outputs") else [])
        ]
        info["inputs"] = inputs
        info["outputs"] = outputs
    return info


@register_handler(
    "graph.create_node",
    mutating=True,
    domain="graph",
    description="Create a node under a parent network with optional parms, position, and color.",
)
def create_node(
    parent_path: str,
    node_type: str,
    name: str | None = None,
    position: list[float] | None = None,
    color: list[float] | None = None,
    exact_type_name: bool = False,
    parms: dict[str, Any] | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = _require_node(parent_path)
    node = parent.createNode(
        node_type,
        node_name=name,
        run_init_scripts=True,
        exact_type_name=exact_type_name,
    )
    if position is not None and len(position) >= 2:
        node.setPosition(hou.Vector2(float(position[0]), float(position[1])))
    if color is not None and len(color) >= 3:
        node.setColor(hou.Color(float(color[0]), float(color[1]), float(color[2])))
    if parms:
        for k, v in parms.items():
            p = node.parm(k)
            if p is not None:
                p.set(v)
            else:
                pt = node.parmTuple(k)
                if pt is not None:
                    pt.set(tuple(v) if isinstance(v, list) else v)
                else:
                    raise RpcError(
                        INVALID_PARAMS,
                        f"Parameter '{k}' not found on created node {node.path()}",
                    )
    return _node_summary(node, include_connections=True)


@register_handler(
    "graph.delete_node",
    mutating=True,
    destructive=True,
    domain="graph",
    description="Delete one or more nodes by path.",
)
def delete_node(
    node_path: str | None = None,
    node_paths: list[str] | None = None,
) -> dict[str, Any]:
    hou = _hou()
    paths: list[str] = []
    if node_path:
        paths.append(node_path)
    if node_paths:
        paths.extend(node_paths)
    if not paths:
        raise RpcError(INVALID_PARAMS, "Provide 'node_path' or 'node_paths'")

    # Delete deepest paths first and ignore paths already destroyed by parent deletion.
    unique_sorted = sorted(set(paths), key=lambda p: p.count("/"), reverse=True)
    deleted: list[str] = []
    for p in unique_sorted:
        node = hou.node(p)
        if node is None:
            if not deleted:
                raise RpcError(INVALID_PARAMS, f"Node not found: {p}")
            continue
        node.destroy()
        deleted.append(p)
    return {"deleted": deleted, "count": len(deleted)}


@register_handler(
    "graph.rename_node",
    mutating=True,
    domain="graph",
    description="Rename an existing node.",
)
def rename_node(node_path: str, new_name: str) -> dict[str, Any]:
    node = _require_node(node_path)
    old_path = node.path()
    node.setName(new_name, unique_name=True)
    return {"old_path": old_path, "new_path": node.path(), "name": node.name()}


@register_handler(
    "graph.copy_nodes",
    mutating=True,
    domain="graph",
    description="Copy one or more nodes into a destination parent network.",
)
def copy_nodes(
    node_paths: list[str],
    dest_parent_path: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    if not node_paths:
        raise RpcError(INVALID_PARAMS, "'node_paths' cannot be empty")
    nodes = [_require_node(p) for p in node_paths]
    dest = _require_node(dest_parent_path) if dest_parent_path else nodes[0].parent()
    copied = hou.copyNodesTo(nodes, dest)
    return {
        "dest_parent": dest.path(),
        "copied": [_node_summary(n) for n in copied],
    }


@register_handler(
    "graph.get_node_info",
    mutating=False,
    domain="graph",
    description="Inspect detailed metadata, connections, flags, errors, and optionally parameters of a node.",
)
def get_node_info(
    node_path: str,
    include_parms: bool = False,
    include_connections: bool = True,
) -> dict[str, Any]:
    node = _require_node(node_path)
    info = _node_summary(node, include_connections=include_connections)
    info["comment"] = node.comment() if hasattr(node, "comment") else ""
    info["children_count"] = len(node.children()) if hasattr(node, "children") else 0
    if include_parms and hasattr(node, "parms"):
        parms_dict: dict[str, Any] = {}
        for p in node.parms():
            try:
                parms_dict[p.name()] = p.eval()
            except Exception:
                parms_dict[p.name()] = str(p.rawValue()) if hasattr(p, "rawValue") else None
        info["parms"] = parms_dict
    return info


@register_handler(
    "graph.list_children",
    mutating=False,
    domain="graph",
    description="List child nodes under a parent network with optional recursion and type filter.",
)
def list_children(
    parent_path: str = "/obj",
    recursive: bool = False,
    max_depth: int = 3,
    type_filter: str | None = None,
) -> dict[str, Any]:
    parent = _require_node(parent_path)
    results: list[dict[str, Any]] = []

    def _walk(node: Any, depth: int) -> None:
        for child in node.children():
            tname = child.type().name()
            if type_filter is None or fnmatch.fnmatch(tname, type_filter):
                item = _node_summary(child, include_connections=False)
                item["depth"] = depth
                results.append(item)
            if recursive and depth < max_depth:
                _walk(child, depth + 1)

    _walk(parent, 1)
    return {"parent": parent.path(), "count": len(results), "children": results}


@register_handler(
    "graph.find_nodes",
    mutating=False,
    domain="graph",
    description="Search nodes under a root path by name and/or node type glob pattern.",
)
def find_nodes(
    root_path: str = "/",
    name_pattern: str = "*",
    type_pattern: str = "*",
    max_results: int = 200,
) -> dict[str, Any]:
    root = _require_node(root_path)
    matches: list[dict[str, Any]] = []

    def _walk(node: Any) -> None:
        if len(matches) >= max_results:
            return
        for child in node.children():
            if len(matches) >= max_results:
                return
            if fnmatch.fnmatch(child.name(), name_pattern) and fnmatch.fnmatch(
                child.type().name(), type_pattern
            ):
                matches.append(_node_summary(child, include_connections=False))
            _walk(child)

    _walk(root)
    return {
        "root": root.path(),
        "count": len(matches),
        "truncated": len(matches) >= max_results,
        "nodes": matches,
    }


@register_handler(
    "graph.list_node_types",
    mutating=False,
    domain="graph",
    description="List available Houdini node types in a category (Sop, Object, Dop, Lop, Cop, Top, Vop, Driver).",
)
def list_node_types(
    category: str = "Sop",
    filter_text: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    hou = _hou()
    cats = hou.nodeTypeCategories()
    cat = cats.get(category)
    if cat is None:
        raise RpcError(
            INVALID_PARAMS,
            f"Unknown node category '{category}'. Available: {sorted(cats.keys())}",
        )
    ft = filter_text.lower()
    items: list[dict[str, str]] = []
    for name, nt in sorted(cat.nodeTypes().items()):
        desc = nt.description() if hasattr(nt, "description") else name
        if not ft or ft in name.lower() or ft in desc.lower():
            items.append({"name": name, "description": desc})
            if len(items) >= limit:
                break
    return {"category": category, "count": len(items), "node_types": items}


@register_handler(
    "graph.connect_nodes",
    mutating=True,
    domain="graph",
    description="Connect source node output to target node input (by index or input name).",
)
def connect_nodes(
    source_path: str,
    target_path: str,
    input_index: int = 0,
    output_index: int = 0,
    input_name: str | None = None,
) -> dict[str, Any]:
    src = _require_node(source_path)
    dst = _require_node(target_path)
    idx = input_index
    if input_name is not None:
        if hasattr(dst, "inputIndex"):
            idx = dst.inputIndex(input_name)
        if idx < 0:
            raise RpcError(
                INVALID_PARAMS,
                f"Input '{input_name}' not found on {dst.path()}",
            )
    dst.setInput(idx, src, output_index)
    return {
        "source": src.path(),
        "output_index": output_index,
        "target": dst.path(),
        "input_index": idx,
    }


@register_handler(
    "graph.disconnect_input",
    mutating=True,
    domain="graph",
    description="Disconnect a specific input index on a node (or all inputs if input_index is None).",
)
def disconnect_input(
    node_path: str,
    input_index: int | None = 0,
) -> dict[str, Any]:
    node = _require_node(node_path)
    if input_index is None:
        for idx in range(len(node.inputs())):
            node.setInput(idx, None)
        return {"node": node.path(), "disconnected": "all"}
    node.setInput(input_index, None)
    return {"node": node.path(), "disconnected_input": input_index}


@register_handler(
    "graph.insert_node_between",
    mutating=True,
    domain="graph",
    description="Insert a new node cleanly between an existing source and target node.",
)
def insert_node_between(
    source_path: str,
    target_path: str,
    node_type: str,
    input_index: int = 0,
    output_index: int = 0,
    name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    src = _require_node(source_path)
    dst = _require_node(target_path)
    parent = dst.parent()
    new_node = parent.createNode(node_type, node_name=name)
    s_pos = src.position()
    d_pos = dst.position()
    new_node.setPosition(
        hou.Vector2((s_pos[0] + d_pos[0]) * 0.5, (s_pos[1] + d_pos[1]) * 0.5)
    )
    new_node.setInput(0, src, output_index)
    dst.setInput(input_index, new_node, 0)
    return {
        "inserted": _node_summary(new_node, include_connections=True),
        "source": src.path(),
        "target": dst.path(),
        "input_index": input_index,
    }


@register_handler(
    "graph.set_flags",
    mutating=True,
    domain="graph",
    description="Set display, render, bypass, template, or selectable flags on a node.",
)
def set_flags(
    node_path: str,
    display: bool | None = None,
    render: bool | None = None,
    bypass: bool | None = None,
    template: bool | None = None,
    selectable: bool | None = None,
) -> dict[str, Any]:
    node = _require_node(node_path)
    if display is not None and hasattr(node, "setDisplayFlag"):
        node.setDisplayFlag(bool(display))
    if render is not None and hasattr(node, "setRenderFlag"):
        node.setRenderFlag(bool(render))
    if bypass is not None and hasattr(node, "bypass"):
        node.bypass(bool(bypass))
    if template is not None and hasattr(node, "setTemplateFlag"):
        node.setTemplateFlag(bool(template))
    if selectable is not None and hasattr(node, "setSelectableFlag"):
        node.setSelectableFlag(bool(selectable))
    return _node_summary(node, include_connections=False)


def _resolve_alias(value: Any, aliases: dict[str, str]) -> Any:
    if isinstance(value, str) and value.startswith("$"):
        key = value[1:]
        if key in aliases:
            return aliases[key]
    return value


@register_handler(
    "graph.batch_execute",
    mutating=True,
    domain="graph",
    description="Atomic Graph-as-Code execution of multiple create/connect/set_parm/flags/layout ops with $alias references and rollback.",
)
def batch_execute(
    operations: list[dict[str, Any]],
    rollback_on_error: bool = True,
    auto_layout: bool = False,
) -> dict[str, Any]:
    if not isinstance(operations, list) or not operations:
        raise RpcError(INVALID_PARAMS, "'operations' must be a non-empty list")

    aliases: dict[str, str] = {}
    created_paths: list[str] = []
    touched_parents: set[str] = set()
    step_results: list[dict[str, Any]] = []

    try:
        for idx, op in enumerate(operations):
            if not isinstance(op, dict):
                raise RpcError(INVALID_PARAMS, f"Operation #{idx} must be a dict")
            kind = op.get("op")
            if kind == "create":
                parent_path = _resolve_alias(op["parent_path"], aliases)
                res = create_node(
                    parent_path=parent_path,
                    node_type=op["node_type"],
                    name=op.get("name"),
                    position=op.get("position"),
                    color=op.get("color"),
                    exact_type_name=bool(op.get("exact_type_name", False)),
                    parms=op.get("parms"),
                )
                created_paths.append(res["path"])
                touched_parents.add(parent_path)
                alias = op.get("alias")
                if alias:
                    aliases[alias] = res["path"]
                step_results.append({"index": idx, "op": kind, "path": res["path"]})

            elif kind == "connect":
                src = _resolve_alias(op["source_path"], aliases)
                dst = _resolve_alias(op["target_path"], aliases)
                res = connect_nodes(
                    source_path=src,
                    target_path=dst,
                    input_index=int(op.get("input_index", 0)),
                    output_index=int(op.get("output_index", 0)),
                    input_name=op.get("input_name"),
                )
                step_results.append({"index": idx, "op": kind, **res})

            elif kind == "disconnect":
                npath = _resolve_alias(op["node_path"], aliases)
                res = disconnect_input(npath, op.get("input_index", 0))
                step_results.append({"index": idx, "op": kind, **res})

            elif kind == "set_parm":
                npath = _resolve_alias(op["node_path"], aliases)
                node = _require_node(npath)
                parms = op.get("parms")
                if parms is None and "parm_name" in op:
                    parms = {op["parm_name"]: op["value"]}
                if not isinstance(parms, dict):
                    raise RpcError(
                        INVALID_PARAMS,
                        f"Operation #{idx} set_parm requires 'parms' dict or 'parm_name'+'value'",
                    )
                for k, v in parms.items():
                    v_resolved = _resolve_alias(v, aliases)
                    p = node.parm(k)
                    if p is not None:
                        p.set(v_resolved)
                    else:
                        pt = node.parmTuple(k)
                        if pt is not None:
                            pt.set(tuple(v_resolved) if isinstance(v_resolved, list) else v_resolved)
                        else:
                            raise RpcError(
                                INVALID_PARAMS,
                                f"Parameter '{k}' not found on {npath}",
                            )
                step_results.append({"index": idx, "op": kind, "node_path": npath})

            elif kind == "set_flags":
                npath = _resolve_alias(op["node_path"], aliases)
                res = set_flags(
                    node_path=npath,
                    display=op.get("display"),
                    render=op.get("render"),
                    bypass=op.get("bypass"),
                    template=op.get("template"),
                    selectable=op.get("selectable"),
                )
                step_results.append({"index": idx, "op": kind, "node_path": res["path"]})

            elif kind == "set_visuals":
                npath = _resolve_alias(op["node_path"], aliases)
                res = set_visuals(
                    node_path=npath,
                    position=op.get("position"),
                    color=op.get("color"),
                    shape=op.get("shape"),
                    comment=op.get("comment"),
                )
                step_results.append({"index": idx, "op": kind, "node_path": res["path"]})

            elif kind == "layout":
                parent_path = _resolve_alias(op["parent_path"], aliases)
                node_paths = [
                    _resolve_alias(p, aliases) for p in (op.get("node_paths") or [])
                ] or None
                res = layout_children(parent_path=parent_path, node_paths=node_paths)
                step_results.append({"index": idx, "op": kind, **res})

            elif kind == "network_box":
                parent_path = _resolve_alias(op["parent_path"], aliases)
                node_paths = [
                    _resolve_alias(p, aliases) for p in (op.get("node_paths") or [])
                ] or None
                res = create_network_box(
                    parent_path=parent_path,
                    name=op.get("name"),
                    label=op.get("label"),
                    node_paths=node_paths,
                    color=op.get("color"),
                )
                step_results.append({"index": idx, "op": kind, **res})

            elif kind == "sticky_note":
                parent_path = _resolve_alias(op["parent_path"], aliases)
                res = create_sticky_note(
                    parent_path=parent_path,
                    text=op["text"],
                    name=op.get("name"),
                    position=op.get("position"),
                    size=op.get("size"),
                    color=op.get("color"),
                )
                step_results.append({"index": idx, "op": kind, **res})

            else:
                raise RpcError(
                    INVALID_PARAMS,
                    f"Unsupported batch operation '{kind}' at index {idx}",
                )

        if auto_layout:
            for p_path in sorted(touched_parents):
                layout_children(parent_path=p_path)

        return {
            "success": True,
            "operations_executed": len(step_results),
            "aliases": aliases,
            "created_nodes": created_paths,
            "steps": step_results,
        }
    except Exception as exc:
        rolled_back: list[str] = []
        if rollback_on_error and created_paths:
            hou = _hou()
            for p in reversed(created_paths):
                try:
                    n = hou.node(p)
                    if n is not None:
                        n.destroy()
                        rolled_back.append(p)
                except Exception:
                    pass
        if isinstance(exc, RpcError):
            raise RpcError(
                exc.code,
                f"Batch failed and rolled back {len(rolled_back)} nodes: {exc.message}",
                data={"rolled_back": rolled_back},
            ) from exc
        raise RpcError(
            INVALID_PARAMS,
            f"Batch failed ({type(exc).__name__}: {exc}) and rolled back {len(rolled_back)} nodes",
            data={"rolled_back": rolled_back},
        ) from exc


@register_handler(
    "graph.layout_children",
    mutating=True,
    domain="graph",
    description="Auto-layout child nodes cleanly inside a network.",
)
def layout_children(
    parent_path: str,
    node_paths: list[str] | None = None,
    horizontal_spacing: float = -1.0,
    vertical_spacing: float = -1.0,
) -> dict[str, Any]:
    parent = _require_node(parent_path)
    items = tuple(_require_node(p) for p in node_paths) if node_paths else ()
    parent.layoutChildren(
        items=items,
        horizontal_spacing=horizontal_spacing,
        vertical_spacing=vertical_spacing,
    )
    return {
        "parent": parent.path(),
        "laid_out_count": len(items) if items else len(parent.children()),
    }


@register_handler(
    "graph.set_visuals",
    mutating=True,
    domain="graph",
    description="Set position, color, shape, and/or comment on a node.",
)
def set_visuals(
    node_path: str,
    position: list[float] | None = None,
    color: list[float] | None = None,
    shape: str | None = None,
    comment: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    node = _require_node(node_path)
    if position is not None and len(position) >= 2:
        node.setPosition(hou.Vector2(float(position[0]), float(position[1])))
    if color is not None and len(color) >= 3:
        node.setColor(hou.Color(float(color[0]), float(color[1]), float(color[2])))
    if shape is not None and hasattr(node, "setUserData"):
        node.setUserData("nodeshape", shape)
    if comment is not None and hasattr(node, "setComment"):
        node.setComment(comment)
        if hasattr(node, "setGenericFlag") and hasattr(hou, "nodeFlag"):
            node.setGenericFlag(hou.nodeFlag.DisplayComment, bool(comment))
    return _node_summary(node, include_connections=False)


@register_handler(
    "graph.create_network_box",
    mutating=True,
    domain="graph",
    description="Create a network box grouping a set of nodes in a parent network.",
)
def create_network_box(
    parent_path: str,
    name: str | None = None,
    label: str | None = None,
    node_paths: list[str] | None = None,
    color: list[float] | None = None,
    position: list[float] | None = None,
    size: list[float] | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = _require_node(parent_path)
    box = parent.createNetworkBox(name)
    if label is not None:
        box.setComment(label)
    if node_paths:
        for p in node_paths:
            box.addItem(_require_node(p))
        box.fitAroundContents()
    if color is not None and len(color) >= 3:
        box.setColor(hou.Color(float(color[0]), float(color[1]), float(color[2])))
    if position is not None and len(position) >= 2:
        box.setPosition(hou.Vector2(float(position[0]), float(position[1])))
    if size is not None and len(size) >= 2:
        box.setSize(hou.Vector2(float(size[0]), float(size[1])))
    return {"name": box.name(), "comment": box.comment(), "parent": parent.path()}


@register_handler(
    "graph.create_sticky_note",
    mutating=True,
    domain="graph",
    description="Create a sticky note annotation in a parent network.",
)
def create_sticky_note(
    parent_path: str,
    text: str,
    name: str | None = None,
    position: list[float] | None = None,
    size: list[float] | None = None,
    color: list[float] | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = _require_node(parent_path)
    note = parent.createStickyNote(name)
    note.setText(text)
    if position is not None and len(position) >= 2:
        note.setPosition(hou.Vector2(float(position[0]), float(position[1])))
    if size is not None and len(size) >= 2:
        note.setSize(hou.Vector2(float(size[0]), float(size[1])))
    if color is not None and len(color) >= 3:
        note.setColor(hou.Color(float(color[0]), float(color[1]), float(color[2])))
    return {"name": note.name(), "parent": parent.path(), "text": note.text()}


@register_handler(
    "graph.serialize_network",
    mutating=False,
    domain="graph",
    description="Serialize a network hierarchy (nodes, connections, flags, optionally non-default parms) to JSON.",
)
def serialize_network(
    parent_path: str = "/obj",
    recursive: bool = False,
    include_parms: bool = False,
) -> dict[str, Any]:
    parent = _require_node(parent_path)

    def _dump(node: Any) -> dict[str, Any]:
        children = []
        for c in node.children():
            entry = _node_summary(c, include_connections=True)
            if include_parms and hasattr(c, "parms"):
                non_default = {}
                for p in c.parms():
                    try:
                        if hasattr(p, "isAtDefault") and not p.isAtDefault():
                            non_default[p.name()] = p.eval()
                    except Exception:
                        pass
                entry["non_default_parms"] = non_default
            if recursive and c.children():
                entry["children"] = _dump(c)["children"]
            children.append(entry)
        return {"path": node.path(), "children": children}

    return _dump(parent)


@register_handler(
    "graph.find_errors",
    mutating=False,
    domain="graph",
    description="Scan a network recursively for any nodes with cook errors or warnings.",
)
def find_errors(
    root_path: str = "/",
    include_warnings: bool = True,
) -> dict[str, Any]:
    root = _require_node(root_path)
    issues: list[dict[str, Any]] = []

    def _walk(node: Any) -> None:
        errs = list(node.errors()) if hasattr(node, "errors") else []
        warns = (
            list(node.warnings())
            if (include_warnings and hasattr(node, "warnings"))
            else []
        )
        if errs or warns:
            issues.append(
                {
                    "path": node.path(),
                    "type": node.type().name(),
                    "errors": errs,
                    "warnings": warns,
                }
            )
        for child in node.children():
            _walk(child)

    _walk(root)
    return {"root": root.path(), "issue_count": len(issues), "issues": issues}


_SNAPSHOTS: dict[str, dict[str, Any]] = {}


def _snapshot_tree(root_path: str, include_parms: bool = True) -> dict[str, Any]:
    root = _require_node(root_path)
    nodes_map: dict[str, dict[str, Any]] = {}

    def _walk(node: Any) -> None:
        for child in node.children():
            inputs = [
                inp.path() if inp is not None else None
                for inp in (child.inputs() if hasattr(child, "inputs") else [])
            ]
            parms: dict[str, Any] = {}
            if include_parms and hasattr(child, "parms"):
                for p in child.parms():
                    try:
                        if hasattr(p, "isAtDefault") and not p.isAtDefault():
                            parms[p.name()] = p.eval()
                    except Exception:
                        pass
            nodes_map[child.path()] = {
                "type": child.type().name(),
                "inputs": inputs,
                "parms": parms,
            }
            if hasattr(child, "children") and child.children():
                _walk(child)

    _walk(root)
    return nodes_map


@register_handler(
    "graph.reorder_inputs",
    mutating=True,
    domain="graph",
    description="Reorder connected inputs on a multi-input node (e.g. merge, switch) by index permutation.",
)
def reorder_inputs(
    node_path: str,
    new_order: list[int],
) -> dict[str, Any]:
    if not isinstance(new_order, list) or not new_order:
        raise RpcError(INVALID_PARAMS, "'new_order' must be a non-empty list of input indices")
    node = _require_node(node_path)
    existing = list(node.inputs())
    out_indices: dict[int, int] = {}
    if hasattr(node, "inputConnections"):
        try:
            for conn in node.inputConnections():
                out_indices[int(conn.inputIndex())] = int(conn.outputIndex())
        except Exception:
            pass

    reordered: list[tuple[Any, int]] = []
    for idx in new_order:
        if idx < 0 or idx >= len(existing):
            raise RpcError(
                INVALID_PARAMS,
                f"Input index {idx} out of range (0..{max(0, len(existing) - 1)}) on {node_path}",
            )
        reordered.append((existing[idx], out_indices.get(idx, 0)))

    for i in range(len(existing)):
        node.setInput(i, None)
    for new_i, (src, out_idx) in enumerate(reordered):
        if src is not None:
            node.setInput(new_i, src, out_idx)

    return {
        "node": node.path(),
        "inputs": [n.path() if n is not None else None for n in node.inputs()],
    }


@register_handler(
    "graph.scene_snapshot",
    mutating=False,
    domain="graph",
    description="Capture an in-memory snapshot of nodes, wiring, and non-default parameters under root_path for later diffing.",
)
def scene_snapshot(
    root_path: str = "/obj",
    snapshot_name: str = "default",
    include_parms: bool = True,
) -> dict[str, Any]:
    tree = _snapshot_tree(root_path, include_parms=include_parms)
    _SNAPSHOTS[snapshot_name] = {"root_path": root_path, "nodes": tree}
    return {
        "snapshot_name": snapshot_name,
        "root_path": root_path,
        "node_count": len(tree),
    }


@register_handler(
    "graph.scene_diff",
    mutating=False,
    domain="graph",
    description="Compare the current live Houdini network under root_path against a previously captured snapshot.",
)
def scene_diff(
    root_path: str = "/obj",
    snapshot_name: str = "default",
    include_parms: bool = True,
) -> dict[str, Any]:
    snap = _SNAPSHOTS.get(snapshot_name)
    if snap is None:
        raise RpcError(
            INVALID_PARAMS,
            f"Snapshot '{snapshot_name}' not found. Call graph.scene_snapshot first.",
        )
    before: dict[str, dict[str, Any]] = snap["nodes"]
    after = _snapshot_tree(root_path, include_parms=include_parms)

    before_paths = set(before.keys())
    after_paths = set(after.keys())

    added_nodes = sorted(after_paths - before_paths)
    removed_nodes = sorted(before_paths - after_paths)
    changed_connections: list[dict[str, Any]] = []
    changed_parms: list[dict[str, Any]] = []

    for path in sorted(before_paths & after_paths):
        b = before[path]
        a = after[path]
        if b["inputs"] != a["inputs"]:
            changed_connections.append(
                {"node": path, "before": b["inputs"], "after": a["inputs"]}
            )
        if include_parms and b["parms"] != a["parms"]:
            all_keys = sorted(set(b["parms"].keys()) | set(a["parms"].keys()))
            diffs = {}
            for k in all_keys:
                bv = b["parms"].get(k)
                av = a["parms"].get(k)
                if bv != av:
                    diffs[k] = {"before": bv, "after": av}
            if diffs:
                changed_parms.append({"node": path, "parms": diffs})

    return {
        "snapshot_name": snapshot_name,
        "root_path": root_path,
        "added_nodes": added_nodes,
        "removed_nodes": removed_nodes,
        "changed_connections": changed_connections,
        "changed_parms": changed_parms,
    }
