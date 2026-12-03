"""MCP Low-Level Server wiring for Houdini 22 MCP (mcp 2.x SDK)."""

from __future__ import annotations

import json
from typing import Any

import mcp.types as types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel.server import Server

from .bridge_client import BridgeClient, BridgeError
from .router import CapabilityRouter


def _sync_client_from_ctx(
    router: CapabilityRouter, ctx: ServerRequestContext[Any]
) -> None:
    try:
        session = ctx.session
        client_params = getattr(session, "client_params", None)
        client_info = getattr(client_params, "clientInfo", None)
        client_name = getattr(client_info, "name", None)
        router.observe_client_info(client_name)
    except Exception:
        pass


def create_mcp_server(
    bridge: BridgeClient,
    router: CapabilityRouter,
) -> Server[Any]:
    """Build and configure the MCP Server instance."""

    async def on_list_tools(
        ctx: ServerRequestContext[Any],
        _params: types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        _sync_client_from_ctx(router, ctx)
        return types.ListToolsResult(tools=router.get_exposed_tools())

    async def on_call_tool(
        ctx: ServerRequestContext[Any],
        params: types.CallToolRequestParams,
    ) -> types.CallToolResult:
        _sync_client_from_ctx(router, ctx)
        try:
            outcome = await router.execute_tool(params.name, params.arguments)
            if outcome.tools_changed:
                try:
                    await ctx.session.send_tool_list_changed()
                except Exception:
                    pass

            content: list[types.TextContent | types.ImageContent] = []
            payload = outcome.payload

            # If screenshot / quad-view returned base64 image data, attach ImageContent(s)
            if (
                isinstance(payload, dict)
                and isinstance(payload.get("images_base64"), list)
                and payload.get("images_base64")
            ):
                meta_copy = {k: v for k, v in payload.items() if k != "images_base64"}
                content.append(
                    types.TextContent(
                        type="text",
                        text=json.dumps(meta_copy, ensure_ascii=False, indent=2),
                    )
                )
                for img_item in payload["images_base64"]:
                    if isinstance(img_item, dict) and img_item.get("data"):
                        content.append(
                            types.ImageContent(
                                type="image",
                                data=str(img_item["data"]),
                                mimeType=str(img_item.get("mime_type", "image/png")),
                            )
                        )
            elif (
                isinstance(payload, dict)
                and isinstance(payload.get("image_base64"), str)
                and payload.get("image_base64")
            ):
                img_b64 = payload["image_base64"]
                mime = str(payload.get("mime_type", "image/png"))
                meta_copy = {k: v for k, v in payload.items() if k != "image_base64"}
                content.append(
                    types.TextContent(
                        type="text",
                        text=json.dumps(meta_copy, ensure_ascii=False, indent=2),
                    )
                )
                content.append(
                    types.ImageContent(type="image", data=img_b64, mimeType=mime)
                )
            else:
                text = (
                    payload
                    if isinstance(payload, str)
                    else json.dumps(payload, ensure_ascii=False, indent=2, default=str)
                )
                content.append(types.TextContent(type="text", text=text))

            return types.CallToolResult(content=content, isError=False)

        except BridgeError as exc:
            err_body = {
                "error": exc.message,
                "code": exc.code,
                "data": exc.data,
            }
            return types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=json.dumps(err_body, ensure_ascii=False, indent=2),
                    )
                ],
                isError=True,
            )
        except Exception as exc:
            return types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=json.dumps(
                            {"error": f"{type(exc).__name__}: {exc}"},
                            ensure_ascii=False,
                            indent=2,
                        ),
                    )
                ],
                isError=True,
            )

    async def on_list_resources(
        _ctx: ServerRequestContext[Any],
        _params: types.PaginatedRequestParams | None,
    ) -> types.ListResourcesResult:
        return types.ListResourcesResult(
            resources=[
                types.Resource(
                    uri="houdini://session/active_context",
                    name="Houdini 22 Active Project Context",
                    description="Live currently open .hip project, active network path, selected nodes, frame/FPS, and top-level networks.",
                    mimeType="application/json",
                ),
                types.Resource(
                    uri="houdini://router/catalog",
                    name="Houdini 22 MCP Action Catalog",
                    description="Full JSON catalog of all 85 Houdini 22 MCP actions across 8 domains.",
                    mimeType="application/json",
                ),
                types.Resource(
                    uri="houdini://system/info",
                    name="Houdini System Info",
                    description="Live Houdini version, HIP file, frame/FPS, and license status.",
                    mimeType="application/json",
                ),
                types.Resource(
                    uri="houdini://scene/overview",
                    name="Houdini Scene Overview",
                    description="Serialized overview of /obj, /stage, /img, and /tasks.",
                    mimeType="application/json",
                ),
            ]
        )

    async def on_read_resource(
        _ctx: ServerRequestContext[Any],
        params: types.ReadResourceRequestParams,
    ) -> types.ReadResourceResult:
        uri = str(params.uri)
        if uri == "houdini://session/active_context":
            data = await bridge.call("sys.active_context", {})
            text = json.dumps(data, ensure_ascii=False, indent=2)
        elif uri == "houdini://router/catalog":
            text = router.catalog_summary_json()
        elif uri == "houdini://system/info":
            data = await bridge.call("sys.info", {})
            text = json.dumps(data, ensure_ascii=False, indent=2)
        elif uri == "houdini://scene/overview":
            overview: dict[str, Any] = {}
            for net in ("/obj", "/stage", "/img", "/tasks"):
                try:
                    overview[net] = await bridge.call(
                        "graph.list_children", {"parent_path": net, "recursive": False}
                    )
                except Exception as exc:
                    overview[net] = {"error": str(exc)}
            text = json.dumps(overview, ensure_ascii=False, indent=2)
        else:
            raise ValueError(f"Unknown resource URI: {uri}")

        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=params.uri,
                    mimeType="application/json",
                    text=text,
                )
            ]
        )

    async def on_list_prompts(
        _ctx: ServerRequestContext[Any],
        _params: types.PaginatedRequestParams | None,
    ) -> types.ListPromptsResult:
        return types.ListPromptsResult(
            prompts=[
                types.Prompt(
                    name="procedural_sop_setup",
                    description="Guide creating a clean procedural SOP network using atomic graph_batch_execute + VEX wrangle + viewport check.",
                    arguments=[
                        types.PromptArgument(
                            name="goal",
                            description="What geometry or effect to build in /obj.",
                            required=True,
                        )
                    ],
                ),
                types.Prompt(
                    name="solaris_karma_lookdev",
                    description="Guide building a Solaris /stage USD lighting, MaterialX, and Karma XPU lookdev pipeline.",
                    arguments=[
                        types.PromptArgument(
                            name="asset_prim",
                            description="Target USD prim pattern (e.g. /world/hero).",
                            required=True,
                        )
                    ],
                ),
            ]
        )

    async def on_get_prompt(
        _ctx: ServerRequestContext[Any],
        params: types.GetPromptRequestParams,
    ) -> types.GetPromptResult:
        args = params.arguments or {}
        if params.name == "procedural_sop_setup":
            goal = args.get("goal", "a procedural asset")
            msg = (
                f"Build '{goal}' inside Houdini /obj using Houdini 22 MCP:\n"
                "1. Inspect /obj with graph_list_children.\n"
                "2. Use graph_batch_execute with $aliases to create the geo container and SOP chain atomically.\n"
                "3. Use geo_create_wrangle for VEX logic and inspect any VEX errors immediately.\n"
                "4. Verify geometry with geo_summary and capture a viewport screenshot via sys_viewport_control(action='screenshot')."
            )
            return types.GetPromptResult(
                description="Procedural SOP workflow",
                messages=[
                    types.PromptMessage(
                        role="user",
                        content=types.TextContent(type="text", text=msg),
                    )
                ],
            )
        if params.name == "solaris_karma_lookdev":
            prim = args.get("asset_prim", "/world/*")
            msg = (
                f"Set up Solaris lookdev & Karma XPU for '{prim}':\n"
                "1. Activate the 'solaris' domain via houdini_router if needed.\n"
                "2. Inspect USD stage with solaris_stage_tree.\n"
                "3. Create MaterialX shader & assign to the prim via solaris_create_materialx_graph.\n"
                "4. Add key/dome lights via solaris_create_light and configure Karma XPU via solaris_karma_setup."
            )
            return types.GetPromptResult(
                description="Solaris & Karma XPU workflow",
                messages=[
                    types.PromptMessage(
                        role="user",
                        content=types.TextContent(type="text", text=msg),
                    )
                ],
            )
        raise ValueError(f"Unknown prompt: {params.name}")

    return Server(
        "houdini-22-mcp",
        version="0.1.0",
        instructions=(
            "You are connected to Houdini 22 via Houdini 22 MCP. "
            "MANDATORY WORKFLOW: Always call `sys_active_context` (or `domain_system_ui` "
            "with action='sys_active_context') FIRST to detect the currently open Houdini "
            "project (.hip file, active network editor path, selected nodes, and existing "
            "networks). Work directly inside that currently open project and NEVER clear "
            "(new) or load a different .hip file unless the user explicitly asks to switch "
            "or start a new project. Use `houdini_router` to search all 85 Houdini actions, "
            "activate specialized domain toolsets, or switch profiles."
        ),
        on_list_tools=on_list_tools,
        on_call_tool=on_call_tool,
        on_list_resources=on_list_resources,
        on_read_resource=on_read_resource,
        on_list_prompts=on_list_prompts,
        on_get_prompt=on_get_prompt,
    )
