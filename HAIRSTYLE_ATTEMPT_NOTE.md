# Hairstyle assembly attempt — closed (2026-12-31)

> **Version 0.7.1 (experimental, branch `experimental/0.7.1`)** — local lab work on top of published 0.7.0; not a release. The former v0.8 / v0.9 / v1.0 labels are withdrawn.

**Status:** closed and removed at the user's request. This file is the record so the attempt can be
resumed or avoided knowingly. Nothing here was committed or pushed; the last pushed state is still
`v0.7.0` (`0ae9ef4`).

## What was attempted

After the Hair Library prototype was built (then mislabelled v1.0), the goal was to prove its real utility by assembling a
complete reference-inspired hairstyle on Elara (crown braid + hairline + long curls, using the
library pieces) and putting it in the live salon showcase:

- **Hairline strip v2** (5 cards) on the scalp boundary — unchanged library piece.
- **Crown fan** (12 wedge cards, 8×5, `c_lock` / `s_lock` cells) combed from the whorl to the braid ring.
- **Crown braid loop**: a real 3-strand plait (`braid_strands` with per-point `n_hint` normals)
  following a 12-point ring around the crown (`axis_lift` 0.016, `lane` 0.0125, `step_len` 0.0165,
  `width` 0.027, `depth` 0.009, `row_spacing` 0.0095).
- **40 placed locks** (28 `s_lock`, 12 `spiral_lock`, plus framing) rooted by azimuth/height on the
  head and clamped ("draped") onto a clearance shell around the head/bust so they lie over the skull
  instead of cutting through it.
- **Elara copy** with iris-textured eyes (`m-eye` + front-planar UV mapping onto Elara's own iris
  texture) and `m-eyelash`.
- Lab renders + sheets and a salon embed (hero bust on the counter, dark salon tint, hero cameras).

Final lab build: 60 hair objects · 10,235 verts · 15,896 tris
(hairline 270 v / 392 t · crown fan 480 v / 672 t · braid loop 3,165 v / 5,040 t · locks 6,320 v / 9,792 t).

## Why it was stopped

The assembly was technically functional (all pieces procedural, deterministic, zero lock vertices
inside the head after draping, the braid reads as a real plait in close-up), but it did **not** reach
the visual bar the user asked for:

- The lock cards still read as separate ribbons/tendrils rather than a full soft mane; coverage
  looked sparse next to the reference, most visibly in the salon showcase lighting.
- Card-based volume, waves and framing did not convince as a finished game hairstyle.
- The salon scene is much brighter and warmer than the lab rig, so the hero needed a separate dark
  tint/lighting calibration, which was still being iterated when the user called it off.

User decision: stop, remove the Elara copy and the hairstyle attempt, restore the project to its
previous state and leave a record.

## What was removed (this attempt only)

- Studio scripts/specs: `studio/hair_lib/build_hairstyle.py`, `render_hairstyle.py`,
  `make_hairstyle_sheet.py`, `make_eye_texture.py`, `eye_look.py`, `scene_embed_hairstyle.py`,
  `hairstyle_ref_spec.json`.
- Review artefacts (gitignored): `review/hair_lib/hairstyle_ref.blend(+.blend1)`,
  `hairstyle_ref_metrics.json`, `hairstyle/` renders, `hairstyle_sheet.png`,
  `hairstyle_ref_vs_ours.png`, `eye_iris.png`, `salon_styled_*.png`,
  `showcase_prev_hairstyle_try.blend`.
- Live salon scene: collections `HAIRSTYLE · Elara (ref-inspired)`, `HAIRSTYLE · Cameras & Light`,
  the moved `HAIR LIB v1.0 · Swatches`, the hero lights/cameras and the wig-stand shift.
- Scratch/cache: temp render folder in the OpenCode temp dir, `/tmp` helper scripts,
  `studio/hair_lib/__pycache__`, `studio/hair_lab/__pycache__`, `tests/__pycache__`,
  `studio/salon_showcase.blend1`.

## What was restored / kept

- **The salon showcase was first restored only to the library-embed state, which was still wrong**
  (it kept the `HAIR LIB v1.0 · Elara / Swatches` heads and lock swatches pinned to the wall, and
  the moved wig). At the user's correction the scene was restored to the **original wig-only
  showroom**, from the pristine pre-embed copy kept at
  `.../T/opencode/strandref/salon_showcase_before_v10.blend`:
  `studio/salon_showcase.blend` now holds only the 8 original collections (`WIG · Mannequin & Hair
  Cards`, `ENV`, `PROPS`, `LASHES · Display`, `BROWS · Palette`, `Card Wig · LOD1`, `Card Wig · LOD2`,
  `LIGHTS & CAMERA`), 83 objects, the original 8 salon lights, cameras `ShotCam` / `WigCam` /
  `MacroCam` (scene camera `ShotCam`), the wig stand back at its original `x = -0.30` and every
  image resolving. No `HL*`, `HS*`, `HAIR LAB`, `HAIR LIB` or `HAIRSTYLE` objects/collections exist.
  It was reloaded in the live Blender session and verified with `look` and a CLI render.
