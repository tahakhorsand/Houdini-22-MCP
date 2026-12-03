"""Parameters, Expressions, Ramps, Multiparms, Spare Parms, and HDA domain handlers."""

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


def _require_parm(node_path: str, parm_name: str) -> tuple[Any, Any]:
    node = _require_node(node_path)
    parm = node.parm(parm_name)
    if parm is not None:
        return node, parm
    pt = node.parmTuple(parm_name)
    if pt is not None:
        return node, pt
    raise RpcError(
        INVALID_PARAMS, f"Parameter '{parm_name}' not found on {node_path}"
    )


def _require_scalar_parm(node_path: str, parm_name: str) -> tuple[Any, Any]:
    node = _require_node(node_path)
    parm = node.parm(parm_name)
    if parm is None:
        if node.parmTuple(parm_name) is not None:
            raise RpcError(
                INVALID_PARAMS,
                f"Parameter '{parm_name}' on {node_path} is a ParmTuple; specify a scalar component (e.g. {parm_name}x).",
            )
        raise RpcError(
            INVALID_PARAMS, f"Scalar parameter '{parm_name}' not found on {node_path}"
        )
    return node, parm


@register_handler(
    "params.get",
    mutating=False,
    domain="params",
    description="Get raw and evaluated values (and expression if any) for one or all parameters of a node.",
)
def get_parms(
    node_path: str,
    parm_names: list[str] | None = None,
    pattern: str = "*",
) -> dict[str, Any]:
    node = _require_node(node_path)
    out: dict[str, Any] = {}
    targets = (
        [node.parm(n) or node.parmTuple(n) for n in parm_names]
        if parm_names
        else list(node.parms())
    )
    for item in targets:
        if item is None:
            continue
        name = item.name()
        if not parm_names and not fnmatch.fnmatch(name, pattern):
            continue
        entry: dict[str, Any] = {}
        try:
            entry["value"] = item.eval()
        except Exception:
            entry["value"] = None
        if hasattr(item, "expression"):
            try:
                expr = item.expression()
                if expr:
                    entry["expression"] = expr
                    entry["expression_language"] = str(item.expressionLanguage())
            except Exception:
                pass
        if hasattr(item, "isAtDefault"):
            try:
                entry["is_default"] = bool(item.isAtDefault())
            except Exception:
                pass
        out[name] = entry
    return {"node": node.path(), "count": len(out), "parms": out}


