# Hair Library — 0.7.1 (experimental) — reusable hair-card resources (local WIP, not committed)

> **Version 0.7.1 (experimental, branch `experimental/0.7.1`)** — local lab work on top of published 0.7.0; not a release. The former v0.8 / v0.9 / v1.0 labels are withdrawn.

_Date: 2026-12-31. Local working note (untracked). Nothing committed/pushed/tagged; `models/elara/elara.blend` untouched._
_Built on the earlier lab stage (0.9): the snapshot `review/hair_lab_v09_snapshot/` is preserved._

## 1. What changed vs the 0.9 lab stage

| Area | 0.9 lab stage (evaluated) | 0.7.1 library prototype |
|---|---|---|
| Lock shapes | one hero curl lock (lab-only 3D guides) | **three deterministic shapes from one generator**: **C-lock**, **S-lock**, **Spiral/ringlet** — geometry differs in the guide curve, not just the texture; parameters: length, width, curl, thickness, tip_taper, rows, cols (spiral: turns) |
| Lock textures | lab curl cells | **per-shape cells** baked with matched aspect: `c_lock` 154×1536, `s_lock` 138×1536, `spiral_lock` 131×1536 (coverage 0.78 / 0.77 / 0.73) |
| Braid | **twisted rope** (3 bundles wound helically in the same direction) | **real 3-strand plait** (chevron weave, outer strands alternate crossing over the middle, true over/under depth), narrower hideable ends, new strand cell `braid_strand` 77×1536 (cov. 0.67) |
| Hairline | 3 cards, regular clumps | **5 overlapping staggered cards** (depths 0.112/0.130/0.146, end-taper on the outer cards), **StrandSet v2**: 13 irregular clumps, weaker clump pull (0.30), staggered tips (tip_min 0.72–0.985), 1120/1088 strands — root→mid→tip coverage 0.31→0.49→0.10 |
| Material | one experimental V11 candidate + dual-lobe | **configurable profile data** with **albedo separated from lighting**: `card_v09`, `v11`, **`mahogany_v1`** (calibrated); dual-lobe kept out of the library (not proven better) |
| Preview | lab close-ups | library scene + 34 renders + master/section sheets + metrics |

## 2. The braid — why it was wrong and how it is now

The previous "braid" wound three bundles helically around the axis (a 3-ply **twisted cord**), all strands running in the
same diagonal direction. A real three-strand braid is built differently: *"alternately from the left and the right, the
outermost strand is brought to the middle"* — left over middle, right over new middle, repeat; the former middle moves to
the outer position, producing the characteristic **zig-zag / chevron** weave with alternating diagonal directions
(Knot Atlas "Three-Strand Flat Braid"; Britannica Kids "braiding": each strand goes diagonally toward one edge and back
at a right angle; animatedknots.com; elinahairstory.com).

**Model used (`lib_core.braid_strands`)**
- Lane waveform for strand A at continuous phase `p` (in crossing steps, period 6): `[0, 0, 1, 2, 2, 1]` (0 = left lane,
  1 = middle, 2 = right lane), cosine-eased; lanes at `-lane, 0, +lane` (`lane = 0.0122`). B and C are the same waveform
  phase-shifted by +2 and +4 steps → at each step exactly one outer strand crosses the middle.
- Depth waveform (period 3, in units of `depth = 0.0088`): rest at edge (−0.65) → **over** (+1.0) while crossing to the
  middle → **under** while the next outer strand crosses over it → rests at the other edge. Result: at every crossing the
  over strand sits ≈0.5–0.85 × depth above the under strand; top-strand sequence rotates 2→0→1→2→0→1 (tested).
- Geometry: 3 ribbon cards (5-column `arc` cross-section, width 0.0255, thickness 0.36 × half-width, 75 rows along a
  0.558 axis, row spacing 0.0075 to keep the diagonals smooth) following `axis_pts` projected on the scalp
  (`axis_lift 0.016`, normal hint (0, −0.2, 1)). Ends: width ×0.42 & lanes/depth ×0.72 over the last 8.5 % (`end_taper`)
  → narrow tails that hide under neighbouring hair.
