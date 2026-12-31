# Changelog

All notable changes to Fiber Studio are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.7.0] - 2026-12-30

Card hair quality, shading and scalability pass toward the Crimson Desert /
Where Winds Meet benchmark.

### Added

- **Fine card presets** (re-baked at 1024×4096): `hair_clump_straight` /
  `hair_clump_wavy` now use 156 / 144 fine strands at 1.35‰ thickness with
  6 / 5 converging sub-clumps, 0.62 / 0.58 lock taper and feathered tips;
  `hair_braid_band` uses 64 fine strands (2.1‰) for a seamless rope-like braid.
- **LOD chain** in `studio/build_card_wig.py` (`--lods`): hidden
  `Card Wig · LOD1` (417 cards, 14,928 tris) and `Card Wig · LOD2`
  (223 cards, 6,240 tris) collections built from the same seed; LOD sheet
  `docs/card-wig-lods.png`.
- **Research & roadmap** `docs/next-gen-hair.md`: how AAA productions groom
  strands → cards, bake strand data, shade with dual-lobe models and scale
  with LODs/impostors; gap table against Crimson Desert / Where Winds Meet and
  the planned dual-lobe shader, atlas/mip-alpha, hairline generator, export
  and optional strand tier.

### Changed

- **Wig LOD0 rebuilt**: 821 cards, 43,496 triangles (was 659 / 33,340) —
  2 base + 3 body + 2 outer + 1 hero + 1 wisp per lower guide, **shingled top
  crown** (root, mid and near-braid rows covering the scalp), 16–18 rows per
  card, 10–13 % bulge, 16 rows/twist braid ribbons.
- **Shading**: roughness range 0.34–0.07 (from 0.36–0.09), coat 0.20,
  stronger hair rim/kicker lights (290 / 170 / 190 W) for visible strand
  sheen; EEVEE scene settings reduce viewport noise (raytracing off, 64 TAA).
- Rebuilt `renders/` and `docs/card-wig-breakdown.png`; results gallery now
  shows the v0.7 card presets.
- Version bumped to 0.7.0.

### Known gaps

- EEVEE dithered alpha still stipples at low samples; Cycles is the reference
  view. Grazing-angle card edges can still read as thin sheets. No atlas
  packing, impostor LOD, export or strand-tier for hero close-ups yet (see
  `docs/next-gen-hair.md`).

## [0.6.0] - 2026-12-30

Card-only showcase rework: the salon wig is now a pure, game-ready hair-card
asset and the strand-curve hybrid render has been removed.

### Added

- **Card wig builder** (`studio/build_card_wig.py`): builds the salon wig from
  baked Fiber Studio maps with no strand curves — 659 cards, 33,340 triangles,
  3 tiling braid ribbons over a 576-vertex core, a dark scalp cap, per-card
  vertex tint and leaf-profile ribbons with outward bulge.
- **Card presets baked at 1024×4096**:
  - `hair_clump_straight` / `hair_clump_wavy`: 66 / 62 bold strands grouped in
    5 / 4 converging sub-clumps with a strong whole-lock taper and feathered tips;
  - `hair_braid_band`: 18-strand vertically tiling band for braids, wraps and
    strand ribbons.
- **Card material** (`FS Cards · <key>`): alpha-tested coverage, card tint ×
  pigment × AO base colour, specular-derived roughness, 16-bit normal map,
  flow/`tangent`-map anisotropy, light coat; optional hair-light boost for the
  salon scene.
- **Breakdown sheet** `docs/card-wig-breakdown.png` (clay + wireframe vs final
  Cycles render of the card wig) and rebuilt salon renders:
  `renders/salon_showcase_main.png`, `salon_showcase_wig.png`,
  `salon_showcase_display.png`.
- Card presets (`hair_clump_straight`, `hair_clump_wavy`, `hair_braid_band`)
  listed in the results gallery (`docs/results.png`, 16 variants).

### Changed

- The salon showcase wig is **100% hair cards**: the 24,564 Cycles strand
  curves from 0.5.0 are no longer built, rendered or required. All visible hair
  in the renders is card geometry (plus the small scalp/bristle core meshes).
- Showcase scene notes rewritten for the card wig; README documents the card
  builder, budgets and limitations.
- Results gallery renamed to `docs/results.png` and updated to 16 variants.
- Version bumped to 0.6.0 (engine, add-on manifest, zip, docs).

### Fixed

- Card roots are narrow and tucked under the braid (leaf width profile), thin
  wisps are alpha-tested so transparent areas no longer pick up sheen, and
  braid/crown seams are covered by the tiling band and scalp cap.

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
