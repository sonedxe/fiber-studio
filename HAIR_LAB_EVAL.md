# Hair Lab — quality evaluation of the three base resources (0.7.1 experimental)

> **Version 0.7.1 (experimental, branch `experimental/0.7.1`)** — local lab work on top of published 0.7.0; not a release. The former v0.8 / v0.9 / v1.0 labels are withdrawn.

_Local evaluation note (untracked, nothing committed/pushed). Date: 2026-12-31._
_Scope: evaluate the existing v0.9 lab resources (curl lock, hairline strip, braid segment) separately —
geometry (clay), texture and material — with single-variable tests. No new hairstyle, no UI, no exporter._

## 0. State preserved

- Snapshot of the v0.9 state before this evaluation:
  `review/hair_lab_v09_snapshot/` (full copy of `review/hair_lab/` + `code/` + `salon_showcase_v09.blend`).
- `models/elara/elara.blend` untouched (mtime 2026-12-29 01:00:36, 2,201,639 bytes). No commits/push/tags.
- Evaluated on the same lab scene (`review/hair_lab/hair_lab.blend`): geometry, camera, lights, exposure and
  resolution identical across every pass of a comparison; only the material (or the view camera for clay) changes.

## 1. Deliverables (review/hair_lab/eval/)

| File | Content |
|---|---|
| `eval_geometry_clay.png` | clay-only multi-angle sheet: A 3/4·front·side, B front·3/4·side·macro, C 3/4·front·top·side |
| `clay_*.png` | 11 individual clay renders (760×900, 48 spp) |
| `eval_material_passes.png` | per resource: clay vs card v0.9 vs dual-lobe vs candidate V11 (same camera/lights/exposure) |
| `eval_material_tests.png` | curl lock: V1–V4 isolation tests + V2b/V4b fixes + V11 candidate + dual-lobe, with pixel stats |
| `eval_decisions.png` | decisions per resource side by side (clay / card v0.9 / candidate V11) |
| `mat_A_*.png`, `mat_B_V11_cand_warm2.png`, `mat_C_V11_cand_warm2.png` | individual material-test renders |
| `mask_A/B/C.png` | hair-only coverage masks used for pixel statistics |
| `eval_metrics.json` | all measured numbers (reference patches, render color/luminance stats, atlas palette, geometry, variants) |
| `material_variants.json`, `eval_cameras.json` | exact variant parameters and camera definitions |

Scripts (new, in `studio/hair_lab/`): `eval_render.py` (clay views + masks), `eval_material_tests.py`
(single-variable materials), `eval_metrics.py`, `eval_sheets.py`.

## 2. Reference target (measured from `ref/ref-damiane.jpeg`, local only)

Hair pixels in the reference: crown/braid patch **RGB 50.6, 44.1, 36.8 · hue 31.6° · sat 0.27 · value 0.20**;
right curls **49.3, 39.0, 34.6 · hue 18.1° · sat 0.30 · value 0.19**; combined **50.2, 42.5, 36.1 · hue 27.1° · sat 0.28 · val 0.20**;
luminance p90 ≈ 75–88, p99 ≈ 113–126, **pixels > 170: 0.0 %**. (The lit patch between braid and hairline is brighter:
108, 88, 79, still sat 0.27.) → the target is a **dark, only moderately saturated warm brown** with restrained highlights.

## 3. Geometry — clay only (neutral gray, fixed lab lights)

**A · Curl lock (3 cards, 266 v / 396 t; arc 5-column ribbons, hero 26×5, secondary 20×5, wisp 12×3)**
- 3/4 and front: the arc cross-section produces visible volume — rounded lobes with a highlight gradient across the width,
  edges tucked behind the guide; the S-bend and tapered tip read as a curl. Not a flat ribbon.
- Side profile (`clay_A_side.png`): real thickness (~0.6 × half-width at the body) — the lock reads as a rounded lobe from the profile too.
- Weak: the lock is still **2–3 smooth “petals”** with no inner lock breakup (sub-clumps are only in the texture), sharp-ish
  silhouette edges, uniform 5-column curvature along the length.
- **Verdict geometry: sufficient base** (5 columns are not the bottleneck; adding polygons is not justified yet).

