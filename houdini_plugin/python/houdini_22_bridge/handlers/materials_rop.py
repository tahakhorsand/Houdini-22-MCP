"""Classic /mat Material shaders and /out ROP rendering handlers."""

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
    "render.create_classic_material",
    mutating=True,
    domain="solaris",
    description="Create a classic /mat material shader (Principled, Redshift, Octane, Mantra) and optionally assign it to an /obj node.",
)
def create_classic_material(
    parent_path: str = "/mat",
    shader_type: str = "principledshader::2.0",
    name: str | None = None,
    parms: dict[str, Any] | None = None,
    assign_to_obj_path: str | None = None,
) -> dict[str, Any]:
    parent = _require_node(parent_path)
    mat_node = parent.createNode(shader_type, node_name=name)
    if parms:
        for k, v in parms.items():
            p = mat_node.parm(k)
            if p is not None:
                p.set(v)
            else:
                pt = mat_node.parmTuple(k)
                if pt is not None:
                    pt.set(tuple(v) if isinstance(v, list) else v)
                else:
                    raise RpcError(
                        INVALID_PARAMS,
                        f"Parameter '{k}' not found on material {mat_node.path()}",
                    )

    assigned_to = None
    if assign_to_obj_path:
        obj = _require_node(assign_to_obj_path)
        sp = obj.parm("shop_materialpath")
        if sp is None:
            raise RpcError(
                INVALID_PARAMS,
                f"Node {assign_to_obj_path} has no 'shop_materialpath' parameter",
            )
        sp.set(mat_node.path())
        assigned_to = obj.path()

    return {
        "material": mat_node.path(),
        "shader_type": mat_node.type().name(),
        "assigned_to": assigned_to,
    }


@register_handler(
    "render.manage_rop",
    mutating=True,
    domain="solaris",
    description="List, create, configure, or trigger render on classic /out ROP nodes (ifd/Mantra, Redshift_ROP, Octane_ROP, fetch, etc.).",
)
def manage_rop(
    action: str = "list",
    rop_path: str | None = None,
    parent_path: str = "/out",
    rop_type: str = "ifd",
    name: str | None = None,
    parms: dict[str, Any] | None = None,
) -> dict[str, Any]:
    act = action.lower()
    if act == "list":
        out_net = _require_node(parent_path)
        return {
            "parent": out_net.path(),
            "rops": [
                {"path": c.path(), "name": c.name(), "type": c.type().name()}
                for c in out_net.children()
            ],
        }

    if act == "create":
        out_net = _require_node(parent_path)
        node = out_net.createNode(rop_type, node_name=name)
    else:
        if not rop_path:
            raise RpcError(INVALID_PARAMS, f"'rop_path' is required for action='{act}'")
        node = _require_node(rop_path)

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
                        f"Parameter '{k}' not found on ROP {node.path()}",
                    )

    if act == "render":
        if hasattr(node, "render"):
            node.render()
        else:
            raise RpcError(INVALID_PARAMS, f"Node {node.path()} does not support render()")

    return {
        "rop": node.path(),
        "type": node.type().name(),
        "action": act,
        "errors": list(node.errors()) if hasattr(node, "errors") else [],
    }
