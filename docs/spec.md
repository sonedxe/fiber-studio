# Fiber Studio · Technical Specification (v0.7.0)

## 1. Coordinate space

Each **cell** (one variant or one atlas cell) is designed in *card space*:

| Axis | Meaning | Normalized range |
|---|---|---|
| **X** | Card width, to the right (`+X` = toward the temple for lashes / toward the tail for brows) | `0 .. A` (H units), where `A = cell width / height` |
| **Y** | Along the strand: **root at the bottom (0) → tip at the top (1)** | `0 .. 1` |
| **Z** | Depth: `0.5` = card plane, `>0.5` toward the camera | `0 .. 1` |

- Recipes use **H units** = cell height. All lengths, thicknesses and amplitudes are fractions of H.
- PNG files (top-left origin): roots are at the **bottom**, tips at the **top**; X grows to the right.
- Blender UV: `u` grows right, `v` grows up. `_layout.json` stores `rect_px` (top-left, PNG) and `uv = [u0, v0, u1, v1]` with `v` up.
- Recipes are **directional**; mirror the card/UV for the opposite side.

Cell formats:

| Mode | `kind` | `cell.aspect` | Canonical cell | Notes |
|---|---|---|---|---|
| Lashes | `lash_upper` | 4.0 | 2048×512 | upper lash row |
| Lashes | `lash_lower` | 2.0 | 1024×512 | lower lash row |
| Brows | `brow` | 4.0 | 2048×512 | brow strip |
| Hair | `hair_lock` | 0.25 | 512×2048 (wavy/straight presets now 1024×4096) | hair lock / wisps / baby hairs |

## 2. Generated maps

All maps come from the same Cycles render of the hair curves (coherent with each other). File: `<id>_<suffix>.png`. Map selection is configurable (`selected_maps` / add-on checklist / CLI `--maps`). Baking removes previous PNGs of that variant/atlas (`clean_stale`) so a folder always reflects the last bake. `specular` and `translucency` are masks derived from the rendered maps.

| Suffix | Bits / channels | Space | Background / default | Content |
|---|---|---|---|---|
| `color` | RGBA 8 | sRGB | RGB = fallback color (root/tip mix), A = 0 | Albedo + soft coverage alpha. RGB dilated and filled |
| `color_cutout` | RGBA 8 | sRGB | same | Same RGB; alpha = `smoothstep(lo, hi, alpha)` (default 0.10→0.50) for alpha-test |
| `alpha` | Gray 8 | Linear | 0 | Soft coverage. **Not dilated** |
| `normal` | RGB 16 | Linear | (0.5, 0.5, 1.0) | Tangent-space **OpenGL (+Y)** normal from Cycles `Geometry.Normal` of the hair curves (2× supersampled), camera space = card space, renormalized per pixel after downsample. Preview engine uses an analytic profile |
| `depth` | Gray 16 | Linear | 0.5 | Cycles `View Z Depth`: `0.5 + z_geom/(H·z_depth)` with `z_depth = 0.05`; 0.5 = card plane, >0.5 toward camera |
| `flow` | RGB 8 | Linear | (0.5, 0.5, 1.0) | `R = 0.5 + 0.5·tx`, `G = 0.5 + 0.5·ty`, `B = 1` (x right, y root→tip). Curve `Flow` attribute pass |
| `tangent` | RGB 8 | Linear | (0.5, 0.5, 0.5) | `0.5 + 0.5·(tx, ty, 0)` derived from the same flow |
| `root` | Gray 8 | Linear | 0 | Root→tip gradient: `Hair Info → Intercept` (0 root, 1 tip) |
| `strand_id` | Gray 8 | Linear | 0.5 | Random per strand: `Hair Info → Random` |
| `clump_id` | Gray 8 | Linear | 0.5 | Random per clump/group (`Clump` attribute); in brows each hair is its own group |
| `ao` | Gray 8 | Linear | 1.0 | Ray-traced clump-scale AO: `ShaderNodeAmbientOcclusion` (16 node rays × 64 camera samples, distance `0.03·H`) rendered at **1/8 resolution**, smoothed with a coverage-weighted box filter (`ao_blur_px = 2`, 2 passes), bilinearly upsampled; contrast `ao = clip(1 − 1.20·(1 − ao_raw), 0.35, 1)`; gap-filled up to `1.2 % H` so soft shadows read continuously |
| `specular` | Gray 8 | Linear | 0 | Derived mask: `0.62·(0.28 + 0.72·nz)·(1−0.38·root)·(0.72+0.56·id)·(0.55+0.45·ao)` using the rendered normal/AO/root/ID |
| `translucency` | Gray 8 | Linear | 0 | Derived mask: `clip(density · 0.92, 0, 1)` with density = blurred rendered alpha (radius ≈ 2.2 % H) |

