"""Domain handler unit tests covering all 8 Houdini domains using MockHou."""

from __future__ import annotations

import sys
import pytest

from houdini_22_bridge.dispatcher import Dispatcher, SafetyMode
from tests.mock_hou import MockHou


@pytest.fixture
def disp(monkeypatch):
    mock_hou = MockHou()
    monkeypatch.setitem(sys.modules, "hou", mock_hou)
    return Dispatcher(safety_mode=SafetyMode.FULL), mock_hou


def test_graph_and_params_handlers(disp):
    d, _hou = disp
    geo = d.dispatch("graph.create_node", {"parent_path": "/obj", "node_type": "geo", "name": "test_geo"})
    box = d.dispatch("graph.create_node", {"parent_path": geo["path"], "node_type": "box", "name": "box1"})
    xf = d.dispatch("graph.insert_node_between", {"source_path": box["path"], "target_path": box["path"], "node_type": "xform"})
    assert xf["inserted"]["type"] == "xform"

    # Ramps, multiparm, spare parms, HDA
    ramp = d.dispatch(
        "params.set_ramp",
        {"node_path": box["path"], "parm_name": "ramp", "keys": [0.0, 0.5, 1.0], "values": [0.0, 1.0, 0.2], "basis": "Linear"},
    )
    assert len(ramp["keys"]) == 3

    mp = d.dispatch("params.multiparm_edit", {"node_path": box["path"], "parm_name": "items", "action": "insert", "index": 0})
    assert mp["count"] == 2

    spare = d.dispatch(
        "params.spare_add",
        {"node_path": box["path"], "parm_type": "float", "name": "custom_scale", "default_value": 2.0},
    )
    assert spare["added"] == "custom_scale"

    sub = d.dispatch("graph.create_node", {"parent_path": "/obj", "node_type": "subnet", "name": "my_subnet"})
    hda = d.dispatch("params.hda_create", {"node_path": sub["path"], "name": "h22mcp::test_hda", "label": "Test HDA", "file_path": "/tmp/test.hda"})
    assert hda["type_name"] == "h22mcp::test_hda"
    sec = d.dispatch("params.hda_edit_section", {"node_path": sub["path"], "section_name": "PythonModule", "action": "read"})
    assert "hello" in sec["contents"]


