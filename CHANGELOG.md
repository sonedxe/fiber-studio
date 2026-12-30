# Changelog

All notable changes to Fiber Studio are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.5.0] - 2026-12-30

First public release: the real hair-curve bake engine, 4K hair presets, atlases,
the Blender 5.1 add-on and the salon showcase renders.

### Added

- **Cycles hair-curve bake engine** (`fiber_engine/render_cycles.py` + `_cycles_worker.py`):
  every strand becomes a native Blender `hair Curves` object rendered by Cycles
  with 2× supersampling. Normal (`Geometry.Normal`), depth (`View Z Depth`),
  color, alpha, flow, root→tip, strand and clump IDs and ray-traced clump-scale
  AO all come from the same render.
- **13 coherent PBR maps** per variant: `color`, `color_cutout`, `alpha`,
  `normal` (16-bit), `depth` (16-bit), `flow`, `tangent`, `root`, `strand_id`,
  `clump_id`, `ao`, `specular`, `translucency`.
- **Selective export**: bake exactly the maps you choose (CLI `--maps`, add-on
  checklist); stale PNGs from previous bakes are removed.
- **4K hair presets**: `hair_lock_wavy` and `hair_lock_straight` bake at
  1024×4096 (240 / 230 fine auburn strands, 5 / 4 clump guides, richer waves);
  new **4096 px (ultra)** size in the add-on.
- **2K atlases** for lashes, brows and hair with `_layout.json` (pixel rects and
  Blender UV rects per cell).
- **Blender 5.1 add-on** with a native recipe list, automatic preview, basic and
  advanced parameters, map checklist, variant and atlas baking, save/discard
  preset, and quick-guide links.
- **Salon showcase**: renders of a hybrid mannequin wig (~24.5k strand fibres +
  braided crown + 4K card maps), lash display, brow palette and serum bottle.
- **Documentation**: quick start, UI guide, technical specification, showcase
  scene notes, annotated map reference, showcase sheets, and the scripts
  `docs/make_reference.py` / `docs/make_showcase.py`.
- **Tests**: engine tests (`tests/test_engine.py`, raster backend, no Blender
  required), Cycles backend tests (`tests/test_cycles.py`) and a headless add-on
  integration test (`tests_blender/test_addon.py`).
- **Packaging**: `dist/fiber_studio-0.5.0.zip` built by `addon/build_zip.py`,
  CI workflow and contribution guidelines.

### Changed

- Baking defaults to **Cycles hair curves**. The analytic CPU rasterizer remains
  for the instant study-card preview, the preview cache and tests
  (`--backend raster` as a fast draft engine).
- Lashes and brows presets are thicker and denser so they read at product scale.
- The add-on locates the repository portably: preferences folder,
  `FIBER_STUDIO_ROOT` environment variable, then its own location.
- English UI, recipe metadata, CLI output and documentation.
- Blender extension manifest declares the MIT license.

### Fixed

- Dotted or broken thin strands at 512 px height (native smooth curves, minimum
  visible radius and 2× supersampling).
- Per-fibre AO speckle (AO is rendered at 1/8 resolution, smoothed with a
  coverage-weighted filter and bilinearly upsampled to clump scale).
- Dark mipmap halos around cards (long color bleed) and white slashes inside the
  AO map (short coverage-aware gap fill).
