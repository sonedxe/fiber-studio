# Hair Lab — controlled test of three base card resources (0.7.1 experimental)

> **Version 0.7.1 (experimental, branch `experimental/0.7.1`)** — local lab work on top of published 0.7.0; not a release. The former v0.8 / v0.9 / v1.0 labels are withdrawn.

_Local working note (untracked, nothing committed/pushed). Date: 2026-12-31._
_Scope: isolated prototype on a copy of Elara's head; **no** full hairstyle, **no** UI, **no** UE5 exporter, **no** AI-driven design._

## 1. Repository audit (verified by inspection)

- **Git**: HEAD `0ae9ef4` (`v0.7.0`); local changes preserved: `M .gitignore`, `M studio/build_card_wig.py`,
  untracked `HAIR_STRATEGY.md`, `studio/make_braid_tile.py`, `studio/make_lock_tile.py`; ignored `ref/`, `review/`, `library/`, `studio/salon_showcase.blend`.
  `models/elara/elara.blend` unchanged (mtime 2026-12-29 01:00:36, 2,201,639 bytes).
- **Existing engine (reused, not replaced)**: `fiber_engine/lashes.py`, `brows.py`, `locks.py` (StrandSet generators);
  `render_cycles.py` + `_cycles_worker.py` (Cycles hair-curve baker, 13 maps: color, color_cutout, alpha, normal 16-bit,
  depth 16-bit, flow, tangent, root, strand_id, clump_id, ao, specular, translucency); `finalize.py` (bleed/encoding);
  `bake_variant` / `bake_atlas` (+ `_layout.json`); `raster.py`; `preview.py`; `cli.py`; addon = recipe editor + preview + PNG/atlas export.
- **Verified gaps before this test**: no guide→card converter, no card-driven UV/atlas regions, no scalp-aware hairline tool,
  no groom editor, no UE5/glTF/FBX exporter, no dual-lobe shader.
- **Elara (read-only probe)**: active collection `v2` (`m-head` 2,783 v base / 5,404 evaluated; `m-scalp` 359 / 696 evaluated
  with Mirror+Shrinkwrap; `m-eye`, `m-eyelash`); front = −Y. `m-scalp` bounds x[−0.32,0.31], y[−1.523,−0.82], z[0.301,1.085];
  its open boundary is an 86-vertex loop: forehead centre `(0.024,−1.523,0.932)`, temples `(±0.21,−1.45,0.874)` → `(±0.275,−1.347,0.767)`, nape z≈0.30.
  Head material `tripo_mat_fc488b25` has **no image texture** (Principled + Normal Map only) → the lab uses a neutral skin shader.
- **New, isolated code** in `studio/hair_lab/` (reuses `fiber_engine`, touches nothing existing) + `tests/test_hair_lab.py`.

## 2. Tool comparison (public documentation; tools not installed or tested first-hand)

| Tool | Manual guides / edit | Guide→cards | Textures / bake | Braids / curls / facial | UV / atlas | Material | LOD / export | License, Blender |
|---|---|---|---|---|---|---|---|---|
| **Agile Hair Cards** (mrybrik; Superhive/docs) | Draw guides on the head, Add brush, guides from existing cards | Live: guide is the only edited thing; Plane/Tube/Cross/custom profiles; width/height/taper/twist/roundness; per-point; adaptive loops; relax loops | **No own baker**: imports atlas from companion **Curve-BStrands**; UV slots per strand, UV editor | Waves, curls, **7 braid patterns** (flows/sub-strands), braid depth | Slots per strand, editable layout | Vertex paint + atlas material | **LODs**; FBX/OBJ/glTF with Unreal/Unity/Godot presets | Commercial ($19), closed; Blender 5.1+ |
| **BGEN Hair** (M2KY; Gumroad/80.lv/3dsinifi, Nov 2026) | Hand guides, Guide Flow, Grow, Design templates, comb, parting lines, fade | One groom → strands / tubes / cards | 8 baked 2K card texture sets; own shader with texture painting | **French/Dutch braids, cornrows, locs from one curve**; 12-style library | Not detailed publicly | Own hair shader | Guide-gravity sim, baking, colliders; LOD/UE5 not detailed | Commercial ($19.99+), closed; Blender 4.5+ |
| **Hair Tool 4** (Jose Conseco; docs) | Hair System modifiers (guides+children), deformers, input masks, Grid/Prism, Glue Mesh, Hair Drawing | **Finalize Hair** curves→cards; multiple profiles (cross) | **Own bake**: diffuse, depth, alpha, flow…; auto UV per strand + editable regions | Curls via deformers; braids not a headline | Automatic strand UVs + regions | Own UV/material docs | Rig + jiggle; no native UE5 exporter mentioned | Commercial, closed; 4.6.x for 5.2/5.3, 4.5.9 for 4.5–5.1 |
| **Humanoit** (github azakhary; MIT) | Browser (Three.js) character editor: body/face, **strand hair grooming** (comb/trim/tint), clothing, animation, MCP/Companion | No card pipeline (strand/lock hair) | No card atlas bake | Locks/curls yes; braids not documented | N/A for cards | Own PBR | GLB/OBJ/CSV export; no card LODs / UE5 | **MIT**, Node 22+, Chrome/Edge |