- A clean copy of that original scene is kept at `review/hair_lib/showcase_original_wig.blend`.
- Contaminated showcase backups (`review/hair_lib/showcase_prev_eval.blend`,
  `showcase_prev_lib.blend`, `showcase_prev_hairstyle_try.blend`) and the temp copy in `strandref/`
  were deleted so the embedded states cannot be reopened by accident.
- Kept as lab record — **not a release**: `studio/hair_lib/` (`lib_core.py`, `lib_spec.json`,
  `bake_lib.py`, `build_lib_scene.py`, `render_lib.py`, `lib_metrics.py`, `make_lib_sheets.py`,
  `scene_embed_lib.py`), `review/hair_lib/` (atlas, cells, 34 renders, `hair_lib_0.7.1.blend`, 4 sheets,
  `library_metrics.json`, 4 salon-embed stills) and the docs `HAIR_LIB_0.7.1_REPORT.md`,
  `HAIR_LAB_EVAL.md`, `HAIR_LAB_REPORT.md`, `HAIR_STRATEGY.md`.
- `review/hair_lab_v09_snapshot/` untouched. `models/elara/elara.blend` was never modified.
- Tests: `tests/test_hair_lib.py` + `tests/test_hair_lab.py` pass (14 passed with `test_engine.py`
  selections). `tests/test_engine.py` reports 4 pre-existing fixture errors (`fixture 'tmp' not found`);
  the file is untouched local history, unrelated to the hair work.

## Working rules recorded for future sessions (user-owned decisions)

- **Version numbers belong to the user.** Never bump or invent versions — not even minor `0.X` —
  without explicit permission. No release labels ("v1.0", "0.10", …) set by the assistant.
- **Acceptance criteria belong to the user.** The assistant's own acceptance criteria are invalid;
  only the user accepts or rejects work.
- **Exclusive user control:** versioning, acceptance criteria and commits. Without explicit
  authorization for that specific action: no commit, no tag, no push, no version bump, no "approved".
- **A one-time order is not a standing rule.** Authorization given once does not extend to other or
  later actions.
- The same rules are stored in the codebase-memory-mcp ADR of the indexed project
  `Volumes-ARIA-Projects-between-hearts-tools-fiber_studio`.

## Naming correction

The "v1.0 / v1.0 Hair Library" label used in the local docs and this note was an internal lab label
set by the assistant — it was not a usable release and is withdrawn. By the user's decision this local
batch is **0.7.1 (experimental)** on branch `experimental/0.7.1` (created from `main`); `main` and the
remote stay at `0.7.0` (`0ae9ef4`). Nothing was committed, tagged or pushed for any of this; the local
work sits uncommitted on the experimental branch. The hair lab / library folders are local prototypes.

## Learnings, in case this is ever resumed

1. **Drape is mandatory.** Straight hanging lock cards rooted at the head equator (z ≈ 0.89) pass
   through the wider skull at ear level — up to ~10 cm inside at z ≈ 0.72. Without clamping onto a
   clearance shell, 33 of 43 cards had vertices inside the head and the hair "disappeared" mid-lock.
   After clamping: 0 vertices inside, max push 11.8 cm, per-layer clearance 0.006 m (under layer),
   0.011 m (bulk S), 0.017 m (spiral).
2. **Crown fan must reach the braid ring** (`end_f` ≈ 1.0, not 0.955) or scalp triangles show under
   the braid. The braid ring sits at z ≈ 0.87–1.02 on Elara (axially at ear-top height at the sides).
3. **Still not enough:** plain single cards draped on the skull give the ribbon/tendril read. A
   better result needs layered multi-card locks (2–3 cards per lock offset in depth), narrower
   overlapping cards and a real placement solver, not just more single locks.
4. **Salon vs lab exposure is huge.** Salon lights are roughly an order of magnitude stronger than
   the lab rig: a material that reads right in the lab at albedo 0.50 reads similar in the salon at
   ~0.03–0.05. Lab profile `mahogany_v1` (tint 0.38/0.80/0.92) works in the lab; in the salon it
   needed ~0.05/0.10/0.13 plus a dedicated front key, and the eye whites blow out (needs a darker
   eye material / lower coat).
5. **Elara eyes:** `models/elara/elara.blend` v2 has `m-eye` (183-v flattened lens, per-eye radius
   ≈ 0.07 m at world scale, plain grey material) and `m-eyelash` (external textures under
   `references/ia-generated/miscellaneous/`, must be packed). Front-planar UV mapping with iris
   radius = 0.5 × eye radius works; direction-from-centre mapping does not (the eyeball is a lens,
   not a sphere). `m-eye.001` + `Ojos_Elara` belong to the v1 head at a different origin.
6. **Live scene hygiene:** all `WIG · Mannequin & Hair Cards` card layers sit at location
   `(x, 0, 0)` with identity rotation/scale (e.g. `(0.345, 0, 0)` when the stand is shifted right);
   never trust unsaved in-memory transforms — re-read and normalise before saving.
7. Deterministic build recipe (if re-created): factory startup → append `m-head`, `m-scalp`, `m-eye`,
   `m-eyelash` from `elara.blend` → build hairline v2, crown fan, braid loop, draped locks →
   `review/hair_lib/hairstyle_ref.blend`. Docs in `HAIR_LIB_0.7.1_REPORT.md` cover the library side.
