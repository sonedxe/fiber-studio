# Fiber Studio

**Procedural hair cards, lashes, brows and strand hair for Blender — free, open source, built for production.**

Fiber Studio is a self-contained toolchain for creating game-ready hair textures and hair assets:

- a **Python engine** that generates hair strands procedurally (lashes, brows, hair locks) and bakes **13 coherent PBR maps** from a real Cycles render of native Blender hair curves;
- a **Blender 5.x add-on** with a card-based study scene, live parameter sliders, instant CPU previews, selective map export and atlas baking;
- a **100% hair-card salon showcase**: an 821-card wig on a mannequin (43,496 triangles at LOD0, zero strand curves, braided crown, alpha-tested 4K card maps) with built-in **LOD1 (14.9k tris) and LOD2 (6.2k tris)** tiers, lash display, brow palette and serum bottle — plus a **card wig builder** (`studio/build_card_wig.py`) that rebuilds it from Fiber Studio textures.

No paid add-ons, no external services, no subscriptions. Everything runs with Blender and NumPy.

![Fiber Studio showcase](renders/salon_showcase_main.png)

| Wig close-up (cards only) | Product display |
|---|---|
| ![Wig close-up](renders/salon_showcase_wig.png) | ![Lashes, brows and serum](renders/salon_showcase_display.png) |

![Card wig breakdown: clay + wireframe vs final render](docs/card-wig-breakdown.png)

## Highlights

