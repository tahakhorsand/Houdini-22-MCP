---
name: houdini-22-mcp
description: Deep control of SideFX Houdini 22 via Houdini 22 MCP (91 actions across 8 domains, active project auto-detection, atomic Graph-as-Code, Solaris/Karma XPU + USD layers, classic /mat & /out, VEX/VOPs, KineFX/APEX Script, simulation, COPs/TOPs, Quad-View/turntable/pane screenshots, visual reference comparison, network cook profiler, background jobs, and built-in Houdini help). Read this skill to both operate Houdini 22 and self-install/configure Houdini 22 MCP for any AI agent (Antigravity, Bionic, LM Studio, Claude Code, Codex, Cursor, Windsurf, Cline).
---

# Houdini 22 MCP — Universal Agent Skill & Setup Guide

**Houdini 22 MCP** (`houdini-22-mcp`) connects any MCP-compatible AI agent to a live SideFX Houdini 22 session over a zero-dependency in-Houdini TCP JSON-RPC 2.0 bridge (`127.0.0.1:18811`) and an external MCP server supporting `stdio`, `streamable-http`, and `sse` transports.

Repository: `https://github.com/tahakhorsand/Houdini-22-MCP`

---

## 1. Mandatory Operating Rules (When Controlling Houdini)

1. **Always Detect the Active Open Project First**:
   - At the start of every session or task, immediately call `sys_active_context` (or `domain_system_ui(action="sys_active_context")` in `compact` mode, or read resource `houdini://session/active_context`).
   - Inspect `hip_file`, `hip_name`, `is_untitled`, `current_network_path`, `selected_nodes`, and `networks` (`/obj`, `/stage`, `/img`, `/tasks`).
   - **Work directly inside the currently open project.**
   - **NEVER** call `sys_scene_manage(action="new")` or `sys_scene_manage(action="load")` to discard or replace the user's open scene unless the user explicitly asks to switch to or create a different `.hip` project.
2. **Use Atomic Graph-as-Code for Networks**:
   - Prefer `graph_batch_execute` with `$alias` references and `auto_layout: true` when creating/wiring multiple nodes so everything executes in a single Houdini undo group with automatic rollback on failure.
3. **Choose the Right Capability Profile**:
   - Flagship agents (Antigravity, Claude Code, Codex): `--profile full` (all 91 granular tools + `houdini_router`) or `--profile adaptive`.
   - Local / compact-context agents (**Bionic**, **LM Studio**, local models): `--profile compact --model-tier local` (10 unified tools: 8 `domain_*` dispatchers + `houdini_batch` + `houdini_router`) or `--profile adaptive`.
   - When using `adaptive` or `compact`, use `houdini_router(action="search_actions", query=...)` and `houdini_router(action="describe_action", action_name=...)` before calling unfamiliar actions.
4. **Always Verify Your Edits**:
   - Look up exact parameter names or VEX/HScript syntax with `sys_houdini_help` instead of guessing.
   - Capture before/after diffs with `graph_scene_snapshot` / `graph_scene_diff`.
   - After modifying SOPs/VEX, check `graph_find_errors`, `geo_summary`, or `geo_create_wrangle` error output.
   - Visually inspect results with `sys_viewport_control(action="screenshot")`, `sys_render_quad_view`, or `sys_capture_pane_screenshot(pane_type="NetworkEditor")`.

---

## 2. How the Architecture Works

- **Houdini-side Plugin** (`houdini_plugin/`): Pure Python 3.13 stdlib + `hou` + `PySide6`/`PySide2` (zero pip dependencies).
  - `houdini_plugin/houdini_22_mcp.json`: Template Houdini 22 package manifest (generated with real paths by `scripts/install.py`).
  - `houdini_plugin/python/houdini_22_bridge/`: Length-prefixed JSON-RPC 2.0 server (`127.0.0.1:18811`), `hdefereval` main-thread dispatcher, automatic `hou.undos.group(...)`, `SafetyMode` (`FULL`, `SAFE`, `READ_ONLY`), Qt panel (`Houdini 22 MCP`), and 85 RPC handlers across 8 domains (`graph`, `params`, `geometry`, `solaris`, `simulation`, `animation`, `cops_tops`, `system_ui`).
