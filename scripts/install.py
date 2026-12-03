"""Portable cross-platform installer for Houdini 22 MCP.

Generates Houdini 22 package manifest and configures MCP entries for
Antigravity, LM Studio, and Bionic without hardcoding paths in the repo.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent


def _executable_path() -> str:
    if platform.system() == "Windows":
        exe = REPO_ROOT / ".venv" / "Scripts" / "houdini-22-mcp.exe"
    else:
        exe = REPO_ROOT / ".venv" / "bin" / "houdini-22-mcp"
    return exe.as_posix()


def _houdini_packages_dir() -> Path:
    sys_name = platform.system()
    if sys_name == "Windows":
        docs = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents"
        return docs / "houdini22.0" / "packages"
    if sys_name == "Darwin":
        return Path.home() / "Library" / "Preferences" / "houdini" / "22.0" / "packages"
    return Path.home() / "houdini22.0" / "packages"


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _save_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def install_houdini(replace_legacy: bool = False) -> None:
    pkg_dir = _houdini_packages_dir()
    pkg_dir.mkdir(parents=True, exist_ok=True)
    plugin_root = (REPO_ROOT / "houdini_plugin").as_posix()
    python_path = (REPO_ROOT / "houdini_plugin" / "python").as_posix()

    manifest = {
        "enable": True,
        "path": plugin_root,
        "env": [
            {"HOUDINI_22_MCP_ROOT": plugin_root},
            {"HOUDINI_22_MCP_PORT": "18811"},
            {"HOUDINI_22_MCP_AUTOSTART": "1"},
            {
                "PYTHONPATH": {
                    "value": python_path,
                    "method": "prepend",
                }
            },
        ],
    }
    target_file = pkg_dir / "houdini_22_mcp.json"
    _save_json(target_file, manifest)
    print(f"[OK] Installed Houdini 22 package: {target_file}")

    if replace_legacy:
        legacy_pkg = pkg_dir / "houdini_mcp.json"
        if legacy_pkg.exists():
            try:
                legacy_data = _load_json(legacy_pkg)
                legacy_data["enable"] = False
                _save_json(legacy_pkg, legacy_data)
                print(f"[OK] Disabled legacy Houdini MCP package: {legacy_pkg}")
            except Exception as exc:
                print(f"[WARN] Could not update legacy package {legacy_pkg}: {exc}")


def _mcp_server_entry(profile: str, model_tier: str | None = None) -> dict[str, Any]:
    args = [
        "--transport",
        "stdio",
        "--profile",
        profile,
    ]
    if model_tier:
        args.extend(["--model-tier", model_tier])
    args.extend(["--houdini-host", "127.0.0.1", "--houdini-port", "18811"])
    return {
        "command": _executable_path(),
        "args": args,
    }


def _update_mcp_config(
    config_path: Path,
    server_key: str,
    entry: dict[str, Any],
    replace_legacy: bool,
) -> None:
    data = _load_json(config_path)
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError(f"'mcpServers' in {config_path} must be a JSON object")

    if replace_legacy and "houdini" in servers and server_key != "houdini":
        del servers["houdini"]
    servers[server_key] = entry
    _save_json(config_path, data)
    print(f"[OK] Configured '{server_key}' in {config_path}")


def install_antigravity(replace_legacy: bool = False) -> None:
    cfg = Path.home() / ".gemini" / "config" / "mcp_config.json"
    key = "houdini" if replace_legacy else "houdini-22-mcp"
    _update_mcp_config(cfg, key, _mcp_server_entry("full"), replace_legacy)


def install_lmstudio_bionic(replace_legacy: bool = False) -> None:
    cfg = Path.home() / ".lmstudio" / "mcp.json"
    key = "houdini" if replace_legacy else "houdini-22-mcp"
    _update_mcp_config(
        cfg, key, _mcp_server_entry("adaptive", model_tier="local"), replace_legacy
    )

    skill_src = REPO_ROOT / "SKILL.md"
    if skill_src.exists():
        skill_dst_dir = Path.home() / ".lmstudio" / "skills" / "houdini-22-mcp"
        skill_dst_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(skill_src, skill_dst_dir / "SKILL.md")
        print(f"[OK] Installed SKILL.md to {skill_dst_dir / 'SKILL.md'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install Houdini 22 MCP locally.")
    parser.add_argument(
        "--target",
        nargs="+",
        choices=["houdini", "antigravity", "lmstudio", "bionic", "all"],
        default=["all"],
        help="Components to configure (default: all).",
    )
    parser.add_argument(
        "--replace-legacy",
        action="store_true",
        help="Disable legacy houdini_mcp.json and replace existing 'houdini' MCP entries.",
    )
    args = parser.parse_args()
    targets = set(args.target)
    do_all = "all" in targets

    if do_all or "houdini" in targets:
        install_houdini(replace_legacy=args.replace_legacy)
    if do_all or "antigravity" in targets:
        install_antigravity(replace_legacy=args.replace_legacy)
    if do_all or "lmstudio" in targets or "bionic" in targets:
        install_lmstudio_bionic(replace_legacy=args.replace_legacy)


if __name__ == "__main__":
    main()
