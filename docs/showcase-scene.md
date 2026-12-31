# Showcase Scene · Salon / Barber (v0.7)

Product scene built with **Fiber Studio 0.7** hair-card textures and a **100% card-only wig** — no strand curves, no hybrid layers.
The scene `.blend` stays local; renders are in `renders/`, the breakdown sheet is `docs/card-wig-breakdown.png`, the LOD chain sheet is `docs/card-wig-lods.png`, and the AAA benchmark research/roadmap is in `docs/next-gen-hair.md`.

## The card wig (LOD0)

| Metric | Value |
|---|---|
| Cards | **821** — 369 straight, 296 wavy, 132 wisps, 21 baby, 3 braid strand ribbons |
| Triangles | **43,496** (hero card-hair budget 20k–60k tris) |
| Strand curves | **0** |
| Texture sets | `hair_clump_straight` (156 strands), `hair_clump_wavy` (144), `hair_wisps`, `hair_baby`, `hair_braid_band` (64 tiling strands) — all 4K, UV-mapped |
| Extra meshes | `Card Wig · Braid Core` (576 verts, dark elliptical tube under the braid ribbons), `Card Wig · Scalp Cap` (2,872 tris, dark hair-base cap hidden under the cards) |
| Builder | `studio/build_card_wig.py` (seed 771) — removes any curves/old card layers, then sweeps the cards on the mannequin |

Object tri counts (LOD0): Straight 19,616 · Wavy 15,796 · Wisps 4,700 · Baby 504 · Braid 2,880.

### Card layers (LOD0)

| Layer | Cards | What it does |
|---|---|---|
| Base | 2 per lower guide (44 guides) | Hugs the head, closes gaps and hides the scalp cap |
| Body | 3 per guide | Main volume: widest clumps, straight/wavy mix (58 / 42) |
| Outer | 2 per guide | More lift, twist and secondary wave; breaks the silhouette |
| Hero clump | 1 per guide | Lifted outer lock with lighter tint; forms the big waves |
| Wisp accents | 1 per guide | Thin sparse cards for flyaway edges and silhouette softness |
| Top sweep (shingled) | 4 + 4 + 3 cards per guide (26 guides) | Crown hair combed from the centre parting to the braid in three overlapping shingle rows (root cards + mid/near-braid shingles), so gaps between layers are covered |
| Fringe + inner framing | 14 + 5 per side | Side-swept clumps under the braid and along the face opening |
| Face-framing tendrils | 14 | Long wavy locks beside the face |
| Baby hairs | 32 | Short fine cards on the forehead/temples |
| Flyaways | 34 | Thin wisps hovering around the hair mass |
| Braid | 3 tiling strand ribbons (+ core + 18 wisps) | Three 15-twist helical bands (16 rows per twist) mapped with the seamless `hair_braid_band` texture around the crown |

Each card is a 3-vertex-wide ribbon following its guide curve: left and right edges plus a centre vertex pushed outward (`bulge` 10–13 % of card width) for a rounder cross-section. The width uses a leaf profile — narrow root (40 %), full body, tapered tip (64 %) — so roots tuck under the braid and shingle layers without forming wide sheets. Cards run 16–18 rows on lower hair (smooth waves, fewer kinks) and 9–14 on crown/fringe layers. UVs run root (v≈0.02) → tip (v≈0.985) with a 0.04–0.96 horizontal crop; every card has a random horizontal flip and a per-card `tint` vertex colour (mean 0.27–0.57, ±3 % chroma shift).

### Card material (`FS Cards · <key>`)

- **Base Color**: `color` sRGB × per-card `tint` (vertex colour) × pigment `(0.70, 1.00, 1.06)` × AO remapped to 0.18–1.0 (deep roots and clump occlusion).
- **Alpha**: masked alpha-test (`alpha(color) > 0.38`).
- **Roughness**: `specular` map → 0.34 (matte) … 0.07 (glossy) for tighter strand highlights.
- **Normal**: 16-bit `normal` map, strength 0.80.
- **Anisotropy**: `Tangent` built from the UV tangent frame combined with the decoded `tangent` map (R=0.5+0.5·tx, G=0.5+0.5·ty), Anisotropic 0.93.
- **Coat** 0.20 (roughness 0.12), Specular IOR Level 0.75, IOR 1.45; double-sided.
- **Braid** material uses the same graph with `hair_braid_band` maps and `REPEAT` extension; UV v is driven by the ribbons' arc length (one full texture pass per ~10 cm of strand).
- **EEVEE**: dithered alpha still stipples at low samples; the scene sets `use_raytracing = False`, `taa_samples = 64`, `taa_render_samples = 64`, `use_shadow_jitter_viewport = False` to reduce viewport noise. Cycles (Rendered) is the reference look-dev view.

