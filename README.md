# SARD UV Toolkit

A Blender extension for dense UV packing, island diagnostics, and UV cluster management.

AI-assisted coding

**[Download SARD UV Toolkit 1.6.8 (ZIP)](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.6.8.zip)** · Blender 5.3+

[Previous versions](#previous-versions)

## Installation

1. Download the 1.6.8 ZIP and leave it compressed. The installer uses the same extension ID as earlier versions.
2. In Blender, open **Edit → Preferences → Get Extensions**.
3. Open the menu in the upper-right corner, choose **Install from Disk…**, and select the ZIP.
4. Open a mesh with a UV map in **Edit Mode**. Press `N` in the **UV Editor** and open **SARD UV Toolkit**.

Use the language selector in the sidebar or the extension preferences. Available languages are English, Simplified Chinese, Hindi, Spanish, Arabic, French, Armenian, Brazilian Portuguese, and Russian.

## What's new in 1.6.8

Open **Diagnostics → Check All** to run all four checks on visible UVs. The report shows when the check ran and leaves your UV layout, selection and overlay settings unchanged. Run it again after editing the layout or changing diagnostic settings.

| Result | What it counts |
| --- | --- |
| Self-intersections | Edge crossings within a polygon and overlapping face pairs within an island. Each face pair counts once, even if several triangles overlap. |
| Risk pairs | Pairs of island outlines closer than twice the zone width. Identical stacked outlines count as one footprint. |
| Stray vertices | Redundant vertices along N-gon edges within the selected angle tolerance. |
| Stretched islands | Islands at or above the stretch threshold, including those marked to skip selection. |

**UV Stretch** is directly below the summary. Adjust the threshold and click **Find Stretched Islands** to select matching islands. The crossed eye keeps an island in the report while excluding it from automatic selection.

[![Check All reports four self-intersections, one risk pair, one stray vertex and two stretched islands. The overlay shows a 3 px gap against a 4 px recommendation.](docs/images/diagnostics-1.6.8.png)](docs/images/diagnostics-1.6.8.png)

### UV Bleed Preview

Enable **Show risk zones** to see spacing update as you move UVs. Choose the texture resolution and set **Zone width (px)** per side. In the example above, a 2 px band on each side requires 4 px of clearance. The measured gap is 3 px.

**Risk zones** draws a band around each island. **Risky areas** highlights both islands in each affected pair and marks the overlap in red. **Select Risky Islands** selects the affected islands without moving them. Actual bleeding also depends on filtering, mipmaps and how padding is filled.

## UV diagnostics

### Detect and select subtle UV distortion

Use **UV Stretch** to find directional distortion that can be difficult to see in the UV Editor. The ignore flag is saved per UV map.

The reported percentage reflects the largest directional scale difference on any triangle in the island, accounting for the texture aspect ratio. A collapsed UV triangle can report `∞`.

<img src="docs/images/uv-stretch-detection.png" width="377" alt="UV Stretch results and a selected island in Blender's UV Editor">

### Select self-intersecting UV islands

**Find UV Self-Intersections** selects islands with crossed polygon edges or overlapping UV faces within the same island. The selected UVs make it easier to locate folds and inspect the affected geometry.

<img src="docs/images/uv-self-intersections.png" width="720" alt="Three circled UV self-intersection areas next to the UV Diagnostics panel">

### Find redundant vertices on N-gon edges

**Find Stray Vertices** selects vertices along straight N-gon edges where exactly two mesh edges meet. A ring flashes three times around each detected point in the UV Editor. Use **Angle tolerance** to include near-collinear vertices. Inspect the selection in the UV Editor or 3D viewport before editing the mesh.

<img src="docs/images/stray-vertices.png" width="680" alt="A redundant N-gon vertex marked in the UV Editor and 3D viewport">

## Packing, Snap, and clusters

- **Pack Islands** evaluates different positions, angles, and island orders. It defaults to 100 passes and supports 1–1000. If the current placement is unsuitable, the packer tries randomized starts while honoring locks and padding. Press `Esc` to stop the search or `Ctrl+Z` to undo an applied layout.
- **Select Similar** finds all matching groups among visible islands, even with an empty selection. It compares the number, positions and connections of UV vertices, including those inside the outline.
- **Snap** aligns matching vertices and creates a cluster for each stack. **Clear Snap** removes automatic clusters and preserves manually merged clusters.
- **Merge into Cluster** creates a cluster, adds islands, or merges selected clusters. The **UV Clusters** table lets you select or disband a cluster. **Remove Selected** takes specific islands out of it. Packing transforms the cluster as a unit, preserving the relative placement of its members. Apply Snap before clustering if you want islands to overlap exactly.

### Preserve island rotation, size, and position

Enable **Rotation**, **Size**, and **Position** independently to protect an island's orientation, dimensions, or placement during packing. A check mark and a highlighted button indicate an active lock. A member's locks constrain its cluster. The same panel provides controls for texture resolution, pixel padding, search passes, compute backend, and overall scaling.

[![Packing panel with all three locks enabled and two UV islands in one cluster](docs/images/icons-packing-en.png)](docs/images/icons-packing-en.png)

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

- **Blender 5.3.0 or newer.** Version 1.6.8 was tested with Blender 5.3.1 on Windows x64.
- **CPU.** A native Windows x64 module is included, with a Python fallback.
- **GPU.** Blender compute shaders support OpenGL or Vulkan. CPU + GPU hybrid mode and direct CUDA are also available. CUDA requires a compatible NVIDIA GPU and driver.

## Previous versions

- [1.5.0 (ZIP)](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.5.0.zip)
- [1.6.7 Beta 1 (ZIP)](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.6.7-beta.1.zip) · [Experimental source](experimental/uv_island_tools/)
- [1.6.5 experimental (ZIP)](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.6.5.zip)

## Source and feedback

[1.6.8 source and build instructions](uv_island_tools/) · [Report an issue](https://github.com/Rorosos/SARD_UV_Toolkit/issues) · [GNU GPL-3.0-or-later](LICENSE)
