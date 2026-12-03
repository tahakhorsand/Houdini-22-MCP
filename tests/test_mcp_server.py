"""End-to-end tests for MCP server callbacks (tools, image content, resources, prompts)."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import pytest
import mcp.types as types

from houdini_22_bridge.dispatcher import Dispatcher, SafetyMode
from houdini_22_bridge.server import Houdini22BridgeServer
from houdini_22_mcp.bridge_client import BridgeClient
from houdini_22_mcp.router import CapabilityRouter, Profile
from houdini_22_mcp.server import create_mcp_server
from tests.mock_hou import MockHou


@pytest.mark.asyncio
async def test_mcp_server_callbacks_with_live_tcp_bridge(monkeypatch):
    mock_hou = MockHou()
    monkeypatch.setitem(sys.modules, "hou", mock_hou)
    bridge_srv = Houdini22BridgeServer("127.0.0.1", 0, Dispatcher(SafetyMode.FULL))
    bridge_srv.start()

    client = BridgeClient("127.0.0.1", bridge_srv.port)
    router = CapabilityRouter(client, profile=Profile.COMPACT)
    mcp_srv = create_mcp_server(client, router)

    class _FakeSession:
        client_params = None

        async def send_tool_list_changed(self):
            pass

    ctx = SimpleNamespace(session=_FakeSession())

    try:
        # List tools via request handler
        lt_handler = mcp_srv.get_request_handler("tools/list").handler
        lt_res = await lt_handler(ctx, None)
        assert len(lt_res.tools) == 10

        # Call tool via domain_graph
        ct_handler = mcp_srv.get_request_handler("tools/call").handler
        ct_res = await ct_handler(
            ctx,
            types.CallToolRequestParams(
                name="domain_graph",
                arguments={
                    "action": "graph_create_node",
                    "arguments": {
                        "parent_path": "/obj",
                        "node_type": "geo",
                        "name": "mcp_geo",
                    },
                },
            ),
        )
        assert ct_res.is_error is False
        data = json.loads(ct_res.content[0].text)
        assert data["path"] == "/obj/mcp_geo"

        # List & read resources (including houdini://session/active_context)
        lr_handler = mcp_srv.get_request_handler("resources/list").handler
        lr_res = await lr_handler(ctx, None)
        assert len(lr_res.resources) == 4

        rr_handler = mcp_srv.get_request_handler("resources/read").handler
        rr_res = await rr_handler(
            ctx,
            types.ReadResourceRequestParams(uri="houdini://system/info"),
        )
        sys_data = json.loads(rr_res.contents[0].text)
        assert sys_data["houdini_version"] == "22.0.368"

        ctx_res = await rr_handler(
            ctx,
            types.ReadResourceRequestParams(uri="houdini://session/active_context"),
        )
        ctx_data = json.loads(ctx_res.contents[0].text)
        assert ctx_data["hip_file"] == "/projects/untitled.hip"
        assert ctx_data["is_untitled"] is True

        # Multi-image quad-view ImageContent formatting test via monkeypatched handler
        from houdini_22_bridge import dispatcher as disp_mod

        orig_fn = disp_mod._HANDLERS["sys.render_quad_view"].fn
        disp_mod._HANDLERS["sys.render_quad_view"].fn = lambda **_kw: {
            "width": 400,
            "height": 300,
            "views": [{"label": "Perspective"}, {"label": "Top"}],
            "images_base64": [
                {"label": "Perspective", "data": "QUJD", "mime_type": "image/png"},
                {"label": "Top", "data": "REVG", "mime_type": "image/png"},
            ],
        }
        try:
            qv_res = await ct_handler(
                ctx,
                types.CallToolRequestParams(
                    name="domain_system_ui",
                    arguments={"action": "sys_render_quad_view", "arguments": {}},
                ),
            )
            assert qv_res.is_error is False
            assert len(qv_res.content) == 3  # 1 JSON TextContent + 2 ImageContent
            assert qv_res.content[1].type == "image"
            assert qv_res.content[2].data == "REVG"
        finally:
            disp_mod._HANDLERS["sys.render_quad_view"].fn = orig_fn

        # Get prompt
        gp_handler = mcp_srv.get_request_handler("prompts/get").handler
        gp_res = await gp_handler(
            ctx,
            types.GetPromptRequestParams(
                name="procedural_sop_setup",
                arguments={"goal": "procedural terrain"},
            ),
        )
        assert "procedural terrain" in gp_res.messages[0].content.text
    finally:
        await client.close()
        bridge_srv.stop()