### LOD chain

`--lods` builds two extra hidden collections from the same seed and guide functions (see `docs/card-wig-lods.png`):

| LOD | Use | Cards | Triangles | What changes |
|---|---|---|---|---|
| **LOD0** | Hero / close-up | 821 | 43,496 | Full layers, 16–18 rows, fringe + framing + tendrils + baby + flyaways, 16-row/twist braid |
| **LOD1** | Gameplay | 417 | 14,928 | Base 1, body 2, outer 1, hero 1; 9-row shingles; half fringe/framing/tendrils/baby/flyaways; 9-row/twist braid |
| **LOD2** | Crowd / far | 223 | 6,240 | Base 1 (wider), body 1, hero 1; 2-row top shingles; no fringe/framing/tendrils/baby; 6 flyaways; 5-row/twist braid; low-res cap/core |

LOD1 keeps the recognizable silhouette and crown; LOD2 drops to a light shell that reads at screen size, inside the 5k–15k NPC card budget.

### Rebuilding the wig

```bash
# from the repository root, after the baked library exists
blender -b studio/salon_showcase.blend --python studio/build_card_wig.py -- \
    --seed 771 --lights --lods --save studio/salon_showcase.blend
```

Options: `--no-braid`, `--no-fringe`, `--no-top`, `--lods`, `--stats stats.json`, `--save file.blend`. `--lights` sets the salon hair lights (`Hair Kicker` 290 W, `Hair Rim Right` 170 W, `Rim Hair` 190 W) that bring out card sheen. The mannequin frame constants (`HX, HY, HZ`, `RX, RY, RZ`) and braid ring (`ZC = HZ + 0.074`) are at the top of the script; change them or the guide functions to fit another head.

## Other assets

| Asset | Objects | Maps / textures used |
|---|---|---|
| **Mannequin & stand** | `Mannequin Head/Neck` (ivory ceramic), `Wig Stand` walnut + brass | — |
| **Lash display** | `Lash Display · Board` (cream, gold frame), 3 raised strips `Lash Strip · lash_upper_dense / natural / wispy`, brass foot and back rest | `lash_upper_dense`, `lash_upper_natural`, `lash_upper_wispy` |
| **Brow palette** | `Brow Palette · Card` (blush, gold frame), 3 strips `Brow Strip · brow_natural / dense / soft`, black stone riser, brass foot | `brow_natural`, `brow_dense`, `brow_soft` |
| **Props** | `Marble Display Slab`, `Serum Bottle` (amber glass, dropper, label), `Brand Card`, deep-teal plaster wall, round brass-rimmed mirror, walnut counter | — |

Lashes and brows use the same card approach (ribbons with `color_cutout` alpha, `normal`, `specular` roughness and tangent anisotropy) built by earlier scene scripts.

## Cameras and render

| Camera | Use | Output |
|---|---|---|
| `ShotCam` (60 mm) | Main scene | `renders/salon_showcase_main.png` (1600×1100) |
| `MacroCam` | Lash display, brow palette and serum close-up | `renders/salon_showcase_display.png` (1400×1050) |
| `WigCam` (75 mm) | Card wig detail (braid, waves, tips) | `renders/salon_showcase_wig.png` (1200×1000) |

Settings: Cycles CPU, 128 samples, adaptive sampling (0.015), OpenImageDenoise, AgX exposure +0.16, DOF on. Area lights: Key Softbox 170 W, Fill 34 W, Rim Hair 190 W, Hair Kicker 290 W, Hair Rim Right 170 W, Product Accent 68 W, Back Wall Wash 14 W and Vanity Warm 24 W. Render times on the test machine: ShotCam 103 s, MacroCam 74 s, WigCam 111 s; clay+wire breakdown 13 s at 900×750 / 48 spp.

## History

- **0.5.0**: hybrid showcase — 24,564 Cycles hair curves with the 4K hair cards hidden as backup. Render-only strands, not a shippable asset.
- **0.6.0**: first all-card wig (659 cards, 33,340 tris) with coarse 2.4‰ strand clumps, single LOD, top gaps.
- **0.7.0**: fine 1.35‰ strand clumps, shingled crown, smoother cards, 64-strand tiling braid, glossier coat/roughness range, LOD1/LOD2, research + roadmap in `docs/next-gen-hair.md`.

Known gaps at 0.7.0: single hairline style, braid is three tiling ribbons over a core, no impostor LOD, no export yet, grazing-angle card edges can still read as thin sheets, and EEVEE viewport dithering remains visibly noisy compared with Cycles. See the roadmap for the dual-lobe shader, atlas/mip-alpha pipeline, hairline generator and optional strand tier for hero close-ups.
