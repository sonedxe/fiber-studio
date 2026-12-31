# Hair strategy hand-off — Fiber Studio 0.7.1 (experimental, local WIP, NOT pushed)

> **Version 0.7.1 (experimental, branch `experimental/0.7.1`)** — local lab work on top of published 0.7.0; not a release. The former v0.8 / v0.9 / v1.0 labels are withdrawn.

_Date: 2026-12-31 · local-only working note (untracked, no commit / tag / release)._
_Last pushed state: `v0.7.0` (commit `0ae9ef4`). Reference screenshot lives in `ref/` (gitignored, never published)._

This note documents what is being done right now on the hair cards, the numbers
behind it and the gaps that are still open, so the findings can be merged with
other research before the next iteration.

---

## 1. Objective and constraints

- Own, free tool (Fiber Studio) to produce realistic, **game-ready hair cards** for mods,
  approaching the look of Crimson Desert / Where Winds Meet.
- Immediate target: rebuild **Damiane's hairstyle** from `ref/ref-damiane.jpeg`
  (480×640, local only) as **100% hair cards** — no strand tier in the scene or in
  the comparison.
- Comparison for review: **only our render vs the game reference** (clean 2-panel sheet).
- Budget must be sane relative to the character: Elara's head is ~5.4k vertices;
  the previous wig was >40k vertices, which triggered this reset.
- Rules kept during this work: no paid plugins, no network reference downloads,
  `models/elara/elara.blend` untouched, no commit/push/tag/release without
  authorization, `ref/`, `review/`, `library/` and `studio/salon_showcase.blend`
  are local and gitignored.

---

## 2. What was tried before and why it was dropped

| Iteration | What it was | Why it failed |
|---|---|---|
| v0.7.0 (pushed) | 821 cards / 43,496 tris LOD0, "ring" braid band + generic wavy locks | Braid looked like a wrapped torus, not a plait; loose wavy silhouette did not match the reference; heavy |
| Native Blender strand tier (local) | ~41k hair curves (`hair_curves`) + Principled Hair BSDF, built as an "alternative/reference" | Looked **worse** than the cards, wrong shape again; user asked to drop it and clean the comparison. All strand scripts, strands scene and renders were deleted; `salon_showcase.blend` has **0 curves** |
| v8 local WIP (previous scene) | 945 cards, "arched" 3-ribbon braid + wavy cards, 41,231 verts / 52,360 tris LOD0 (measured from backup) | Still a band wrapped over a torus, not a braid; long hair too loose/wavy; ~7.7× the vertices of Elara's face mesh |

**Diagnosis (the actual missing piece, hypothesis):** the problem was not only
the layout but **information density per card**:

- The stock card textures (`hair_clump_*`, `hair_lock_*` from 0.7) only cover
  **28–32 %** of their strip; a card is mostly transparent. Density had to come
  from piling 5–6 overlapping layers of huge cards → 17k–41k vertices.
- The braid was **modelled with smooth ribbons**, so no matter the layout it
  never read as interlaced strands.
- There was **no dedicated hairline layer** (gap between braid and forehead, or a
  visor-like cap edge).
- Long hair was generic "wavy cards" instead of **firm locks with a clear curl
  silhouette**, and top/bottom edges were straight cuts.

---

## 3. Current strategy (0.7.1 experimental): "few, dense, purpose-built cards"

The idea: **bake the strand information the cards need, then use fewer cards
with a clear job each.**

### 3.1 New baked textures (own tools, Fiber Studio Cycles baker)

| Texture (in `library/hair/`, gitignored) | Size | Content | Coverage | Bake |
|---|---|---|---|---|
| `hair_braid_crown` | 4096×1024 (4:1, **seamless along U**) | 3-bundle helical plait, 3 × 850 = 2,550 native hair curves, real over/under depth with AO/normal/flow | 0.926 | 166 s |
| `hair_lock_dense_straight` | 768×3072 | Dense firm lock, 542 strands, mild clump structure | 0.755 | 68 s |
| `hair_lock_dense_curl` | 768×3072 | Dense firm S-wavy lock, 520 strands | 0.723 | 70 s |
| `hair_lock_dense_hairline` | 768×3072 | Dense lock with **staggered/sparse root edge** for the hairline | 0.752 | 67 s |