@register_handler(
    "params.set",
    mutating=True,
    domain="params",
    description="Set one or many parameter values (supports scalar, vector tuple, string, or pressButton).",
)
def set_parms(
    node_path: str,
    parms: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(parms, dict) or not parms:
        raise RpcError(INVALID_PARAMS, "'parms' must be a non-empty dictionary")
    node = _require_node(node_path)
    updated: dict[str, Any] = {}
    for name, val in parms.items():
        p = node.parm(name)
        if p is not None:
            if val == "__PRESS_BUTTON__" and hasattr(p, "pressButton"):
                p.pressButton()
                updated[name] = "pressed"
            else:
                p.set(val)
                updated[name] = p.eval()
            continue
        pt = node.parmTuple(name)
        if pt is not None:
            pt.set(tuple(val) if isinstance(val, list) else val)
            updated[name] = list(pt.eval())
            continue
        raise RpcError(
            INVALID_PARAMS, f"Parameter '{name}' not found on {node.path()}"
        )
    return {"node": node.path(), "updated": updated}


@register_handler(
    "params.eval",
    mutating=False,
    domain="params",
    description="Evaluate a parameter or parmTuple at an optional specific frame/time.",
)
def eval_parm(
    node_path: str,
    parm_name: str,
    frame: float | None = None,
) -> dict[str, Any]:
    hou = _hou()
    node, target = _require_parm(node_path, parm_name)
    if frame is not None and hasattr(target, "evalAtFrame"):
        val = target.evalAtFrame(float(frame))
    elif frame is not None and hasattr(hou, "frameToTime") and hasattr(target, "evalAtTime"):
        val = target.evalAtTime(hou.frameToTime(float(frame)))
    else:
        val = target.eval()
    return {"node": node.path(), "parm": parm_name, "frame": frame, "value": val}


@register_handler(
    "params.get_schema",
    mutating=False,
    domain="params",
    description="Introspect parameter templates (type, label, min/max, menu items, defaults) on a node.",
)
def get_schema(
    node_path: str,
    filter_text: str = "",
    limit: int = 120,
) -> dict[str, Any]:
    node = _require_node(node_path)
    ptg = node.parmTemplateGroup()
    ft = filter_text.lower()
    schema: list[dict[str, Any]] = []

    def _walk(templates: Any) -> None:
        for t in templates:
            if len(schema) >= limit:
                return
            t_type = str(t.type()).split(".")[-1]
            name = t.name()
            label = t.label()
            if hasattr(t, "parmTemplates"):
                _walk(t.parmTemplates())
                continue
            if ft and ft not in name.lower() and ft not in label.lower():
                continue
            item: dict[str, Any] = {
                "name": name,
                "label": label,
                "type": t_type,
            }
            if hasattr(t, "numComponents"):
                item["components"] = t.numComponents()
            if hasattr(t, "minValue"):
                try:
                    item["min"] = t.minValue()
                except Exception:
                    pass
            if hasattr(t, "maxValue"):
                try:
                    item["max"] = t.maxValue()
                except Exception:
                    pass
            if hasattr(t, "defaultValue"):
                try:
                    dv = t.defaultValue()
                    item["default"] = list(dv) if isinstance(dv, tuple) else dv
                except Exception:
                    pass
            if hasattr(t, "menuItems"):
                try:
                    mi = list(t.menuItems())
                    ml = list(t.menuLabels())
                    if mi:
                        item["menu"] = [
                            {"value": v, "label": l} for v, l in zip(mi, ml)
                        ]
                except Exception:
                    pass
            schema.append(item)

    _walk(ptg.entries())
    return {"node": node.path(), "count": len(schema), "parameters": schema}


@register_handler(
    "params.set_expression",
    mutating=True,
    domain="params",
    description="Set an HScript or Python expression on a parameter.",
)
def set_expression(
    node_path: str,
    parm_name: str,
    expression: str,
    language: str = "hscript",
) -> dict[str, Any]:
    hou = _hou()
    node, parm = _require_scalar_parm(node_path, parm_name)
    lang = (
        hou.exprLanguage.Python
        if language.lower() == "python"
        else hou.exprLanguage.Hscript
    )
    parm.setExpression(expression, language=lang)
    return {
        "node": node.path(),
        "parm": parm_name,
        "expression": expression,
        "language": language.lower(),
        "evaluated": parm.eval(),
    }


@register_handler(
    "params.link_channel",
    mutating=True,
    domain="params",
    description="Link target parameter to source parameter via ch()/chs() expression.",
)
def link_channel(
    source_node_path: str,
    source_parm: str,
    target_node_path: str,
    target_parm: str,
    relative: bool = True,
    string_channel: bool = False,
) -> dict[str, Any]:
    hou = _hou()
    src_node, _ = _require_parm(source_node_path, source_parm)
    dst_node, dst_parm = _require_scalar_parm(target_node_path, target_parm)
    ref_path = (
        dst_node.relativePathTo(src_node)
        if relative and hasattr(dst_node, "relativePathTo")
        else src_node.path()
    )
    fn = "chs" if string_channel else "ch"
    expr = f'{fn}("{ref_path}/{source_parm}")'
    dst_parm.setExpression(expr, language=hou.exprLanguage.Hscript)
    return {
        "target": f"{dst_node.path()}/{target_parm}",
        "expression": expr,
        "evaluated": dst_parm.eval(),
    }


@register_handler(
    "params.revert_to_default",
    mutating=True,
    domain="params",
    description="Revert one or more parameters (or all parameters) on a node to defaults.",
)
def revert_to_default(
    node_path: str,
    parm_names: list[str] | None = None,
) -> dict[str, Any]:
    node = _require_node(node_path)
    reverted: list[str] = []
    if parm_names:
        for name in parm_names:
            _, p = _require_parm(node_path, name)
            p.revertToDefaults()
            reverted.append(name)
    else:
        for p in node.parms():
            p.revertToDefaults()
            reverted.append(p.name())
    return {"node": node.path(), "reverted": reverted}


@register_handler(
    "params.get_ramp",
    mutating=False,
    domain="params",
    description="Read a ramp parameter's basis, positions (keys), and values (float or RGB).",
)
def get_ramp(node_path: str, parm_name: str) -> dict[str, Any]:
    node, parm = _require_scalar_parm(node_path, parm_name)
    ramp = parm.evalAsRamp()
    return {
        "node": node.path(),
        "parm": parm_name,
        "is_color": bool(ramp.isColor()),
        "basis": [str(b).split(".")[-1] for b in ramp.basis()],
        "keys": list(ramp.keys()),
        "values": [list(v) if isinstance(v, (tuple, list)) else v for v in ramp.values()],
    }


@register_handler(
    "params.set_ramp",
    mutating=True,
    domain="params",
    description="Set a float or color ramp parameter from basis list, keys (0..1), and values.",
)
def set_ramp(
    node_path: str,
    parm_name: str,
    keys: list[float],
    values: list[Any],
    basis: list[str] | str = "Linear",
) -> dict[str, Any]:
    hou = _hou()
    if len(keys) != len(values) or not keys:
        raise RpcError(
            INVALID_PARAMS, "'keys' and 'values' must be non-empty lists of equal length"
        )
    node, parm = _require_scalar_parm(node_path, parm_name)

    def _to_basis(name: str) -> Any:
        rb = hou.rampBasis
        mapping = {
            "constant": rb.Constant,
            "linear": rb.Linear,
            "catmullrom": rb.CatmullRom,
            "monotonecubic": rb.MonotoneCubic,
            "bezier": rb.Bezier,
            "bspline": rb.BSpline,
            "hermite": rb.Hermite,
        }
        key = name.replace("_", "").replace("-", "").lower()
        if key not in mapping:
            raise RpcError(INVALID_PARAMS, f"Unknown ramp basis: {name}")
        return mapping[key]

    if isinstance(basis, str):
        basis_list = [_to_basis(basis)] * len(keys)
    else:
        if len(basis) != len(keys):
            raise RpcError(INVALID_PARAMS, "'basis' list length must match 'keys'")
        basis_list = [_to_basis(b) for b in basis]

    norm_vals = [tuple(v) if isinstance(v, list) else float(v) for v in values]
    ramp = hou.Ramp(basis_list, tuple(float(k) for k in keys), tuple(norm_vals))
    parm.set(ramp)
    return get_ramp(node_path, parm_name)


@register_handler(
    "params.multiparm_edit",
    mutating=True,
    domain="params",
    description="Get/set count, insert, or remove instances of a multiparm block parameter.",
)
def multiparm_edit(
    node_path: str,
    parm_name: str,
    action: str = "get_count",
    count: int | None = None,
    index: int = 0,
) -> dict[str, Any]:
    node, parm = _require_scalar_parm(node_path, parm_name)
    act = action.lower()
    if act == "get_count":
        return {"node": node.path(), "parm": parm_name, "count": int(parm.eval())}
    if act == "set_count":
        if count is None or count < 0:
            raise RpcError(INVALID_PARAMS, "'count' >= 0 is required for set_count")
        parm.set(int(count))
    elif act == "insert":
        parm.insertMultiParmInstance(int(index))
    elif act == "remove":
        parm.removeMultiParmInstance(int(index))
    else:
        raise RpcError(
            INVALID_PARAMS,
            f"Unknown multiparm action '{action}'. Use get_count, set_count, insert, remove.",
        )
    return {"node": node.path(), "parm": parm_name, "count": int(parm.eval())}


@register_handler(
    "params.spare_list",
    mutating=False,
    domain="params",
    description="List spare parameters added to a node's parameter template group.",
)
def spare_list(node_path: str) -> dict[str, Any]:
    node = _require_node(node_path)
    ptg = node.parmTemplateGroup()
    spares: list[dict[str, Any]] = []

    def _walk(entries: Any) -> None:
        for t in entries:
            if hasattr(t, "parmTemplates"):
                _walk(t.parmTemplates())
            else:
                # Spare parms usually carry spare tags or we report all templates with tags
                tags = t.tags() if hasattr(t, "tags") else {}
                spares.append(
                    {
                        "name": t.name(),
                        "label": t.label(),
                        "type": str(t.type()).split(".")[-1],
                        "tags": dict(tags) if tags else {},
                    }
                )

    _walk(ptg.entries())
    return {"node": node.path(), "count": len(spares), "templates": spares}


@register_handler(
    "params.spare_add",
    mutating=True,
    domain="params",
    description="Add a spare parameter (float, int, string, toggle, menu, ramp, button, folder, separator) to a node.",
)
def spare_add(
    node_path: str,
    parm_type: str,
    name: str,
    label: str | None = None,
    num_components: int = 1,
    default_value: Any = None,
    min_value: float = 0.0,
    max_value: float = 10.0,
    menu_items: list[str] | None = None,
    menu_labels: list[str] | None = None,
    script_callback: str | None = None,
    folder_name: str | None = None,
) -> dict[str, Any]:
    hou = _hou()
    node = _require_node(node_path)
    ptg = node.parmTemplateGroup()
    lbl = label or name
    pt_kind = parm_type.lower()

    if pt_kind == "float":
        dv = (
            tuple(default_value)
            if isinstance(default_value, list)
            else ((float(default_value),) * num_components if default_value is not None else (0.0,) * num_components)
        )
        tmpl = hou.FloatParmTemplate(
            name, lbl, num_components, default_value=dv, min=min_value, max=max_value
        )
    elif pt_kind == "int":
        dv = (
            tuple(int(x) for x in default_value)
            if isinstance(default_value, list)
            else ((int(default_value),) * num_components if default_value is not None else (0,) * num_components)
        )
        tmpl = hou.IntParmTemplate(
            name, lbl, num_components, default_value=dv, min=int(min_value), max=int(max_value)
        )
    elif pt_kind == "string":
        dv = (str(default_value),) if default_value is not None else ("",)
        tmpl = hou.StringParmTemplate(name, lbl, 1, default_value=dv)
    elif pt_kind == "toggle":
        tmpl = hou.ToggleParmTemplate(
            name, lbl, default_value=bool(default_value) if default_value is not None else False
        )
    elif pt_kind == "menu":
        items = tuple(menu_items or ["a", "b"])
        labels = tuple(menu_labels or items)
        tmpl = hou.MenuParmTemplate(name, lbl, items, menu_labels=labels)
    elif pt_kind == "ramp":
        tmpl = hou.RampParmTemplate(name, lbl, hou.rampParmType.Float)
    elif pt_kind == "color_ramp":
        tmpl = hou.RampParmTemplate(name, lbl, hou.rampParmType.Color)
    elif pt_kind == "button":
        tmpl = hou.ButtonParmTemplate(name, lbl, script_callback=script_callback or "")
    elif pt_kind == "separator":
        tmpl = hou.SeparatorParmTemplate(name)
    elif pt_kind == "folder":
        tmpl = hou.FolderParmTemplate(name, lbl)
    else:
        raise RpcError(INVALID_PARAMS, f"Unsupported spare parm_type: {parm_type}")

    if script_callback and pt_kind != "button" and hasattr(tmpl, "setScriptCallback"):
        tmpl.setScriptCallback(script_callback)

    if folder_name:
        folder = ptg.find(folder_name)
        if folder is None:
            raise RpcError(INVALID_PARAMS, f"Folder '{folder_name}' not found on {node_path}")
        ptg.appendToFolder(folder, tmpl)
    else:
        ptg.append(tmpl)

    node.setParmTemplateGroup(ptg)
    return {"node": node.path(), "added": name, "type": pt_kind}


@register_handler(
    "params.spare_remove",
    mutating=True,
    domain="params",
    description="Remove a spare parameter from a node's parameter template group.",
)
def spare_remove(node_path: str, parm_name: str) -> dict[str, Any]:
    node = _require_node(node_path)
    ptg = node.parmTemplateGroup()
    tmpl = ptg.find(parm_name)
    if tmpl is None:
        raise RpcError(INVALID_PARAMS, f"Template '{parm_name}' not found on {node_path}")
    ptg.remove(tmpl)
    node.setParmTemplateGroup(ptg)
    return {"node": node.path(), "removed": parm_name}


@register_handler(
    "params.hda_create",
    mutating=True,
    domain="params",
    description="Convert a subnet node into a Digital Asset (HDA) saved to disk.",
)
def hda_create(
    node_path: str,
    name: str,
    label: str,
    file_path: str,
    min_inputs: int = 0,
    max_inputs: int = 1,
) -> dict[str, Any]:
    node = _require_node(node_path)
    hda_node = node.createDigitalAsset(
        name=name,
        hda_file_name=file_path,
        description=label,
        min_num_inputs=min_inputs,
        max_num_inputs=max_inputs,
    )
    defn = hda_node.type().definition()
    return {
        "node": hda_node.path(),
        "type_name": hda_node.type().name(),
        "library_file": defn.libraryFilePath() if defn else file_path,
    }


@register_handler(
    "params.hda_info",
    mutating=False,
    domain="params",
    description="Inspect an HDA node's definition (type, library file, version, sections, inputs).",
)
def hda_info(node_path: str) -> dict[str, Any]:
    node = _require_node(node_path)
    defn = node.type().definition()
    if defn is None:
        raise RpcError(INVALID_PARAMS, f"Node {node_path} is not an HDA instance")
    return {
        "node": node.path(),
        "type_name": node.type().name(),
        "description": defn.description(),
        "library_file": defn.libraryFilePath(),
        "version": defn.version(),
        "min_inputs": defn.minNumInputs(),
        "max_inputs": defn.maxNumInputs(),
        "sections": sorted(defn.sections().keys()),
        "unlocked": bool(node.isEditable()) if hasattr(node, "isEditable") else False,
    }


@register_handler(
    "params.hda_edit_section",
    mutating=True,
    domain="params",
    description="Read or write an HDA definition section (e.g. PythonModule, OnCreated, ExtraFileOptions).",
)
def hda_edit_section(
    node_path: str,
    section_name: str,
    action: str = "read",
    contents: str | None = None,
) -> dict[str, Any]:
    node = _require_node(node_path)
    defn = node.type().definition()
    if defn is None:
        raise RpcError(INVALID_PARAMS, f"Node {node_path} is not an HDA instance")
    act = action.lower()
    if act == "read":
        sec = defn.sections().get(section_name)
        if sec is None:
            raise RpcError(INVALID_PARAMS, f"Section '{section_name}' not found")
        return {
            "node": node.path(),
            "section": section_name,
            "contents": sec.contents(),
        }
    if act == "write":
        if contents is None:
            raise RpcError(INVALID_PARAMS, "'contents' is required when action='write'")
        sec = defn.sections().get(section_name)
        if sec is not None:
            sec.setContents(contents)
        else:
            defn.addSection(section_name, contents)
        return {
            "node": node.path(),
            "section": section_name,
            "written_bytes": len(contents.encode("utf-8")),
        }
    raise RpcError(INVALID_PARAMS, f"Unknown action '{action}'. Use 'read' or 'write'.")


@register_handler(
    "params.hda_save_and_reload",
    mutating=True,
    domain="params",
    description="Save an unlocked HDA's definition back to its .hda library file and optionally lock it.",
)
def hda_save_and_reload(
    node_path: str,
    lock_after_save: bool = False,
) -> dict[str, Any]:
    node = _require_node(node_path)
    defn = node.type().definition()
    if defn is None:
        raise RpcError(INVALID_PARAMS, f"Node {node_path} is not an HDA instance")
    defn.updateFromNode(node)
    defn.save(defn.libraryFilePath(), template_node=node)
    if lock_after_save and hasattr(node, "matchCurrentDefinition"):
        node.matchCurrentDefinition()
    return {
        "node": node.path(),
        "library_file": defn.libraryFilePath(),
        "locked": lock_after_save,
    }