**B · Hairline strip (3 cards, 155 v / 224 t; conformed to Elara's evaluated scalp boundary loop, root rows ~7–9 mm onto skin)**
- Clay shows plain conforming plates with seams; thickness only from lift (1.4–5.5 mm). The strip hugs the forehead curvature
  and the root edge sits on the skin — the skin transition itself is produced entirely by the texture alpha.
- Visible in clay: straight card cut ends at the temples (`clay_B_side.png`) and a straight-ish top edge (`clay_B_34.png`);
  `clay_B_macro.png` confirms the root edge is a clean card boundary.
- **Verdict geometry: intentional simple cards; not the bottleneck.**

**C · Braid segment (3 helical bundle ribbons 46×5, 690 v / 1,080 t; 2.10 twists, r_h 0.021, r_b 0.0138)**
- 3/4, front, top and side: consistent **3-strand interweave with true over/under depth**; bundles are rounded and pass over
  and under each other; no view breaks the illusion. Ends taper but are cut/tucked abruptly.
- **Verdict geometry: approved base** (needs ends hidden under neighbouring hair when used).

## 4. Texture

| cell | strands | coverage | bands root→tip | palette mean (sRGB) | palette HSV |
|---|---|---|---|---|---|
| curl_a (0.12) | 316 | 0.789 | 0.82→0.51 | 82, 38, 22 | H 16.3° S 0.74 V 0.32 |
| curl_b (0.13) | 299 | 0.771 | 0.83→0.46 | 81, 37, 21 | H 16.3° S 0.74 V 0.32 |
| bundle_a (0.10) | 240 | 0.773 | 0.80→0.44 | 83, 38, 22 | H 16.3° S 0.74 V 0.33 |
| hairline_a (1.9) | 990 | 0.317 | 0.29→0.50→0.20 | 78, 36, 21 | H 16.2° S 0.74 V 0.31 |
| hairline_b (1.9) | 935 | 0.290 | 0.27→0.46→0.21 | 79, 36, 21 | H 16.2° S 0.74 V 0.31 |

- Dense lock/bundle cells: coverage 0.77–0.79, strand detail and directional flow read well in renders; **the baked palette is
  far more saturated (S 0.74) and more orange (H 16°) than the reference hair (S 0.28, H 27°)** — the root cause of the copper cast.
- Hairline cells: the 990-strand strip with main/baby/edge families gives the low→high→low coverage ramp and reads as
  combed hair, not a visor. Clump spacing (10 soft locks across 1.9 aspect) is slightly regular; top band sparse (0.20) so it
  needs neighbour overlap above.
- Two shared lock cells for 3 curl cards and one bundle cell for 3 bundles: acceptable for the test, limits variation.

## 5. Material diagnosis (curl lock, same camera/lights/exposure; one variable per test)

| variant | change | mean RGB | hue / sat / val | p90 | p99 | % > 170 |
|---|---|---|---|---|---|---|
| **reference hair** | — | 50, 43, 36 | 27° / 0.28 / 0.20 | 75 | 113 | 0.0 % |
| card v0.9 | (baseline) | 81, 61, 54 | 15.6° / 0.34 / 0.32 | 123 | 194 | 3.9 % |
| dual-lobe | experimental shader | 80, 57, 49 | 16.7° / 0.40 / 0.32 | 131 | 178 | 1.9 % |
| V1 | anisotropy 0.85 → 0 | 79, 58, 51 | 15.7° / 0.36 / 0.31 | 126 | 198 | 4.1 % |
| V2 | roughness 0.32–0.10 → 0.55–0.26 | 83, 64, 57 | 15.5° / 0.31 / 0.33 | 116 | 176 | 1.6 % |
| V3 | coat 0.10 → 0 | 80, 59, 52 | 15.6° / 0.35 / 0.31 | 121 | 191 | 3.1 % |
| V4 | pigment (0.98,1.25,1.55) → (1,1,1) | 81, 59, 51 | 14.7° / 0.37 / 0.32 | 123 | 194 | 3.9 % |
| V2b | roughness 0.32–0.10 → 0.60–0.32 | 82, 63, 56 | 15.5° / 0.32 / 0.32 | 113 | 170 | 1.0 % |
| V4b | only pigment → (0.46, 1.08, 1.36) | 68, 59, 53 | 23.6° / 0.22 / 0.27 | 122 | 194 | 3.9 % |
| V8 / V9 | intermediate pigments (0.68,1.12,1.36) / (0.62,1.06,1.24) | 74, 60, 53 / 73, 59, 53 | 18.6° / 0.28 · 19.4° / 0.28 | 122 | 194 | 3.9 % |
| **V11 candidate** | pigment (0.70,1.10,1.30) + roughness 0.50–0.22 + coat 0.05 + anisotropy 0.78 | **77, 62, 56** | **18.2° / 0.27 / 0.30** | **118** | **178** | **2.0 %** |

**Conclusions from the isolation tests**
- **Copper cast** = baked palette (H 16°, S 0.74) + pigment lift `(0.98, 1.25, 1.55)` + strong/warm lab light → effective albedo
  stays a saturated orange; mean hue 15.6° vs reference 27°, value 0.32 vs 0.20. Pigment alone (V4b/V8/V9) moves hue to 19–24°
  and drops saturation to 0.22–0.28, but leaves the specular streaks untouched.
- **Harsh white lines** = **roughness range too low** (0.32–0.10 → near-mirror highlights along the baked per-strand normals).
  Raising roughness (V2/V2b) cuts >170 pixels from 3.9 % to 1.0–1.6 % and p99 from 194 to 170–176.
  **Anisotropy (V1) and coat (V3) are minor contributors** (V1 ≈ baseline, even slightly brighter p99; coat only −0.8 pp >170).
- **Dual-lobe is not better**: more saturated (S 0.40) and similar highlight area (p90 131) than the card material; it shares the
  same orange palette. Not adopted.
- **V11 (tuned card)**: lines softened, hue 18.2°, sat 0.27, value 0.30, >170 halved to 2.0 % — clearly closer to the reference;
  still brighter than the reference because of the lab key light (not a material hue problem anymore). A slightly warmer pigment
  or a darker baked palette (re-bake with desaturated root/tip colours) is the remaining step.
- The **baker is not at fault**: normal/flow/specular maps behave as expected; the colour palette chosen in the generator
  (`#24110b` → `#75371f`) and the material's pigment/gloss settings are.

## 6. Decisions

| Resource | Decision | Why | Next concrete fix |
|---|---|---|---|
| **A · Curl lock** | **REQUIERE AJUSTES** | Geometry base works (volume, curl, profile); failure is in **texture palette** (S 0.74 orange) + **material** (glossy copper); only 2 shared lock cells. | Adopt tuned material (V11 recipe); re-bake lock cells with a desaturated dark-chestnut palette; add 3–4 distinct curl shapes (C/S/ringlet). |
| **B · Hairline strip** | **REQUIERE AJUSTES** | Technique works (real scalp boundary, sparse-root strip, reads as hair not visor); card ends/top edge visible without neighbours; clump spacing regular; v0.9 material too bright. | Overlap neighbours / stagger strip lengths; soften top edge (fade); tuned material (V11: >170 0.9 % on hairline). |
| **C · Braid segment** | **APROBADO (con condiciones)** | Real 3D interweave consistent from all views; coherent bundle texture; only ends and the copper/glossy material are weak. | Use with tuned material (V11); tuck/taper ends under adjacent hair in the groom. |

**Overall:** the three base techniques are usable; the **main failure was the material (hue/gloss)** and, to a lesser degree,
the baked palette saturation and small card-edge integration issues. No need to rewrite the generators or add card polygons.

## 7. Showcase (live Blender + saved `studio/salon_showcase.blend`)

- Collection `HAIR LAB v0.9 · Elara` now holds **two busts** on the counter left of the v0.8 wig stand:
  - `HL Live · Root` — **card bust** with the tuned material (eval V11 recipe, pigment compensated for the brighter/warmer
    salon lights: pigment (0.075, 0.135, 0.19), roughness 0.56–0.30, coat 0, anisotropy 0.55) → rendered hair in the salon
    measures RGB ≈ 99, 73, 59 (hue 21–24°), vs the copper RGB 125, 93, 72 of the earlier embed.
  - `HL Live · Clay Root` — **clay twin** (same geometry, neutral gray 0.045, modifiers baked so the twin's scalp does not
    shrink-wrap to the card bust — bug found and fixed in `scene_embed.py`).
- Cameras: `ShotCam` (counter: clay twin + card bust + wig + mirror + products), `HL Live · EvalCam` (both busts close-up),
  `HL Live · LabCam` (card bust close-up). 3D viewport set to frame both busts.
- Verification stills: `review/hair_lab/salon_embed_evalcam.png`, `salon_embed_labcam.png`, `salon_embed_shotcam.png`.
- Re-embed anytime: `studio/hair_lab/scene_embed.py` (idempotent; run via MCP or
  `Blender -b studio/salon_showcase.blend --python studio/hair_lab/scene_embed.py`).

## 8. Reproduce

```bash
cd tools/fiber_studio
python3 tests/test_hair_lab.py
python3 tests/test_engine.py
# evaluation renders (on the existing v0.9 lab scene; does not modify it)
Blender -b review/hair_lab/hair_lab.blend --python studio/hair_lab/eval_render.py
Blender -b review/hair_lab/hair_lab.blend --python studio/hair_lab/eval_material_tests.py -- --only V11_cand_warm2
python3 studio/hair_lab/eval_metrics.py
python3 studio/hair_lab/eval_sheets.py
```

## 9. What cannot be concluded yet

- Real-time/UE5 cost (overdraw, shader) and behaviour under animation; not tested by design.
- Full-wig assembly (density/layering/placement) — not built here.
- Whether the remaining brightness gap needs a darker baked palette or only lighting-dependent pigment; both are one-variable
  follow-ups (pigment scale / re-baked palette).
- The curl lock's lack of inner lock separation (clumps only in texture) — geometry or texture family, not tested yet.
