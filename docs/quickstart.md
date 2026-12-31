# Fiber Studio · Quick Start

Fiber Studio is a project-agnostic tool for creating **hair card textures** — eyelashes, eyebrows and hair locks — from procedural recipes — including dedicated card-clump and braid-band presets — plus a card-only, game-ready showcase wig built by `studio/build_card_wig.py`. It works with **Blender 5.1+** and does not depend on any character: presets and atlases are generic and reusable.

## 1. Install the add-on

1. Blender → **Edit → Preferences → Extensions → Install from Disk…** → select `dist/fiber_studio-0.7.0.zip`.
2. In the add-on preferences, set the **Fiber Studio folder** to this repository (if you run the add-on directly from `addon/fiber_studio`, the repository root is detected automatically; the `FIBER_STUDIO_ROOT` environment variable is also supported).
3. Open `studio/fiber_studio.blend`. In the 3D Viewport press `N` → **Fiber Studio** tab.
   - `Numpad 0`: camera view. `Z → Material Preview` or `Rendered`: see the preview card.

> Nothing here saves or modifies character files. The study scene is a separate `.blend` that only contains the preview card, camera, lights and backdrop.

## 2. The study window

- The **card** in the centre shows a quick color + alpha preview of the active recipe.
- The add-on reframes camera and resolution for the recipe format: lashes and brows are wide strips (4:1); hair locks are tall columns (1:4).
- The card is a **fast CPU preview** (256 px high) for instant slider feedback. Final PNGs are baked with **Cycles hair curves** at the size you choose. If the card looks blurry, press **Update Preview**.

## 3. Workflow

1. **Mode**: choose **Lashes · Brows · Hair** at the top. Switching mode loads that mode’s recipes, atlas and default recipe.
2. **Recipes**: click a recipe in the list. It loads immediately (no separate Load button): parameters update and a preview is baked. The active recipe’s description appears underneath.
3. **Parameters**: adjust the basic sliders (density, length, curl, fan, thickness, colors…). With **Auto preview on change**, the card refreshes ~0.35 s after the last edit. **Random seed** rolls a new seed (another variation). Curl/wave/thickness values are shown in pixels/degrees at the current bake size.
4. **Advanced** (collapsible): the remaining parameters that meaningfully change the result (variations, clumps, waves, strays…), adapted per mode.
5. **Export / Bake**:
   - **Engine**: **Cycles · Hair Curves** (default): every strand becomes a native Blender hair curve rendered with Cycles at 2× supersampling; normal, clump-scale AO, depth, color and alpha all come from the render. **Fast (CPU, draft)** is an analytic approximation for drafts/tests only.
   - **Size**: 256 (draft), 512 (standard lashes/brows → 2048×512), 1024 (high), 2048 (standard hair → 512×2048), 4096 (ultra → 1024×4096).
   - **Maps**: choose exactly the maps you need (or *All*, *Basic*, *None*). Only ticked maps are written.
   - **Bake Variant**: writes PNGs + previews + manifest to `library/<mode>/<id>/`. The exact path appears in *Status* with an **Open Output Folder** button. Cycles bakes take seconds to ~1–2 minutes depending on size; do not cancel early.
   - **Bake Atlas**: packs the presets **saved on disk** for the current mode. The atlas is selected automatically from the mode (e.g. `lashes_atlas_2k`); scale ≠ 1× adds a resolution suffix. Output: `library/atlases/<atlas>/`.
6. **Save Preset**: type a name in the *Recipes* box and click **Save Preset**; creates `presets/<mode>/<id>.json` without overwriting the original. If there are unsaved changes a **Discard Changes** button reloads the stored recipe.

### Where files are saved

| What | Where |
|---|---|
| Baked variant (PNG maps + `manifest.json` + previews) | `library/<lashes\|brows\|hair>/<id>/` |
| Baked atlas (+ `<name>_layout.json` with UV rects) | `library/atlases/<name>/` |
| Internal study preview cache | `library/.cache/preview/<id>/` (not for production) |
| Presets / recipes | `presets/<lashes\|brows\|hair>/<id>.json` |
| Atlas definitions | `presets/atlases/<name>.json` |
| Installable add-on | `dist/fiber_studio-0.7.0.zip` |

## 4. The maps: what each one is and why it looks like that

All final maps come from the **same Cycles render** of real hair curves (2× supersampling), so they are coherent with each other. `specular` and `translucency` are masks derived from those rendered maps. See `docs/map-reference.png` (annotated grid) and `docs/normal-zoom.png` (3× zoom of color/alpha/normal). Example renders: `docs/results.png` (16 variants) and `docs/maps-detail.png`.