### 2.0 Render engines

Baking (`bake_variant`, `bake_atlas`, add-on buttons, CLI) defaults to **`backend="cycles"`**; `backend="raster"` is for drafts/tests. The study preview card and `library/.cache/preview/` always use `raster` (fast, 256 px).

**Cycles hair-curves engine (real bake).** `render_cycles.py` freezes the `StrandSet` into an `.npz` and launches `blender -b --factory-startup -P _cycles_worker.py -- job.json` in a separate process (the same Blender binary when invoked from the add-on: `bpy.app.binary_path`). The worker:

1. Builds a native **`hair Curves`** object (`bpy.data.hair_curves.new`): one curve per strand with `S` points, positions in render pixels (`x·Hr`, `y·Hr`, `z = (z−0.5)·Hr·z_depth`), `radius = radius·Hr·fade^0.35` with a **minimum visible radius** `min_radius_px = 0.35 px` of the final cell (tips/roots do not collapse to zero). `cycles_curves.shape = 'THICK'`, `subdivisions = 2`.
2. Point attributes: `Col` (linear root→tip color using `t^color_pow`), `Flow` (normalized XY tangent `0.5+0.5·(tx,ty)`) and `Clump`.
3. Scene: **orthographic camera** at `(Wr/2, Hr/2, 2000)` looking down −Z with `ortho_scale = max(Wr, Hr)` → camera space = card space (X right, Y up, Z toward camera; +Y = OpenGL). `film_transparent = True`, `view_transform = Raw`, RGBA 16-bit PNG, fixed `cycles.seed = 0` (deterministic on CPU).
4. **2× supersampling**: render at `Wr×Hr = (W·2)×(H·2)` and reduce in the worker with a 2×2 box filter **weighted by coverage** (premultiplied RGB; straight color = sum rgb·α / sum α). `render_scale` configurable (default 2).
5. Renders passes with Cycles (16 samples/pixel per emission pass at 2× = 64 effective samples per final pixel):
   - **normal**: `Geometry.Normal` of the curve → `0.5 + 0.5·n` (emission);
   - **color**: `Col` attribute → emission (linear; the main process converts to sRGB);
   - **flow**: `Flow` attribute → emission;
   - **pack**: `R = Hair Info → Intercept`, `G = Hair Info → Random`, `B = Clump` attribute → Combine Color → emission;
   - **depth**: `Camera Data → View Z Depth` → `0.5 + (cam_z − viewZ)/(Hr·z_depth)` clamped;
   - **ao**: `ShaderNodeAmbientOcclusion` (16 rays/node, distance `0.03·H`), 64 camera samples, rendered at **1/8 resolution** (`ao_div = 8`). Low resolution averages occlusion across many fibers → clump-scale AO. The worker applies a coverage-weighted box blur (`ao_blur_px = 2`, 2 passes: `box(rgb·α)/box(α)`), filling gaps from neighbours, then bilinearly upsamples to the final size. Result: continuous shading without fiber speckle (~0.1–0.5 s).
6. Writes `passes.npz` at final resolution; the main process applies AO contrast, derives `specular`/`translucency`, and builds the 13 maps with `finalize.py` (normal renormalization, linear→sRGB, cutout, bleed, 8/16-bit PNG).

**Raster engine (fast, preview/draft only).** `raster.py` draws strands as 2D ribbons with its own g-buffer (2×2 supersampling) and computes normals/AO/specular analytically. Used for the study card, the 256 px preview cache and unit tests; needs no Blender.

### 2.1 Normal map verification

Measured on baked Cycles-curve variants (v0.5.0):

