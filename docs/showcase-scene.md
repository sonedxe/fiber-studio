# Showcase Scene · Salon / Barber (v0.5)

Product scene built with **Fiber Studio 0.5** textures and techniques (hair-curve Cycles engine + strand hair).
Reference scene files stay local; renders are in `renders/`.

## Assets

| Asset | Objects | Maps / textures used |
|---|---|---|
| **Wavy wig on mannequin** | `Mannequin Head/Neck`, `Wig Cap`, turned walnut + brass pedestal; **hybrid hair**: `Hair · Main Waves (strands)` (18.9k fibres), `Hair · Top Sweep` (3.6k), `Hair · Fringe & Baby` (0.4k), `Hair · Braid Fibers` (1.4k), `Hair · Flyaways` (0.2k) with Principled Hair BSDF; `Hair Cards · …` layers (1024×4096 maps, Cycles hair curves) remain hidden as backup / LOD | `hair_lock_wavy`, `hair_lock_straight` baked at 1024×4096 (fine dark-auburn strands), `hair_wisps`, `hair_baby` |
| **Lash display** | `Lash Display · Board` (cream, gold frame, Bodoni title), 3 raised strips `Lash Strip · lash_upper_dense / natural / wispy`, brass foot and back rest | `lash_upper_dense`, `lash_upper_natural`, `lash_upper_wispy` |
| **Brow palette** | `Brow Palette · Card` (blush, gold frame), 3 strips `Brow Strip · brow_natural / dense / soft`, black stone riser, brass foot | `brow_natural`, `brow_dense`, `brow_soft` |
| **Props** | `Marble Display Slab`, `Serum Bottle` (amber glass, dropper, label), `Brand Card`, deep-teal plaster wall, round brass-rimmed mirror, walnut counter | — |

Hair cards are UV-mapped ribbons (v=0 root → v=1 tip). The demo wig grew from layered cards into a **strand-based hybrid**: 4K card layers provide volume and backup, while real Cycles hair curves provide the visible strands, sheen, hairline wisps and braided crown.

## Fiber Studio materials

Each variant has a Blender material `FS · <id>` consuming the baked maps:

- **Base Color**: `color` (sRGB) → HSV tint → UV root-to-tip gradient (`FS_RootRamp`: 0.62 at root → 1.10 at tip) → multiplied by `ao` (≈0.68).
- **Opacity**: `color` alpha (hair cards) or `color_cutout` alpha with `FS_AlphaBoost` (lashes/brows) → `Mix Shader` with `Transparent BSDF`.
- **Normal**: `normal` (16-bit, Non-Color) → `Normal Map` (strength 1.0).
- **Roughness**: `specular` → `Map Range` (0.50 → 0.24 for hair cards; matte 0.68 for lashes/brows).
- **Anisotropy (cards & braid)**: `tangent` map decoded to a vector → Principled `Tangent`; `Anisotropic` 0.88, coat 0.2.
- **Translucency**: `translucency` × factor → `Translucent BSDF` mixed with the Principled BSDF.
- **Strand fibres**: Cycles `hair_curves` with **Principled Hair BSDF** (`COLOR` mode), root-dark → tip-warm ramp driven by `Hair Info → Intercept`, per-strand `Random` variation, roughness 0.20, coat 0.34.
- Double-sided; `surface_render_method = DITHERED` for Eevee.

## Cameras and render

| Camera | Use | Output |
|---|---|---|
| `ShotCam` (60 mm) | Main scene | `renders/salon_showcase_main.png` (1600×1100) |
| `MacroCam` | Lash display, brow palette and serum close-up | `renders/salon_showcase_display.png` (1400×1050) |
| `WigCam` | Wig detail (parting, waves, normals/AO, braid) | `renders/salon_showcase_wig.png` (1200×1000) |

Settings: Cycles CPU, 128 samples, adaptive sampling (0.015), OpenImageDenoise, AgX exposure +0.16, DOF on. Area lights: Key Softbox, Fill, Rim Hair, Hair Kicker, Hair Rim Right, Product Accent, Back Wall Wash and Vanity Warm (specular reflection disabled on lights so they don’t show up in the mirror).

## Realism iteration (critique vs. Crimson Desert)

The previous card-only wig was compared at zoom against AAA strand hair (Crimson Desert reference kept locally during development). Diagnosis:

- flat textured ribbons with square roots and hard card edges;
- no anisotropic highlight, flat colour;
- wire-like curve flyaways across the forehead; dark cap patch showing under the braid.

Changes made:

- **Textures**: hair presets moved to 1024×4096, finer and denser strands (240 strands, root_thickness 1.05‰, 5 clump guides, richer waves) and a dark-auburn palette (#24110b → #75371f); wisps and baby hairs matched.
- **Strand hair**: ≈24.5k Cycles hair fibres with sub-clumps, root→tip shading, fringe, baby hairs, face-framing tendrils, 1.4k-fibre braided crown and subtle flyaways.
- **Materials & lighting**: anisotropic Principled card shader with tangent map, Principled Hair BSDF for fibres, stronger key and warm kicker/rim for clean glossy highlights.

Honest remaining gaps: the showcase is a studio mannequin (no face/outfit), the braid is slightly thicker and more regular than the reference and the waves are softer than tight reference curls; the hair now reads as real fibres with lighting response rather than flat cards.