- `studio/make_braid_tile.py` — generates the braid with `StrandSet` +
  `render_cell_cycles` (same 13 maps as every Fiber Studio card variant).
- `studio/make_lock_tile.py` — three dense lock recipes baked through
  `fiber_engine.bake.bake_variant` (`fiber_engine/locks.py`).
- Stock 0.7 strips (28–32 % coverage) are only kept as light accent layers
  (`clump`, `wavy`) and for wisps/baby hair.

### 3.2 Layers of the wig (`studio/build_card_wig.py`)

| Layer | Cards (LOD0) | Texture(s) | Role |
|---|---|---|---|
| **Crown braid band** | 1 grid card (64 rows × 5 cols, 325 v) | `hair_braid_crown` (U repeated 5× around the ring) | 3D band hugging the head ellipsoid on the crown loop: polar angle `β(φ) = 76.5° − 20.5° cosφ − 3.0° cos2φ` (front 53° = high over the forehead, sides 79.5°, back 97°); half-width 10–22.5 mm (thickest at front), radial bulge ≈ 0.55 × half-width; UV v spans the full plait height (0.01–0.99) so the tile's scalloped lobes form the band edges |
| **Hairline band** | 24 | `dense_hairline` (68 %), `dense_straight`, `dense_curl` | Shingled cards from the hairline curve (soft root edge at the forehead) up under the braid; covers the scalp strip below the braid |
| Hairline soft edge | 10 (+ 6 baby) | `wisps`, `baby` | Sparse fine strands over the forehead / hairline |
| **Crown top** | 26 | `dense_straight` 56 %, `dense_curl` 22 %, `clump`, `wavy` | Shingled, staggered, slightly rolled cards from the whorl (shifted +12 mm back) out to **under** the braid (extended past the braid centre to close gaps) |
| **Under layer** | 14 | `dense_straight`, `clump` | Short dark cards at the back/sides, from under the braid to z ≈ 1.01–1.06 |
| **Body locks** | 24 | `dense_curl` 40 %, `dense_straight` 36 %, accents | Longer firm locks to z ≈ 0.925–1.005; front-side locks cascade slightly toward the centre |
| **Outer curl locks** | 12 | `dense_curl` 82 %, `dense_straight`, `wavy` | Outer layer with pronounced S-wave (radial + azimuthal), tip hooks |
| **Face-framing locks** | 8 (4 per side) | `dense_curl` | Cheek tendril, front lock, body lock and one big cascade ringlet that drifts toward the chest |
| Braid wisps / flyaways | 6 + 5 | `wisps` | Stray fibres hugging the braid edges and outer silhouette |
| **Scalp cap** | mesh 186 v / 300 t | solid near-black material | Head cap from the top to the hairline curve (no skin gaps under card roots) |
| **Volume shell** | mesh 120 v / 190 t | `dense_straight` maps, **alpha forced opaque**, dark tint | Inner hair mass from under the braid to z = 0.995; blocks neck see-through and reads as shadowed hair instead of a flat plate |

Guides are analytic curves on the head/neck envelope (no simulation, no
dependencies). Every card gets a per-card vertex `tint`, root→tip UV and the
usual Fiber Studio PBR maps.

### 3.3 Material

Same node graph as before (one material per texture key):

- colour × vertex tint × `PIGMENT (0.37, 0.39, 0.42)` × AO (remapped 0.18–1.0);
- alpha-test on the colour map's alpha, threshold 0.38;
- roughness 0.30 → 0.06 driven by the `specular` map;
- normal map strength 0.88; anisotropy 0.93 from the `tangent`/flow map;
- coat 0.24 (coat roughness 0.10), IOR 1.45, specular level 0.75;
- braid uses a channel-balanced tint (`0.86×, 1.0×, 1.10×` of base) so its albedo
  matches the dense lock strips.

---

## 4. Budget: measured numbers (final `studio/salon_showcase.blend`)