- `|n| = 1.0000` on all covered pixels after renormalization (16-bit rounding); `nz > 0`; `nz → 1` along the tube centre; `nx` sweeps −1..+1 across the tube.
- Symmetric lateral component: `lash_upper_natural` 43.9 % with `nx < −0.1` and 43.8 % with `nx > +0.1` (`nz` mean 0.848); `brow_natural` 36.6 % / 36.6 % (`nz` 0.898); `hair_lock_straight` 43.2 % / 44.8 % (`nz` 0.876).
- Exactly neutral background `(0.5, 0.5, 1.0)` beyond the short data margin.
- The normal silhouette matches the `alpha` silhouette of the same render; antialiasing comes from curve rendering + 2× supersampling (no profile formulas in the main path).
- Agreement with the preview rasterizer (same geometry, `lash_upper_wispy` 1024×256): alpha correlation 0.966, mean color difference 0.028.
- Clump-scale AO without speckles: `lash_upper_natural` mean 0.892 (min 0.765); `brow_natural` 0.738 (min 0.631); `hair_lock_straight` 0.537 (min 0.424); standard deviation 0.048–0.063; 0 isolated dark pixels.
- Determinism: two consecutive renders with the same seed produce identical PNGs (including AO).
- On thin strands (2–5 px at 512 height) the PNG looks like fine pink/green lines; that is the real tube profile. At 1024 px the continuous pink→blue→green gradient appears (see `docs/normal-512-vs-1024.png`).

### 2.2 Bleed — two levels

- **Color (`color`, `color_cutout`)**: long nearest-neighbour dilation to `bleed_px = max(1, round(bleed_h · height))` (default `bleed_h = 0.035`; hair 0.03) → 18 px at 512, 36 px at 1024. Never black under alpha 0: filled with the lock’s fallback color. Avoids dark halos in mipmaps.
- **Data maps (`normal`, `flow`, `tangent`, `depth`, `root`, `strand_id`, `clump_id`, `ao`, `specular`, `translucency`)**: minimal dilation `data_bleed_px = max(1, round(data_bleed_h · height))` with `data_bleed_h = 0.0015` → 1 px at 512, 2 px at 1024, 3 px at 2048. Covers the immediate silhouette edge for bilinear filtering; beyond it values return to neutral.
- **AO**: in addition to the short bleed, nearest-neighbour gap filling up to `max(2·data_bleed_px, 1.2 % of H)` (e.g. ≈24 px at 2048 high) so the soft map has no white slashes inside a lock; outside that range it stays 1.0.
- Neutral values: `normal` (0.5, 0.5, 1.0), `flow` (0.5, 0.5, 1.0), `tangent` (0.5, 0.5, 0.5), `depth` 0.5, `root` 0, IDs 0.5, `ao` 1, `specular` 0, `translucency` 0.
- `alpha` is not dilated.
- `manifest.stats` includes `bleed_px`, `data_bleed_px`, `backend`, `samples`, `ao_samples`, `ao_div`, `ao_blur_px`, `render_scale`, `render_size`, `worker_timings`, etc.

### 2.3 Antialiasing

- **Cycles + curves**: native smooth curves (`THICK`, subdivisions 2) plus **2× supersampling** (render at 2× and coverage-weighted box reduce) with 16 samples/pixel per emission pass (64 effective samples per final pixel). Coverage alpha comes from the real Cycles alpha channel with `film_transparent`. Cost scales with rendered area (≈4× per 2× resolution).
- **Raster (preview only)**: rasterization at `height · supersample` (2×2) with linear coverage; `supersample=1` for the 256 px cache.
- Rule: bake 1024+ height for close-ups. With curves and 2× supersampling, strands are no longer dotted or broken at 512.

## 3. Recipes (`fiber_studio.recipe/1`)

JSON file in `presets/<lashes|brows|hair>/<id>.json`.