**Read for Fiber Studio:** keep and extend what is already strong (StrandSet generators, 13-map Cycles baker, atlas, CLI);
develop our own **guide→card ribbon converter + card-local UV/atlas** (Agile's specialty, Hair Tool's core, missing here);
borrow design ideas for braids/bundle primitives (Agile flows, BGEN curve braids); do **not** build from scratch a
hair-curve sculpting/combing/simulation suite or a browser editor (Humanoit/BGEN/Hair Tool are mature there and we do not need them).

## 3. Prototype (three isolated resources, copy of Elara)

Files: `studio/hair_lab/` — `core.py` (splines, frames, `arc`/`ridge` cross-section, `ribbon`, atlas UV, hairline StrandSet),
`lab_spec.json` (all parameters), `bake_atlas.py`, `materials.py`, `build_lab.py`, `render_lab.py`, `make_sheets.py`;
tests: `tests/test_hair_lab.py` (6 tests, all pass; `tests/test_engine.py` still passes).

- **Cells baked with the existing Cycles baker** (then packed into one 2048² atlas, 56.8 % used):

| cell | size | generator | strands | coverage | bake |
|---|---|---|---|---|---|
| `curl_a` | 184×1536 (0.12) | `locks.generate_lock_strands` dense recipe, 6 clumps | 316 | 0.789 | 9.2 s |
| `curl_b` | 200×1536 (0.13) | same, wavier | 299 | 0.771 | 9.8 s |
| `bundle_a` | 154×1536 (0.10) | dense straight bundle recipe | 240 | 0.773 | 7.5 s |
| `hairline_a` | 1216×640 (1.9) | new `core.hairline_strandset` (660 main + 220 baby + 110 fuzz) | 990 | 0.317 | 13.3 s |
| `hairline_b` | 1216×640 (1.9) | same (620 + 200 + 115) | 935 | 0.290 | 12.5 s |

  Hairline coverage per bands (root edge → tip): a `0.29, 0.38, 0.43, 0.50, 0.47, 0.42, 0.40, 0.20`; b `0.27, 0.34, 0.40, 0.46, 0.43, 0.39, 0.36, 0.21`.
  `inspect cells/*/*_maps.npz` holds the exact arrays; `review/hair_lab/atlas/atlas_*.png` the packed maps.
- **A · curl lock** (`HL A · main / secondary / wisp`): guides → Catmull-Rom → 26×5, 20×5, 12×3 cards with an **`arc` cross-section**
  (centre ahead of the guide, edges tucked behind; depth = 0.60/0.58/0.35 × half-width). 266 v / 396 t. Placed beside Elara's left cheek from temple to shoulder, roots at the side hairline.
- **B · hairline strip** (`HL B · Hairline L/M/R`): 3 cards projected with a BVH onto Elara's real `m-scalp` from its boundary loop toward the crown;
  roots start ≈7–9 mm below the boundary on the forehead skin (lift 1.4 mm), rows lift 2→5.5 mm inward; `ridge` camber 1.2–1.4 mm; 155 v / 224 t.
  Reuses 2 hairline cells across 3 cards.
- **C · braid segment** (`HL C · Braid bundle 1..3`): axis of 5 points ray-cast onto the scalp, lifted 0.021, spline 0.566 long;
  3 helical bundle centre-lines (r_h 0.021, r_b 0.0138, 2.10 twists, phase 120°), each an `arc` ribbon 46×5 (half-width 1.48·r_b, depth 0.95·r_b, ends tapered to 0.5);
  690 v / 1,080 t. Real over/under depth; all 3 bundles share `bundle_a`.
- **Materials**: `HL Card` / `HL Card Hairline` = Principled + atlas color×pigment×AO, alpha test, roughness from specular, normal map, flow-rotated anisotropic tangent, coat
  (same graph family as v0.8, pigment lifted to `[0.98,1.25,1.55]` for the lab lighting). `HL DualLobe` = experimental diffuse + two anisotropic lobes
  (tangent rotated ±0.22/−0.12 rad, white primary + tinted secondary). `HL Clay` = grey matte. `HL Scalp` = dark warm brown.
- **Renders** (`review/hair_lab/renders/`, 16 PNGs, Cycles CPU 760×900, 48 spp + denoise, 4–7 s each ≈ 86 s total):
  per resource clay / card material / dual-lobe + extra front/side views + `all_*` overview.
  Sheets: `review/hair_lab/prototype_sheet.png`, `overview_sheet.png`, `atlas_maps_sheet.png`.
- **Total prototype geometry: 9 objects / 1,111 verts / 1,700 tris** (A 266/396, B 155/224, C 690/1,080).

## 4. Metrics summary