- Scale/orientation: the generator only needs an axis polyline + normal hint; crossing density is fixed per unit length
  (`step_len`), so any length/orientation/tilt gives the same weave density (tested: rows/L ratio within 12 %; rotated
  axis validated; width parameter scales the ribbons).
- Cost: 3 cards · 1,125 verts · 1,776 tris (was 690 v / 1,080 t for the wrong rope; the extra rows are required for the
  3D chevron diagonals — the 3 strands no longer follow a trivial helix).

## 3. Lock shapes (C / S / spiral) — parameters and metrics

Generator: `L.lock_card(shape, length, width, curl, thickness, tip_taper, rows, cols[, turns])`
→ `P(t)` guide in local space (root at origin, hangs −Z, card faces −Y) → `frames_var` → 5-column `arc` ribbon.
Shared silhouette profile `lock_width_profile`: root 0.42 → full body → tapered tip (`tip_taper`). Local arc ribbons;
UVs map the full card onto its own cell (uu 0.03–0.97, vv 0.015–0.985).

| Lock | formula (x lateral, z = −L·t) | v / t | size x×y×z | arc | cell / px | params (defaults) |
|---|---|---|---|---|---|---|
| **C-LOCK** | `x = curl·sin(πt)^0.92`, `y = −0.16·curl·sin(πt)` | 130 / 200 | 0.115 × 0.018 × 0.62 | 0.672 | `c_lock` 154×1536 (cov 0.78) | length 0.62, width 0.086, curl 0.115, thick 0.56, tip_taper 0.22, 26×5 |
| **S-LOCK** | `x = curl·sin(2πt)`, `y = −0.06·curl·sin(2πt+π/2)` | 140 / 216 | 0.160 × 0.010 × 0.66 | 0.747 | `s_lock` 138×1536 (cov 0.77) | length 0.66, width 0.078, curl 0.080, thick 0.54, tip_taper 0.20, 28×5 |
| **SPIRAL / RINGLET** | helix `θ = 2π·turns·t^0.96`, `R(t)` narrows at root/tip, `x = R sinθ`, `y = −0.82·R(1−cosθ)` | 200 / 312 | 0.080 × 0.065 × 0.52 | 0.649 | `spiral_lock` 131×1536 (cov 0.73) | length 0.52, width 0.062, curl (R) 0.040, thick 0.52, tip_taper 0.20, turns 1.85, 40×5 |

The shapes are geometrically distinct (tested: C positive bulge returning to the axis, S uses both sides, spiral ≥3
lateral sign changes + real depth variation). Card normal hints: −Y for C/S, radial-blended-toward-viewer for the coil.

## 4. Material profiles — albedo separated from lighting

Profiles are plain data in `studio/hair_lib/lib_spec.json` (`materials.<name>`), built by
`make_card_material(name, atlas, pigment=albedo.channel_tint, **lighting, alpha_threshold=…)`:

| profile | albedo `channel_tint` (× baked albedo) | effective albedo (sRGB · HSV) | lighting: rough · coat · spec · aniso · normal |
|---|---|---|---|
| `card_v09` | 0.98, 1.25, 1.55 | 86.8, 45.8, 30.2 · H16.6 S0.65 V0.34 | 0.32–0.10 · 0.10 · 0.60 · 0.85 · 0.80 |
| `v11` | 0.70, 1.10, 1.30 | 73.6, 42.7, 27.0 · H20.2 S0.63 V0.29 | 0.50–0.22 · 0.05 · 0.60 · 0.78 · 0.80 |
| **`mahogany_v1`** | **0.38, 0.80, 0.92** | **53.9, 35.7, 21.5 · H26.2 S0.60 V0.21** | **0.58–0.30 · 0.00 · 0.45 · 0.65 · 0.80** |

Calibration on the identical C-lock front view (same camera, lights, exposure; foreground pixel stats):