```jsonc
{
  "schema": "fiber_studio.recipe/1",
  "id": "lash_upper_natural",
  "kind": "lash_upper",              // lash_upper | lash_lower | brow | hair_lock
  "label": "Upper · Natural",
  "description": "…",
  "seed": 1101,                      // deterministic
  "cell": { "aspect": 4.0, "height": 512 },
  "bake": { "backend": "cycles", "render_scale": 2, "samples": 16,
            "ao_samples": 64, "ao_node_samples": 16, "ao_dist_h": 0.03, "ao_div": 8,
            "ao_blur_px": 2.0, "min_radius_px": 0.35, "data_bleed_h": 0.0015,
            "bleed_h": 0.035, "cutout": [0.10, 0.50] },
  // All "bake" keys are optional (defaults shown above).
  // "supersample" and "backend": "raster" only apply to the fast preview/draft engine.
  "shape": { /* see 3.1–3.3 */ },
  "color": { "root": "#150e0b", "tip": "#33221b", "t_pow": 1.1,
             "value_variation": 0.16, "hue_variation": 0.05 }
}
```

Profiles (`*_profile`, `density`, `root_line`): lists `[[x, y], …]` with increasing `x`, interpolated with monotone PCHIP. `density` is sampled by CDF.

### 3.1 Lashes (`lash_upper`, `lash_lower`)

| Key | Default | Unit | Description |
|---|---|---|---|
| `count` | 150 | int | Main strands |
| `x_start`, `x_end` | 0.02, 0.86 | width fraction | Root zone (leaves room for the outer fan) |
| `density` | — | profile | Root density across the strip |
| `root_y`, `root_line`, `root_jitter_y` | 0.035, `[[0,0],[1,0]]`, 0.006 | H | Root line (arc) and vertical jitter |
| `length`, `length_profile`, `length_random` | 0.80, —, 0.15 | H / profile / ± | Maximum length, profile across width, per-strand variation |
| `lean_profile`, `lean_jitter_deg` | —, 6 | ° | Base angle from +Y toward +X (fan) and scatter |
| `curl_deg`, `curl_profile`, `curl_pow`, `curl_random` | 26, —, 1.45, 0.22 | ° / profile / — / ± | Progressive curl `θ(t)=lean+curl·t^curl_pow` |
| `wave_amp`, `wave_cycles` | 0.004, 0.55 | H, cycles | Waviness perpendicular to the base direction |
| `clump_size`, `clump_strength`, `clump_pow` | 4, 0.34, 1.65 | int, 0–1, — | Consecutive strands converge toward their guide |
| `root_thickness`, `tip_ratio`, `taper_pow`, `thickness_random` | 0.0105, 0.14, 1.45, 0.16 | H (diameter), 0–1, —, ± | Thickness: `d(t)=d_root·(tip_ratio+(1−tip_ratio)(1−t)^p)` |
| `root_fade`, `tip_fade`, `opacity` | 0.055, 0.015, 1.0 | t fraction, 0–1 | Alpha rises 0→1 over `root_fade`, falls to 0 over `tip_fade` |
| `depth_spread`, `depth_slope` | 0.26, 0.05 | — | Z spread across strands and slope along the strand |
| `strays`, `stray_length`, `stray_thickness`, `stray_jitter_deg` | 10, 0.32, 0.55, 12 | int, fraction, fraction, ° | Fine short stray hairs |
| `points` | 28 | int | Points per polyline |

Preset overrides (v0.5.0) increase thickness for product readability: `lash_upper_natural` root_thickness 0.0165 / tip_ratio 0.22; `lash_upper_dense` 0.0170 / 0.22; `lash_upper_wispy` 0.0125 / 0.16; `lash_lower_natural` 0.0125 / 0.20; `lash_lower_sparse` 0.0100 / 0.16.

### 3.2 Brows (`brow`)