- **Geometry**: see above; cards per resource 3 / 3 / 3; atlas cells 5 for 9 cards (shared regions, no cell stretching beyond its aspect: cell aspect = card mean width / length).
- **Texture**: coverage means 0.77–0.79 (locks), 0.29–0.32 (hairline; peak 0.46–0.50 mid, sparse 0.20–0.21 tip, 0.27–0.29 root edge); all 13 maps per cell, color α straight.
- **Performance proxy**: bake 52.3 s (5 cells) + atlas pack <2 s; rebuild scene ~2 s; render ~5.4 s/view; atlas memory 2048²×8 maps ≈ 84 MB raw RGBA8-equivalent (normal/depth 16-bit).
- **Overdraw (qualitative)**: max 3 overlapping card layers (hairline), 3 (curl cluster at root), 3 bundles crossing (braid).

## 5. Conclusions

**Works (evidence):**
1. **Cards with an `arc` cross-section read as volumetric locks, not flat ribbons** — clay renders show rounded forms and a curl silhouette; the textured lock reads as a chestnut lock with directional highlight.
2. **Hairline from the real scalp boundary + sparse-root strip works**: coverage climbs 0.29 → 0.50, roots extend a few mm onto skin, render shows a combed hairline with fine strands rather than an opaque visor.
3. **Braid from 3 helical `arc` ribbons reads as a real interwoven plait** (clay + textured) with true over/under depth and shared bundle texture.
4. **Existing baker/generators are confirmed useful**: dense lock cells (0.77–0.79 coverage) + one atlas give consistent results; the new hairline generator adds the missing skin-transition texture type.
5. **Atlas + UV from cards** works (cell aspect tracked, two-layer reuse), and the whole lab rebuilds deterministically in ~1 min.

**Fails / weak (diagnosed):**
1. **Hairline strip**: still slightly band-like and tufty (soft clumps of 9–10 locks); card ends and top edge are visible straight cuts when not overlapped by neighbours; edge irregularity is modest.
2. **Curl lock**: reads as 2–3 separate smooth locks, not yet a rich curl cluster (no sub-clump flyaways, no cross-lock breakup); edge-on thickness is limited by the card depth.
3. **Braid ends** are tapered but cut (not tucked under hair); sample only.
4. **Material**: Principled card material is acceptable but uniform/clean; the experimental dual-lobe (after tuning gains down 4× to avoid the first chrome result) is only marginally different from HL Card — **not adopted** as an improvement.
5. **Bugs found & fixed during the test**: 16-bit normal maps were corrupted when packed through an 8-bit reader (hair rendered black/chrome) → packing now uses raw `.npz` arrays; light energies had to be cut ~3.6× for correct exposure; `ShaderNodeBsdfAnisotropic` input is `Anisotropy` in Blender 5.1.
6. **Caveat**: Elara's head is faceless/untextured here (original material has no texture), so anatomical integration is judged on the scalp boundary, not on a finished character.

**Cannot be concluded yet:** real-time cost/overdraw in UE5; full-wig placement/density; animation/LOD behaviour; whether per-card unique bakes beat shared cells; comparison under the reference's lighting/colour. No parity claim.

## 6. Next smallest useful modification (recommended)

1. **Turn the lab converter into a viewport-editable card operation** (small add-on/operator + `core.ribbon`): editable Blender Curve objects as guides with per-guide props (width, depth, profile, cell, rows) and a "Rebuild cards" button; hairline cards parameterised by an arc range along the scalp boundary. Decision gates: (a) change a guide + rebuild + quick preview in < 30 s without touching code; (b) a 6–8-guide curl cluster built this way reads as distinct clumps from front and 3/4; (c) hairline strip overlapped by neighbours shows no card end/top edges at 1:1; (d) full-wig LOD0 estimate ≤ 8k tris. If (a)–(c) fail, the bottleneck is texture-family variety/clump design, not geometry.
2. Supporting improvements (after gate): 3–4 distinct curl-shape cells (C/S/ringlet, not one shared strip); 2 staggered hairline rows per card; tuck braid ends.

## 7. Reproduce

```bash
cd tools/fiber_studio
python3 tests/test_hair_lab.py
python3 tests/test_engine.py
python3 studio/hair_lab/bake_atlas.py                 # 5 cells + atlas (~53 s)
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python studio/hair_lab/build_lab.py
/Applications/Blender.app/Contents/MacOS/Blender -b review/hair_lab/hair_lab.blend \
    --python studio/hair_lab/render_lab.py -- --samples 48 --res 760x900
python3 studio/hair_lab/make_sheets.py
```

All outputs live in `review/hair_lab/` (gitignored): `hair_lab.blend`, `renders/*.png`, `prototype_sheet.png`,
`overview_sheet.png`, `atlas_maps_sheet.png`, `atlas/` (8 maps + layout + metrics + per-cell PNGs/npz), `lab_metrics.json`.
New tracked-candidate code (untracked, no commit): `studio/hair_lab/{__init__,core,bake_atlas,materials,build_lab,render_lab,make_sheets}.py`,
`studio/hair_lab/lab_spec.json`, `tests/test_hair_lab.py`.