def test_geometry_solaris_simulation_animation_cops_tops_sys(disp):
    d, _hou = disp
    geo = d.dispatch("graph.create_node", {"parent_path": "/obj", "node_type": "geo", "name": "sim_geo"})
    wrangle = d.dispatch(
        "geo.create_wrangle",
        {"parent_path": geo["path"], "snippet": "@P.y += 1.0;", "run_over": "Points"},
    )
    assert wrangle["errors"] == []
    summary = d.dispatch("geo.summary", {"node_path": wrangle["node"]})
    assert summary["points"] == 3
    sheet = d.dispatch("geo.inspect_spreadsheet", {"node_path": wrangle["node"], "attrib_class": "point"})
    assert len(sheet["rows"]) == 3

    # Solaris
    stage = d.dispatch("solaris.stage_tree", {"node_path": "/stage"})
    assert stage["count"] >= 2
    prim = d.dispatch("solaris.inspect_prim", {"node_path": "/stage", "prim_path": "/world/hero"})
    assert prim["type"] == "Mesh"
    mtlx = d.dispatch("solaris.create_materialx_graph", {"parent_path": "/stage", "material_name": "chrome", "metallic": 1.0, "assign_to_prim_pattern": "/world/hero"})
    assert mtlx["assign_node"] is not None
    karma = d.dispatch("solaris.karma_setup", {"parent_path": "/stage", "engine": "xpu", "samples": 64})
    assert karma["engine"] == "xpu"

    # Simulation
    dop = d.dispatch("graph.create_node", {"parent_path": "/obj", "node_type": "dopnet", "name": "dop1"})
    d.dispatch("sim.configure_solver", {"node_path": dop["path"], "substeps": 4})
    dop_info = d.dispatch("sim.inspect_dop", {"node_path": dop["path"]})
    assert dop_info["objects"][0]["name"] == "smoke"
    kits = d.dispatch("sim.list_installed_toolkits", {})
    assert "axiom" in kits["toolkits"]

    # Animation
    d.dispatch("anim.set_timeline", {"frame": 12, "fps": 30, "frame_range": [1, 120]})
    d.dispatch("anim.keyframe_set", {"node_path": wrangle["node"], "parm_name": "tx", "frame": 12, "value": 5.0})
    kfs = d.dispatch("anim.keyframe_list", {"node_path": wrangle["node"], "parm_name": "tx"})
    assert kfs["keyframes"][0]["value"] == 5.0
    takes = d.dispatch("anim.takes_manage", {"action": "create", "take_name": "lighting_take"})
    assert takes["current"] == "lighting_take"

    # COPs & TOPs
    cop = d.dispatch("cops.create_graph_and_export", {"network_path": "/img", "node_type": "noise", "export_file_path": "/tmp/out.png"})
    assert cop["exported_to"] == "/tmp/out.png"
    d.dispatch("graph.create_node", {"parent_path": "/tasks", "node_type": "pythonscript", "name": "top1"})
    tops = d.dispatch("tops.inspect_graph", {"network_path": "/tasks"})
    assert tops["nodes"][0]["total_work_items"] == 2

    # System & Active Context
    _hou._selected = [_hou.node(wrangle["node"])]
    ctx_info = d.dispatch("sys.active_context", {})
    assert ctx_info["hip_file"] == "/projects/untitled.hip"
    assert ctx_info["hip_dir"] == "/projects"
    assert ctx_info["is_untitled"] is True
    assert ctx_info["frame"] == 12.0
    assert ctx_info["fps"] == 30.0
    assert "/obj" in ctx_info["networks"]
    assert ctx_info["selected_nodes"][0]["path"] == wrangle["node"]

    py = d.dispatch("sys.execute_python", {"code": "result = 21 * 2"})
    assert py["result"] == 42

    # Help lookup + injection guard
    hlp = d.dispatch("sys.houdini_help", {"topic": "box", "category": "Sop"})
    assert hlp["found"] is True
    assert hlp["found_node_type"] == "box"

    from houdini_22_bridge.dispatcher import RpcError

    with pytest.raises(RpcError):
        d.dispatch("sys.houdini_help", {"topic": "box; quit"})

    # Overlapping parent + child delete_node does not crash
    del_geo = d.dispatch("graph.create_node", {"parent_path": "/obj", "node_type": "geo", "name": "del_parent"})
    del_child = d.dispatch("graph.create_node", {"parent_path": del_geo["path"], "node_type": "box", "name": "del_child"})
    del_res = d.dispatch("graph.delete_node", {"node_paths": [del_geo["path"], del_child["path"]]})
    assert del_res["count"] == 2

    # Reorder inputs & scene snapshot/diff
    d.dispatch("graph.scene_snapshot", {"root_path": "/obj", "snapshot_name": "before"})
    m_geo = d.dispatch("graph.create_node", {"parent_path": "/obj", "node_type": "geo", "name": "merge_geo"})
    b1 = d.dispatch("graph.create_node", {"parent_path": m_geo["path"], "node_type": "box", "name": "b1"})
    b2 = d.dispatch("graph.create_node", {"parent_path": m_geo["path"], "node_type": "box", "name": "b2"})
    mg = d.dispatch("graph.create_node", {"parent_path": m_geo["path"], "node_type": "merge", "name": "mg"})
    d.dispatch("graph.connect_nodes", {"source_path": b1["path"], "target_path": mg["path"], "input_index": 0})
    d.dispatch("graph.connect_nodes", {"source_path": b2["path"], "target_path": mg["path"], "input_index": 1})
    reordered = d.dispatch("graph.reorder_inputs", {"node_path": mg["path"], "new_order": [1, 0]})
    assert reordered["inputs"] == [b2["path"], b1["path"]]
    diff = d.dispatch("graph.scene_diff", {"root_path": "/obj", "snapshot_name": "before"})
    assert m_geo["path"] in diff["added_nodes"]

    # Classic /mat & /out ROP
    mat = d.dispatch(
        "render.create_classic_material",
        {"parent_path": "/mat", "shader_type": "principledshader::2.0", "name": "metal", "assign_to_obj_path": m_geo["path"]},
    )
    assert mat["assigned_to"] == m_geo["path"]
    rop = d.dispatch("render.manage_rop", {"action": "create", "parent_path": "/out", "rop_type": "ifd", "name": "mantra1"})
    assert rop["rop"] == "/out/mantra1"

    # VOPs & KineFX / APEX Rigging
    vop_res = d.dispatch(
        "vop.build_network",
        {
            "parent_path": m_geo["path"],
            "nodes": [
                {"alias": "c1", "node_type": "const", "name": "color_const"},
                {"alias": "sh", "node_type": "principledshader::2.0", "name": "vop_out"},
            ],
            "connections": [{"source": "$c1", "output": "clr", "target": "$sh", "input": "basecolor"}],
        },
    )
    assert len(vop_res["connections"]) == 1

    rig = d.dispatch("rig.create_kinefx_chain", {"parent_path": m_geo["path"], "joints": 5, "name": "arm_skel"})
    assert rig["rigpose"] is not None
    skel_info = d.dispatch("rig.inspect_skeleton", {"node_path": rig["skeleton"]})
    assert skel_info["joint_count"] == 3
    apex_info = d.dispatch("rig.inspect_apex_graph", {"node_path": rig["skeleton"]})
    assert apex_info["apex_node_count"] == 3

    # APEX Script Helper, USD Layers, Network Profiler & Background Jobs
    apex_types = d.dispatch("rig.apex_script_helper", {"action": "list_types"})
    assert apex_types["count"] >= 2
    snip = d.dispatch("rig.apex_script_helper", {"action": "get_snippet", "snippet_name": "fk_chain"})
    assert "TransformObject" in snip["code"]

    layers = d.dispatch("solaris.inspect_layers", {"node_path": "/stage"})
    assert layers["root_layer"] == "anon:root.usda"
    assert layers["sublayers"] == ["shots/base.usda"]

    prof = d.dispatch("sys.profile_network", {"network_path": "/obj"})
    assert prof["node_count"] >= 1

    job = d.dispatch("sys.job_manage", {"action": "start", "node_path": rig["skeleton"], "job_type": "cook"})
    assert "job_id" in job
    jobs_list = d.dispatch("sys.job_manage", {"action": "list"})
    assert jobs_list["count"] >= 1
