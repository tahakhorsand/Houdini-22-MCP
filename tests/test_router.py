"""Tests for CapabilityRouter profiles, client detection, meta-actions, and catalog consistency."""

from __future__ import annotations

import pytest

import houdini_22_bridge
from houdini_22_mcp.bridge_client import BridgeClient
from houdini_22_mcp.catalog import ACTION_BY_RPC, ACTIONS, DOMAINS
from houdini_22_mcp.router import CapabilityRouter, ModelTier, Profile


class FakeBridge(BridgeClient):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[tuple[str, dict]] = []

    async def call(self, method: str, params=None):
        self.calls.append((method, params or {}))
        return {"ok": True, "method": method, "params": params or {}}


def test_catalog_matches_registered_houdini_handlers():
    registered = set(houdini_22_bridge.get_registered_methods())
    catalog_rpcs = set(ACTION_BY_RPC.keys())
    assert catalog_rpcs == registered
    assert len(ACTIONS) == 85


def test_profiles_and_tool_counts():
    bridge = FakeBridge()

    full_router = CapabilityRouter(bridge, profile=Profile.FULL)
    full_tools = full_router.get_exposed_tools()
    assert len(full_tools) == len(ACTIONS) + 1  # 85 granular + houdini_router

    compact_router = CapabilityRouter(bridge, profile=Profile.COMPACT)
    compact_tools = compact_router.get_exposed_tools()
    assert len(compact_tools) == len(DOMAINS) + 2  # 8 domains + houdini_batch + houdini_router
    compact_names = {t.name for t in compact_tools}
    assert "domain_graph" in compact_names
    assert "houdini_batch" in compact_names
    assert "houdini_router" in compact_names

    balanced_router = CapabilityRouter(bridge, profile=Profile.BALANCED)
    balanced_names = {t.name for t in balanced_router.get_exposed_tools()}
    assert "domain_solaris" in balanced_names
    assert "graph_create_node" in balanced_names  # core tool


def test_adaptive_client_detection():
    bridge = FakeBridge()
    router = CapabilityRouter(bridge, profile=Profile.ADAPTIVE, model_tier=ModelTier.AUTO)

    # Local client hint (LM Studio / Bionic) -> compact 10-tool footprint
    changed = router.observe_client_info("lm-studio-0.3")
    assert changed is True
    assert len(router.get_exposed_tools()) == 10

    bionic_router = CapabilityRouter(bridge, profile=Profile.ADAPTIVE, model_tier=ModelTier.AUTO)
    assert bionic_router.observe_client_info("Bionic-1.2.1") is True
    assert bionic_router.model_tier == ModelTier.LOCAL
    assert len(bionic_router.get_exposed_tools()) == 10

    # Flagship client
    router2 = CapabilityRouter(bridge, profile=Profile.ADAPTIVE, model_tier=ModelTier.AUTO)
    router2.observe_client_info("antigravity-ide")
    names2 = {t.name for t in router2.get_exposed_tools()}
    assert "graph_create_node" in names2
    assert "solaris_karma_setup" not in names2  # standard tier, not activated yet


@pytest.mark.asyncio
async def test_router_meta_actions_and_domain_dispatch():
    bridge = FakeBridge()
    router = CapabilityRouter(bridge, profile=Profile.ADAPTIVE, model_tier=ModelTier.FLAGSHIP)

    # Search actions
    search_res = await router.execute_tool(
        "houdini_router", {"action": "search_actions", "query": "karma"}
    )
    assert search_res.payload["count"] >= 1
    assert search_res.payload["actions"][0]["name"] == "solaris_karma_setup"

    # Describe action
    desc_res = await router.execute_tool(
        "houdini_router", {"action": "describe_action", "action_name": "params_set_ramp"}
    )
    assert desc_res.payload["rpc_method"] == "params.set_ramp"

    # Activate solaris domain dynamically
    act_res = await router.execute_tool(
        "houdini_router", {"action": "activate_domains", "domains": ["solaris"]}
    )
    assert act_res.tools_changed is True
    assert "solaris_karma_setup" in {t.name for t in router.get_exposed_tools()}

    # Direct invoke via router
    inv_res = await router.execute_tool(
        "houdini_router",
        {
            "action": "invoke",
            "action_name": "solaris_karma_setup",
            "arguments": {"engine": "xpu", "samples": 128},
        },
    )
    assert inv_res.payload["method"] == "solaris.karma_setup"

    # Switch to compact and dispatch via unified domain tool
    sw_res = await router.execute_tool(
        "houdini_router", {"action": "switch_profile", "profile": "compact"}
    )
    assert sw_res.tools_changed is True
    dom_res = await router.execute_tool(
        "domain_params",
        {
            "action": "params_set",
            "arguments": {"node_path": "/obj/box1", "parms": {"tx": 3.0}},
        },
    )
    assert dom_res.payload["method"] == "params.set"

    # Local model passing `arguments` as JSON string
    str_res = await router.execute_tool(
        "domain_params",
        {
            "action": "params_set",
            "arguments": '{"node_path": "/obj/box1", "parms": {"tx": 5.0}}',
        },
    )
    assert str_res.payload["params"]["parms"]["tx"] == 5.0