| Map | Purpose | What it looks like |
|---|---|---|
| **Color + alpha** (`color`, RGBA sRGB) | Main map: hair color with soft coverage alpha | Rendered emission of the root→tip color. RGB is dilated and filled under transparent areas to avoid dark halos |
| **Color cutout** (`color_cutout`) | Same color with hardened alpha for alpha-test/clip pipelines | Same color; firmer edges and solid core |
| **Alpha** (`alpha`) | Coverage mask in grayscale | White strands on black with soft antialiased edges |
| **Normal** (`normal`, 16-bit) | Gives cylindrical volume to each strand | Cycles `Geometry.Normal` of the real hair curves (OpenGL +Y), smooth 2× supersampled. Neutral violet background `(128,128,255)`; each strand shows pink/cyan on its sides because the normal sweeps across the tube. At 512 px height lashes are only 2–5 px wide; use 1024 px for hero close-ups |
| **Depth** (`depth`, 16-bit) | Which strand is in front; parallax / layer blending | Cycles `View Z Depth` normalized: mid-gray = card plane (0.5); nearer strands are brighter |
| **Flow** (`flow`) / **Tangent** (`tangent`) | Anisotropic highlights following hair direction | Cyan/violet tint according to strand direction (R = X component, G = Y component; 0.5 = neutral) |
| **Root → tip** (`root`) | Tint, fade or vary properties along the strand | `Hair Info → Intercept`: black at root, white at tip |
| **Strand ID / Clump ID** | Vary color/brightness per strand or clump | Per-strand `Hair Info → Random`; per-clump attribute. Gray noise |
| **Ambient occlusion** (`ao`) | Contact shadow between clumps (grounds the layers) | Ray-traced in Cycles (`ShaderNodeAmbientOcclusion`) at 1/8 resolution, coverage-smoothed and upsampled: soft continuous shadow, no speckle. 1 = open |
| **Specular** | Per-strand highlight mask (stronger at tube centre and near root) | Derived from the rendered maps. Light lines on black |
| **Translucency** | Rough thickness / light transmission hint | Derived: smoothed coverage density. Soft light areas where hair is dense |

**Minimum maps:** start with **Color + alpha** and **Normal** (press *Basic* if you also want `color_cutout`, `alpha`, `depth`, `root` and `ao`). The rest are optional extras for advanced shaders.

## 5. Included recipes (v0.7.0)

- **Lashes** (`presets/lashes/`): `lash_upper_natural`, `lash_upper_dense`, `lash_upper_wispy`, `lash_lower_natural`, `lash_lower_sparse`. Atlas `lashes_atlas_2k` (2048×2048: three 2048×512 upper rows + two 1024×512 lower cells).
- **Brows** (`presets/brows/`): `brow_natural`, `brow_soft`, `brow_dense`, `brow_straight`. Atlas `brows_atlas_2k`.
- **Hair** (`presets/hair/`): `hair_lock_straight`, `hair_lock_wavy`, `hair_wisps`, `hair_baby` (fine lock textures, atlas `hair_atlas_2k`, 2048×2048; four 512×2048 cells) plus three **card presets** baked at 1024×4096:
  - `hair_clump_straight`, `hair_clump_wavy`: fewer, bolder strands grouped into converging sub-clumps with a tapered, feathered tip — built for game hair cards;
  - `hair_braid_band`: a vertically tiling strand band for braids, wraps and strand ribbons.
- **Card wig**: the salon showcase wig is 100% cards — 821 cards / 43,496 triangles at LOD0, with LOD1 (14,928 tris) and LOD2 (6,240 tris) for gameplay/crowds, 0 strand curves — built from those presets by `studio/build_card_wig.py --lods`. Sheets: `docs/card-wig-breakdown.png`, `docs/card-wig-lods.png`; research and roadmap: `docs/next-gen-hair.md`.

Convention: roots at the bottom, tips at the top; `+X` (right) points toward the temple for lashes and toward the tail for brows. Mirror the card/UV for the opposite side.

## 6. FAQ

- **Where did my baked variant go?** Check *Status* → “Variant baked (Cycles) to library/…” and press *Open Output Folder*. `library/.cache` is only the preview cache.
- **I changed sliders but the atlas did not change.** Atlases use presets **saved to disk**; press **Save Preset** (or bake the variant for that preset) before baking the atlas.
- **The preview takes ~0.5 s after moving a slider.** Expected: it is recalculated after a short pause (0.35 s) so dragging stays smooth. Disable *Auto preview* if you prefer the manual button. Previews use the fast CPU rasterizer; final Cycles bakes take longer (≈5–20 s per 2K-ish variant, ≈1–2 min per atlas, ≈70 s for a 4096-high hair variant).
- **The normal map looks stripy or pixelated at high zoom.** Keep in mind: at 512 px height a lash is only 2–5 px wide, so the tube profile (pink on one side, green on the other) occupies almost every pixel of the strand. That is physically correct for a thin tube. For close-ups bake at **1024 px** or higher; comparison in `docs/normal-512-vs-1024.png`.
- **Do I need Materialize or another PBR generator?** No. Materialize derives approximate normal/AO/height maps from photos or height maps. Here normals and AO come directly from the Cycles render of the actual hair curves.
- **Why does Cycles take longer than the old CPU preview?** Quality first: each strand is a real hair curve, rendered at 2× resolution (true antialiasing) and AO is ray-traced. Final bakes are one-off per texture; the study preview stays instant.
- **What is the “Fast (CPU, draft)” engine?** A NumPy analytic rasterizer that needs no Blender. It is used for the study’s live preview, the preview cache and tests. Normals and AO there are approximations — use it only for drafts; keep **Cycles · Hair Curves** for final PNGs.
- **Blender is not found from the CLI.** Set `FIBER_BLENDER=/path/to/Blender` (or ensure `blender` is on `PATH`). From the add-on the same Blender binary is used automatically.
- **Can I use my recipes on another character?** Yes: recipes and atlases are character-independent. Copy the PNGs/atlas and use `_layout.json` to map cells.

For technical details (recipe schema, channel conventions, bake pipeline, manifests) see [`spec.md`](spec.md) and the [README](../README.md).
