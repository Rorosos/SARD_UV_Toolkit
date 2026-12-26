# SARD UV Toolkit

A Blender extension for dense UV packing, island diagnostics, and UV cluster management.

AI-assisted coding

| Version | Installer | Features |
| --- | --- | --- |
| **1.5.0 · Stable** | [Download ZIP](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.5.0.zip) | Packing, clusters and UV diagnostics |
| **1.6.7 Beta 1 · Experimental** | [Download ZIP](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.6.7-beta.1.zip) | Unified sidebar, 22 tool icons, automatic Snap clusters and live UV Bleed Preview |

## Installation

1. Choose one ZIP above. Both builds use the same extension ID, so installing one replaces the other.
2. In Blender, open **Edit → Preferences → Get Extensions**.
3. Open the menu in the upper-right corner, choose **Install from Disk…**, and select the ZIP.
4. Open a mesh with a UV map in **Edit Mode**. Press `N` in the **UV Editor** and open **SARD UV Toolkit**.

Use the language selector in the sidebar or the extension preferences. Available languages are English, Simplified Chinese, Hindi, Spanish, Arabic, French, Armenian, Brazilian Portuguese, and Russian.

## What's new in 1.6.7 Beta 1

The **SARD UV Toolkit** tab now groups the tools into two collapsible sections. The sidebar uses 22 compact tool icons. The language selector sits below both sections.

### Packing

- **Select Similar** finds all matching groups among visible islands, even when nothing is selected.
- **Snap** automatically creates a cluster for each matching group. **Clear Snap** removes automatic clusters and preserves manually merged clusters.
- A check mark and a highlighted button show which **Rotation**, **Size** and **Position** locks are active.

[![Packing panel with all three locks enabled and two UV islands in one cluster](docs/images/icons-packing-en.png)](docs/images/icons-packing-en.png)

### Diagnostics and UV Bleed Preview

Open **Diagnostics** to inspect UV stretch, stray vertices and self-intersections. **Find Stray Vertices** flashes a ring three times around each detected point.

Enable **Show risk zones** and choose the texture resolution. Adjust **Zone width (px)** per side or use the reset icon to restore the preset. **Risk zones** draws a band around each island. **Risky areas** highlights both islands in each affected pair and marks the overlap in red. **Select Risky Islands** selects the affected islands without moving them.

[![Diagnostics showing UV stretch results and a 6.40 px gap against a recommended 12 px at 512 × 512](docs/images/icons-diagnostics-en.png)](docs/images/icons-diagnostics-en.png)

In this example, a 6 px band on each side requires a 12 px gap. The measured gap is 6.40 px. The preview updates as you move UVs and counts exactly stacked outlines as one footprint. Actual bleeding also depends on filtering, mipmaps and how padding is filled.

## UV diagnostics

### Detect and select subtle UV distortion

In **UV Stretch**, set a threshold to find islands with directional distortion that can be difficult to see in the UV Editor. The results table lists visible islands at or above the threshold and selects them for inspection. Use the eye button to keep an island in the report while excluding it from automatic selection. The ignore flag is saved per UV map.

The reported percentage reflects the largest directional scale difference on any triangle in the island, accounting for the texture aspect ratio. A collapsed UV triangle can report `∞`.

<img src="docs/images/uv-stretch-detection.png" width="377" alt="UV Stretch results and a selected island in Blender's UV Editor">

### Select self-intersecting UV islands

**Find UV Self-Intersections** selects islands with crossed polygon edges or overlapping UV faces within the same island. The selected UVs make it easier to locate folds and inspect the affected geometry.

<img src="docs/images/uv-self-intersections.png" width="720" alt="Three circled UV self-intersection areas next to the UV Diagnostics panel">

### Find redundant vertices on N-gon edges

**Find Stray Vertices** selects vertices along straight N-gon edges where exactly two mesh edges meet. Use **Angle tolerance** to include near-collinear vertices. Inspect the selection in the UV Editor or 3D viewport before editing the mesh.

<img src="docs/images/stray-vertices.png" width="680" alt="A redundant N-gon vertex marked in the UV Editor and 3D viewport">

## Packing, Snap, and clusters

- **Pack Islands** evaluates different positions, angles, and island orders. It defaults to 100 passes and supports 1–1000. If the current placement is unsuitable, the packer tries randomized starts while honoring locks and padding. Press `Esc` to stop the search or `Ctrl+Z` to undo an applied layout.
- **Select Similar** compares the number, positions, and connections of UV vertices, including those inside the outline. **Snap** aligns matching vertices to the reference and keeps the islands stacked during packing.
- **Merge into Cluster** creates a cluster, adds islands, or merges selected clusters. The **UV Clusters** table lets you select or disband a cluster. **Remove Selected** takes specific islands out of it. Packing transforms the cluster as a unit, preserving the relative placement of its members. Apply Snap before clustering if you want islands to overlap exactly.

### Preserve island rotation, size, and position

Enable **Rotation**, **Size**, and **Position** independently to protect an island's orientation, dimensions, or placement during packing. A member's locks constrain its cluster. The same panel provides controls for texture resolution, pixel padding, search passes, compute backend, and overall scaling.

Unlocked island sizes are normalized by 3D surface area. Enable **Overall scale** to let the packer adjust the shared scale for better tile usage.

<img src="docs/images/uv-island-locks.png" width="1000" alt="Selected UV islands with rotation, size, and position locks enabled alongside the corresponding 3D mesh">

### Texture sizes and padding

| Preset | Gap between islands | Border |
| --- | ---: | ---: |
| 512 × 512 | 4 px | 2 px |
| 1024 × 1024 | 8 px | 4 px |
| 2048 × 2048 | 16 px | 8 px |
| 4096 × 4096 | 32 px | 16 px |
| 8192 × 8192 | 64 px | 32 px |

Both margins are editable in pixels. Choose **Custom resolution** for rectangular textures.

## Hive packing example

<img src="docs/images/hive-models.jpg" width="400" alt="Two copies of the Hive model in Blender">

The UV layouts use the same view scale. The toolkit capture is from version 1.3.0, when the extension was called UV Island Tools.

| Blender Smart UV Project | Toolkit packing (1.3.0) |
| --- | --- |
| <img src="docs/images/hive-smart-uv.jpg" width="420" alt="Hive UV layout after Blender Smart UV Project"> | <img src="docs/images/hive-plugin-uv.jpg" width="420" alt="Hive UV layout packed by the toolkit"> |

## Requirements

- **Blender 5.3.0 or newer.** On Windows x64, we tested 1.5.0 with Blender 5.3.0 and 1.6.7 Beta 1 with Blender 5.3.1.
- **CPU.** A native Windows x64 module is included, with a Python fallback.
- **GPU.** Blender compute shaders support OpenGL or Vulkan. CPU + GPU hybrid mode and direct CUDA are also available. CUDA requires a compatible NVIDIA GPU and driver.

## Source and feedback

- [Stable source and build instructions](uv_island_tools/)
- [Experimental source and build instructions](experimental/uv_island_tools/)
- [Earlier experimental installer (1.6.5)](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.6.5.zip)
- [Report an issue](https://github.com/Rorosos/SARD_UV_Toolkit/issues)

[GNU GPL-3.0-or-later](LICENSE)
