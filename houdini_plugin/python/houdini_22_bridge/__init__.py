"""Houdini 22 MCP — Houdini-side bridge package.

Exposes lifecycle helpers (`start_server`, `stop_server`, `restart_server`,
`get_server_status`, `get_dispatcher`, `get_registered_methods`) with zero
external dependencies so it runs natively inside Houdini 22.
"""

from __future__ import annotations

import os
from typing import Any

from .dispatcher import (
    Dispatcher,
    SafetyMode,
    get_registered_handlers,
    get_registered_methods,
)
from .server import Houdini22BridgeServer

# Import all domain handlers so every RPC method is registered immediately.
from . import handlers as _handlers  # noqa: F401

DEFAULT_HOST = os.environ.get("HOUDINI_22_MCP_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("HOUDINI_22_MCP_PORT", "18811"))

_dispatcher = Dispatcher(
    safety_mode=SafetyMode(os.environ.get("HOUDINI_22_MCP_SAFETY", "full"))
)
_server: Houdini22BridgeServer | None = None


def get_dispatcher() -> Dispatcher:
    """Return the global Houdini 22 MCP command dispatcher."""
    return _dispatcher


def get_server() -> Houdini22BridgeServer | None:
    """Return the active Houdini22BridgeServer instance, if created."""
    return _server


def start_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    safety_mode: SafetyMode | str | None = None,
) -> dict[str, Any]:
    """Start the Houdini 22 MCP TCP bridge server."""
    global _server
    if safety_mode is not None:
        _dispatcher.safety_mode = safety_mode
    if _server is not None and _server.is_running:
        if _server.host == host and _server.port == port:
            return _server.status()
        _server.stop()
    _server = Houdini22BridgeServer(host=host, port=port, dispatcher=_dispatcher)
    _server.start()
    return _server.status()


def stop_server() -> dict[str, Any]:
    """Stop the running Houdini 22 MCP TCP bridge server."""
    global _server
    if _server is not None:
        _server.stop()
        return _server.status()
    return {
        "running": False,
        "host": DEFAULT_HOST,
        "port": DEFAULT_PORT,
        "connected_clients": 0,
        **_dispatcher.get_stats(),
    }


def restart_server(
    host: str | None = None,
    port: int | None = None,
) -> dict[str, Any]:
    """Restart the Houdini 22 MCP TCP bridge server."""
    h = host or (_server.host if _server else DEFAULT_HOST)
    p = port or (_server.port if _server else DEFAULT_PORT)
    stop_server()
    return start_server(host=h, port=p)


def get_server_status() -> dict[str, Any]:
    """Return server status, safety mode, and call statistics."""
    if _server is not None:
        return _server.status()
    return {
        "running": False,
        "host": DEFAULT_HOST,
        "port": DEFAULT_PORT,
        "connected_clients": 0,
        **_dispatcher.get_stats(),
    }


__all__ = [
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "Dispatcher",
    "Houdini22BridgeServer",
    "SafetyMode",
    "get_dispatcher",
    "get_registered_handlers",
    "get_registered_methods",
    "get_server",
    "get_server_status",
    "restart_server",
    "start_server",
    "stop_server",
]
