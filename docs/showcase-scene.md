# Showcase Scene · Salon / Barber (v0.6)

Product scene built with **Fiber Studio 0.6** hair-card textures and a **100% card-only wig** — no strand curves, no hybrid layers.
The scene `.blend` stays local; renders are in `renders/`, and the breakdown sheet is `docs/card-wig-breakdown.png`.

## The card wig

| Metric | Value |
|---|---|
| Cards | **659** — 314 straight, 211 wavy, 106 wisps, 25 baby, 3 braid strand ribbons |
| Triangles | **33,340** (hero hair budget 20k–60k tris) |
| Strand curves | **0** |
| Texture sets | `hair_clump_straight`, `hair_clump_wavy`, `hair_wisps`, `hair_baby`, `hair_braid_band` (all UV-mapped PBR card sets) |
| Extra meshes | `Card Wig · Braid Core` (576 verts, dark elliptical tube under the braid ribbons), `Card Wig · Scalp Cap` (1,568 verts, dark hair-base cap hidden under the cards) |
| Builder | `studio/build_card_wig.py` (seed 771) — removes any curves/old card layers, then sweeps the cards on the mannequin |

Object tri counts: Straight 16,004 · Wavy 10,592 · Wisps 3,804 · Baby 600 · Braid 2,340.

### Card layers

| Layer | Cards | What it does |
|---|---|---|
| Base | 1 per lower guide (44 guides) | Hugs the head, hides the scalp cap and skin between locks |
| Body | 2 per guide | Main volume: widest clumps, straight/wavy mix (60 / 40) |
| Outer | 2 per guide | More lift, twist and secondary wave; breaks the silhouette |
| Hero clump | 1 per guide | Lifted outer lock with lighter tint; forms the big waves |
| Wisp accents | ½ guides | Thin sparse cards for flyaway edges and silhouette softness |
| Top sweep | 7 per guide (26 guides) | Crown hair combed from the centre parting to the braid |
| Fringe + inner framing | 14 + 5 per side | Side-swept clumps under the braid and along the face opening |
| Face-framing tendrils | 14 | Long wavy locks beside the face |
| Baby hairs | 32 | Short fine cards on the forehead/temples |
| Flyaways | 34 | Thin wisps hovering around the hair mass |
| Braid | 3 tiling strand ribbons (+ core + 18 wisps) | Three 15-twist helical bands mapped with the seamless `hair_braid_band` texture around the crown |

Each card is a 3-vertex-wide ribbon following its guide curve: left and right edges plus a centre vertex pushed outward (`bulge` 5.5–16 % of card width) for a rounder cross-section. Width uses a leaf profile — narrow root (40 %), full body, tapered tip (64 %) — so roots tuck under the braid and layers without forming wide sheets at the top. UVs run root (v≈0.02) → tip (v≈0.985) with a 0.04–0.96 horizontal crop; every card has a random horizontal flip and a per-card `tint` vertex colour (mean 0.27–0.57, ±3 % chroma shift) for layer value variation.

### Card material (`FS Cards · <key>`)

- **Base Color**: `color` sRGB × per-card `tint` (vertex colour) × pigment `(0.70, 1.00, 1.06)` × AO remapped to 0.18–1.0 (deep roots and clump occlusion).
- **Alpha**: masked alpha-test (`alpha(color) > 0.38`); transparent areas cast no shadow and show no sheen.
- **Roughness**: `specular` map → 0.36 (matte) … 0.09 (glossy).
- **Normal**: 16-bit `normal` map, strength 0.80.
- **Anisotropy**: `Tangent` built from the UV tangent frame combined with the decoded `tangent` map (`R=0.5+0.5·tx`, `G=0.5+0.5·ty`), Anisotropic 0.93.
- **Coat** 0.10 (roughness 0.12), Specular IOR Level 0.75, IOR 1.45; double-sided.
- The braid material uses the same graph with `hair_braid_band` maps and `REPEAT` extension; UV v is driven by the ropes' arc length (one full texture pass per ~9.6 cm of strand).

### Rebuilding the wig

```bash
# from the repository root, after the baked library exists
blender -b studio/salon_showcase.blend --python studio/build_card_wig.py -- \
    --seed 771 --lights --save studio/salon_showcase.blend
```

Options: `--no-braid`, `--no-fringe`, `--no-top`, `--stats stats.json`, `--save file.blend`. `--lights` sets the salon hair lights (`Hair Kicker` 170 W, `Hair Rim Right` 96 W, `Rim Hair` 112 W) that bring out card sheen. The mannequin frame constants (`HX, HY, HZ`, `RX, RY, RZ`) and braid ring (`ZC = HZ + 0.074`) are at the top of the script; change them or the guide functions to fit another head.

## Other assets

| Asset | Objects | Maps / textures used |
|---|---|---|
| **Mannequin & stand** | `Mannequin Head/Neck` (ivory ceramic), `Wig Stand` walnut + brass | — |
| **Lash display** | `Lash Display · Board` (cream, gold frame), 3 raised strips `Lash Strip · lash_upper_dense / natural / wispy`, brass foot and back rest | `lash_upper_dense`, `lash_upper_natural`, `lash_upper_wispy` |
| **Brow palette** | `Brow Palette · Card` (blush, gold frame), 3 strips `Brow Strip · brow_natural / dense / soft`, black stone riser, brass foot | `brow_natural`, `brow_dense`, `brow_soft` |
| **Props** | `Marble Display Slab`, `Serum Bottle` (amber glass, dropper, label), `Brand Card`, deep-teal plaster wall, round brass-rimmed mirror, walnut counter | — |

Lashes and brows use the same card approach (ribbons with `color_cutout` alpha, `normal`, `specular` roughness and tangent anisotropy) built by the earlier scene scripts.

## Cameras and render

| Camera | Use | Output |
|---|---|---|
| `ShotCam` (60 mm) | Main scene | `renders/salon_showcase_main.png` (1600×1100) |
| `MacroCam` | Lash display, brow palette and serum close-up | `renders/salon_showcase_display.png` (1400×1050) |
| `WigCam` (75 mm) | Card wig detail (braid, waves, tips) | `renders/salon_showcase_wig.png` (1200×1000) |

Settings: Cycles CPU, 128 samples, adaptive sampling (0.015), OpenImageDenoise, AgX exposure +0.16, DOF on. Area lights: Key Softbox 170 W, Fill 34 W, Rim Hair 112 W, Hair Kicker 170 W, Hair Rim Right 96 W, Product Accent 68 W, Back Wall Wash 14 W and Vanity Warm 24 W. Render times on the test machine: ShotCam 99 s, MacroCam 72 s, WigCam 109 s; clay+wire breakdown 13 s at 900×750 / 48 spp.

## Relation to v0.5.0

The 0.5.0 renders used a hybrid wig: 24,564 Cycles hair curves with the 4K hair cards hidden as backup. That made the showcase depend on render-only strand hair and did not represent a game-shippable asset. In 0.6.0 the wig is rebuilt from cards only; every visible hair in `renders/` is one of the 659 cards (or the two small cap/core meshes). The card texture sets come from Fiber Studio's own bakes (`presets/hair/hair_clump_*.json`, `hair_braid_band.json`).

Known gaps at v0.6.0: single LOD (no automatic LOD/export yet), the braid is three tiling ribbons over a core, and grazing-angle card edges can still read as thin sheets. See the README roadmap.