| render | mean RGB | H / S / V | p50 / p90 / p99 | % px > 170 |
|---|---|---|---|---|
| reference hair (local ref, from eval) | 50, 43, 36 | 27° / 0.28 / 0.20 | 38 / 75 / 113 | 0.0 % |
| `card_v09` | 100, 77, 69 | 14.1° / 0.31 / 0.39 | 70 / 140 / 192 | 2.7 % |
| `v11` | 92, 75, 68 | 17.0° / 0.26 / 0.36 | 71 / 125 / 184 | 1.8 % |
| **`mahogany_v1`** | **72, 62, 56** | **22.5° / 0.22 / 0.28** | **58 / 102 / 169** | **0.9 %** |
| clay (geometry only) | 178, 180, 181 | — | 182 / 198 / 204 | — |

Single-variable notes (from the calibration runs): the albedo tint moves hue/saturation (copper 14–17° → mahogany 22–26°)
but barely changes highlight blow-outs; roughness/spec/coat move p99 and >170 (V11 → mahogany: 1.8 % → 0.9 %). The
profile keeps albedo and lighting separate so both can be retuned independently; `mahogany_v1` is calibrated for
dark-chestnut/mahogany and can be reused on any cell of this atlas (and on future atlas cells by keeping the same
albedo construction). Dual-lobe remains out (not proven better in the eval).

## 5. Hairline strip v2

- `lib_core.hairline_strandset_v2`: **13 irregular clump centres** (jittered ±0.055 × aspect, clump_pull 0.30 vs 0.38),
  tips spread over 0.72–0.985 (staggered, sparse upper band), more baby (240) and edge-fuzz (120) strands, 760 main;
  cells `hairline_a` (1120 strands, cov 0.303) and `hairline_b` (1088, 0.286).
  Coverage root→tip bands: A `0.31, 0.41, 0.45, 0.49, 0.47, 0.43, 0.31, 0.10`; B `0.31, 0.37, 0.44, 0.48, 0.44, 0.41, 0.28, 0.09`.
- Geometry: **5 cards** on Elara's real scalp boundary (span d −0.275…+0.275): L1/L2/M/R2/R1, depths 0.112 / 0.130 /
  0.146 / 0.130 / 0.112 (top edges staggered), lifts 2.2–6.2 mm layered (2.2/2.9/3.6/2.9/2.2 base), root rows ≈7 mm onto the
  forehead skin, end-taper on the outer cards; 270 v / 392 t; rows 10–12 × 5 cols.
- Result: front/3-4/side renders show a softer gradient at the forehead (no visor line), staggered top that dissolves into
  the scalp, overlapped neighbours hiding straight cut ends, softer less-regular tufts. No opaque plate, no extra layers.

## 6. Library scene, renders and exact paths

- **Library blend**: `review/hair_lib/hair_lib_0.7.1.blend` — collections `LIB · C Lock`, `LIB · S Lock`, `LIB · Spiral Lock`
  (standalone cards, local space), `LIB · Braid (Elara)`, `LIB · Hairline (Elara)`, `LIB · Stage (Elara copy)`,
  `LIB · Lights & Camera`; materials `LIB · Card v0.9`, `LIB · V11`, `LIB · Mahogany v1` (+ `· hairline` variants), `LIB Clay`.
- **Atlas / textures**: `review/hair_lib/atlas/atlas_{color,alpha,normal,ao,specular,tangent,flow,depth}.png` (2048²,
  55.4 % used) + `atlas_layout.json` + `atlas_metrics.json`; per-cell maps/npz/meta in `review/hair_lib/cells/<cell>/`.
- **Renders**: `review/hair_lib/renders/` — 34 PNGs: locks `lock_{c,s,spiral}_{front,side,34}_{clay,tex}.png`, braid
  `braid_{front,34,top}_{clay,tex}.png`, hairline `hairline_{front,34,side}_{clay,tex}.png`, material
  `mat_c_front_{v09,v11}.png`, `mat_hairline_front_{v09,v11}.png` (620×740, 40 spp, Cycles CPU, lab light set).