- **Real render, not hand-made normals.** Each strand becomes a native Blender hair curve rendered by Cycles with 2× supersampling. Normal, AO, depth, color, alpha, flow, root-to-tip and IDs all come from the render.
- **13 maps per variant:** `color`, `color_cutout`, `alpha`, `normal` (16-bit), `depth` (16-bit), `flow`, `tangent`, `root`, `strand_id`, `clump_id`, `ao`, `specular`, `translucency`.
- **Selective export:** choose exactly which maps you bake; stale PNGs are cleaned automatically. Manifest per variant/atlas records cell size, stats, generation data and the full recipe.
- **Deterministic:** same recipe + seed ⇒ byte-identical PNGs.
- **Atlas packing:** 2K atlases for lashes, brows and hair with `_layout.json` (pixel rects + UVs) ready for cards.
- **Fast preview vs. final quality:** the add-on’s live card preview uses a fast analytic CPU rasterizer (~0.4 s); final bakes use Cycles hair curves.
- **Game-ready card showcase with LODs:** the salon wig is built only from cards — **821 cards, 43,496 tris (LOD0)**, **417 / 14,928 (LOD1)**, **223 / 6,240 (LOD2)**, 0 strand curves — using five 4K texture sets, leaf-profile ribbons, shingled crown, alpha-tested cards, per-card vertex tint and flow-driven anisotropic highlights. See [Card wig builder](#card-wig-builder-game-ready) and [`docs/next-gen-hair.md`](docs/next-gen-hair.md) for the AAA benchmark research and roadmap.
- **16 ready-made presets** (5 lash, 4 brow, 7 hair) and 3 atlases: 4K locks, fine **card clump presets** (156/144 strands, 6/5 converging sub-clumps, feathered tips), a **tiling braid band** (`hair_braid_band`, 64 strands) and 2K wisps/baby hairs.
- **Blender-native add-on UI:** native preset list, sliders, tooltips, export checklist, collapsible advanced/export/help panels.

## Repository layout

```text
fiber_studio/
├─ fiber_engine/            Pure Python + NumPy engine
│  ├─ lashes.py             Procedural lash strands (upper/lower)
│  ├─ brows.py              Procedural brow strands (band, direction, arch)
│  ├─ locks.py              Procedural hair locks (straight, wavy, wisps, baby hairs)
│  ├─ render_cycles.py      Cycles hair-curve backend (orchestrates Blender worker)
│  ├─ _cycles_worker.py     Blender worker: hair curves, passes, 2× supersampling
│  ├─ raster.py             Fast analytic rasterizer (preview / fallback only)
│  ├─ finalize.py           Shared bleed, encoding and stats
│  ├─ preview.py            Preview sheets and contact strips
│  ├─ bake.py               Variant / atlas orchestration + manifests
│  ├─ pngio.py              8/16-bit PNG writer + header reader (no external deps)
│  ├─ profiles.py           Monotone PCHIP profiles and density sampling
│  ├─ color.py              sRGB ↔ linear helpers
│  └─ cli.py                Command line interface
├─ addon/fiber_studio/      Blender 5.x extension (UI, operators, study card)
├─ presets/                 Recipe JSONs: lashes/, brows/, hair/, atlases/
├─ library/                 Generated outputs (ignored by git — regenerate with CLI)
├─ studio/
│  ├─ fiber_studio.blend    Study scene (preview card, camera, lights, backdrop)
│  ├─ build_studio_blend.py Rebuilds the study .blend
│  └─ build_card_wig.py     Builds the card-only salon wig (cards, braid, cap)
├─ renders/                 Showcase renders (salon demo scene)
├─ docs/                    Guides, specification, map reference images
├─ tests/                   Engine and Cycles backend tests (Python)
├─ tests_blender/           Add-on integration test (headless Blender)
├─ dist/                    Installable extension zip
├─ CHANGELOG.md
├─ CONTRIBUTING.md
└─ LICENSE (MIT)
```

## Requirements

- **Blender 5.1+** (tested with **Blender 5.1.2**, Cycles on CPU). Blender ships with the NumPy used by the engine.
- **Python 3.10+ with NumPy** for the CLI and engine tests (tested with Python 3.14 / NumPy 2.x). The engine tests use the raster backend and do not need Blender.
- **Pillow** only for the documentation image scripts (`docs/make_reference.py`, `docs/make_showcase.py`); the 512 vs 1024 px comparison in `make_reference.py` also bakes with Cycles.
- macOS, Linux or Windows. The engine and add-on use only the standard library plus NumPy.

`library/` is intentionally not tracked: baked textures are generated artifacts. Run the CLI once after cloning to recreate them.

## Install the add-on

1. Build or use the bundled extension: `dist/fiber_studio-0.7.0.zip`.
2. In Blender: **Edit → Preferences → Extensions → Install from Disk…** and choose the zip.
3. In the add-on preferences set the **Fiber Studio folder** to this repository (for example `/path/to/fiber-studio`). The add-on also reads `FIBER_STUDIO_ROOT` from the environment. If you launch the add-on directly from the repository (`addon/fiber_studio` on `sys.path`), it detects the repository root automatically.
4. Open `studio/fiber_studio.blend`. In the 3D Viewport press `N` and open the **Fiber Studio** tab. Use `Numpad 0` for the camera view and `Z → Rendered` to see the card.

The add-on never saves `.blend` files automatically and never modifies character files.

## Quick start

1. Choose the **mode**: **Lashes · Brows · Hair**.
2. Click a **recipe** in the list. It loads immediately and renders a preview on the study card.
3. Adjust **Parameters** (and the collapsible **Advanced** panel). With **Auto preview on change** the card refreshes ~0.35 s after the last change. **Random** next to Seed rolls a new variation.
4. Open **Export / Bake**:
   - choose the **Engine** — **Cycles · Hair Curves** (default, real render) or **Fast (CPU, draft)**;
   - choose **Size** (256 / 512 / 1024 / 2048 / 4096 px height) and tick only the maps you need;
   - **Bake Variant** writes PNGs + previews + manifest to `library/<mode>/<id>/`;
   - **Bake Atlas** packs the presets saved on disk into `library/atlases/<atlas>/`.
5. To keep edits, enter a name and click **Save Preset**; **Discard Changes** reloads the stored preset.

Bake times with Cycles (CPU, 2× supersampling): lashes/brows 512 px ≈ 5–13 s per variant, hair 2048 px ≈ 9–21 s, hair 4096 px ≈ 70 s; 2K atlases ≈ 30–55 s.

## Card wig builder (game-ready)

The salon wig is **not** rendered with strand hair. It is a pure hair-card asset built by [`studio/build_card_wig.py`](studio/build_card_wig.py) from Fiber Studio's baked card presets:

| Metric | Value |
|---|---|
| Cards (LOD0) | **821** (369 straight, 296 wavy, 132 wisps, 21 baby, 3 braid strand ribbons) |
| Triangles | **43,496** LOD0 (hero budget 20k–60k) · **14,928** LOD1 (gameplay, 417 cards) · **6,240** LOD2 (crowd/far, 223 cards) |
| Strand curves in the render | **0** |
| Texture sets | 5 UV-mapped 4K sets: `hair_clump_straight` (156 strands), `hair_clump_wavy` (144), `hair_wisps`, `hair_baby`, `hair_braid_band` (64 tiling strands) |
| Geometry | 3-vertex-wide leaf-profile cards with outward bulge (narrow roots, tapered tips), **shingled crown layers**, 16–18 rows per card, per-card vertex tint, root→tip UVs; braided crown of 3 tiling strand ribbons (16 rows/twist) over a 576-vertex core; dark scalp cap |
| Shading | Alpha-tested coverage (`alpha > 0.38`), per-card tint × AO, specular-derived roughness (0.34→0.07), tangent-space normals, flow/`tangent`-map anisotropy, coat 0.20; game-equivalent masked materials |
| Viewport | EEVEE settings in the scene disable raytracing/noise; dithering still stipples at low samples — use Cycles (Rendered) for final look-dev |

Rebuild it on the salon scene (needs the baked `library/`):

```bash
blender -b studio/salon_showcase.blend --python studio/build_card_wig.py -- --lights --lods --save studio/salon_showcase.blend
# options: --seed 771  --lods  --no-braid  --no-fringe  --no-top  --stats build.json
```

The builder removes every strand curve and old card layer, then generates the guide-flow cards around the mannequin ellipsoid (`HX, HY, HZ`, `RX, RY, RZ` at the top of the script — change them or the guide functions for another head). `--lods` adds hidden `Card Wig · LOD1` / `Card Wig · LOD2` collections driven by the same seed, so LOD switches keep the silhouette and flow. Earlier 0.5.0 showcase renders used 24,564 Cycles hair curves; 0.6.0 replaced them with cards and 0.7.0 refines strands, crown shingling, shading and LODs. See [`docs/showcase-scene.md`](docs/showcase-scene.md) for the layer breakdown and shader notes, [`docs/card-wig-lods.png`](docs/card-wig-lods.png) for the LOD chain, and [`docs/next-gen-hair.md`](docs/next-gen-hair.md) for the AAA benchmark research and roadmap.

![Card wig LOD chain](docs/card-wig-lods.png)

## Command line

From the repository root:

```bash
python3 -m fiber_engine.cli list-presets
python3 -m fiber_engine.cli bake lash_upper_natural --height 512
python3 -m fiber_engine.cli bake hair_lock_wavy --height 4096 --maps basic
python3 -m fiber_engine.cli bake-all --mode all              # all 16 recipes (Cycles)
python3 -m fiber_engine.cli bake-atlas lashes_atlas_2k
python3 -m fiber_engine.cli bake-atlas hair_atlas_2k --scale 0.5   # -> hair_atlas_2k_1024x1024
python3 -m fiber_engine.cli previews                          # fast 256 px preview cache (raster)
python3 -m fiber_engine.cli build-all --mode all              # variants + atlases + previews
python3 -m fiber_engine.cli bake brow_soft --backend raster   # fast draft engine (no Blender needed)
```

- `--backend cycles` (default) requires Blender. The CLI locates it via `FIBER_BLENDER`, `PATH` or platform defaults (on macOS `/Applications/Blender.app/Contents/MacOS/Blender`).
- `--maps` accepts a comma-separated list (`color,alpha,normal`), `basic` or `all`.
- `--backend raster` uses the analytic CPU rasterizer and does not need Blender (draft/tests only).
- The add-on passes its own Blender binary path (`bpy.app.binary_path`) to the worker.

## How the Cycles bake works

For each cell (one variant or one atlas cell) `render_cycles.py` freezes the generated `StrandSet` and launches:

```text
blender -b --factory-startup -P fiber_engine/_cycles_worker.py -- job.json
```

The worker:

1. Builds a native **`hair Curves`** object: one curve per strand with per-point radius (minimum visible radius avoids broken tips).
2. Adds point attributes `Col` (linear root→tip color), `Flow` (XY tangent), `Clump`.
3. Renders with an **orthographic camera** aligned to the card plane at **2× the target resolution** (`render_scale = 2`) using Cycles (`cycles_curves.shape = 'THICK'`):
   - **normal** — `Geometry.Normal` of the hair curves, encoded `0.5 + 0.5·n` (OpenGL +Y);
   - **color** — emission with the root→tip attribute (linear, converted to sRGB later);
   - **flow** — emission of the `Flow` attribute;
   - **pack** — R = `Hair Info → Intercept` (root→tip), G = `Hair Info → Random` (strand ID), B = `Clump` attribute;
   - **depth** — `Camera Data → View Z Depth` normalized so 0.5 is the card plane;
   - **ao** — `ShaderNodeAmbientOcclusion` ray-traced in Cycles, rendered at **1/8 resolution** (averaging occlusion across fibers), smoothed with a coverage-weighted box filter and bilinearly upsampled: smooth clump-scale AO with no per-fiber speckle.
4. Reads the 16-bit PNG passes back, box-downsamples 2× with coverage weighting, and returns float maps.
5. The main process applies AO contrast, derives `specular` and `translucency` masks, runs the shared finalization (normal renormalization, sRGB, cutout alpha, color bleed 18 px at 512 high, data bleed 1–3 px, PNG encoding 8/16-bit).

The output is fully deterministic (fixed Cycles seed, CPU rendering).

The **raster** backend keeps a pure NumPy analytic rasterizer for the instant preview card, the preview cache and unit tests. It is not used for final production bakes.

See [`docs/spec.md`](docs/spec.md) for the complete map specification, bleed rules, recipe parameters, manifests and performance notes.

## Maps

| Map | Format | Purpose |
|---|---|---|
| `color` | RGBA 8 sRGB | Albedo + soft coverage alpha; RGB bled and filled to avoid dark mipmap halos |
| `color_cutout` | RGBA 8 sRGB | Same RGB with hardened alpha (`smoothstep(0.10, 0.50, alpha)`) for alpha-test/clip pipelines |
| `alpha` | Gray 8 | Soft coverage mask (not dilated) |
| `normal` | RGB 16 | Tangent-space normal, OpenGL (+Y), from the Cycles hair-curve render. Neutral background (0.5, 0.5, 1.0) |
| `depth` | Gray 16 | Normalized View Z Depth: 0.5 = card plane, brighter = toward camera |
| `flow` | RGB 8 | Strand XY direction: R = 0.5 + 0.5·tx, G = 0.5 + 0.5·ty, B = 1 |
| `tangent` | RGB 8 | Strand direction vector: 0.5 + 0.5·(tx, ty, 0) |
| `root` | Gray 8 | Root (0) → tip (1) gradient (`Hair Info → Intercept`) |
| `strand_id` | Gray 8 | Random per-strand value (`Hair Info → Random`) |
| `clump_id` | Gray 8 | Random per-clump value (`Clump` attribute) |
| `ao` | Gray 8 | Ray-traced clump-scale ambient occlusion (1 = open, smooth, gap-filled) |
| `specular` | Gray 8 | Specular mask derived from rendered normal/AO/root/ID (tube highlight, stronger near root) |
| `translucency` | Gray 8 | Translucency approximation: smoothed coverage density |

Detailed map gallery and normal-map explanations: [`docs/quickstart.md`](docs/quickstart.md) and [`docs/map-reference.png`](docs/map-reference.png).

## Tests

```bash
python3 tests/test_engine.py       # engine, PNG, raster preview, baking, atlases (no Blender needed)
python3 tests/test_cycles.py       # Cycles hair-curve backend (needs Blender; skipped if missing)
blender -b --factory-startup --python tests_blender/test_addon.py   # add-on integration (Blender 5.1+)
```

All tests clean up after themselves (temporary presets, bakes, atlases and preview caches). `tests_blender/test_addon.py` opens `studio/fiber_studio.blend` headless, never saves it and never modifies character files. CI runs the engine tests and preset validation on Linux without Blender.

## Rebuilding documentation images and the study scene

```bash
python3 docs/make_reference.py          # map reference, normal zoom, 512 vs 1024 comparison (needs Pillow; Cycles for the comparison bake)
python3 docs/make_showcase.py           # 16-variant gallery + map detail sheet (needs Pillow + baked library/)
blender -b --factory-startup --python studio/build_studio_blend.py
blender -b studio/salon_showcase.blend --python studio/build_card_wig.py -- --lights --save studio/salon_showcase.blend
python3 addon/build_zip.py              # builds dist/fiber_studio-<version>.zip
blender --command extension validate dist/fiber_studio-0.7.0.zip
# optional: bake a 4096 px card preset used by the builder
python3 -m fiber_engine.cli bake hair_clump_wavy --height 4096
```

## Showcase scene

`renders/` contains renders of a salon display built inside Blender: a card-only wavy wig on a mannequin (821 cards, 43,496 triangles at LOD0, LOD1/LOD2 collections in the `.blend`, zero curves, braided crown, 4K card maps), a cream lash display with three lash strips, a blush brow palette with three brows, a serum bottle, walnut counter, marble slab and brass-rimmed mirror. See [`docs/showcase-scene.md`](docs/showcase-scene.md) for the asset breakdown, builder details, material wiring and cameras.

The demo `.blend` itself is not tracked because it references the generated `library/` textures; all source assets (recipes, add-on, engine, card wig builder, studio scene builder) are in this repository. Rebuild the baked library once with `build-all` (it bakes all 16 presets at the cell height stored in each recipe — including the three 4096 px card presets — plus the three 2K atlases), then run the card wig builder. `library/`, `studio/salon_showcase.blend` and third-party reference images under `docs/referencias/` are listed in `.gitignore`.

## Versioning

Fiber Studio uses semantic versioning. Current version: **0.7.0**. See [`CHANGELOG.md`](CHANGELOG.md). Releases are tagged `vX.Y.Z`; each tag has an installable extension zip.

## Limitations and roadmap

- The card wig builder is tuned to the salon mannequin’s head ellipsoid and one groom; it is a reference implementation for building card hair from Fiber Studio textures, not yet a general-purpose groom editor for arbitrary heads.
- The card wig ships card LOD0/LOD1/LOD2; impostors, glTF/FBX/engine export and texture packing are not automated yet. The braided crown uses three tiling strand ribbons (cards) over a dark core, not a full braided-card mesh.
- EEVEE viewport uses dithered alpha, which stipples at low samples; the scene disables EEVEE raytracing and raises TAA samples, but Cycles (Rendered) remains the reference look-dev view.
- Grazing-angle card edges can still read as thin sheets and the crown lacks individual stray fibres; the dual-lobe hair shader, atlas/mip-alpha pipeline and optional strand tier for hero close-ups are planned in [`docs/next-gen-hair.md`](docs/next-gen-hair.md).
- `specular` and `translucency` are derived masks, not physical render passes.

## License

[MIT](LICENSE) © 2026 Edson Gutierrez.
