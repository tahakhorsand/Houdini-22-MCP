"""Portable cross-platform installer for Houdini 22 MCP.

Supports both in-place installation from a cloned repo and clean standalone
runtime-only deployment into a separate `--install-dir` (excluding tests,
git history, source dev files, and dev dependencies).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent


def _executable_path(base_root: Path) -> str:
    if platform.system() == "Windows":
        exe = base_root / ".venv" / "Scripts" / "houdini-22-mcp.exe"
    else:
        exe = base_root / ".venv" / "bin" / "houdini-22-mcp"
    return exe.as_posix()


def _venv_python_path(base_root: Path) -> Path:
    if platform.system() == "Windows":
        return base_root / ".venv" / "Scripts" / "python.exe"
    return base_root / ".venv" / "bin" / "python"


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


def copy_runtime_files(repo_root: Path, install_dir: Path) -> None:
    """Copy only runtime plugin & documentation files into `install_dir`."""
    install_dir.mkdir(parents=True, exist_ok=True)

    src_plugin = repo_root / "houdini_plugin"
    dst_plugin = install_dir / "houdini_plugin"
    if dst_plugin.exists():
        shutil.rmtree(dst_plugin)

    def _ignore(directory: str, names: list[str]) -> set[str]:
        ignored: set[str] = set()
        for name in names:
            if name in ("__pycache__", ".pytest_cache") or name.endswith((".pyc", ".pyo")):
                ignored.add(name)
            elif Path(directory) == src_plugin and name == "houdini_22_mcp.json":
                # Omit template manifest; real manifest goes to Houdini packages dir.
                ignored.add(name)
        return ignored

    shutil.copytree(src_plugin, dst_plugin, ignore=_ignore)

    src_skills = repo_root / "skills"
    dst_skills = install_dir / "skills"
    if dst_skills.exists():
        shutil.rmtree(dst_skills)
    if src_skills.is_dir():
        shutil.copytree(src_skills, dst_skills)

    for fname in ("SKILL.md", "LICENSE"):
        src_file = repo_root / fname
        if src_file.exists():
            shutil.copy2(src_file, install_dir / fname)


def setup_standalone_venv(repo_root: Path, install_dir: Path) -> None:
    """Create a production-only venv inside `install_dir` and install the wheel."""
    uv_bin = shutil.which("uv")
    venv_dir = install_dir / ".venv"
    if uv_bin:
        subprocess.run([uv_bin, "venv", str(venv_dir), "--clear"], check=True)
        subprocess.run(
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(_venv_python_path(install_dir)),
                str(repo_root),
            ],
            check=True,
        )
    else:
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(venv_dir)], check=True)
        subprocess.run(
            [str(_venv_python_path(install_dir)), "-m", "pip", "install", str(repo_root)],
            check=True,
        )
    print(f"[OK] Prepared standalone runtime venv: {venv_dir}")


def install_houdini(base_root: Path, replace_legacy: bool = False) -> None:
    pkg_dir = _houdini_packages_dir()
    pkg_dir.mkdir(parents=True, exist_ok=True)
    plugin_root = (base_root / "houdini_plugin").as_posix()
    python_path = (base_root / "houdini_plugin" / "python").as_posix()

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


def _mcp_server_entry(
    base_root: Path, profile: str, model_tier: str | None = None
) -> dict[str, Any]:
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
        "command": _executable_path(base_root),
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


def install_antigravity(base_root: Path, replace_legacy: bool = False) -> None:
    cfg = Path.home() / ".gemini" / "config" / "mcp_config.json"
    key = "houdini" if replace_legacy else "houdini-22-mcp"
    _update_mcp_config(cfg, key, _mcp_server_entry(base_root, "full"), replace_legacy)


def install_lmstudio_bionic(
    base_root: Path, replace_legacy: bool = False
) -> None:
    cfg = Path.home() / ".lmstudio" / "mcp.json"
    key = "houdini" if replace_legacy else "houdini-22-mcp"
    _update_mcp_config(
        cfg,
        key,
        _mcp_server_entry(base_root, "adaptive", model_tier="local"),
        replace_legacy,
    )

    skill_src = base_root / "SKILL.md"
    if not skill_src.exists():
        skill_src = REPO_ROOT / "SKILL.md"
    if skill_src.exists():
        skill_dst_dir = Path.home() / ".lmstudio" / "skills" / "houdini-22-mcp"
        skill_dst_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(skill_src, skill_dst_dir / "SKILL.md")
        print(f"[OK] Installed SKILL.md to {skill_dst_dir / 'SKILL.md'}")

    skills_dir = base_root / "skills"
    if not skills_dir.is_dir():
        skills_dir = REPO_ROOT / "skills"
    if skills_dir.is_dir():
        for sub in skills_dir.iterdir():
            sub_skill = sub / "SKILL.md"
            if sub.is_dir() and sub_skill.is_file():
                dst = Path.home() / ".lmstudio" / "skills" / sub.name
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copy2(sub_skill, dst / "SKILL.md")
                print(f"[OK] Installed skill '{sub.name}' to {dst / 'SKILL.md'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install Houdini 22 MCP locally.")
    parser.add_argument(
        "--install-dir",
        type=Path,
        default=None,
        help="Optional standalone target directory for runtime-only files + production .venv (no tests/git/dev files).",
    )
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

    if args.install_dir is not None:
        base_root = args.install_dir.expanduser().resolve()
        if base_root == REPO_ROOT.resolve():
            raise ValueError("--install-dir must be separate from the git repository root")
        copy_runtime_files(REPO_ROOT, base_root)
        setup_standalone_venv(REPO_ROOT, base_root)
    else:
        base_root = REPO_ROOT

    targets = set(args.target)
    do_all = "all" in targets

    if do_all or "houdini" in targets:
        install_houdini(base_root, replace_legacy=args.replace_legacy)
    if do_all or "antigravity" in targets:
        install_antigravity(base_root, replace_legacy=args.replace_legacy)
    if do_all or "lmstudio" in targets or "bionic" in targets:
        install_lmstudio_bionic(base_root, replace_legacy=args.replace_legacy)


if __name__ == "__main__":
    main()
