"""Geometry, Attributes, VEX Wrangle, and Import/Export domain handlers."""

from __future__ import annotations

from typing import Any

from ..dispatcher import RpcError, register_handler
from ..protocol import INVALID_PARAMS


def _hou() -> Any:
    import hou  # type: ignore

    return hou


def _require_sop(path: str) -> tuple[Any, Any]:
    hou = _hou()
    node = hou.node(path)
    if node is None:
        raise RpcError(INVALID_PARAMS, f"SOP node not found: {path}")
    geo = node.geometry() if hasattr(node, "geometry") else None
    if geo is None:
        raise RpcError(
            INVALID_PARAMS, f"Node {path} has no cooked SOP geometry"
        )
    return node, geo


@register_handler(
    "geo.summary",
    mutating=False,
    domain="geometry",
    description="Inspect cooked SOP geometry summary: point/prim/vert counts, bbox, attributes, groups, volumes/VDBs.",
)
def geo_summary(node_path: str) -> dict[str, Any]:
    hou = _hou()
    node, geo = _require_sop(node_path)
    bbox = geo.boundingBox()
    bmin = list(bbox.minvec())
    bmax = list(bbox.maxvec())

    def _attr_list(attrs: Any) -> list[dict[str, Any]]:
        out = []
        for a in attrs:
            out.append(
                {
                    "name": a.name(),
                    "data_type": str(a.dataType()).split(".")[-1],
                    "size": a.size(),
                }
            )
        return out

    volumes = []
    if hasattr(hou, "Volume") or hasattr(hou, "VDB"):
        for prim in geo.prims():
            ptype = str(prim.type()).split(".")[-1]
            if ptype in ("Volume", "VDB"):
                v_info: dict[str, Any] = {
                    "index": prim.number(),
                    "type": ptype,
                }
                if hasattr(prim, "attribValue"):
                    try:
                        v_info["name"] = prim.attribValue("name")
                    except Exception:
                        pass
                if hasattr(prim, "resolution"):
                    try:
                        v_info["resolution"] = list(prim.resolution())
                    except Exception:
                        pass
                if hasattr(prim, "activeVoxelCount"):
                    try:
                        v_info["active_voxels"] = int(prim.activeVoxelCount())
                    except Exception:
                        pass
                volumes.append(v_info)
                if len(volumes) >= 64:
                    break

    def _intrinsic_int(name: str, fallback: int) -> int:
        if hasattr(geo, "intrinsicValue"):
            try:
                return int(geo.intrinsicValue(name))
            except Exception:
                pass
        return fallback

    prims_list = geo.prims()
    if hasattr(geo, "intrinsicValue"):
        vert_count = _intrinsic_int("vertexcount", 0)
    else:
        vert_count = sum(
            p.numVertices() if hasattr(p, "numVertices") else 0 for p in prims_list
        )

    return {
        "node": node.path(),
        "points": _intrinsic_int("pointcount", len(geo.points())),
        "prims": _intrinsic_int("primitivecount", len(prims_list)),
        "vertices": vert_count,
        "bbox": {"min": bmin, "max": bmax, "size": [bmax[i] - bmin[i] for i in range(3)]},
        "point_attribs": _attr_list(geo.pointAttribs()),
        "prim_attribs": _attr_list(geo.primAttribs()),
        "vertex_attribs": _attr_list(geo.vertexAttribs()),
        "detail_attribs": _attr_list(geo.globalAttribs()),
        "point_groups": [g.name() for g in geo.pointGroups()],
        "prim_groups": [g.name() for g in geo.primGroups()],
        "volumes": volumes,
    }


