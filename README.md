# Houdini 22 MCP — SideFX Houdini 22 Model Context Protocol Server & Plugin

[![Houdini 22](https://img.shields.io/badge/SideFX-Houdini%2022-FF4713?style=flat-square&logo=houdini&logoColor=white)](https://www.sidefx.com/)
[![Python 3.10–3.13](https://img.shields.io/badge/Python-3.10%E2%80%933.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![MCP Tools](https://img.shields.io/badge/MCP%20Tools-91%20Actions%20%7C%208%20Domains-0EA5E9?style=flat-square)](#deep-houdini-domains-91-actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=flat-square)](LICENSE)
[![GitHub Stars](https://img.shields.io/github/stars/tahakhorsand/Houdini-22-MCP?style=flat-square)](https://github.com/tahakhorsand/Houdini-22-MCP/stargazers)

**Houdini 22 MCP** (`houdini-22-mcp`) is a deep, production-grade **SideFX Houdini 22 Model Context Protocol (MCP) server** and **zero-dependency native Houdini 22 plugin** (`houdini_22_bridge`). It gives AI coding and 3D agents full procedural control over **SOPs, LOPs / Solaris USD, Karma XPU, VEX Wrangles, VOPs, DOPs simulations, PDG / TOPs, Copernicus (COPs), KineFX & APEX rigging, HDAs, viewport screenshots, and live scene inspection**.

Designed for **Antigravity**, **LM Studio**, **Bionic**, **Claude Code**, **Cursor**, **Windsurf**, **Cline**, **OpenAI Codex**, and any MCP-compatible client over **`stdio`**, **`sse`**, or **`streamable-http`**.

## Key Highlights

- **91 deep Houdini RPC actions** across **8 domains** (`graph`, `params`, `geometry`, `solaris`, `simulation`, `animation`, `cops_tops`, `system_ui`)
- **Active Project Auto-Detection (`sys_active_context`)**: Automatically detects the currently open `.hip` scene, active network editor path, selected nodes, and `/obj` `/stage` `/img` `/tasks` contents so the agent works inside your live project without overwriting or resetting it
- **Zero-dependency Houdini 22 plugin** (Python 3.13 stdlib + `hou` + `PySide6`/`PySide2`) on TCP port `18811`
- **Atomic Graph-as-Code (`graph_batch_execute`)**: Build, wire (`$alias`), layout, and color entire node networks in one call with single-undo grouping (`hou.undos.group`) and automatic rollback on failure
- **Visual Viewport & Render Feedback**: Capture single viewport PNGs, specific UI panes, 4-camera **quad views**, **turntable** sequences, and pixel-level **image diffs** (`compare_images`)
- **Qt Control Panel (`Houdini 22 MCP`)**: Start/Stop/Restart server, live RPC log, Safety Modes (`FULL`, `SAFE`, `READ_ONLY`), and `Undo Last`
- **LM Studio & Bionic Ready**: Auto-detects `lm-studio` / `bionic` clients and adapts tool count to **10 compact unified tools** with full access to all **91 actions**

## Table of Contents

- [Quick Install (Recommended)](#quick-install-recommended)
- [Universal 1-Prompt Setup (For Any AI Agent)](#universal-1-prompt-setup-for-any-ai-agent)
- [Manual Client Configurations](#manual-client-configurations)
- [Active Project Auto-Detection (`sys_active_context`)](#active-project-auto-detection-sys_active_context)
- [Capability Router Profiles](#capability-router-profiles)
- [Deep Houdini Domains (91 Actions)](#deep-houdini-domains-91-actions)
- [Included Agent Skills](#included-agent-skills)
- [FAQ](#faq)

---

## Quick Install (Recommended)

Clone the repository and run the portable cross-platform installer (`uv` required):

```bash
git clone https://github.com/tahakhorsand/Houdini-22-MCP.git
cd Houdini-22-MCP
uv sync --extra dev

# Install Houdini 22 package + configure Antigravity, LM Studio & Bionic automatically:
uv run python scripts/install.py --target all

# Optional: clean standalone runtime-only install (excludes tests, git, and dev files):
uv run python scripts/install.py --install-dir "<INSTALL_DIR>" --target all
```

If you are upgrading from an older Houdini MCP plugin, add `--replace-legacy` to disable `houdini_mcp.json` and update existing `"houdini"` MCP entries cleanly:

```bash
uv run python scripts/install.py --target all --replace-legacy
```

When Houdini 22 starts:
- `scripts/456.py` auto-starts the bridge on `127.0.0.1:18811` (disable with `HOUDINI_22_MCP_AUTOSTART=0`).
- Open the Qt panel via **Windows → Python Panel → Houdini 22 MCP** or click **Houdini 22 MCP Panel** on the **Houdini 22 MCP** shelf.

---

## Universal 1-Prompt Setup (For Any AI Agent)

Using **Claude Code**, **OpenAI Codex**, **Bionic**, **LM Studio**, **Cursor**, **Windsurf**, **Cline**, or another agent?  
Just clone this repository, open your agent in the repository folder, and paste this prompt — the agent will read [`SKILL.md`](SKILL.md) and install & configure **Houdini 22 MCP** for itself automatically:

> Read `./SKILL.md` in this repository and follow its self-installation procedure to set up and configure **Houdini 22 MCP** for yourself and Houdini 22, then verify the live connection using `sys_active_context`.

---

## Manual Client Configurations

Template files are provided in [`configs/`](configs/). Replace `<PATH_TO_REPO>` with your local clone path (or run `scripts/install.py` to generate them automatically):

- **Antigravity (`full` or `adaptive`)**: [`configs/antigravity_mcp.json`](configs/antigravity_mcp.json)
- **LM Studio & Bionic (`stdio` compact/adaptive)**: [`configs/lmstudio_mcp_stdio.json`](configs/lmstudio_mcp_stdio.json) / [`configs/bionic_mcp_stdio.json`](configs/bionic_mcp_stdio.json) (stored in `~/.lmstudio/mcp.json`)
- **LM Studio & Bionic (`streamable-http`)**: Start the server via `uv run houdini-22-mcp --transport streamable-http --host 127.0.0.1 --port 8765 --profile compact` and connect to `http://127.0.0.1:8765/mcp` ([`configs/lmstudio_mcp_http.json`](configs/lmstudio_mcp_http.json) / [`configs/bionic_mcp_http.json`](configs/bionic_mcp_http.json))
- **Claude Code**: [`configs/claude_code_mcp.json`](configs/claude_code_mcp.json)
- **OpenAI Codex**: [`configs/codex_mcp.toml`](configs/codex_mcp.toml)

---

## Active Project Auto-Detection (`sys_active_context`)

Whenever an agent connects to **Houdini 22 MCP**, its server instructions and [`SKILL.md`](SKILL.md) direct it to call `sys_active_context` (or read `houdini://session/active_context`) **before making any edits**. This returns:
- Open `.hip` path (`hip_file`, `hip_name`, `hip_dir`, `is_untitled`, `has_unsaved_changes`)
- Current `frame`, `fps`, `frame_range`, `playback_range`
- Active desktop & Network Editor current path (`current_network_path`)
- Currently selected nodes (`selected_nodes`)
- Immediate children of `/obj`, `/stage`, `/img`, and `/tasks`

The agent works directly inside your open Houdini project unless you explicitly ask it to open or create another file.

---

## Capability Router Profiles

| Profile | Exposed Tools | Best For |
| --- | --- | --- |
| `full` | All **91 granular tools** + `houdini_router` | Antigravity, Claude Code, Codex |
| `balanced` | `core` granular tools + 8 unified `domain_*` dispatchers + `houdini_router` | Mid-size models |
| `compact` | 8 unified `domain_*` dispatchers + `houdini_batch` + `houdini_router` (**10 tools total**) | LM Studio, Bionic local models |
| `adaptive` | Auto-detects client/model tier (`bionic`, `lm-studio`, `antigravity`, etc.); starts lean and expands domains live via `houdini_router` | Universal default |

---

## Deep Houdini Domains (91 Actions)

1. **`graph`** (22 actions): `create_node`, `delete_node`, `rename_node`, `copy_nodes`, `get_node_info`, `list_children`, `find_nodes`, `list_node_types`, `connect_nodes`, `disconnect_input`, `insert_node_between`, `reorder_inputs`, `set_flags`, `batch_execute` (atomic `$alias` + rollback), `layout_children`, `set_visuals`, `create_network_box`, `create_sticky_note`, `serialize_network`, `scene_snapshot`, `scene_diff`, `find_errors`.
2. **`params`** (17 actions): `get`, `set`, `eval`, `get_schema`, `set_expression`, `link_channel`, `revert_to_default`, `get_ramp`, `set_ramp`, `multiparm_edit`, `spare_list`, `spare_add`, `spare_remove`, `hda_create`, `hda_info`, `hda_edit_section`, `hda_save_and_reload`.
3. **`geometry`** (6 actions): `summary` (incl. VDB/volumes), `inspect_spreadsheet` (paginated), `create_wrangle` (instant VEX compile check), `vop_build_network` (connector-name VOP wiring), `import_file`, `export_file`.
4. **`solaris`** (11 actions): `stage_tree`, `inspect_prim`, `inspect_layers`, `set_variant`, `create_light`, `light_link`, `create_materialx_graph`, `karma_setup` (XPU/CPU), `set_hydra_delegate`, `render_create_classic_material` (`/mat`), `render_manage_rop` (`/out`).
5. **`simulation`** (6 actions): `inspect_dop`, `configure_solver`, `step_and_cook`, `reset_sim`, `cache_manage`, `list_installed_toolkits` (Axiom, MOPS, qLib, Modeler, Labs).
6. **`animation`** (11 actions): `get_timeline`, `set_timeline`, `playback`, `keyframe_set`, `keyframe_delete`, `keyframe_list`, `takes_manage`, `rig_inspect_skeleton`, `rig_create_kinefx_chain`, `rig_inspect_apex_graph`, `rig_apex_script_helper`.
7. **`cops_tops`** (4 actions): `cops.list_and_inspect`, `cops.create_graph_and_export`, `tops.inspect_graph`, `tops.cook_or_dirty`.
8. **`system_ui`** (14 actions): `active_context` (live open project detection), `info`, `scene_manage`, `env_and_prefs`, `viewport_control` (incl. PNG screenshot), `capture_pane_screenshot`, `render_quad_view`, `capture_turntable`, `compare_images`, `profile_network`, `job_manage`, `houdini_help`, `desktop_control`, `execute_python`.

---

## Included Agent Skills

- [`SKILL.md`](SKILL.md): Core Houdini 22 MCP usage & universal self-installation guide
- [`skills/houdini-artist/SKILL.md`](skills/houdini-artist/SKILL.md): Production Houdini 22 artist workflow (`OUT_*` / `CONTROLS` conventions, stage-boundary inspection, MaterialX builders)
- [`skills/copernicus-pbr/SKILL.md`](skills/copernicus-pbr/SKILL.md): Tileable procedural PBR material authoring in Copernicus & Karma XPU lookdev

---

## FAQ

**Does Houdini 22 include a general-purpose MCP server out of the box?**  
No. SideFX Houdini 22's built-in `bin/mcp` CLI is a legacy movie conversion utility, and SideFX's experimental APEX Script MCP preview focuses only on APEX rigging documentation. **Houdini 22 MCP** provides full live scene control across SOPs, LOPs/Solaris, Karma, VEX, VOPs, DOPs, TOPs, Copernicus, KineFX, APEX, and viewport capture.

**How does Houdini 22 MCP avoid overwhelming local LLMs (LM Studio / Bionic / small context windows)?**  
The built-in **Capability Router** exposes 10 unified tools in `compact` / `adaptive` mode (`8 domain_* dispatchers + houdini_batch + houdini_router`) while keeping all 91 actions callable—and expands individual domains on demand.

**Is it safe to use on an existing production `.hip` file?**  
Yes. All mutations run inside Houdini's main thread with `hou.undos.group`, `graph_batch_execute` rolls back on error, `READ_ONLY` and `SAFE` modes block destructive actions in the Qt panel, and `sys_active_context` ensures the agent inspects your live scene first.

---

Licensed under the [MIT License](LICENSE).
