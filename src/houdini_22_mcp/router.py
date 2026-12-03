"""Central Intelligent Capability Router for Houdini 22 MCP.

Distributes either granular Houdini tools, unified domain dispatchers, or a
dynamic adaptive mix based on the active profile and client/model capabilities.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

import mcp.types as types

from .bridge_client import BridgeClient
from .catalog import (
    ACTION_BY_NAME,
    ACTIONS,
    ACTIONS_BY_DOMAIN,
    DOMAINS,
    ActionSpec,
)


class Profile(str, Enum):
    FULL = "full"
    BALANCED = "balanced"
    COMPACT = "compact"
    ADAPTIVE = "adaptive"


class ModelTier(str, Enum):
    AUTO = "auto"
    FLAGSHIP = "flagship"
    LOCAL = "local"


_LOCAL_CLIENT_HINTS = (
    "bionic",
    "elementlabs",
    "lm-studio",
    "lmstudio",
    "ollama",
    "jan",
    "llama",
    "local",
)


@dataclass
class RouteOutcome:
    """Result of executing a tool through CapabilityRouter."""

    payload: Any
    tools_changed: bool = False


class CapabilityRouter:
    """Manages active MCP tool exposure and routes tool calls to Houdini."""

    ROUTER_TOOL_NAME = "houdini_router"
    BATCH_TOOL_NAME = "houdini_batch"

    def __init__(
        self,
        bridge: BridgeClient,
        profile: Profile | str = Profile.ADAPTIVE,
        model_tier: ModelTier | str = ModelTier.AUTO,
    ) -> None:
        self.bridge = bridge
        self.profile = Profile(profile) if not isinstance(profile, Profile) else profile
        self.model_tier = (
            ModelTier(model_tier)
            if not isinstance(model_tier, ModelTier)
            else model_tier
        )
        self.detected_client_name: str = ""
        self.active_domains: set[str] = set()

    def observe_client_info(self, client_name: str | None) -> bool:
        """Adjust adaptive defaults based on MCP clientInfo; returns True if changed."""
        if not client_name:
            return False
        name_lower = client_name.lower()
        if name_lower == self.detected_client_name:
            return False
        self.detected_client_name = name_lower
        if self.profile == Profile.ADAPTIVE and self.model_tier == ModelTier.AUTO:
            if any(hint in name_lower for hint in _LOCAL_CLIENT_HINTS):
                self.model_tier = ModelTier.LOCAL
                return True
            self.model_tier = ModelTier.FLAGSHIP
            return True
        return False

    def _effective_tier(self) -> ModelTier:
        if self.model_tier != ModelTier.AUTO:
            return self.model_tier
        if any(hint in self.detected_client_name for hint in _LOCAL_CLIENT_HINTS):
            return ModelTier.LOCAL
        return ModelTier.FLAGSHIP

    def _build_router_tool(self) -> types.Tool:
        return types.Tool(
            name=self.ROUTER_TOOL_NAME,
            description=(
                "Central Houdini 22 capability controller. Search all 85 Houdini actions, "
                "inspect schemas, activate/deactivate domain toolsets dynamically, switch "
                "tool distribution profile (full/balanced/compact/adaptive), or invoke any "
                "action directly by name."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "status",
                            "search_actions",
                            "describe_action",
                            "activate_domains",
                            "deactivate_domains",
                            "switch_profile",
                            "invoke",
                        ],
                    },
                    "query": {"type": "string"},
                    "domain": {
                        "type": "string",
                        "enum": sorted(DOMAINS.keys()),
                    },
                    "domains": {
                        "type": "array",
                        "items": {"type": "string", "enum": sorted(DOMAINS.keys())},
                    },
                    "profile": {
                        "type": "string",
                        "enum": [p.value for p in Profile],
                    },
                    "action_name": {"type": "string"},
                    "arguments": {"type": "object", "additionalProperties": True},
                },
                "required": ["action"],
            },
        )

    def _build_domain_tool(self, domain: str) -> types.Tool:
        actions = ACTIONS_BY_DOMAIN[domain]
        action_names = [a.name for a in actions]
        summary_lines = "; ".join(f"{a.name}" for a in actions)
        return types.Tool(
            name=f"domain_{domain}",
            description=(
                f"Unified {domain} domain dispatcher ({DOMAINS[domain]}). "
                f"Actions: {summary_lines}. Use houdini_router(action='describe_action') "
                "for full parameter schema of any action."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": action_names,
                    },
                    "arguments": {
                        "type": "object",
                        "additionalProperties": True,
                        "description": "Arguments dictionary for the selected action.",
                    },
                },
                "required": ["action"],
            },
        )

    def _build_batch_tool(self) -> types.Tool:
        spec = ACTION_BY_NAME["graph_batch_execute"]
        return types.Tool(
            name=self.BATCH_TOOL_NAME,
            description=spec.description,
            inputSchema=spec.input_schema,
        )

    @staticmethod
    def _spec_to_tool(spec: ActionSpec) -> types.Tool:
        return types.Tool(
            name=spec.name,
            description=f"[{spec.domain}] {spec.description}",
            inputSchema=spec.input_schema,
        )

    def get_exposed_tools(self) -> list[types.Tool]:
        """Return the active list of MCP Tools according to profile & active domains."""
        tools: list[types.Tool] = []
        seen: set[str] = set()

        def _add(tool: types.Tool) -> None:
            if tool.name not in seen:
                seen.add(tool.name)
                tools.append(tool)

        if self.profile == Profile.FULL:
            for spec in ACTIONS:
                _add(self._spec_to_tool(spec))
            _add(self._build_router_tool())
            return tools

        if self.profile == Profile.COMPACT:
            for domain in DOMAINS:
                _add(self._build_domain_tool(domain))
            _add(self._build_batch_tool())
            _add(self._build_router_tool())
            return tools

        if self.profile == Profile.BALANCED:
            for spec in ACTIONS:
                if spec.tier == "core" or spec.domain in self.active_domains:
                    _add(self._spec_to_tool(spec))
            for domain in DOMAINS:
                _add(self._build_domain_tool(domain))
            _add(self._build_router_tool())
            return tools

        # ADAPTIVE profile
        if self._effective_tier() == ModelTier.LOCAL and not self.active_domains:
            for domain in DOMAINS:
                _add(self._build_domain_tool(domain))
            _add(self._build_batch_tool())
            _add(self._build_router_tool())
            return tools

        for spec in ACTIONS:
            if spec.tier == "core" or spec.domain in self.active_domains:
                _add(self._spec_to_tool(spec))
        _add(self._build_router_tool())
        return tools

    async def execute_tool(
        self, name: str, arguments: dict[str, Any] | None
    ) -> RouteOutcome:
        """Route a tool call either to the router itself, a domain dispatcher, or Houdini."""
        args = arguments if isinstance(arguments, dict) else {}

        if name == self.ROUTER_TOOL_NAME:
            return await self._handle_router(args)

        if name == self.BATCH_TOOL_NAME:
            res = await self.bridge.call("graph.batch_execute", args)
            return RouteOutcome(payload=res)

        if name.startswith("domain_"):
            domain = name[len("domain_") :]
            if domain not in DOMAINS:
                raise ValueError(f"Unknown domain tool: {name}")
            act_name = args.get("action")
            if not isinstance(act_name, str) or act_name not in ACTION_BY_NAME:
                valid = [a.name for a in ACTIONS_BY_DOMAIN[domain]]
                raise ValueError(
                    f"Invalid action '{act_name}' for {name}. Valid actions: {valid}"
                )
            spec = ACTION_BY_NAME[act_name]
            if spec.domain != domain:
                raise ValueError(
                    f"Action '{act_name}' belongs to domain '{spec.domain}', not '{domain}'"
                )
            sub_args = args.get("arguments") or {}
            if isinstance(sub_args, str):
                try:
                    sub_args = json.loads(sub_args)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"'arguments' JSON string is invalid: {exc}") from exc
            if not isinstance(sub_args, dict):
                raise ValueError("'arguments' must be an object")
            res = await self.bridge.call(spec.rpc_method, sub_args)
            return RouteOutcome(payload=res)

        spec = ACTION_BY_NAME.get(name)
        if spec is None:
            raise ValueError(f"Unknown tool: {name}")
        res = await self.bridge.call(spec.rpc_method, args)
        return RouteOutcome(payload=res)

    async def _handle_router(self, args: dict[str, Any]) -> RouteOutcome:
        act = str(args.get("action", "")).lower()

        if act == "status":
            exposed = self.get_exposed_tools()
            return RouteOutcome(
                payload={
                    "profile": self.profile.value,
                    "model_tier": self._effective_tier().value,
                    "detected_client": self.detected_client_name or None,
                    "active_domains": sorted(self.active_domains),
                    "exposed_tool_count": len(exposed),
                    "total_catalog_actions": len(ACTIONS),
                    "domains": {
                        d: {
                            "description": desc,
                            "action_count": len(ACTIONS_BY_DOMAIN[d]),
                            "active": d in self.active_domains,
                        }
                        for d, desc in DOMAINS.items()
                    },
                }
            )

        if act == "search_actions":
            q = str(args.get("query", "")).lower().strip()
            dom = args.get("domain")
            matches = []
            for spec in ACTIONS:
                if dom and spec.domain != dom:
                    continue
                if (
                    not q
                    or q in spec.name.lower()
                    or q in spec.description.lower()
                    or q in spec.rpc_method.lower()
                ):
                    matches.append(
                        {
                            "name": spec.name,
                            "domain": spec.domain,
                            "rpc_method": spec.rpc_method,
                            "tier": spec.tier,
                            "mutating": spec.mutating,
                            "description": spec.description,
                            "required": spec.input_schema.get("required", []),
                        }
                    )
            return RouteOutcome(payload={"count": len(matches), "actions": matches})

        if act == "describe_action":
            aname = str(args.get("action_name", ""))
            spec = ACTION_BY_NAME.get(aname)
            if spec is None:
                raise ValueError(f"Action not found: {aname}")
            return RouteOutcome(
                payload={
                    "name": spec.name,
                    "domain": spec.domain,
                    "rpc_method": spec.rpc_method,
                    "tier": spec.tier,
                    "mutating": spec.mutating,
                    "description": spec.description,
                    "input_schema": spec.input_schema,
                }
            )

        if act == "activate_domains":
            doms = args.get("domains") or (
                [args["domain"]] if args.get("domain") else []
            )
            invalid = [d for d in doms if d not in DOMAINS]
            if invalid:
                raise ValueError(f"Unknown domains: {invalid}")
            before = set(self.active_domains)
            self.active_domains.update(doms)
            changed = self.active_domains != before
            return RouteOutcome(
                payload={
                    "active_domains": sorted(self.active_domains),
                    "exposed_tool_count": len(self.get_exposed_tools()),
                },
                tools_changed=changed,
            )

        if act == "deactivate_domains":
            doms = args.get("domains") or (
                [args["domain"]] if args.get("domain") else []
            )
            before = set(self.active_domains)
            self.active_domains.difference_update(doms)
            changed = self.active_domains != before
            return RouteOutcome(
                payload={
                    "active_domains": sorted(self.active_domains),
                    "exposed_tool_count": len(self.get_exposed_tools()),
                },
                tools_changed=changed,
            )

        if act == "switch_profile":
            raw_p = str(args.get("profile", "")).lower()
            new_profile = Profile(raw_p)
            changed = new_profile != self.profile
            self.profile = new_profile
            return RouteOutcome(
                payload={
                    "profile": self.profile.value,
                    "exposed_tool_count": len(self.get_exposed_tools()),
                },
                tools_changed=changed,
            )

        if act == "invoke":
            aname = str(args.get("action_name", ""))
            spec = ACTION_BY_NAME.get(aname)
            if spec is None:
                raise ValueError(f"Action not found: {aname}")
            sub_args = args.get("arguments") or {}
            if isinstance(sub_args, str):
                try:
                    sub_args = json.loads(sub_args)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"'arguments' JSON string is invalid: {exc}") from exc
            if not isinstance(sub_args, dict):
                raise ValueError("'arguments' must be an object")
            res = await self.bridge.call(spec.rpc_method, sub_args)
            return RouteOutcome(payload=res)

        raise ValueError(f"Unsupported houdini_router action: '{act}'")

    def catalog_summary_json(self) -> str:
        return json.dumps(
            {
                "domains": DOMAINS,
                "actions": [
                    {
                        "name": a.name,
                        "domain": a.domain,
                        "rpc_method": a.rpc_method,
                        "tier": a.tier,
                        "mutating": a.mutating,
                        "description": a.description,
                    }
                    for a in ACTIONS
                ],
            },
            indent=2,
        )
