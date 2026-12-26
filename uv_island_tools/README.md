# SARD UV Toolkit 1.6.8

SARD UV Toolkit is a Blender 5.3+ extension for packing, inspecting, and organizing UV islands. Install the ZIP from **Edit → Preferences → Get Extensions → Install from Disk…**. In Edit Mode, press `N` in the UV Editor and open **SARD UV Toolkit**.

- **Packing** includes island packing, alignment, transform locks and UV clusters. **Select Similar** finds all matching sets among visible islands, even with an empty selection. **Snap** creates a cluster for each aligned set. **Clear Snap** removes the automatic cluster and preserves manually merged clusters.
- **Diagnostics** includes UV Stretch, stray vertices, UV self-intersections and bleed preview. **Find Stray Vertices** flashes a ring around each detected UV location three times.
- The language selector is below both sections.

The [project README](https://github.com/Rorosos/SARD_UV_Toolkit) explains the tools, shows a Hive packing example, and links to the current installer. The extension ID `uv_island_tools` is used for upgrades from the earlier UV Island Tools builds.

## Check All

Open **Diagnostics → Check All** to see a timestamped report for visible UVs without changing selection or enabling the overlay. Run it again after editing UVs or changing settings.

- **Self-intersections** counts crossings inside a polygon and overlapping face pairs within an island. Multiple overlapping triangles from the same pair of faces count once.
- **Risk pairs** counts pairs of distinct outlines below the safe gap. Exactly stacked outlines count as one footprint.
- **Stray vertices** counts redundant N-gon vertices using the current angle tolerance.
- **Stretched islands** includes all islands meeting the UV Stretch threshold and updates the results table. **Find Stretched Islands** selects the matches except those marked with the crossed eye.

## UV Bleed Preview

Open **Diagnostics** and enable **Show risk zones**. The preview updates as you move islands. **Risk zones** displays yellow bands on all visible island boundaries. **Risky areas** fills both islands in each affected pair. Red marks the overlap of their bands. Labels show the actual and recommended gaps in texture pixels.

The preview uses its own resolution and zone width. The preset width is 2, 4, 8, 16 or 32 px per side for 512 through 8192 px textures. Adjust the width manually or use the reset button. For custom dimensions the reset uses the longer side divided by 256, rounded to the nearest pixel with a minimum of 1 px. The recommended gap is twice the zone width.

Coincident outlines count as one footprint. **Select Risky Islands** selects all affected members. The preview estimates risk. Filtering, mipmaps and padding fill also affect texture bleeding.

## Source layout

- `__init__.py` registers the extension.
- `operators.py` contains the main panel, packing controls, Snap, and locks.
- `blender_data.py` reads UV topology and persists island metadata on mesh faces.
- `geometry.py` matches island topology and measures directional UV stretch.
- `diagnostics.py` runs Check All and finds redundant N-gon vertices and self-intersecting UV islands.
- `icons.py` loads the 22 toolbar icons from `icons/` and releases them when the extension is disabled.
- `bleed_data.py` reads UV snapshots, `bleed.py` measures clearances and `bleed_ui.py` draws the overlay.
- `island_ui.py` provides cluster tools and the stretch report.
- `i18n.py` contains the extension preferences and interface translations.
- `packing.py` generates candidate layouts and validates exact UV clearance. `gpu_backend.py`, `cuda_backend.py`, and `native_cpu.py` provide optional acceleration.

## Build the extension

Run these commands from the directory containing `blender_manifest.toml`.

```powershell
blender --command extension validate
blender --command extension build --output-filepath sard_uv_toolkit-1.6.8.zip
```

To rebuild the native modules, open the Visual Studio x64 developer shell with the CUDA Toolkit installed. The packaged runtime modules are included in the ZIP.

```powershell
nvcc -ptx -arch=compute_75 --fmad=false cuda_geometry.cu -o cuda_geometry.ptx
cl /O2 /fp:precise /std:c++17 /EHsc /MT /LD /TP cuda_geometry.cu /link /OUT:uvit_cpu_win64.dll
```