| Key | Default | Unit | Description |
|---|---|---|---|
| `count` | 760 | int | Main hairs |
| `x_start`, `x_end`, `density` | 0.05, 0.95, profile | width fraction | Root zone (inner → tail) |
| `center_profile` | `[[0,0.34],[0.25,0.40],[0.55,0.455],[0.72,0.455],[0.9,0.40],[1,0.36]]` | H | Centre line of the brow band |
| `half_profile` | `[[0,0.070],[0.18,0.075],[0.45,0.058],[0.72,0.042],[0.9,0.024],[1,0.008]]` | H | Band half-thickness |
| `band_scale`, `arch` | 1.0, 0.0 | —, H | Band thickness scale and extra arch bump (centred near p≈0.6) |
| `flow_in_deg`, `flow_out_deg` | 78, 14 | ° from +X | Hair direction at inner end and tail |
| `comb_deg` | 20 | ° | Tilt of upper/lower hairs toward the centre (`θx = flow(p) − comb·v`, v∈[−1,1]) |
| `length`, `length_profile`, `length_random` | 0.16, —, 0.25 | H / profile / ± | Hair length (short, shorter toward the tail) |
| `lean_jitter_deg`, `curl_deg`, `curl_profile`, `curl_pow`, `curl_random` | 9, 16, —, 1.35, 0.35 | ° / — / ± | Scatter and hair curvature |
| `wave_amp`, `wave_cycles` | 0.003, 0.5 | H, cycles | Slight waviness |
| `root_thickness`, `tip_ratio`, `taper_pow`, `thickness_random` | 0.0050, 0.25, 1.2, 0.30 | — | Thickness and taper |
| `root_fade`, `tip_fade`, `opacity` | 0.08, 0.10, 1.0 | — | Alpha |
| `depth_spread`, `depth_slope` | 0.30, 0.03 | — | Depth |
| `strays`, `stray_length`, `stray_thickness`, `stray_jitter_deg` | 18, 0.70, 0.60, 14 | — | Long stray hairs (biased toward the upper edge) |
| `points` | 12 | int | Points per hair |

Preset thickness overrides (v0.5.0): `brow_natural` 0.0082 / tip_ratio 0.34; `brow_dense` 0.0088 / 0.34; `brow_soft` 0.0068 / 0.32; `brow_straight` 0.0082 / 0.34.

### 3.3 Hair (`hair_lock`)

| Key | Default | Unit | Description |
|---|---|---|---|
| `count` | 175 | int | Strands in the lock |
| `x_start`, `x_end`, `density` | 0.04, 0.96, profile | width fraction | Root distribution (leave margins for waves and strays) |
| `root_y`, `root_line`, `root_jitter_y` | 0.014, —, 0.007 | H | Root line and jitter |
| `length`, `length_profile`, `length_random` | 0.94, —, 0.12 | H / profile / ± | Lock length |
| `lean_profile`, `lean_jitter_deg` | —, 3.5 | ° | Lean across the lock and scatter |
| `curl_deg`, `curl_profile`, `curl_pow`, `curl_random` | 0.0, —, —, 0.25 | ° / — / ± | Curl |
| `wave_amp`, `wave_cycles`, `wave_phase_base`, `wave_phase_jitter`, `wave_amp_random`, `wave_cycles_random` | 0.006, 0.35, 0.7, π, 0.25, 0.12 | H, cycles, rad, rad, ±, ± | Coherent wave and per-strand variation |
| `clump_count`, `clump_strength`, `clump_pow` | 3, 0.35, 1.5 | int, 0–1, — | Guide locks strands converge to |
| `lock_taper`, `lock_taper_pow` | 0.45, 1.4 | 0–1, — | Whole-lock taper toward the tip: `x' = xc + (x−xc)·(1 − taper·t^p)` |
| `root_thickness`, `tip_ratio`, `taper_pow`, `thickness_random` | 0.0085, 0.30, 1.15, 0.22 | H, 0–1, —, ± | Strand thickness |
| `root_fade`, `tip_fade`, `opacity` | 0.015, 0.04, 1.0 | — | Alpha |
| `depth_spread`, `depth_slope` | 0.34, 0.04 | — | Depth |
| `strays`, `stray_length`, `stray_thickness`, `stray_wave_mul`, `stray_jitter_deg` | 12, 0.90, 0.55, 1.7, 6.0 | — | Loose flyaway strands |
| `points` | 32 | int | Points per strand |

Hair preset overrides (v0.5.0): `hair_lock_wavy` and `hair_lock_straight` use `cell.height = 4096`, auburn colors (`#24110b` → `#75371f`), `root_thickness = 0.00105`, `count = 240 / 230`, `clump_count = 5 / 4`, `points = 40`, richer waves; `hair_wisps` and `hair_baby` use the same palette and finer strands at 512×2048.

Card presets (v0.7.0, 1024×4096):