| Tier | Cards | Vertices | Triangles | Notes |
|---|---|---|---|---|
| **LOD0** | **146** | **4,012** | **4,930** | cards 3,706 v / 4,440 t + scalp cap 186 v / 300 t + volume shell 120 v / 190 t |
| LOD1 | 67 | 1,577 | 1,878 | hidden collection `Card Wig · LOD1` |
| LOD2 | 32 | 621 | 700 | hidden collection `Card Wig · LOD2` |
| Previous local WIP | 945 | 41,231 | 52,360 | backup of the scene before this rebuild |
| v0.7.0 (pushed) | 821 | — | 43,496 | for reference |

LOD0 card breakdown: lock 43, curl 36, hairline 18, clump 9, wavy 2, wisps 25,
baby 12, braid 1.

Comparison with the character:

- Elara head meshes: `m-head` 2,783 v + `m-head.001` 2,595 v = **5,378 v** (10,283 tris).
- Hair LOD0 = **0.75× the vertices of Elara's head** (was ~7.7× in the previous WIP).
- Reduction vs previous WIP: **−90 % vertices, −91 % triangles**.

Build time: 0.1–0.4 s in Blender. Portrait render (Cycles CPU, 750×1000, 72 spp,
denoise): ≈ 23 s. Scene audit: 0 hair curves, 76 file images all relative and
present, lights `Hair Kicker 290 W`, `Hair Rim Right 170 W`, `Rim Hair 190 W`.

---

## 5. How the reference hairstyle reads (what we are aiming at)

- **Braid:** an arched **crown braid** from temple to temple over the forehead,
  sitting high on the head; chunky, with large overlapping plait lobes (~20–25 %
  of head height at the front); a small tuft of combed crown hair shows above it;
  stray fibres escape around its edges.
- **Hairline:** soft, slightly irregular forehead hairline with fine wisps
  crossing the skin; temple hair is combed up/back into the braid; no hard line.
- **Long hair:** a **firm, solid mass of big S/C curls** (not loose waves),
  dark chestnut/mahogany with warm highlights, falling from under the braid,
  framing the cheeks and cascading in front of the shoulders with chunky ringlets;
  it runs past the bottom of the portrait.
- **Read:** dark glossy clumps with sharp specular streaks; dense, not fuzzy.

---

## 6. Honest self-critique — gaps still open

1. **Hairline / forehead:** the dense hairline band still reads a bit like a dark
   visor with a fairly straight lower edge; the reference hairline is organic,
   with skin showing between fine strands. The 0.7/0.8 wisp textures only cover
   2–7 %, so soft-edge cards contribute very little.
2. **Braid:** it now clearly reads as a plait (baked tile with real lobes,
   scalloped edges), but it sits like one thick ring around the crown; the
   reference braid is integrated into the hair (crown hair above, temple hair
   sweeping into its ends, larger irregular lobes, stray fibres). Small
   background slivers can still show at the band sides near the temples.
3. **Long hair shape:** ours is a shoulder-length bell with moderate S-waves;
   the reference is longer, fuller, and built from distinct bold curl clusters
   (especially the cascade over the shoulder). Our shadow side looks flat.
4. **Colour / finish:** the lit locks read coppery-orange; the reference is darker
   mahogany with sharper specular streaks. The crown region still looks a bit
   smooth/clay-like; real dual-lobe hair shading is not implemented.
5. **Validation surface:** renders are on the faceless mannequin; fit on Elara's
   scalp mask, hairline placement and clipping are not tested yet.
6. **Only two views validated** (front portrait + one 3/4); LOD1/LOD2 are counted
   and saved but not rendered/compared. No dynamics, wind or bone rig.
7. **No parity claim:** this is still visibly below Crimson Desert / Where Winds
   Meet at close-up range.

---

## 7. Hypotheses for the cross-AI synthesis ("close but something is missing")

