---
name: houdini-artist
description: "Work in SideFX Houdini 22 like a careful production artist using Houdini 22 MCP. Use when modeling, building procedural setups, setting up lookdev, cleaning up networks, debugging slow or broken nodes, or preparing a scene for handoff."
compatibility: "Designed for Houdini 22 MCP (houdini-22-mcp) and SideFX Houdini 22."
---

# Houdini Artist Workflow (Houdini 22 MCP)

## 1. House Conventions
- **Active Project First**: Always call `sys_active_context` first. Work inside the user's open `.hip` scene unless explicitly asked to open or create another file.
- **Output Markers**: Place a green `null` at the end of each branch named `OUT_<what_it_is>`.
- **Controls**: Place a yellow `null` named `CONTROLS` at the top of the network holding user-facing spare parameters (`params_spare_add`), and link downstream parameters via `params_link_channel` (`ch()`/`chs()`).
- **Node Colors**:
  - Green `[0.2, 0.7, 0.3]`: `OUT_` outputs
  - Blue `[0.2, 0.5, 0.9]`: inputs / imports
  - Yellow `[0.95, 0.8, 0.2]`: `CONTROLS` null
  - Purple `[0.6, 0.3, 0.8]`: file caches
  - Red `[0.85, 0.2, 0.2]`: broken or temporary debug nodes
- **Materials**: Build shaders cleanly inside MaterialX / Material Library builders (via `solaris_create_materialx_graph` or `vop_build_network`), named for the material (`lowercase_with_underscores`), rather than leaving loose shader nodes scattered.
- **Scale & Naming**: Default to `1 unit = 1 metre` unless the scene specifies otherwise. Use `lowercase_with_underscores` for key boundary nodes (`OUT_*`, `CONTROLS`, caches); leave internal helper nodes at default names.
- **Incremental Saves & Revision Budget**: Save before risky changes (`sys_scene_manage(action="save")`). Stop and report to the user after 3 failed attempts on a single detail rather than looping blindly.

## 2. Think & Plan at Stage Boundaries
1. **Explain the mechanism first**: What drives what, what attributes/groups cross each stage, and whether procedural/keyed motion is cleaner and faster than a full simulation.
2. **Build atomically**: Use `graph_batch_execute` with `$alias` references, `auto_layout: true`, and `network_box` / `sticky_note` annotations so the network stays readable and executes in a single undo group.
3. **Check node docs instead of guessing**: Call `sys_houdini_help` or `params_get_schema` before setting unfamiliar parameters or VEX functions.
4. **Inspect at stage boundaries**:
   - Geometry/VEX: `geo_summary`, `geo_inspect_spreadsheet`, `graph_find_errors`.
   - Scene diffing: `graph_scene_snapshot` before major edits, `graph_scene_diff` after.
   - Visual verification: `sys_viewport_control(action="screenshot")`, `sys_render_quad_view`, and `sys_capture_pane_screenshot(pane_type="NetworkEditor")`.

## 3. Handoff Report Checklist
When finishing a task, report clearly:
- Scene path (`.hip`) and what changed
- Key `CONTROLS` and `OUT_` node paths
- Checks run (`graph_find_errors`, `geo_summary`, viewport/quad-view renders) and any remaining caveats