- `hair_clump_straight` / `hair_clump_wavy`: 156 / 144 fine strands (`root_thickness = 0.00135`), 6 / 5 converging sub-clumps (`clump_strength = 0.48`, `clump_pow = 1.5`), strong whole-lock taper (`lock_taper = 0.62 / 0.58`, power 1.85 / 1.80), `length = 0.93` with `length_random = 0.18` and edge-shorter length profile for feathered tips, `tip_ratio = 0.22`, 12 strays; wave `amp 0.006` (0.65 cycles, jitter 0.30) / `amp 0.015` (1.08 cycles, jitter 0.32); `root_fade = 0.012`, `tip_fade = 0.06`.
- `hair_braid_band`: 64 strands (`root_thickness = 0.0021`), no taper, no root/tip fade, integer wave cycles (2.0, no phase jitter) so the full texture tiles vertically along a strand ribbon.

## 4. Atlas (`fiber_studio.atlas/1`)

```jsonc
{
  "schema": "fiber_studio.atlas/1",
  "name": "lashes_atlas_2k",
  "label": "Lashes · 2K Atlas",
  "mode": "lashes",
  "resolution": [2048, 2048],
  "cells": [
    { "recipe": "lash_upper_natural", "rect_px": [0, 0, 2048, 512] },
    { "recipe": "lash_upper_dense", "rect_px": [0, 512, 2048, 512] },
    { "recipe": "lash_upper_wispy", "rect_px": [0, 1024, 2048, 512] },
    { "recipe": "lash_lower_natural", "rect_px": [0, 1536, 1024, 512] },
    { "recipe": "lash_lower_sparse", "rect_px": [1024, 1536, 1024, 512] }
  ]
}
```

- `rect_px = [x, y, w, h]`, top-left origin. Each cell bakes with its real aspect `w/h` (strands are generated for that aspect).
- Output in `library/atlases/<out_name>/`: `<out_name>_<suffix>.png` (selected maps only), `<out_name>_preview.png`, `<out_name>_layout.json`, `manifest.json`.
- `out_name = name` when `scale = 1`; otherwise `name_<W>x<H>` (e.g. `lashes_atlas_2k_1024x1024`).
- `_layout.json`: `resolution`, `uv_convention`, `cells[]` with `recipe`, `kind`, `label`, `rect_px`, `uv [u0,v0,u1,v1]` (v up), `aspect`, stats and generation data.
- Atlas backgrounds: color RGBA → alpha 0 and RGB = cell fallback color inside its rect; `normal` neutral (0.5, 0.5, 1); `depth` 0.5; `flow` (0.5, 0.5, 1); `tangent` (0.5, 0.5, 0.5); `ao` 1; IDs 0.5; others 0.
- Shipped atlases: `lashes_atlas_2k`, `brows_atlas_2k`, `hair_atlas_2k` (2048×2048; hair: four 512×2048 columns).

## 5. Manifests and cache

- **Variant** (`library/<mode>/<id>/manifest.json`): `schema`, `engine_version`, `backend` (`cycles` or `raster`), `id`, `kind`, `family`, `label`, `cell`, `maps` (baked maps with descriptions and bit depth), `previews`, `stats` (backend, coverage, alpha bbox, bleed px, data_bleed_px, samples, worker timings, cutout…), `generation`, full `recipe`.
- **Atlas**: `manifest.json` (with `backend`) + `<name>_layout.json`; each cell stores its own `stats` and `generation`.
- **Preview cache**: `library/.cache/preview/<id>/` (256 px high, `raster` engine: color/alpha/normal maps + previews). Internal to the study; not for production.

## 6. Performance (indicative, current test machine)

