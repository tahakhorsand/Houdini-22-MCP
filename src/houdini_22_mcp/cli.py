"""CLI entrypoint supporting stdio, SSE, and Streamable HTTP transports."""

from __future__ import annotations

import argparse
import asyncio
import os
from typing import Any

import uvicorn
from mcp.server.lowlevel.server import NotificationOptions
from mcp.server.sse import SseServerTransport
from mcp.server.stdio import stdio_server
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from .bridge_client import BridgeClient
from .router import CapabilityRouter, ModelTier, Profile
from .server import create_mcp_server


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="houdini-22-mcp",
        description="Houdini 22 MCP Server with active project detection and adaptive capability routing.",
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default=os.environ.get("HOUDINI_22_MCP_TRANSPORT", "stdio"),
        help="MCP transport protocol (default: stdio).",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("HOUDINI_22_MCP_SERVER_HOST", "127.0.0.1"),
        help="Bind host for sse / streamable-http transports (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("HOUDINI_22_MCP_SERVER_PORT", "8765")),
        help="Bind port for sse / streamable-http transports (default: 8765).",
    )
    parser.add_argument(
        "--houdini-host",
        default=os.environ.get("HOUDINI_22_MCP_HOST", "127.0.0.1"),
        help="Houdini bridge host (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--houdini-port",
        type=int,
        default=int(os.environ.get("HOUDINI_22_MCP_PORT", "18811")),
        help="Houdini bridge TCP port (default: 18811).",
    )
    parser.add_argument(
        "--profile",
        choices=[p.value for p in Profile],
        default=os.environ.get("HOUDINI_22_MCP_PROFILE", Profile.ADAPTIVE.value),
        help="Tool distribution profile (default: adaptive).",
    )
    parser.add_argument(
        "--model-tier",
        choices=[m.value for m in ModelTier],
        default=os.environ.get("HOUDINI_22_MCP_MODEL_TIER", ModelTier.AUTO.value),
        help="Model capability tier hint for adaptive routing (default: auto).",
    )
    return parser.parse_args(argv)


async def _run_stdio(server: Any, bridge: BridgeClient) -> None:
    init_opts = server.create_initialization_options(
        notification_options=NotificationOptions(tools_changed=True)
    )
    try:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(read_stream, write_stream, init_opts)
    finally:
        await bridge.close()


def _run_sse(server: Any, host: str, port: int) -> None:
    sse = SseServerTransport("/messages/")

    async def handle_sse(request: Any) -> Any:
        init_opts = server.create_initialization_options(
            notification_options=NotificationOptions(tools_changed=True)
        )
        async with sse.connect_sse(
            request.scope, request.receive, request._send
        ) as (read_stream, write_stream):
            await server.run(read_stream, write_stream, init_opts)

    async def health(_request: Any) -> JSONResponse:
        return JSONResponse({"status": "ok", "server": "houdini-22-mcp", "transport": "sse"})

    app = Starlette(
        routes=[
            Route("/health", endpoint=health, methods=["GET"]),
            Route("/sse", endpoint=handle_sse, methods=["GET"]),
            Mount("/messages/", app=sse.handle_post_message),
        ]
    )
    uvicorn.run(app, host=host, port=port, log_level="info")


def _run_streamable_http(server: Any, host: str, port: int) -> None:
    app = server.streamable_http_app(
        streamable_http_path="/mcp",
        host=host,
    )
    uvicorn.run(app, host=host, port=port, log_level="info")


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    bridge = BridgeClient(host=args.houdini_host, port=args.houdini_port)
    router = CapabilityRouter(
        bridge=bridge,
        profile=args.profile,
        model_tier=args.model_tier,
    )
    server = create_mcp_server(bridge=bridge, router=router)

    if args.transport == "stdio":
        asyncio.run(_run_stdio(server, bridge))
    elif args.transport == "sse":
        _run_sse(server, args.host, args.port)
    else:
        _run_streamable_http(server, args.host, args.port)


if __name__ == "__main__":
    main()