1. **Groom-first, then cards:** the single biggest visual jump came from baking
   denser textures (+ baking the braid instead of faking it with ribbons). The
   logical next step is to generate the card layout **from a 3D strand groom**
   (Fiber Studio guides/clumps → cards that follow actual locks → bake each
   lock's own texture) instead of shared atlas strips placed by hand-written
   procedural guides.
2. **Curl library instead of one wavy strip:** the reference silhouette is defined
   by ~10–15 major curl shapes. A small set of baked curl-lock strips (C-curve,
   S-curve, ringlet, hook + tip flip) placed as explicit curl clusters would
   probably match the silhouette faster than generic wave parameters.
3. **Hairline as a skin transition:** needs its own technique (sparse-root
   hairline strip + scalp/skin alpha fade + fine wisp overlay), not dense cards
   cut at a hairline curve.
4. **Shading:** implement a dual-lobe hair model (Kajiya–Kay / Scheuermann
   primary + tinted secondary lobe, wrapped diffuse, flow-map tangent, per-strand
   random) as a Cycles node group and matching engine templates. Current
   Principled + anisotropy cannot produce the reference's crisp streaks.
5. **Braid integration:** tuck the band ends under temple/crown cards, add
   stray-fibre cards along the edges, consider a slightly smaller band with 2–3
   overlapping plait-tile pieces at the front (different tilts) instead of one
   uniform ring.
6. **Proportion targets from the reference:** measure ratios (braid thickness /
   head height, hairline height, hair mass width at cheek and shoulder, curl
   wavelength) and drive the guides with them; consider a mask-overlap (IoU)
   silhouette check against the reference.
7. **Hybrid fallback:** industry answer is strands for hero close-ups + cards for
   gameplay, baked from the same groom. Our quick native-Blender strand prototype
   looked worse than the cards and was removed, so it is not the answer **as
   built**, but a better strand pass (proper clumping/shading) could return later
   as a hero tier.

---

## 8. Files and commands (all local/untracked unless noted)

Changed / added in the repo working tree (not committed):

- `studio/build_card_wig.py` — local rewrite (uncommitted) of the lean builder (layers above,
  `--lods`, `--lights`, `--save`, `--stats`).
- `studio/make_braid_tile.py` — new: bakes the seamless braid tile.
- `studio/make_lock_tile.py` — new: bakes the 3 dense lock strips.
- `HAIR_STRATEGY.md` — this note.
- `.gitignore` — `/ref/`, `/review/` added (plus existing `/library/`,
  `/studio/salon_showcase.blend`, `/docs/referencias/`).

Local, gitignored artifacts:

- `studio/salon_showcase.blend` — rebuilt salon scene with the lean wig + LODs
  (LOD1/LOD2 hidden), no curves.
- `library/hair/hair_braid_crown/`, `library/hair/hair_lock_dense_*/` — new
  baked map sets (13 maps + manifest + previews each).
- `review/fiber_studio_wig_portrait.png` — 750×1000 final portrait.
- `review/fiber_studio_wig_threequarter.png` — 3/4 validation render.
- `review/compare_ref_vs_fiber_studio.png` — clean 2-panel sheet
  (game reference | our cards only).
- `ref/ref-damiane.jpeg` — reference (never publish).

Rebuild commands (from `tools/fiber_studio`):

```bash
python3 studio/make_braid_tile.py --cell-height 1024 --out library/hair/hair_braid_crown
python3 studio/make_lock_tile.py --height 3072 --out library/hair
/Applications/Blender.app/Contents/MacOS/Blender -b studio/salon_showcase.blend \
  --python studio/build_card_wig.py -- --lights --lods --save studio/salon_showcase.blend
```

Removed during the cleanup: `studio/build_strand_wig.py`,
`studio/build_compare_scene.py`, `studio/salon_compare.blend*`, all strand and
comparison renders from `review/`.

Git state: HEAD is still `v0.7.0` (`0ae9ef4`); nothing was committed, tagged or
pushed.

---

## 9. Next experiments, in priority order

1. Port the wig onto **Elara's head/scalp** (scalp mask + fitted hairline) and
   check fit/clipping — the faceless mannequin hides real problems.
2. **Hairline strip + skin fade** (sparse root texture, wisps overlay) to kill the
   "visor" edge.
3. **Curl library + explicit curl clusters** for the long hair to match the
   reference silhouette (length, volume, ringlets in front of the shoulders).
4. **Dual-lobe hair shader** node group using the flow map (and matching UE/Unity
   formula in docs), retune pigment toward darker mahogany.
5. **Braid integration** (tucked ends, stray fibres, optional two-tile front) and
   render + compare LOD1/LOD2.
6. Re-measure against reference ratios; keep LOD0 near ~4–6k vertices.
