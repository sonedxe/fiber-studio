"""Hair Lab v0.9 — evaluation renders, part 2: material diagnosis on the curl lock.

Same geometry, camera (CamA), lights and exposure as the canonical renders; only the
material changes. V1-V4 each modify ONE variable of the HL Card material:

  card    HL Card as shipped in v0.9 (reference)
  V1_aniso0   anisotropy 0.85 -> 0.0            (isolates the flow-tangent anisotropy)
  V2_rough    roughness range 0.32-0.10 -> 0.55-0.26 (isolates gloss / roughness)
  V3_nocoat   coat weight 0.10 -> 0.0            (isolates clear-coat sheen)
  V4_pig_neutral  pigment (0.98,1.25,1.55) -> (1,1,1) (isolates the baked colour palette)
  V5_candidate    darker / less saturated pigment + calmer gloss (combined candidate fix)
  V6_palette_fix  optional: same as card but pigment tuned for a desaturated baked palette

Run:
    Blender -b review/hair_lab/hair_lab.blend --python studio/hair_lab/eval_material_tests.py
Outputs: review/hair_lab/eval/mat_A_<variant>.png
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import bpy

LAB = Path(__file__).resolve().parent
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
import core  # noqa: E402
import materials as M  # noqa: E402

EVAL = core.REVIEW_DIR / "eval"

VARIANTS = {
    # name: overrides over the HL Card parameters
    "V1_aniso0": {"anisotropy": 0.0},
    "V2_rough": {"rough_min": 0.55, "rough_max": 0.26},
    "V3_nocoat": {"coat": 0.0},
    "V4_pig_neutral": {"pigment": (1.0, 1.0, 1.0)},
    "V5_candidate": {"pigment": (0.60, 1.15, 1.20), "rough_min": 0.50, "rough_max": 0.22,
                     "coat": 0.04, "anisotropy": 0.70},
    # second round (one variable each, then the combined candidate)
    "V4b_pig_chestnut": {"pigment": (0.46, 1.08, 1.36)},
    "V2b_rough_hi": {"rough_min": 0.60, "rough_max": 0.32},
    "V6_candidate": {"pigment": (0.46, 1.08, 1.36), "rough_min": 0.52, "rough_max": 0.24,
                     "coat": 0.04, "anisotropy": 0.75},
    "V7_candidate_warm": {"pigment": (0.50, 0.98, 1.16), "rough_min": 0.52, "rough_max": 0.24,
                          "coat": 0.04, "anisotropy": 0.75},
    "V8_pig_68_112_136": {"pigment": (0.68, 1.12, 1.36)},
    "V9_pig_62_106_124": {"pigment": (0.62, 1.06, 1.24)},
    "V10_cand_warm": {"pigment": (0.62, 1.06, 1.24), "rough_min": 0.52, "rough_max": 0.24,
                      "coat": 0.04, "anisotropy": 0.75},
    "V11_cand_warm2": {"pigment": (0.70, 1.10, 1.30), "rough_min": 0.50, "rough_max": 0.22,
                       "coat": 0.05, "anisotropy": 0.78},
}


def main():
    EVAL.mkdir(parents=True, exist_ok=True)
    sc = bpy.context.scene
    spec = core.load_spec()
    mspec = spec["materials"]
    atlas = core.REVIEW_DIR / "atlas"
    base = dict(alpha_threshold=mspec["alpha_threshold"], pigment=tuple(mspec["pigment"]),
                normal_strength=mspec["normal_strength"], rough_min=mspec["rough_min"],
                rough_max=mspec["rough_max"], coat=mspec["coat"], coat_roughness=mspec["coat_roughness"],
                spec_level=mspec["spec_level"], anisotropy=mspec["anisotropy"])
    hair_objs = [o for o in bpy.data.objects if o.get("hl_station") and o.type == "MESH"]
    for o in hair_objs:
        o.hide_render = o["hl_station"] != "A"
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 48
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.025
    sc.cycles.use_denoising = True
    sc.render.resolution_x = 760
    sc.render.resolution_y = 900
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.film_transparent = False
    sc.camera = bpy.data.objects["CamA"]

    only = []
    if "--" in sys.argv:
        extra = sys.argv[sys.argv.index("--") + 1:]
        if "--only" in extra:
            only = [x.strip() for x in extra[extra.index("--only") + 1].split(",") if x.strip()]
    made = {}
    for name, ov in VARIANTS.items():
        if only and name not in only:
            continue
        params = dict(base)
        params.update(ov)
        mat = M.make_card_material(f"Eval {name}", atlas, **params)
        made[name] = mat
    (EVAL / "material_variants.json").write_text(json.dumps(
        {"base": base, "variants": {k: {kk: list(vv) if isinstance(vv, tuple) else vv for kk, vv in v.items()} for k, v in VARIANTS.items()}},
        indent=2), encoding="utf-8")

    for name, mat in made.items():
        for o in hair_objs:
            if o["hl_station"] == "A":
                o.data.materials.clear()
                o.data.materials.append(mat)
        sc.render.filepath = str(EVAL / f"mat_A_{name}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[eval] mat_A_{name}.png {time.time() - t0:5.1f}s", flush=True)

    # candidate also on the other two stations (canonical cameras) for the decision sheet
    cand = next((c for c in ("V11_cand_warm2", "V10_cand_warm", "V7_candidate_warm", "V6_candidate", "V5_candidate") if c in made), None)
    if cand is not None:
        for station, cam, fn in (("B", "CamB", f"mat_B_{cand}.png"), ("C", "CamC", f"mat_C_{cand}.png")):
            for o in hair_objs:
                o.hide_render = o["hl_station"] != station
                if o["hl_station"] == station:
                    o.data.materials.clear()
                    o.data.materials.append(made[cand])
            sc.camera = bpy.data.objects[cam]
            sc.render.filepath = str(EVAL / fn)
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"[eval] {fn} {time.time() - t0:5.1f}s", flush=True)
    print("[eval] material tests DONE")


if __name__ == "__main__":
    main()
