"""Hair Lab render script — clay / textured / dual-lobe passes of the three prototype stations.

Run on the saved lab scene:

    /Applications/Blender.app/Contents/MacOS/Blender -b review/hair_lab/hair_lab.blend \
        --python studio/hair_lab/render_lab.py -- [--samples 48] [--res 760x900] [--only A_curl]

Writes PNG renders to review/hair_lab/renders/ (gitignored).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import bpy

LAB = Path(__file__).resolve().parent
TOOL_ROOT = LAB.parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
import core  # noqa: E402

JOBS = [
    # name, camera, stations visible, pass
    ("A_curl_clay", "CamA", {"A"}, "clay"),
    ("A_curl_tex", "CamA", {"A"}, "tex"),
    ("A_curl_dual", "CamA", {"A"}, "dual"),
    ("A_curl_front_tex", "CamA_front", {"A"}, "tex"),
    ("B_hairline_clay", "CamB", {"B"}, "clay"),
    ("B_hairline_tex", "CamB", {"B"}, "tex"),
    ("B_hairline_dual", "CamB", {"B"}, "dual"),
    ("B_hairline_side_tex", "CamB_side", {"B"}, "tex"),
    ("C_braid_clay", "CamC", {"C"}, "clay"),
    ("C_braid_tex", "CamC", {"C"}, "tex"),
    ("C_braid_dual", "CamC", {"C"}, "dual"),
    ("C_braid_front_tex", "CamC_front", {"C"}, "tex"),
    ("all_clay", "CamAll", {"A", "B", "C"}, "clay"),
    ("all_tex", "CamAll", {"A", "B", "C"}, "tex"),
    ("all_dual", "CamAll", {"A", "B", "C"}, "dual"),
    ("all_front_tex", "CamAll_front", {"A", "B", "C"}, "tex"),
]


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--res", default="760x900")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=str(core.REVIEW_DIR / "renders"))
    args = ap.parse_args(argv)
    rw, rh = [int(x) for x in args.res.lower().split("x")]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(args.samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.render.resolution_x = rw
    scene.render.resolution_y = rh
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False

    hair_objs = [o for o in bpy.data.objects if o.get("hl_station") and o.type == "MESH"]
    mats = {m.name: m for m in bpy.data.materials}
    for nm in ("HL Clay", "HL Card", "HL Card Hairline", "HL DualLobe", "HL DualLobe Hairline"):
        if nm not in mats:
            raise RuntimeError(f"missing material {nm} in lab scene")

    only = [s.strip() for s in args.only.split(",") if s.strip()]
    for name, cam_name, stations, p in JOBS:
        if only and not any(tok in name for tok in only):
            continue
        for o in hair_objs:
            st = o.get("hl_station")
            o.hide_render = st not in stations
            if p == "clay":
                mname = "HL Clay"
            elif p == "tex":
                mname = o["hl_mat"]
            else:
                mname = "HL DualLobe" if o["hl_mat"] == "HL Card" else "HL DualLobe Hairline"
            o.data.materials.clear()
            o.data.materials.append(mats[mname])
        cam = bpy.data.objects[cam_name]
        scene.camera = cam
        scene.render.filepath = str(out_dir / f"{name}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[render] {name:22s} cam={cam_name:12s} pass={p:5s} {time.time() - t0:5.1f}s", flush=True)
    print("[render] DONE")


if __name__ == "__main__":
    main()
