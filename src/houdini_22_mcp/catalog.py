"""Canonical catalog of all 91 Houdini 22 MCP actions across 8 domains."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


DOMAINS: dict[str, str] = {
    "graph": "Node creation, deletion, wiring, flags, atomic batch graph-as-code, layout, network boxes, and error scanning.",
    "params": "Parameters, expressions, channel links, ramps, multiparms, spare parameters, and HDA authoring.",
    "geometry": "Cooked SOP geometry summary, attribute spreadsheet slicing, VEX wrangles, and FBX/USD/ABC/BGEO/VDB I/O.",
    "solaris": "USD stage traversal, prim inspection, variants, USD lights, light linking, MaterialX graphs, Karma XPU setup, and Hydra delegate.",
    "simulation": "DOP inspection, solver config, frame stepping/cooking, reset, FileCache management, and installed toolkits (Axiom/MOPS/qLib/Labs).",
    "animation": "Timeline, FPS, playback, keyframes, and Houdini Takes.",
    "cops_tops": "Copernicus GPU COPs inspection/export and TOPs/PDG graph inspection & cooking.",
    "system_ui": "Houdini system info, HIP scene management, env/HScript/prefs, viewport control & screenshots, desktop focus, and Python execution.",
}


@dataclass(frozen=True)
class ActionSpec:
    """Metadata and JSON schema for a single Houdini 22 MCP capability."""

    name: str
    domain: str
    rpc_method: str
    description: str
    input_schema: dict[str, Any]
    mutating: bool = False
    tier: str = "standard"  # "core" | "standard" | "advanced"


def _obj(
    props: dict[str, Any],
    required: list[str] | None = None,
) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": props,
        "additionalProperties": False,
    }
    if required:
        schema["required"] = required
    return schema


_STR = {"type": "string"}
_INT = {"type": "integer"}
_NUM = {"type": "number"}
_BOOL = {"type": "boolean"}
_ARR_STR = {"type": "array", "items": _STR}
_ARR_NUM = {"type": "array", "items": _NUM}
_ARR_INT = {"type": "array", "items": _INT}
_DICT = {"type": "object", "additionalProperties": True}


ACTIONS: list[ActionSpec] = [
    # ------------------------------------------------------------------ GRAPH (19)
    ActionSpec(
        name="graph_create_node",
        domain="graph",
        rpc_method="graph.create_node",
        description="Create a node under parent_path with optional name, position, color, and initial parms.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "node_type": _STR,
                "name": _STR,
                "position": _ARR_NUM,
                "color": _ARR_NUM,
                "exact_type_name": _BOOL,
                "parms": _DICT,
            },
            ["parent_path", "node_type"],
        ),
    ),
    ActionSpec(
        name="graph_delete_node",
        domain="graph",
        rpc_method="graph.delete_node",
        description="Delete one or more nodes by path.",
        mutating=True,
        tier="core",
        input_schema=_obj({"node_path": _STR, "node_paths": _ARR_STR}),
    ),
    ActionSpec(
        name="graph_rename_node",
        domain="graph",
        rpc_method="graph.rename_node",
        description="Rename an existing node.",
        mutating=True,
        tier="standard",
        input_schema=_obj({"node_path": _STR, "new_name": _STR}, ["node_path", "new_name"]),
    ),
    ActionSpec(
        name="graph_copy_nodes",
        domain="graph",
        rpc_method="graph.copy_nodes",
        description="Copy one or more nodes into a destination parent network.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {"node_paths": _ARR_STR, "dest_parent_path": _STR}, ["node_paths"]
        ),
    ),
    ActionSpec(
        name="graph_get_node_info",
        domain="graph",
        rpc_method="graph.get_node_info",
        description="Inspect node metadata, connections, flags, errors, and optionally parameters.",
        mutating=False,
        tier="core",
        input_schema=_obj(
            {
                "node_path": _STR,
                "include_parms": _BOOL,
                "include_connections": _BOOL,
            },
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="graph_list_children",
        domain="graph",
        rpc_method="graph.list_children",
        description="List child nodes under a parent network with optional recursion and type filter.",
        mutating=False,
        tier="core",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "recursive": _BOOL,
                "max_depth": _INT,
                "type_filter": _STR,
            }
        ),
    ),
    ActionSpec(
        name="graph_find_nodes",
        domain="graph",
        rpc_method="graph.find_nodes",
        description="Search nodes recursively by name and/or type glob pattern.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "root_path": _STR,
                "name_pattern": _STR,
                "type_pattern": _STR,
                "max_results": _INT,
            }
        ),
    ),
    ActionSpec(
        name="graph_list_node_types",
        domain="graph",
        rpc_method="graph.list_node_types",
        description="List available Houdini node types in a category (Sop, Object, Dop, Lop, Cop, Top, Vop, Driver).",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {"category": _STR, "filter_text": _STR, "limit": _INT}
        ),
    ),
    ActionSpec(
        name="graph_connect_nodes",
        domain="graph",
        rpc_method="graph.connect_nodes",
        description="Connect source node output to target node input by index or input name.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {
                "source_path": _STR,
                "target_path": _STR,
                "input_index": _INT,
                "output_index": _INT,
                "input_name": _STR,
            },
            ["source_path", "target_path"],
        ),
    ),
    ActionSpec(
        name="graph_disconnect_input",
        domain="graph",
        rpc_method="graph.disconnect_input",
        description="Disconnect a specific input index on a node (or null to disconnect all inputs).",
        mutating=True,
        tier="standard",
        input_schema=_obj({"node_path": _STR, "input_index": _INT}, ["node_path"]),
    ),
    ActionSpec(
        name="graph_insert_node_between",
        domain="graph",
        rpc_method="graph.insert_node_between",
        description="Insert a new node cleanly between an existing source and target node.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "source_path": _STR,
                "target_path": _STR,
                "node_type": _STR,
                "input_index": _INT,
                "output_index": _INT,
                "name": _STR,
            },
            ["source_path", "target_path", "node_type"],
        ),
    ),
    ActionSpec(
        name="graph_set_flags",
        domain="graph",
        rpc_method="graph.set_flags",
        description="Set display, render, bypass, template, or selectable flags on a node.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {
                "node_path": _STR,
                "display": _BOOL,
                "render": _BOOL,
                "bypass": _BOOL,
                "template": _BOOL,
                "selectable": _BOOL,
            },
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="graph_batch_execute",
        domain="graph",
        rpc_method="graph.batch_execute",
        description="Atomic Graph-as-Code: run create/connect/set_parm/set_flags/layout/network_box/sticky_note ops with $alias references and rollback on error.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {
                "operations": {
                    "type": "array",
                    "items": _DICT,
                    "description": "Ordered list of operation objects with 'op' key.",
                },
                "rollback_on_error": _BOOL,
                "auto_layout": _BOOL,
            },
            ["operations"],
        ),
    ),
    ActionSpec(
        name="graph_layout_children",
        domain="graph",
        rpc_method="graph.layout_children",
        description="Auto-layout child nodes inside a parent network.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "node_paths": _ARR_STR,
                "horizontal_spacing": _NUM,
                "vertical_spacing": _NUM,
            },
            ["parent_path"],
        ),
    ),
    ActionSpec(
        name="graph_set_visuals",
        domain="graph",
        rpc_method="graph.set_visuals",
        description="Set position, color, shape, and comment on a node.",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {
                "node_path": _STR,
                "position": _ARR_NUM,
                "color": _ARR_NUM,
                "shape": _STR,
                "comment": _STR,
            },
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="graph_create_network_box",
        domain="graph",
        rpc_method="graph.create_network_box",
        description="Create a network box grouping nodes inside a parent network.",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "name": _STR,
                "label": _STR,
                "node_paths": _ARR_STR,
                "color": _ARR_NUM,
                "position": _ARR_NUM,
                "size": _ARR_NUM,
            },
            ["parent_path"],
        ),
    ),
    ActionSpec(
        name="graph_create_sticky_note",
        domain="graph",
        rpc_method="graph.create_sticky_note",
        description="Create a sticky note annotation in a parent network.",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "text": _STR,
                "name": _STR,
                "position": _ARR_NUM,
                "size": _ARR_NUM,
                "color": _ARR_NUM,
            },
            ["parent_path", "text"],
        ),
    ),
    ActionSpec(
        name="graph_serialize_network",
        domain="graph",
        rpc_method="graph.serialize_network",
        description="Serialize a network hierarchy (nodes, wiring, flags, optional non-default parms) to JSON.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "recursive": _BOOL,
                "include_parms": _BOOL,
            }
        ),
    ),
    ActionSpec(
        name="graph_find_errors",
        domain="graph",
        rpc_method="graph.find_errors",
        description="Scan a network recursively for any nodes with cook errors or warnings.",
        mutating=False,
        tier="core",
        input_schema=_obj({"root_path": _STR, "include_warnings": _BOOL}),
    ),

    # ------------------------------------------------------------------ PARAMS (17)
    ActionSpec(
        name="params_get",
        domain="params",
        rpc_method="params.get",
        description="Read parameter values and expressions on a node.",
        mutating=False,
        tier="core",
        input_schema=_obj(
            {"node_path": _STR, "parm_names": _ARR_STR, "pattern": _STR},
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="params_set",
        domain="params",
        rpc_method="params.set",
        description="Set one or many scalar/tuple/string/button parameters on a node.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {"node_path": _STR, "parms": _DICT}, ["node_path", "parms"]
        ),
    ),
    ActionSpec(
        name="params_eval",
        domain="params",
        rpc_method="params.eval",
        description="Evaluate a parameter at an optional specific frame.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {"node_path": _STR, "parm_name": _STR, "frame": _NUM},
            ["node_path", "parm_name"],
        ),
    ),
    ActionSpec(
        name="params_get_schema",
        domain="params",
        rpc_method="params.get_schema",
        description="Introspect parameter templates (types, min/max, menus, defaults) on a node.",
        mutating=False,
        tier="core",
        input_schema=_obj(
            {"node_path": _STR, "filter_text": _STR, "limit": _INT},
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="params_set_expression",
        domain="params",
        rpc_method="params.set_expression",
        description="Set an HScript or Python expression on a parameter.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "parm_name": _STR,
                "expression": _STR,
                "language": _STR,
            },
            ["node_path", "parm_name", "expression"],
        ),
    ),
    ActionSpec(
        name="params_link_channel",
        domain="params",
        rpc_method="params.link_channel",
        description="Link target parameter to source parameter via ch()/chs() channel reference.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "source_node_path": _STR,
                "source_parm": _STR,
                "target_node_path": _STR,
                "target_parm": _STR,
                "relative": _BOOL,
                "string_channel": _BOOL,
            },
            ["source_node_path", "source_parm", "target_node_path", "target_parm"],
        ),
    ),
    ActionSpec(
        name="params_revert_to_default",
        domain="params",
        rpc_method="params.revert_to_default",
        description="Revert specified parameters (or all parameters) on a node to defaults.",
        mutating=True,
        tier="advanced",
        input_schema=_obj({"node_path": _STR, "parm_names": _ARR_STR}, ["node_path"]),
    ),
    ActionSpec(
        name="params_get_ramp",
        domain="params",
        rpc_method="params.get_ramp",
        description="Read a float or color ramp parameter's basis, keys, and values.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"node_path": _STR, "parm_name": _STR}, ["node_path", "parm_name"]),
    ),
    ActionSpec(
        name="params_set_ramp",
        domain="params",
        rpc_method="params.set_ramp",
        description="Set a float or color ramp parameter from basis, keys (0..1), and values.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "parm_name": _STR,
                "keys": _ARR_NUM,
                "values": {"type": "array"},
                "basis": {},
            },
            ["node_path", "parm_name", "keys", "values"],
        ),
    ),
    ActionSpec(
        name="params_multiparm_edit",
        domain="params",
        rpc_method="params.multiparm_edit",
        description="Get/set count, insert, or remove instances of a multiparm block parameter.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "parm_name": _STR,
                "action": _STR,
                "count": _INT,
                "index": _INT,
            },
            ["node_path", "parm_name"],
        ),
    ),
    ActionSpec(
        name="params_spare_list",
        domain="params",
        rpc_method="params.spare_list",
        description="List parameter templates on a node.",
        mutating=False,
        tier="advanced",
        input_schema=_obj({"node_path": _STR}, ["node_path"]),
    ),
    ActionSpec(
        name="params_spare_add",
        domain="params",
        rpc_method="params.spare_add",
        description="Add a spare parameter (float, int, string, toggle, menu, ramp, color_ramp, button, separator, folder) to a node.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "parm_type": _STR,
                "name": _STR,
                "label": _STR,
                "num_components": _INT,
                "default_value": {},
                "min_value": _NUM,
                "max_value": _NUM,
                "menu_items": _ARR_STR,
                "menu_labels": _ARR_STR,
                "script_callback": _STR,
                "folder_name": _STR,
            },
            ["node_path", "parm_type", "name"],
        ),
    ),
    ActionSpec(
        name="params_spare_remove",
        domain="params",
        rpc_method="params.spare_remove",
        description="Remove a spare parameter template from a node.",
        mutating=True,
        tier="advanced",
        input_schema=_obj({"node_path": _STR, "parm_name": _STR}, ["node_path", "parm_name"]),
    ),
    ActionSpec(
        name="params_hda_create",
        domain="params",
        rpc_method="params.hda_create",
        description="Convert a subnet node into a Digital Asset (HDA) saved to disk.",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {
                "node_path": _STR,
                "name": _STR,
                "label": _STR,
                "file_path": _STR,
                "min_inputs": _INT,
                "max_inputs": _INT,
            },
            ["node_path", "name", "label", "file_path"],
        ),
    ),
    ActionSpec(
        name="params_hda_info",
        domain="params",
        rpc_method="params.hda_info",
        description="Inspect an HDA node's definition, library file, version, and sections.",
        mutating=False,
        tier="advanced",
        input_schema=_obj({"node_path": _STR}, ["node_path"]),
    ),
    ActionSpec(
        name="params_hda_edit_section",
        domain="params",
        rpc_method="params.hda_edit_section",
        description="Read or write an HDA definition section (e.g. PythonModule, OnCreated).",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {
                "node_path": _STR,
                "section_name": _STR,
                "action": _STR,
                "contents": _STR,
            },
            ["node_path", "section_name"],
        ),
    ),
    ActionSpec(
        name="params_hda_save_and_reload",
        domain="params",
        rpc_method="params.hda_save_and_reload",
        description="Save an unlocked HDA's definition back to its .hda file and optionally lock it.",
        mutating=True,
        tier="advanced",
        input_schema=_obj({"node_path": _STR, "lock_after_save": _BOOL}, ["node_path"]),
    ),

    # ------------------------------------------------------------------ GEOMETRY (5)
    ActionSpec(
        name="geo_summary",
        domain="geometry",
        rpc_method="geo.summary",
        description="Inspect cooked SOP geometry summary: point/prim counts, bbox, attributes, groups, and volumes/VDBs.",
        mutating=False,
        tier="core",
        input_schema=_obj({"node_path": _STR}, ["node_path"]),
    ),
    ActionSpec(
        name="geo_inspect_spreadsheet",
        domain="geometry",
        rpc_method="geo.inspect_spreadsheet",
        description="Sample paginated attribute values (point, prim, or detail) from cooked SOP geometry.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "attrib_class": _STR,
                "attrib_names": _ARR_STR,
                "offset": _INT,
                "limit": _INT,
            },
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="geo_create_wrangle",
        domain="geometry",
        rpc_method="geo.create_wrangle",
        description="Create an attribwrangle or volumewrangle SOP, set VEX snippet, wire input, cook, and report VEX errors.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "snippet": _STR,
                "run_over": _STR,
                "name": _STR,
                "input_node_path": _STR,
                "wrangle_type": _STR,
                "set_display": _BOOL,
            },
            ["parent_path", "snippet"],
        ),
    ),
    ActionSpec(
        name="geo_import_file",
        domain="geometry",
        rpc_method="geo.import_file",
        description="Import FBX, USD, Alembic, OBJ, BGEO, or VDB by creating the appropriate Houdini loader node.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {"file_path": _STR, "parent_path": _STR, "node_name": _STR},
            ["file_path"],
        ),
    ),
    ActionSpec(
        name="geo_export_file",
        domain="geometry",
        rpc_method="geo.export_file",
        description="Export cooked SOP geometry to .bgeo.sc, .obj, .vdb, .abc, or .fbx.",
        mutating=True,
        tier="standard",
        input_schema=_obj({"node_path": _STR, "file_path": _STR}, ["node_path", "file_path"]),
    ),

    # ------------------------------------------------------------------ SOLARIS (8)
    ActionSpec(
        name="solaris_stage_tree",
        domain="solaris",
        rpc_method="solaris.stage_tree",
        description="Traverse the USD stage scene graph of a LOP node.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "root_prim": _STR,
                "max_depth": _INT,
                "type_filter": _STR,
                "limit": _INT,
            },
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="solaris_inspect_prim",
        domain="solaris",
        rpc_method="solaris.inspect_prim",
        description="Inspect a USD prim's attributes, relationships, and variant sets on a LOP stage.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"node_path": _STR, "prim_path": _STR}, ["node_path", "prim_path"]),
    ),
    ActionSpec(
        name="solaris_set_variant",
        domain="solaris",
        rpc_method="solaris.set_variant",
        description="Create a Set Variant LOP node to select a USD variant on a prim.",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "prim_pattern": _STR,
                "variant_set": _STR,
                "variant_name": _STR,
                "input_node_path": _STR,
                "node_name": _STR,
            }
        ),
    ),
    ActionSpec(
        name="solaris_create_light",
        domain="solaris",
        rpc_method="solaris.create_light",
        description="Create and configure a Solaris USD Light (dome, distant, sphere, rect, disk) in /stage.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "light_type": _STR,
                "prim_path": _STR,
                "intensity": _NUM,
                "exposure": _NUM,
                "color": _ARR_NUM,
                "texture_file": _STR,
                "input_node_path": _STR,
                "node_name": _STR,
            }
        ),
    ),
    ActionSpec(
        name="solaris_light_link",
        domain="solaris",
        rpc_method="solaris.light_link",
        description="Create a Light Linker LOP node to include or exclude geometry prims from a light.",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "light_pattern": _STR,
                "geometry_pattern": _STR,
                "rule": _STR,
                "input_node_path": _STR,
                "node_name": _STR,
            }
        ),
    ),
    ActionSpec(
        name="solaris_create_materialx_graph",
        domain="solaris",
        rpc_method="solaris.create_materialx_graph",
        description="Create a Material Library LOP with a MaterialX Standard Surface shader and optional assignment.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "material_name": _STR,
                "base_color": _ARR_NUM,
                "roughness": _NUM,
                "metallic": _NUM,
                "assign_to_prim_pattern": _STR,
                "input_node_path": _STR,
            }
        ),
    ),
    ActionSpec(
        name="solaris_karma_setup",
        domain="solaris",
        rpc_method="solaris.karma_setup",
        description="Create and configure Karma Render Settings (XPU/CPU, samples, resolution, camera) + USD Render ROP.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "engine": _STR,
                "samples": _INT,
                "resolution": _ARR_INT,
                "camera_prim": _STR,
                "output_picture": _STR,
                "input_node_path": _STR,
            }
        ),
    ),
    ActionSpec(
        name="solaris_set_hydra_delegate",
        domain="solaris",
        rpc_method="solaris.set_hydra_delegate",
        description="Switch the Scene Viewer Hydra delegate (e.g. Houdini GL, BRAY_HdKarma, BRAY_HdKarmaXPU).",
        mutating=True,
        tier="advanced",
        input_schema=_obj({"delegate_name": _STR}),
    ),

    # ------------------------------------------------------------------ SIMULATION (6)
    ActionSpec(
        name="sim_inspect_dop",
        domain="simulation",
        rpc_method="sim.inspect_dop",
        description="Inspect a DOP network or DOP node: objects, subdata, time, and memory usage.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"node_path": _STR}, ["node_path"]),
    ),
    ActionSpec(
        name="sim_configure_solver",
        domain="simulation",
        rpc_method="sim.configure_solver",
        description="Configure substeps, time_scale, start_frame, cache_memory_mb, or extra parms on a solver node.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "substeps": _INT,
                "time_scale": _NUM,
                "start_frame": _NUM,
                "cache_memory_mb": _INT,
                "extra_parms": _DICT,
            },
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="sim_step_and_cook",
        domain="simulation",
        rpc_method="sim.step_and_cook",
        description="Advance timeline across a frame or range and cook a simulation/SOP node.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {"node_path": _STR, "start_frame": _INT, "end_frame": _INT},
            ["node_path"],
        ),
    ),
    ActionSpec(
        name="sim_reset_sim",
        domain="simulation",
        rpc_method="sim.reset_sim",
        description="Reset simulation cache on a DOP network or solver node.",
        mutating=True,
        tier="standard",
        input_schema=_obj({"node_path": _STR}, ["node_path"]),
    ),
    ActionSpec(
        name="sim_cache_manage",
        domain="simulation",
        rpc_method="sim.cache_manage",
        description="Create, configure, or execute a File Cache / Geometry ROP node for simulation caching.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "action": _STR,
                "node_path": _STR,
                "parent_path": _STR,
                "input_node_path": _STR,
                "file_path": _STR,
                "frame_range": _ARR_INT,
                "node_name": _STR,
            }
        ),
    ),
    ActionSpec(
        name="sim_list_installed_toolkits",
        domain="simulation",
        rpc_method="sim.list_installed_toolkits",
        description="Detect installed third-party toolkits (Axiom, MOPS, qLib, Modeler, Labs) and list node types.",
        mutating=False,
        tier="advanced",
        input_schema=_obj({"filter_prefix": _STR}),
    ),

    # ------------------------------------------------------------------ ANIMATION (7)
    ActionSpec(
        name="anim_get_timeline",
        domain="animation",
        rpc_method="anim.get_timeline",
        description="Get current frame, FPS, frame range, and playback range.",
        mutating=False,
        tier="core",
        input_schema=_obj({}),
    ),
    ActionSpec(
        name="anim_set_timeline",
        domain="animation",
        rpc_method="anim.set_timeline",
        description="Set current frame, FPS, global frame range, and/or playback range.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "frame": _NUM,
                "fps": _NUM,
                "frame_range": _ARR_NUM,
                "playback_range": _ARR_NUM,
            }
        ),
    ),
    ActionSpec(
        name="anim_playback",
        domain="animation",
        rpc_method="anim.playback",
        description="Control timeline playback: play, reverse, stop, or jump_to_frame.",
        mutating=True,
        tier="advanced",
        input_schema=_obj({"action": _STR, "frame": _NUM}),
    ),
    ActionSpec(
        name="anim_keyframe_set",
        domain="animation",
        rpc_method="anim.keyframe_set",
        description="Set a keyframe on a scalar parameter at a given frame and value.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "node_path": _STR,
                "parm_name": _STR,
                "frame": _NUM,
                "value": _NUM,
                "expression": _STR,
            },
            ["node_path", "parm_name", "frame", "value"],
        ),
    ),
    ActionSpec(
        name="anim_keyframe_delete",
        domain="animation",
        rpc_method="anim.keyframe_delete",
        description="Delete a keyframe at a specific frame (or all keyframes if frame is omitted).",
        mutating=True,
        tier="advanced",
        input_schema=_obj(
            {"node_path": _STR, "parm_name": _STR, "frame": _NUM},
            ["node_path", "parm_name"],
        ),
    ),
    ActionSpec(
        name="anim_keyframe_list",
        domain="animation",
        rpc_method="anim.keyframe_list",
        description="List all keyframes on a scalar parameter.",
        mutating=False,
        tier="advanced",
        input_schema=_obj({"node_path": _STR, "parm_name": _STR}, ["node_path", "parm_name"]),
    ),
    ActionSpec(
        name="anim_takes_manage",
        domain="animation",
        rpc_method="anim.takes_manage",
        description="List, create, or switch Houdini Takes.",
        mutating=True,
        tier="advanced",
        input_schema=_obj({"action": _STR, "take_name": _STR}),
    ),

    # ------------------------------------------------------------------ COPS & TOPS (4)
    ActionSpec(
        name="cops_list_and_inspect",
        domain="cops_tops",
        rpc_method="cops.list_and_inspect",
        description="Inspect a Copernicus /img or SOP copnet network: child nodes, planes, resolution, errors.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"network_path": _STR}),
    ),
    ActionSpec(
        name="cops_create_graph_and_export",
        domain="cops_tops",
        rpc_method="cops.create_graph_and_export",
        description="Create/wire Copernicus nodes and optionally export an image via rop_image.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "network_path": _STR,
                "node_type": _STR,
                "node_name": _STR,
                "parms": _DICT,
                "input_node_path": _STR,
                "export_file_path": _STR,
            }
        ),
    ),
    ActionSpec(
        name="tops_inspect_graph",
        domain="cops_tops",
        rpc_method="tops.inspect_graph",
        description="Inspect a TOP / PDG network and work item counts by state.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"network_path": _STR}),
    ),
    ActionSpec(
        name="tops_cook_or_dirty",
        domain="cops_tops",
        rpc_method="tops.cook_or_dirty",
        description="Cook, dirty, or cancel a TOP/PDG node or network.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {"node_path": _STR, "action": _STR, "block": _BOOL}, ["node_path"]
        ),
    ),

    # ------------------------------------------------------------------ SYSTEM & UI (7)
    ActionSpec(
        name="sys_active_context",
        domain="system_ui",
        rpc_method="sys.active_context",
        description="Detect the currently open Houdini 22 project (.hip file, HIP dir, frame/FPS, active network editor path, selected nodes, and /obj /stage /img /tasks contents). Call this FIRST before making changes.",
        mutating=False,
        tier="core",
        input_schema=_obj({}),
    ),
    ActionSpec(
        name="sys_info",
        domain="system_ui",
        rpc_method="sys.info",
        description="Get Houdini version, Python version, HIP file, UI availability, frame/FPS, and license.",
        mutating=False,
        tier="core",
        input_schema=_obj({}),
    ),
    ActionSpec(
        name="sys_scene_manage",
        domain="system_ui",
        rpc_method="sys.scene_manage",
        description="Manage Houdini HIP scenes: new, load, save, save_as, or merge.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {"action": _STR, "file_path": _STR, "suppress_save_prompt": _BOOL}
        ),
    ),
    ActionSpec(
        name="sys_env_and_prefs",
        domain="system_ui",
        rpc_method="sys.env_and_prefs",
        description="Get/set Houdini environment variables, run HScript commands, or get/set preferences.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {"action": _STR, "key": _STR, "value": {}, "hscript_command": _STR}
        ),
    ),
    ActionSpec(
        name="sys_viewport_control",
        domain="system_ui",
        rpc_method="sys.viewport_control",
        description="Control Scene Viewer viewport (inspect, set_camera, frame, set_shading) or capture PNG screenshot.",
        mutating=True,
        tier="core",
        input_schema=_obj(
            {
                "action": _STR,
                "camera_path": _STR,
                "shading_mode": _STR,
                "frame_target": _STR,
                "node_path": _STR,
                "output_path": _STR,
                "width": _INT,
                "height": _INT,
                "return_base64": _BOOL,
            }
        ),
    ),
    ActionSpec(
        name="sys_desktop_control",
        domain="system_ui",
        rpc_method="sys.desktop_control",
        description="List/switch desktops, focus network editor on a node, or open floating Python Panel.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "action": _STR,
                "desktop_name": _STR,
                "node_path": _STR,
                "panel_name": _STR,
            }
        ),
    ),
    ActionSpec(
        name="sys_execute_python",
        domain="system_ui",
        rpc_method="sys.execute_python",
        description="Execute arbitrary Python inside Houdini's main thread with hou available.",
        mutating=True,
        tier="core",
        input_schema=_obj({"code": _STR}, ["code"]),
    ),
    ActionSpec(
        name="sys_capture_pane_screenshot",
        domain="system_ui",
        rpc_method="sys.capture_pane_screenshot",
        description="Capture a PNG screenshot of a specific Houdini pane tab (NetworkEditor, SceneViewer, Parm, GeoSpreadsheet, PythonPanel).",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {"pane_type": _STR, "output_path": _STR, "return_base64": _BOOL}
        ),
    ),
    ActionSpec(
        name="sys_render_quad_view",
        domain="system_ui",
        rpc_method="sys.render_quad_view",
        description="Capture 4-angle Quad-View PNG screenshots (Perspective, Top, Front, Right) from SceneViewer.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "output_dir": _STR,
                "width": _INT,
                "height": _INT,
                "return_base64": _BOOL,
            }
        ),
    ),
    ActionSpec(
        name="sys_houdini_help",
        domain="system_ui",
        rpc_method="sys.houdini_help",
        description="Look up built-in Houdini 22 documentation for a node type or HScript/expression topic.",
        mutating=False,
        tier="core",
        input_schema=_obj(
            {"topic": _STR, "category": _STR, "max_chars": _INT}, ["topic"]
        ),
    ),

    # ------------------------------------------------------------------ GRAPH DIFF & REORDER (+3)
    ActionSpec(
        name="graph_reorder_inputs",
        domain="graph",
        rpc_method="graph.reorder_inputs",
        description="Reorder connected inputs on a multi-input node (e.g. merge, switch) by index permutation.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {"node_path": _STR, "new_order": _ARR_INT}, ["node_path", "new_order"]
        ),
    ),
    ActionSpec(
        name="graph_scene_snapshot",
        domain="graph",
        rpc_method="graph.scene_snapshot",
        description="Capture an in-memory snapshot of nodes, wiring, and non-default parameters under root_path for diffing.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {"root_path": _STR, "snapshot_name": _STR, "include_parms": _BOOL}
        ),
    ),
    ActionSpec(
        name="graph_scene_diff",
        domain="graph",
        rpc_method="graph.scene_diff",
        description="Compare the live Houdini network under root_path against a previously captured snapshot.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {"root_path": _STR, "snapshot_name": _STR, "include_parms": _BOOL}
        ),
    ),

    # ------------------------------------------------------------------ CLASSIC /mat & /out (+2)
    ActionSpec(
        name="render_create_classic_material",
        domain="solaris",
        rpc_method="render.create_classic_material",
        description="Create a classic /mat material shader (Principled, Redshift, Octane, Mantra) and optionally assign to an /obj node.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "shader_type": _STR,
                "name": _STR,
                "parms": _DICT,
                "assign_to_obj_path": _STR,
            }
        ),
    ),
    ActionSpec(
        name="render_manage_rop",
        domain="solaris",
        rpc_method="render.manage_rop",
        description="List, create, configure, or render classic /out ROP nodes (ifd, Redshift_ROP, Octane_ROP, etc.).",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "action": _STR,
                "rop_path": _STR,
                "parent_path": _STR,
                "rop_type": _STR,
                "name": _STR,
                "parms": _DICT,
            }
        ),
    ),

    # ------------------------------------------------------------------ VOPs & KineFX / APEX RIGGING (+4)
    ActionSpec(
        name="vop_build_network",
        domain="geometry",
        rpc_method="vop.build_network",
        description="Create VOP nodes with $alias support and wire them by connector name or index.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "nodes": {"type": "array", "items": _DICT},
                "connections": {"type": "array", "items": _DICT},
                "auto_layout": _BOOL,
            },
            ["parent_path", "nodes"],
        ),
    ),
    ActionSpec(
        name="rig_inspect_skeleton",
        domain="animation",
        rpc_method="rig.inspect_skeleton",
        description="Inspect a KineFX SOP skeleton: joint count, joint names, and positions.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"node_path": _STR, "limit": _INT}, ["node_path"]),
    ),
    ActionSpec(
        name="rig_create_kinefx_chain",
        domain="animation",
        rpc_method="rig.create_kinefx_chain",
        description="Create a KineFX skeleton SOP (and optional rigpose SOP) inside a geo network.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "parent_path": _STR,
                "joints": _INT,
                "name": _STR,
                "add_rigpose": _BOOL,
                "input_node_path": _STR,
            },
            ["parent_path"],
        ),
    ),
    ActionSpec(
        name="rig_inspect_apex_graph",
        domain="animation",
        rpc_method="rig.inspect_apex_graph",
        description="Inspect a Houdini 22 APEX graph SOP or packed APEX rig geometry.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"node_path": _STR, "limit": _INT}, ["node_path"]),
    ),
    ActionSpec(
        name="rig_apex_script_helper",
        domain="animation",
        rpc_method="rig.apex_script_helper",
        description="Query Houdini 22 APEX node types/snippets or create an apexscript SOP with a validated script.",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "action": _STR,
                "filter_text": _STR,
                "snippet_name": _STR,
                "parent_path": _STR,
                "script": _STR,
                "node_name": _STR,
            }
        ),
    ),

    # ------------------------------------------------------------------ COMPARE, TURNTABLE, PROFILER, JOBS & USD LAYERS (+5)
    ActionSpec(
        name="sys_compare_images",
        domain="system_ui",
        rpc_method="sys.compare_images",
        description="Compare a candidate render/viewport image against a reference image (MAE, RMSE, PSNR, diff PNG).",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "candidate_path": _STR,
                "reference_path": _STR,
                "diff_output_path": _STR,
                "return_base64": _BOOL,
            },
            ["candidate_path", "reference_path"],
        ),
    ),
    ActionSpec(
        name="sys_capture_turntable",
        domain="system_ui",
        rpc_method="sys.capture_turntable",
        description="Capture a multi-angle turntable contact sheet from SceneViewer.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "steps": _INT,
                "width": _INT,
                "height": _INT,
                "output_path": _STR,
                "return_base64": _BOOL,
            }
        ),
    ),
    ActionSpec(
        name="sys_profile_network",
        domain="system_ui",
        rpc_method="sys.profile_network",
        description="Profile node cook times under a network path and rank slowest bottleneck nodes.",
        mutating=False,
        tier="standard",
        input_schema=_obj(
            {
                "network_path": _STR,
                "recursive": _BOOL,
                "force_recook": _BOOL,
                "limit": _INT,
            }
        ),
    ),
    ActionSpec(
        name="sys_job_manage",
        domain="system_ui",
        rpc_method="sys.job_manage",
        description="Track or run long-running background cook/render jobs (list, start, status, cancel).",
        mutating=True,
        tier="standard",
        input_schema=_obj(
            {
                "action": _STR,
                "job_id": _STR,
                "node_path": _STR,
                "job_type": _STR,
            }
        ),
    ),
    ActionSpec(
        name="solaris_inspect_layers",
        domain="solaris",
        rpc_method="solaris.inspect_layers",
        description="Inspect USD stage layers (root layer, sublayers, session layer, muted/used layers) on a LOP node.",
        mutating=False,
        tier="standard",
        input_schema=_obj({"node_path": _STR}, ["node_path"]),
    ),
]

ACTION_BY_NAME: dict[str, ActionSpec] = {a.name: a for a in ACTIONS}
ACTION_BY_RPC: dict[str, ActionSpec] = {a.rpc_method: a for a in ACTIONS}
ACTIONS_BY_DOMAIN: dict[str, list[ActionSpec]] = {
    d: [a for a in ACTIONS if a.domain == d] for d in DOMAINS
}
