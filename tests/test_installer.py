"""Tests for standalone runtime-only copy in scripts/install.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_installer():
    repo_root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "install_script", repo_root / "scripts" / "install.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, repo_root


def test_copy_runtime_files_excludes_dev_files(tmp_path: Path):
    installer, repo_root = _load_installer()
    target = tmp_path / "clean_install"
    installer.copy_runtime_files(repo_root, target)

    # Expected runtime artifacts exist
    assert (target / "houdini_plugin" / "python" / "houdini_22_bridge" / "__init__.py").is_file()
    assert (target / "houdini_plugin" / "python_panels" / "houdini_22_mcp.pypanel").is_file()
    assert (target / "houdini_plugin" / "toolbar" / "houdini_22_mcp.shelf").is_file()
    assert (target / "skills" / "houdini-artist" / "SKILL.md").is_file()
    assert (target / "skills" / "copernicus-pbr" / "SKILL.md").is_file()
    assert (target / "SKILL.md").is_file()
    assert (target / "LICENSE").is_file()

    # Dev files and template manifest must NOT be copied
    assert not (target / "houdini_plugin" / "houdini_22_mcp.json").exists()
    assert not (target / ".git").exists()
    assert not (target / "tests").exists()
    assert not (target / "src").exists()
    assert not (target / "scripts").exists()
    assert not (target / "configs").exists()
    assert not list(target.rglob("__pycache__"))
