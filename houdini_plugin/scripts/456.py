"""Optional Houdini scene-ready hook to auto-start Houdini 22 MCP."""

import os


def _autostart() -> None:
    if os.environ.get("HOUDINI_22_MCP_AUTOSTART", "1") in ("1", "true", "TRUE", "yes"):
        try:
            import houdini_22_bridge

            houdini_22_bridge.start_server()
        except Exception as exc:
            print(f"[Houdini 22 MCP] Auto-start skipped: {exc}")


_autostart()
