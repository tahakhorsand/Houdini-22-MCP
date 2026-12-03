---
name: copernicus-pbr
description: "Author tileable procedural PBR materials in Houdini 22 Copernicus (COPs GPU) and verify them in Solaris / Karma XPU using Houdini 22 MCP. Use when recreating surface materials from references, building procedural texture packs (concrete, metal, wood, plaster, stone, fabric), or fixing flat/repetitive procedural materials."
compatibility: "Designed for Houdini 22 MCP (houdini-22-mcp) and SideFX Houdini 22."
---

# Copernicus Procedural PBR Materials (Houdini 22 MCP)

Read `skills/houdini-artist/SKILL.md` first for house conventions (`CONTROLS`, `OUT_*`, node colors, and verification).

## 1. Analyze the Surface Before Building
Before placing any Copernicus nodes, identify the exact target surface and describe:
- **How it was made**: cast, poured, sawn, brushed, rolled, sprayed, woven.
- **Joints & scale**: fix the real-world size of one tile in metres (e.g. `1.0m x 1.0m`) and carry height in millimetres.
- **Weathering & aging**: where wear physically gathers (along seams, edges, traffic paths, water leaks) — avoid uniform random noise everywhere.
- **Light response**: matte vs. burnished, micro-roughness variation, specular weight.

## 2. Build Readable Layered Networks in Copernicus (`/img` or `copnet`)
Use `cops_create_graph_and_export`, `cops_list_and_inspect`, and `graph_batch_execute`:
- **One layer per physical cause**: separate base grain, joints/seams, cracks, staining, and edge wear into clearly named `network_box` groups (`01_BASE`, `02_JOINTS`, `03_WEATHERING`, `OUTPUTS`).
- **Tile seamlessly**: ensure every noise/pattern uses periodic/tileable coordinates.
- **Standard PBR Outputs**: expose green output markers for:
  - `OUT_basecolor` (linear Rec.709 color)
  - `OUT_roughness` (single-channel data)
  - `OUT_specular` (single-channel data)
  - `OUT_height` (0..1 around 0.5 mid-level)
  - `OUT_normal` (tangent-space normal data)
  - `OUT_ao` (ambient occlusion data)
- **Centralize user knobs**: place a yellow `CONTROLS` null at top-left with spare parameters (`params_spare_add`) driving tile size, wear intensity, and roughness range via `params_link_channel`.

## 3. Lookdev Verification (Solaris + Karma XPU)
1. Export or reference the COPs maps into a MaterialX graph (`solaris_create_materialx_graph`).
2. Light with a dome HDRI + key light (`solaris_create_light`) rotated so highlights rake across the surface (flat front lighting hides bump and roughness flaws).
3. Configure Karma XPU (`solaris_karma_setup(engine="xpu")`) and inspect the result from multiple angles (`sys_render_quad_view` / `sys_viewport_control(action="screenshot")`) plus the network layout (`sys_capture_pane_screenshot(pane_type="NetworkEditor")`).