- **Sheets**: `review/hair_lib/library_sheet.png` (master), `library_locks_sheet.png`,
  `library_braid_hairline_sheet.png`, `library_material_sheet.png`.
- **Metrics**: `review/hair_lib/library_metrics.json` (geometry, params, cells, albedo, render stats, reference).

## 7. Using the library without AI (deterministic)

1. **Ready pieces**: open `review/hair_lib/hair_lib_0.7.1.blend` → append any object from the `LIB · …` collections
   (locks are rooted at the origin, hang toward −Z, face −Y: rotate/place/scale manually in Blender; braid/hairline objects
   are in Elara's coordinates; for another head move the 3 braid cards / 5 hairline cards together, or re-generate).
2. **Parameters**: edit `studio/hair_lib/lib_spec.json` (`locks.<shape>`, `braid`, `hairline.cards`, `materials.<profile>`)
   or call `lib_core.lock_card("s", length=0.6, width=0.09, curl=0.07, thickness=0.5, tip_taper=0.25)` from Python.
3. **Switch material profile**: assign `LIB · Card v0.9`, `LIB · V11` or `LIB · Mahogany v1` (or `· hairline`) to the card
   objects; profiles never touch the geometry.
4. **Regenerate everything**:
```bash
cd tools/fiber_studio
python3 tests/test_hair_lib.py                          # 5 tests (braid pattern, lock shapes, hairline, atlas layout)
python3 studio/hair_lib/bake_lib.py                     # ~58 s: 6 cells + atlas
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python studio/hair_lib/build_lib_scene.py
/Applications/Blender.app/Contents/MacOS/Blender -b review/hair_lib/hair_lib_0.7.1.blend --python studio/hair_lib/render_lib.py
python3 studio/hair_lib/lib_metrics.py
python3 studio/hair_lib/make_lib_sheets.py
```

## 8. Showcase (live Blender + `studio/salon_showcase.blend`)

- **The salon showcase was restored to the original wig-only showroom** at the user's request; it carries
  no embedded lab/library heads, swatches, cameras or lights. Clean copy of the original scene:
  `review/hair_lib/showcase_original_wig.blend`.
- The 0.7.1 showcase embed is kept only as a reproducible script (not applied to the scene):
  `studio/hair_lib/scene_embed_lib.py` builds `HAIR LIB 0.7.1 · Elara` (card bust with `mahogany_v1`,
  salon-compensated pigment `(0.042, 0.098, 0.130)` + clay twin, hairline strip v2 + 3-strand braid),
  `HAIR LIB 0.7.1 · Swatches` (C / S / Spiral, scale 0.34) and cameras `ShotCam`, `HL Lib · EvalCam`,
  `HL Lib · LabCam`, `HL Lib · SwatchCam`.
- Verification stills from the time of the embed (before it was removed):
  `review/hair_lib/salon_embed_{shotcam,evalcam,labcam,swatches}.png`.
- The embedded-showcase backup copies (`showcase_prev_eval.blend`, `showcase_prev_lib.blend`) were deleted.

## 9. Files summary

New (untracked): `studio/hair_lib/{__init__,lib_core,bake_lib,build_lib_scene,render_lib,lib_metrics,make_lib_sheets,scene_embed_lib}.py`,
`studio/hair_lib/lib_spec.json`, `tests/test_hair_lib.py`, `HAIR_LIB_0.7.1_REPORT.md`.
Local outputs (gitignored): `review/hair_lib/**` (clean original showcase copy: `review/hair_lib/showcase_original_wig.blend`).
Tests: `tests/test_hair_lib.py` 5/5, `tests/test_hair_lab.py` 6/6, `tests/test_engine.py` OK.

## 10. Known limits / next

- No groom editor, no full hairstyle, no UE5 export (per scope). Locks are single ribbons (no sub-clump cards); spiral side
  view is edge-on by nature of a ribbon coil; hairline still needs neighbour overlap in a real wig; braid ends must be
  hidden under adjacent hair; `mahogany_v1` is calibrated for the LIB light set (re-tint for brighter stages, as done for
  the salon).