| Configuration (v0.5, hair curves + Cycles) | Time | Notes |
|---|---|---|
| Preview 256 px high (CPU raster, ss=1) | ~0.4–0.9 s | study card / preview cache |
| Cycles bake lash 512 px high (2048×512 → render 4096×1024) | ~4–13 s | 16 spp emission passes + AO ≈0.1 s |
| Cycles bake brow 512 px high (2048×512) | ~7–9 s | 574–940 curves |
| Cycles bake hair 2048 px high (512×2048 → render 1024×4096) | ~9–21 s | dense locks ≈18–20 s |
| Cycles bake hair 4096 px high (1024×4096 → render 2048×8192) | ~70 s | wavy/straight default presets |
| 2K atlas (Cycles) | lashes ≈40 s · brows ≈32 s · hair ≈50 s | sequential cells |
| `build-all` (16 variants + 3 atlases + raster preview cache) | ≈8–10 min with 4K hair/card presets | Cycles |
| Raster engine (draft/preview): lash 512 ss=2 / hair 2048 ss=2 | ~1.2–1.8 s / ~2.7–4.2 s | not for production |
| Tests: `test_engine.py` (~4.5 s, raster) + `test_cycles.py` (~8 s, Cycles) | ~13 s | `test_cycles.py` skips if Blender is missing |
| Card wig build (LOD0 821 cards / 43,496 tris + LOD1 14,928 + LOD2 6,240, geometry only) | < 1 s | `studio/build_card_wig.py --lods`; sweeps cards on the baked presets |

`bake_height` in the add-on: 256 / 512 / 1024 / 2048 / 4096. In Cycles the cost is driven by rendered area at 2× and 16 samples per emission pass; the low-resolution AO pass is negligible.

## 7. Card wig builder (v0.7.0)

`studio/build_card_wig.py` builds the salon showcase wig as a pure hair-card asset (no curves):

- **Budget (LOD0)**: 821 cards, 43,496 triangles, 0 strand curves — 369 straight, 296 wavy, 132 wisps, 21 baby cards, 3 braided-crown ribbon cards, plus a 576-vertex braid core and a 2,872-tri dark scalp cap.
- **LODs** (`--lods`, same seed): LOD1 = 417 cards / 14,928 tris; LOD2 = 223 cards / 6,240 tris. Each LOD reduces base/body/outer counts, rows, shingle rows, fringe/framing/tendrils/baby/flyaways, braid rows per twist and cap/core resolution.
- **Guide flow**: 44 lower-hair guides around the head (`phi` 0.56 … 2π−0.56), 26 top-sweep guides from a centre parting to the braid, fringe and face-framing guides; the mannequin frame is `HX, HY, HZ = −0.30, 0.03, 1.17`, radii `0.078, 0.093, 0.116`, braid ring at `ZC = HZ + 0.074`.
- **Card ribbon**: 3 vertices across (left, centre bulged 10–13 % of width outward, right), 16–18 rows on lower hair (9–14 on crown/fringe), leaf width profile `0.40 + 0.60·smoothstep(0, 0.32, q)·(1 − 0.36·smoothstep(0.60, 1, q))`, root→tip UVs (u 0.04–0.96, v 0.02–0.985) and a per-card `tint` vertex colour.
- **Layers**: base (2 cards/guide), body (3), outer (2), hero clump (1), thin wisp accent (1), shingled top sweep (root + mid + near-braid rows: 4 + 4 + 3 cards/guide), fringe (14/side), inner face-framing (5/side), face-framing tendrils (14), baby hairs (32), flyaways (34), braid (3 tiling ribbon cards along 15-twist helical ropes at 16 rows/twist + 18 wispy flyaways).
- **Material** (`FS Cards · <key>`): base colour = `color` × card `tint` × pigment `(0.70, 1.00, 1.06)` × AO remapped to 0.18–1.0; alpha = `alpha > 0.38` (masked alpha-test); roughness 0.34–0.07 from `specular`; normal map strength 0.80; tangent = UV tangent frame combined with the decoded `tangent` map; Anisotropic 0.93, Coat 0.20 (roughness 0.12), Specular IOR Level 0.75, IOR 1.45. The braid uses the same maps with `REPEAT` extension and v = arc length / tile length.
- **Rebuild**: `blender -b studio/salon_showcase.blend --python studio/build_card_wig.py -- --lights --lods --save studio/salon_showcase.blend`; sheets in `docs/card-wig-breakdown.png` and `docs/card-wig-lods.png`; research/roadmap in `docs/next-gen-hair.md`.

## 8. Pending / future

- Generalise the card wig builder to arbitrary head meshes; automatic LODs, atlas packing and glTF/FBX/engine export.
- Braids and updos as dedicated card/ribbon assets; full layered card styling tools.
- Baking directly from user-groomed hair curves inside the add-on.
- Unreal/Unity material presets, `rootuv` / `iridescence` maps.
