"""Hair Lab v0.9 — evaluation renders, part 1: clay geometry multi-angle + hair masks.

Run on the lab scene (does NOT modify the saved blend):

    Blender -b review/hair_lab/hair_lab.blend --python studio/hair_lab/eval_render.py

Outputs to review/hair_lab/eval/:
  clay_A_{34,front,side}.png, clay_B_{front,34,side,macro}.png, clay_C_{34,front,top,side}.png
  mask_A.png, mask_B.png, mask_C.png  (hair-only coverage masks, film transparent, canonical cameras)
  eval_cameras.json                    (camera definitions used)
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

LAB = Path(__file__).resolve().parent
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
import core  # noqa: E402

EVAL = core.REVIEW_DIR / "eval"


def place_cam(scene, name, target, direction, frame_height, lens=70.0):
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
    d = Vector(direction)
    d.normalize()
    cam.location = Vector(target) + d * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def main():
    EVAL.mkdir(parents=True, exist_ok=True)
    sc = bpy.context.scene
    hair_objs = [o for o in bpy.data.objects if o.get("hl_station") and o.type == "MESH"]
    mats = {m.name: m for m in bpy.data.materials}
    ctx = [o for o in bpy.data.objects if o.name.startswith(("m-head", "m-scalp"))]
    print("[eval] hair obj stations:", sorted({o["hl_station"] for o in hair_objs}), "| ctx:", [o.name for o in ctx])

    cams = {
        # curl lock
        "A_34": ("CamA", None), "A_front": ("CamA_front", None),
        "A_side": (None, dict(target=(0.27, -1.455, 0.60), dir=(1.05, -0.32, 0.06), frame=0.78, lens=70)),
        # hairline
        "B_front": ("CamB", None), "B_side": ("CamB_side", None),
        "B_34": (None, dict(target=(0.0, -1.47, 0.905), dir=(-0.55, -1.0, 0.20), frame=0.46, lens=70)),
        "B_macro": (None, dict(target=(0.03, -1.495, 0.928), dir=(0.22, -1.0, 0.12), frame=0.19, lens=70)),
        # braid
        "C_34": ("CamC", None), "C_front": ("CamC_front", None),
        "C_top": (None, dict(target=(-0.02, -1.245, 1.045), dir=(0.05, -0.35, 1.0), frame=0.58, lens=65)),
        "C_side": (None, dict(target=(-0.02, -1.25, 1.04), dir=(0.95, -0.50, 0.42), frame=0.64, lens=65)),
    }
    cam_json = {}
    for key, (existing, spec) in cams.items():
        if existing is not None:
            cam_json[key] = {"object": existing}
        else:
            nm = f"EvalCam_{key}"
            place_cam(sc, nm, spec["target"], spec["dir"], spec["frame"], spec["lens"])
            cam_json[key] = {"object": nm, **spec}
    (EVAL / "eval_cameras.json").write_text(json.dumps(cam_json, indent=2), encoding="utf-8")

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

    def render(cam_name, path):
        sc.camera = bpy.data.objects[cam_name]
        sc.render.filepath = str(path)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[eval] {path.name:24s} {time.time() - t0:5.1f}s", flush=True)

    # ------------------------------------------------------------------ clay passes
    for o in hair_objs:
        o.data.materials.clear()
        o.data.materials.append(mats["HL Clay"])
    jobs = [
        ("A", "A_34"), ("A", "A_front"), ("A", "A_side"),
        ("B", "B_front"), ("B", "B_34"), ("B", "B_side"), ("B", "B_macro"),
        ("C", "C_34"), ("C", "C_front"), ("C", "C_top"), ("C", "C_side"),
    ]
    for station, view in jobs:
        for o in hair_objs:
            o.hide_render = o["hl_station"] != station
        render(cam_json[view]["object"], EVAL / f"clay_{view}.png")

    # ------------------------------------------------------------------ masks (canonical cameras)
    em = bpy.data.materials.get("EvalMask") or bpy.data.materials.new("EvalMask")
    em.use_nodes = True
    nt = em.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emi = nt.nodes.new("ShaderNodeEmission")
    emi.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    emi.inputs["Strength"].default_value = 1.0
    nt.links.new(emi.outputs[0], out.inputs["Surface"])
    for o in hair_objs:
        o.data.materials.clear()
        o.data.materials.append(em)
    for o in ctx:
        o.hide_render = True
    sc.render.film_transparent = True
    sc.cycles.samples = 1
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.use_denoising = False
    sc.render.image_settings.color_mode = "RGBA"
    for station, view in (("A", "A_34"), ("B", "B_front"), ("C", "C_34")):
        for o in hair_objs:
            o.hide_render = o["hl_station"] != station
        render(cam_json[view]["object"], EVAL / f"mask_{station}.png")
    print("[eval] DONE")


if __name__ == "__main__":
    main()
