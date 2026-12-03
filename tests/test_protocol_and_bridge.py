"""Real loopback TCP bridge tests: framing, errors, safety modes, undo groups, batch rollback."""

from __future__ import annotations

import sys
import pytest

from houdini_22_bridge.dispatcher import Dispatcher, SafetyMode
from houdini_22_bridge.protocol import METHOD_NOT_FOUND, SAFETY_BLOCKED
from houdini_22_bridge.server import Houdini22BridgeServer
from houdini_22_mcp.bridge_client import BridgeClient, BridgeError

from tests.mock_hou import MockHou


@pytest.fixture
def live_bridge(monkeypatch):
    mock_hou = MockHou()
    monkeypatch.setitem(sys.modules, "hou", mock_hou)
    dispatcher = Dispatcher(safety_mode=SafetyMode.FULL)
    server = Houdini22BridgeServer(host="127.0.0.1", port=0, dispatcher=dispatcher)
    server.start()
    yield server, dispatcher, mock_hou
    server.stop()


@pytest.mark.asyncio
async def test_tcp_roundtrip_and_undo_group(live_bridge):
    server, _dispatcher, mock_hou = live_bridge
    client = BridgeClient("127.0.0.1", server.port)
    try:
        info = await client.call("sys.info")
        assert info["houdini_version"] == "22.0.368"
        assert mock_hou.undo_groups == []

        created = await client.call(
            "graph.create_node",
            {"parent_path": "/obj", "node_type": "geo", "name": "hero_geo"},
        )
        assert created["path"] == "/obj/hero_geo"
        assert "Houdini 22 MCP: graph.create_node" in mock_hou.undo_groups
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_unknown_method_and_safety_modes(live_bridge):
    server, dispatcher, _mock_hou = live_bridge
    client = BridgeClient("127.0.0.1", server.port)
    try:
        with pytest.raises(BridgeError) as exc_info:
            await client.call("nonexistent.method")
        assert exc_info.value.code == METHOD_NOT_FOUND

        # SAFE mode blocks destructive ops (delete_node, execute_python) but allows create_node
        dispatcher.safety_mode = SafetyMode.SAFE
        created = await client.call(
            "graph.create_node",
            {"parent_path": "/obj", "node_type": "geo", "name": "safe_geo"},
        )
        assert created["path"] == "/obj/safe_geo"

        with pytest.raises(BridgeError) as sec_err:
            await client.call("graph.delete_node", {"node_path": "/obj/safe_geo"})
        assert sec_err.value.code == SAFETY_BLOCKED

        with pytest.raises(BridgeError) as py_err:
            await client.call("sys.execute_python", {"code": "result = 1"})
        assert py_err.value.code == SAFETY_BLOCKED

        # SAFE mode blocks destructive scene_manage(new/load) but allows save
        with pytest.raises(BridgeError) as new_err:
            await client.call("sys.scene_manage", {"action": "new"})
        assert new_err.value.code == SAFETY_BLOCKED
        save_res = await client.call("sys.scene_manage", {"action": "save"})
        assert save_res["action"] == "save"

        # READ_ONLY mode blocks all mutating ops
        dispatcher.safety_mode = SafetyMode.READ_ONLY
        with pytest.raises(BridgeError) as ro_err:
            await client.call(
                "graph.create_node",
                {"parent_path": "/obj", "node_type": "geo", "name": "blocked_geo"},
            )
        assert ro_err.value.code == SAFETY_BLOCKED

        # Read-only calls still succeed
        children = await client.call("graph.list_children", {"parent_path": "/obj"})
        assert children["count"] == 1
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_batch_execute_aliases_and_atomic_rollback(live_bridge):
    server, _dispatcher, mock_hou = live_bridge
    client = BridgeClient("127.0.0.1", server.port)
    try:
        # Successful atomic batch with $alias wiring
        res = await client.call(
            "graph.batch_execute",
            {
                "operations": [
                    {"op": "create", "alias": "geo", "parent_path": "/obj", "node_type": "geo", "name": "procedural"},
                    {"op": "create", "alias": "box", "parent_path": "$geo", "node_type": "box", "name": "base_box"},
                    {"op": "create", "alias": "xf", "parent_path": "$geo", "node_type": "xform", "name": "move_up"},
                    {"op": "connect", "source_path": "$box", "target_path": "$xf"},
                    {"op": "set_parm", "node_path": "$xf", "parms": {"ty": 2.5}},
                    {"op": "set_flags", "node_path": "$xf", "display": True, "render": True},
                ],
                "auto_layout": True,
            },
        )
        assert res["success"] is True
        assert res["aliases"]["xf"] == "/obj/procedural/move_up"
        assert mock_hou.node("/obj/procedural/move_up").parm("ty").eval() == 2.5

        # Failing batch must roll back newly created nodes
        with pytest.raises(BridgeError) as batch_err:
            await client.call(
                "graph.batch_execute",
                {
                    "operations": [
                        {"op": "create", "alias": "tmp", "parent_path": "/obj", "node_type": "geo", "name": "should_rollback"},
                        {"op": "set_parm", "node_path": "$tmp", "parms": {"nonexistent_parm": 123}},
                    ],
                    "rollback_on_error": True,
                },
            )
        assert "rolled back" in batch_err.value.message.lower()
        assert mock_hou.node("/obj/should_rollback") is None
    finally:
        await client.close()
