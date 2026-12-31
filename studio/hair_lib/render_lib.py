"""Hair Library 0.7.1 (experimental) — library preview renders (clay + textured, views, material comparison).

Run on the library scene (does not modify the saved blend):

    /Applications/Blender.app/Contents/MacOS/Blender -b review/hair_lib/hair_lib_0.7.1.blend \
        --python studio/hair_lib/render_lib.py [-- --samples 40 --res 620x740 --only lock_c]

Writes PNGs to review/hair_lib/renders/.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

LIB_DIR = Path(__file__).resolve().parent
TOOL_ROOT = LIB_DIR.parents[1]
for p in (str(LIB_DIR), str(TOOL_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
from studio.hair_lib import lib_core as L  # noqa: E402

OUT = L.REVIEW / "renders"

LOCK_VIEWS = {
    "front": dict(dir=(0.0, -1.0, 0.06)),
    "side": dict(dir=(-1.0, -0.06, 0.06)),
    "34": dict(dir=(0.62, -1.0, 0.16)),
}
BRAID_VIEWS = {
    "34": dict(target=(-0.03, -1.26, 1.05), dir=(-0.42, -1.0, 0.62), frame=0.60, lens=65),
    "front": dict(target=(-0.04, -1.25, 1.04), dir=(0.10, -1.0, 0.38), frame=0.60, lens=65),
    "top": dict(target=(-0.02, -1.245, 1.045), dir=(0.05, -0.35, 1.0), frame=0.58, lens=65),
}
HAIRLINE_VIEWS = {
    "front": dict(target=(0.0, -1.48, 0.905), dir=(0.14, -1.0, 0.10), frame=0.46, lens=70),
    "34": dict(target=(0.0, -1.47, 0.905), dir=(-0.55, -1.0, 0.20), frame=0.46, lens=70),
    "side": dict(target=(0.10, -1.42, 0.895), dir=(0.85, -1.0, 0.14), frame=0.48, lens=70),
}


def _place_cam(scene, name, target, direction, frame_height, lens):
    cam = bpy.data.objects.get(name)
    if cam is None:
        cd = bpy.data.cameras.new(name)
        cam = bpy.data.objects.new(name, cd)
        scene.collection.objects.link(cam)
    cam.data.lens = float(lens)
    cam.data.sensor_width = 36.0
    cam.data.sensor_fit = "AUTO"
    fov = 2.0 * math.atan(18.0 / float(lens))
    dist = (frame_height * 0.5) / math.tan(fov * 0.5)
    d = Vector(direction); d.normalize()
    cam.location = Vector(target) + d * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=40)
    ap.add_argument("--res", default="620x740")
    ap.add_argument("--only", default="")
    args = ap.parse_args(argv)
    rw, rh = [int(x) for x in args.res.lower().split("x")]
    OUT.mkdir(parents=True, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"
    sc.cycles.samples = int(args.samples); sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.025; sc.cycles.use_denoising = True
    sc.render.resolution_x = rw; sc.render.resolution_y = rh; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"; sc.render.image_settings.color_depth = "8"
    sc.render.film_transparent = False
    mats = {m.name: m for m in bpy.data.materials}
    M_CLAY = "LIB Clay"
    M_TEX = {"lock": "LIB · Mahogany v1", "braid": "LIB · Mahogany v1", "hairline": "LIB · Mahogany v1 · hairline"}
    M_ALT = {"v09": "LIB · Card v0.9", "v11": "LIB · V11", "v09_h": "LIB · Card v0.9 · hairline", "v11_h": "LIB · V11 · hairline"}

    stage = [o for o in bpy.data.collections["LIB · Stage (Elara copy)"].objects]
    locks = {k: bpy.data.objects[f"LIB {k.upper()}-Lock"] for k in ("c", "s", "spiral")}
    braid = [o for o in bpy.data.collections["LIB · Braid (Elara)"].objects]
    hairline = [o for o in bpy.data.collections["LIB · Hairline (Elara)"].objects]

    # pre-compute lock targets / frames from their evaluated world bboxes
    lock_cam = {}
    for k, ob in locks.items():
        bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        mn = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
        mx = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
        ctr = (mn + mx) * 0.5
        size = mx - mn
        frame = max(size.z * 1.13, size.x * 1.12)
        lock_cam[k] = (tuple(ctr), frame)

    def set_mat(objs, mname):
        for o in objs:
            o.data.materials.clear()
            o.data.materials.append(mats[mname])

    def show(group):
        for o in locks.values():
            o.hide_render = True
        for o in braid + hairline:
            o.hide_render = True
        for o in stage:
            o.hide_render = True
        if group == "lock":
            pass
        elif group == "braid":
            for o in braid:
                o.hide_render = False
            for o in stage:
                o.hide_render = False
        elif group == "hairline":
            for o in hairline:
                o.hide_render = False
            for o in stage:
                o.hide_render = False

    jobs = []
    for k in ("c", "s", "spiral"):
        for v in ("front", "side", "34"):
            jobs.append((f"lock_{k}_{v}_clay", "lock", k, "clay", None, f"lock_{v}"))
            jobs.append((f"lock_{k}_{v}_tex", "lock", k, "tex", None, f"lock_{v}"))
    for v in ("34", "front", "top"):
        jobs.append((f"braid_{v}_clay", "braid", None, "clay", None, v))
        jobs.append((f"braid_{v}_tex", "braid", None, "tex", None, v))
    for v in ("front", "34", "side"):
        jobs.append((f"hairline_{v}_clay", "hairline", None, "clay", None, v))
        jobs.append((f"hairline_{v}_tex", "hairline", None, "tex", None, v))
    jobs.append(("mat_c_front_v09", "lock", "c", "alt", "v09", "lock_front"))
    jobs.append(("mat_c_front_v11", "lock", "c", "alt", "v11", "lock_front"))
    jobs.append(("mat_hairline_front_v09", "hairline", None, "alt", "v09_h", "front"))
    jobs.append(("mat_hairline_front_v11", "hairline", None, "alt", "v11_h", "front"))

    only = [s.strip() for s in args.only.split(",") if s.strip()]
    for name, group, key, mode, alt, view in jobs:
        if only and not any(tok in name for tok in only):
            continue
        show(group)
        # visibility + camera
        if group == "lock":
            for kk, o in locks.items():
                o.hide_render = kk != key
            target, frame = lock_cam[key]
            vname = view.replace("lock_", "")
            vd = LOCK_VIEWS[vname]["dir"]
            cam = _place_cam(sc, f"LibCam_lock_{vname}", target, vd, frame, 70.0)
            objs = [locks[key]]
            for o in locks.values():
                o.hide_render = o is not locks[key]
            base_mat = M_TEX["lock"]
        elif group == "braid":
            vv = BRAID_VIEWS[view]
            cam = _place_cam(sc, f"LibCam_braid_{view}", vv["target"], vv["dir"], vv["frame"], vv["lens"])
            objs = braid
            base_mat = M_TEX["braid"]
        else:
            vv = HAIRLINE_VIEWS[view]
            cam = _place_cam(sc, f"LibCam_hairline_{view}", vv["target"], vv["dir"], vv["frame"], vv["lens"])
            objs = hairline
            base_mat = M_TEX["hairline"]
        sc.camera = cam
        if mode == "clay":
            # clay also for the Elara stage skin/scalp when visible so geometry reads as neutral study
            set_mat(objs, M_CLAY)
        elif mode == "tex":
            set_mat(objs, base_mat)
        else:
            set_mat(objs, M_ALT[alt])
        sc.render.filepath = str(OUT / f"{name}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[render] {name:24s} {time.time() - t0:5.1f}s", flush=True)
    print("[render] DONE")


if __name__ == "__main__":
    main()