- **External MCP Server** (`src/houdini_22_mcp/`):
  - Entrypoint: `houdini-22-mcp` inside `.venv` (or `uv --directory <PATH_TO_REPO> run houdini-22-mcp`).
  - `CapabilityRouter` (`router.py`): Distributes granular tools, unified domain dispatchers, or adaptive domain expansion depending on `--profile` and detected client (`bionic`, `lm-studio`, `antigravity`, etc.).

---

## 3. Universal Self-Installation Procedure (For Any AI Agent)

If the user asks you to install or configure **Houdini 22 MCP** for yourself (whether you are **Claude Code**, **OpenAI Codex**, **Bionic**, **LM Studio**, **Antigravity**, **Cursor**, **Windsurf**, **Cline**, or another agent), execute these exact steps from the cloned repository root (`<PATH_TO_REPO>`):

### Step A: Build the Python Virtual Environment
```bash
uv sync --extra dev
```
Verify the CLI works:
```bash
uv run houdini-22-mcp --help
```

### Step B: Run the Portable Installer
The cross-platform installer (`scripts/install.py`) automatically resolves `<PATH_TO_REPO>`, generates `houdini_22_mcp.json` inside the user's Houdini 22 `packages/` directory, and updates MCP configs for Antigravity, LM Studio, and Bionic:
```bash
# Install for all supported clients (add --replace-legacy to replace an older Houdini MCP):
uv run python scripts/install.py --target all --replace-legacy

# Or deploy ONLY runtime files + a clean production venv into a separate <INSTALL_DIR> (zero dev files):
uv run python scripts/install.py --install-dir "<INSTALL_DIR>" --target all --replace-legacy
```

Or install manually for a specific agent using `<PATH_TO_REPO>` replaced with the actual repository directory:
1. **Antigravity**: Merge `configs/antigravity_mcp.json` into `~/.gemini/config/mcp_config.json` (`--transport stdio --profile full`).
2. **LM Studio / Bionic**: Merge `configs/bionic_mcp_stdio.json` or `configs/lmstudio_mcp_stdio.json` into `~/.lmstudio/mcp.json` (`--transport stdio --profile adaptive --model-tier local`), and copy `./SKILL.md` to `~/.lmstudio/skills/houdini-22-mcp/SKILL.md`.
   - Or for **Streamable HTTP** (`configs/bionic_mcp_http.json`), run:
     `uv run houdini-22-mcp --transport streamable-http --host 127.0.0.1 --port 8765 --profile compact`
     and connect to `http://127.0.0.1:8765/mcp`.
3. **Claude Code**:
   `claude mcp add houdini-22-mcp -- <PATH_TO_REPO>/.venv/Scripts/houdini-22-mcp.exe --transport stdio --profile full` (or `.venv/bin/houdini-22-mcp` on Linux/macOS).
4. **OpenAI Codex CLI / App**:
   Merge `configs/codex_mcp.toml` into `~/.codex/config.toml` replacing `<PATH_TO_REPO>`.
5. **Cursor / Windsurf / Cline / Other MCP Agents**:
   Add an MCP server entry running `<PATH_TO_REPO>/.venv/Scripts/houdini-22-mcp.exe` (or `uv --directory <PATH_TO_REPO> run houdini-22-mcp`) with args `["--transport", "stdio", "--profile", "adaptive"]`.

## 4. Included Workflow Skills
- `skills/houdini-artist/SKILL.md`: Production Houdini 22 artist conventions (`CONTROLS` yellow null, `OUT_*` green nulls, MaterialX Builder, stage-boundary checks, 3-attempt revision budget).
- `skills/copernicus-pbr/SKILL.md`: Copernicus procedural PBR material authoring & Solaris/Karma XPU lookdev verification.

---

## 5. Verification
1. Launch **Houdini 22** (or open **Windows → Python Panel → Houdini 22 MCP** if Houdini was already open).
2. Call `sys_active_context` and confirm Houdini's active `.hip` file, version (`22.0.x`), and networks are returned.
