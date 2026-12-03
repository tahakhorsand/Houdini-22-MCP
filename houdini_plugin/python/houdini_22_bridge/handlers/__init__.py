"""Houdini 22 MCP domain handlers package.

Importing this package registers all RPC methods across all 8 Houdini domains.
"""

from . import (
    animation,
    cops_tops,
    geometry,
    graph,
    materials_rop,
    params,
    rigging_vops,
    simulation,
    solaris,
    system_ui,
)

__all__ = [
    "animation",
    "cops_tops",
    "geometry",
    "graph",
    "materials_rop",
    "params",
    "rigging_vops",
    "simulation",
    "solaris",
    "system_ui",
]