@register_handler(
    "geo.inspect_spreadsheet",
    mutating=False,
    domain="geometry",
    description="Sample paginated attribute values (point, prim, or detail) from cooked SOP geometry.",
)
def inspect_spreadsheet(
    node_path: str,
    attrib_class: str = "point",
    attrib_names: list[str] | None = None,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    _, geo = _require_sop(node_path)
    cls = attrib_class.lower()
    limit = max(1, min(int(limit), 250))
    offset = max(0, int(offset))

    if cls == "detail":
        attrs = geo.globalAttribs()
        data: dict[str, Any] = {}
        for a in attrs:
            if attrib_names and a.name() not in attrib_names:
                continue
            val = geo.attribValue(a.name())
            data[a.name()] = list(val) if isinstance(val, tuple) else val
        return {"node": node_path, "class": "detail", "data": data}

    if cls == "point":
        elements = geo.points()
        attrs = geo.pointAttribs()
    elif cls == "prim":
        elements = geo.prims()
        attrs = geo.primAttribs()
    else:
        raise RpcError(
            INVALID_PARAMS, f"Unsupported attrib_class '{attrib_class}'. Use point, prim, or detail."
        )

    selected_attrs = [
        a.name() for a in attrs if not attrib_names or a.name() in attrib_names
    ]
    total = len(elements)
    slice_elems = elements[offset : offset + limit]
    rows: list[dict[str, Any]] = []
    for elem in slice_elems:
        row: dict[str, Any] = {"index": elem.number()}
        for aname in selected_attrs:
            val = elem.attribValue(aname)
            row[aname] = list(val) if isinstance(val, tuple) else val
        rows.append(row)

    return {
        "node": node_path,
        "class": cls,
        "total": total,
        "offset": offset,
        "limit": limit,
        "attribs": selected_attrs,
        "rows": rows,
    }


@register_handler(
    "geo.create_wrangle",
    mutating=True,
    domain="geometry",
    description="Create an attribwrangle or volumewrangle SOP, set VEX snippet, wire input, cook, and report any VEX errors.",
)
def create_wrangle(
    parent_path: str,
    snippet: str,
    run_over: str = "Points",
    name: str | None = None,
    input_node_path: str | None = None,
    wrangle_type: str = "attribwrangle",
    set_display: bool = True,
) -> dict[str, Any]:
    hou = _hou()
    parent = hou.node(parent_path)
    if parent is None:
        raise RpcError(INVALID_PARAMS, f"Parent node not found: {parent_path}")
    node = parent.createNode(wrangle_type, node_name=name)
    if input_node_path:
        src = hou.node(input_node_path)
        if src is None:
            raise RpcError(INVALID_PARAMS, f"Input node not found: {input_node_path}")
        node.setInput(0, src, 0)

    class_map = {
        "detail": 0,
        "primitives": 1,
        "prims": 1,
        "points": 2,
        "vertices": 3,
        "numbers": 4,
    }
    cls_parm = node.parm("class")
    if cls_parm is not None:
        key = run_over.lower()
        if key in class_map:
            cls_parm.set(class_map[key])

    snip_parm = node.parm("snippet")
    if snip_parm is not None:
        snip_parm.set(snippet)

    if set_display and hasattr(node, "setDisplayFlag"):
        node.setDisplayFlag(True)
    if set_display and hasattr(node, "setRenderFlag"):
        node.setRenderFlag(True)

    if hasattr(node, "cook"):
        try:
            node.cook(force=True)
        except Exception:
            pass

    return {
        "node": node.path(),
        "type": node.type().name(),
        "run_over": run_over,
        "errors": list(node.errors()) if hasattr(node, "errors") else [],
        "warnings": list(node.warnings()) if hasattr(node, "warnings") else [],
    }


@register_handler(
    "geo.import_file",
    mutating=True,
    domain="geometry",
    description="Import FBX, USD, Alembic, OBJ, BGEO, or VDB by creating the appropriate Houdini loader node.",
)
def import_file(
    file_path: str,
    parent_path: str = "/obj",
    node_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    parent = hou.node(parent_path)
    if parent is None:
        raise RpcError(INVALID_PARAMS, f"Parent node not found: {parent_path}")

    lower = file_path.lower()
    cat = parent.type().category().name()

    if cat == "Lop":
        node = parent.createNode("sublayer", node_name=node_name)
        if node.parm("filepath1") is not None:
            node.parm("filepath1").set(file_path)
        return {"node": node.path(), "type": node.type().name(), "file": file_path}

    # If parent is /obj, create a geo container first unless importing Alembic/FBX at obj level
    target_parent = parent
    if cat == "Object":
        target_parent = parent.createNode("geo", node_name=node_name or "imported_geo")

    if lower.endswith(".abc"):
        node = target_parent.createNode("alembic", node_name=node_name)
        if node.parm("fileName") is not None:
            node.parm("fileName").set(file_path)
    elif lower.endswith((".usd", ".usda", ".usdc", ".usdz")):
        node = target_parent.createNode("usdimport", node_name=node_name)
        if node.parm("filepath1") is not None:
            node.parm("filepath1").set(file_path)
    else:
        node = target_parent.createNode("file", node_name=node_name)
        if node.parm("file") is not None:
            node.parm("file").set(file_path)

    return {"node": node.path(), "type": node.type().name(), "file": file_path}


@register_handler(
    "geo.export_file",
    mutating=True,
    domain="geometry",
    description="Export cooked SOP geometry directly to .bgeo.sc, .obj, .vdb, .ply, or via rop_alembic / rop_fbx.",
)
def export_file(
    node_path: str,
    file_path: str,
) -> dict[str, Any]:
    node, geo = _require_sop(node_path)
    lower = file_path.lower()
    if lower.endswith(".abc"):
        rop = node.parent().createNode("rop_alembic")
        rop.setInput(0, node, 0)
        rop.parm("filename").set(file_path)
        rop.render()
    elif lower.endswith(".fbx"):
        rop = node.parent().createNode("rop_fbx")
        rop.setInput(0, node, 0)
        rop.parm("sopoutput").set(file_path)
        rop.render()
    else:
        geo.saveToFile(file_path)
    return {"node": node.path(), "exported_to": file_path}
