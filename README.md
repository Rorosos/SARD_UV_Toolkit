# SARD UV Toolkit

A Blender extension for dense UV packing, island diagnostics, and UV cluster management.

AI-assisted coding

**[Download SARD UV Toolkit 1.6.0 (ZIP)](https://raw.githubusercontent.com/Rorosos/SARD_UV_Toolkit/main/downloads/sard_uv_toolkit-1.6.0.zip)**

## Installation

1. Download the ZIP.
2. In Blender, open **Edit → Preferences → Get Extensions**.
3. Open the menu in the upper-right corner, choose **Install from Disk…**, and select the ZIP.
4. Open a mesh with a UV map in **Edit Mode**. Press `N` in the **UV Editor** and open **SARD UV Toolkit**.

Use the language selector in the sidebar or the extension preferences. Available languages are English, Simplified Chinese, Hindi, Spanish, Arabic, French, Armenian, Brazilian Portuguese, and Russian.

## UV diagnostics

### UV Bleed Preview

In the UV Editor, press `N`, open **UV Bleed Preview**, and enable **Show risk zones**. Choose the texture resolution and set **Gap (px)**. The preview measures the shortest distance between island boundaries in texture pixels, accounting for width and height independently.

Each translucent yellow band extends half the recommended gap from an island's boundary. Red marks the areas where two bands overlap. The recommendation follows the packing gap, with a minimum of 1 px.

<img src="docs/images/uv-bleed-preview.png" width="1000" alt="Blender UV Bleed Preview showing yellow bands and red overlaps at gaps of 4 and 10 pixels against a 16-pixel recommendation">

The labels show the **actual gap / recommended gap**. In this 512 × 512 example, the upper pair is 4 px apart and the lower pair is 10 px apart. Both fall below the 16 px recommendation. The sidebar reports the smallest gap and the number of affected pairs.

**Select Risky Islands** selects the affected islands for inspection. The preview and selection preserve all UV coordinates. Members of the same Snap group are excluded from comparisons with each other. Enable **Ignore exact stacks** to exclude coincident outlines without Snap metadata.

This overlay estimates risk. Actual texture bleeding also depends on filtering, mipmaps, and how the padding is filled.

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

- **Blender 5.3.0 or newer.** Version 1.6.0 was tested with Blender 5.3.0 on Windows x64.
- **CPU.** A native Windows x64 module is included, with a Python fallback.
- **GPU.** Blender compute shaders support OpenGL or Vulkan. CPU + GPU hybrid mode and direct CUDA are also available. CUDA requires a compatible NVIDIA GPU and driver.

## Source and feedback

See the [extension source and build instructions](uv_island_tools/) or [open an issue](https://github.com/Rorosos/SARD_UV_Toolkit/issues).

[GNU GPL-3.0-or-later](LICENSE)
