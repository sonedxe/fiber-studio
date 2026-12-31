"""Hair Library 0.7.1 (experimental) — build the library preview scene (studio + copy of Elara).

Run inside Blender (factory startup; elara.blend is only appended from):

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
        --python studio/hair_lib/build_lib_scene.py

Creates review/hair_lib/hair_lib_0.7.1.blend (local, gitignored):
  LIB · C Lock / S Lock / Spiral Lock   three standalone lock cards (local space: root at top, hangs -Z, faces -Y)
  LIB · Braid (Elara)                   real 3-strand plait (3 ribbon cards) on Elara's crown
  LIB · Hairline (Elara)                refined 5-card hairline strip on Elara's scalp boundary
  LIB · Stage                           copy of Elara head+scalp, neutral skin/scalp shaders, 5 lab lights
  materials                             LIB · Card v0.9 / V11 / Mahogany v1 (+ hairline variants), LIB Clay
and review/hair_lib/library_metrics.json (geometry + texture parameters per resource).
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

LIB_DIR = Path(__file__).resolve().parent
TOOL_ROOT = LIB_DIR.parents[1]
for p in (str(TOOL_ROOT), str(LIB_DIR), str(TOOL_ROOT / "studio" / "hair_lab")):
    if p not in sys.path:
        sys.path.insert(0, p)

from studio.hair_lab import core as lab  # noqa: E402
from studio.hair_lab import materials as M  # noqa: E402
from studio.hair_lib import lib_core as L  # noqa: E402

REVIEW = L.REVIEW
ATLAS = REVIEW / "atlas"
HEAD_CENTER = np.array([-0.006, -1.17, 0.70])

LOCK_PLACE = {  # left of Elara's bust, on a dark studio background
    "c": (-1.52, -1.05, 1.00),
    "s": (-1.20, -1.05, 1.00),
    "spiral": (-0.90, -1.05, 1.00),
}


def _coll(scene, name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def _mesh_obj(name, verts, faces, uv_v, coll, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(float(x) for x in v) for v in verts], [], [tuple(int(i) for i in f) for f in faces])
    me.update()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    uvl = me.uv_layers.new(name="UVMap")
    uv_np = np.asarray(uv_v, dtype=np.float32)
    loop_uv = np.zeros((len(me.loops), 2), dtype=np.float32)
    for li, lp in enumerate(me.loops):
        loop_uv[li] = uv_np[lp.vertex_index]
    uvl.data.foreach_set("uv", loop_uv.reshape(-1))
    me.materials.append(mat)
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def _solid(name, rgb, rough=0.58, spec=0.35):
    mat, nodes, links = M._fresh_material(name)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (300, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (0, 0)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat.use_fake_user = True
    return mat


def _profile_material(name, profile, alpha_threshold):
    a = profile["albedo"]
    l = profile["lighting"]
    mat = M.make_card_material(
        name, ATLAS, alpha_threshold=alpha_threshold,
        pigment=tuple(a["channel_tint"]), normal_strength=l["normal_strength"],
        rough_min=l["rough_min"], rough_max=l["rough_max"], coat=l["coat"],
        coat_roughness=l["coat_roughness"], spec_level=l["spec_level"], anisotropy=l["anisotropy"],
    )
    mat.use_fake_user = True
    return mat


def _area(scene, coll, name, loc, target, energy, size, color=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = float(energy); ld.size = float(size); ld.color = color
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


def main():
    spec = L.load_spec()
    layout = json.loads((ATLAS / "atlas_layout.json").read_text(encoding="utf-8"))
    AS = layout["atlas_size"]
    cells = layout["cells"]
    mspec = spec["materials"]
    ARCH = mspec["alpha_threshold"]; HA = mspec["hairline_alpha_threshold"]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    world = bpy.data.worlds.new("LIB World"); scene.world = world; world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.040, 0.046, 0.055, 1.0); bg.inputs[1].default_value = 1.0

    # ---------------- materials
    mats = {}
    for pid in ("card_v09", "v11", "mahogany_v1"):
        label = {"card_v09": "Card v0.9", "v11": "V11", "mahogany_v1": "Mahogany v1"}[pid]
        mats[pid] = _profile_material(f"LIB · {label}", mspec[pid], ARCH)
        mats[pid + "_hairline"] = _profile_material(f"LIB · {label} · hairline", mspec[pid], HA)
    mat_clay = M.make_clay_material("LIB Clay")
    mat_skin = _solid("LIB Skin", (0.50, 0.385, 0.335), 0.58)
    mat_scalp = _solid("LIB Scalp", (0.030, 0.016, 0.011), 0.60)

    # ---------------- Elara copy (append only) + stage
    coll_stage = _coll(scene, "LIB · Stage (Elara copy)")
    with bpy.data.libraries.load(str(lab.ELARA_BLEND), link=False) as (df, dt):
        dt.objects = [n for n in ("m-head", "m-scalp") if n in df.objects]
    loaded = [o for o in dt.objects if o is not None]
    head = next(o for o in loaded if o.name.startswith("m-head"))
    scalp = next(o for o in loaded if o.name.startswith("m-scalp"))
    for o in loaded:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll_stage.objects.link(o)
        o.hide_render = False
    scalp.data.materials.clear(); scalp.data.materials.append(mat_scalp)
    head.data.materials.clear(); head.data.materials.append(mat_skin)

    # ---------------- scalp BVH + boundary loop (same as lab)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    eo = scalp.evaluated_get(dg); me = eo.to_mesh()
    V = np.array([list(eo.matrix_world @ v.co) for v in me.vertices], dtype=np.float64)
    bvh = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(p.vertices) for p in me.polygons])
    ec = defaultdict(int)
    for p in me.polygons:
        vs = list(p.vertices)
        for i in range(len(vs)):
            a, b = vs[i], vs[(i + 1) % len(vs)]
            ec[(min(a, b), max(a, b))] += 1
    adj = defaultdict(list)
    for (a, b), c in ec.items():
        if c == 1:
            adj[a].append(b); adj[b].append(a)
    start = min(adj, key=lambda v: V[v][2])
    loop = [start]; prev, cur = None, start
    while True:
        nxts = [n for n in adj[cur] if n != prev]
        if not nxts:
            break
        nxt = nxts[0]
        if nxt == start:
            break
        loop.append(nxt); prev, cur = cur, nxt
    Ploop = V[loop]
    Ploop = np.roll(Ploop, -int(np.argmin(Ploop[:, 1])), axis=0)
    n_loop = len(Ploop)
    eo.to_mesh_clear()
    K = 12
    seg = [Ploop[(n_loop + i) % n_loop] for i in range(-K, 0)] + [Ploop[i % n_loop] for i in range(0, K + 1)]
    dense = lab.catmull_rom(np.asarray(seg), n_per_seg=10)
    j0 = int(np.argmin(np.linalg.norm(dense - Ploop[0], axis=1)))
    ds = lab.arclen(dense) - lab.arclen(dense)[j0]

    def hairline_sample(d):
        return np.array([np.interp(d, ds, dense[:, k]) for k in range(3)], dtype=np.float64)

    def scalp_project(p, lift=0.0):
        loc, nor, idx, dist = bvh.find_nearest(Vector([float(x) for x in p]))
        loc = np.array(loc, dtype=np.float64); nor = np.array(nor, dtype=np.float64)
        if np.dot(nor, loc - HEAD_CENTER) < 0:
            nor = -nor
        return loc + nor * lift, nor

    metrics = {"resources": {}, "cells": {}, "materials": {}}
    for cid, c in cells.items():
        am = json.loads((REVIEW / "atlas" / "atlas_metrics.json").read_text(encoding="utf-8"))["cells"][cid]
        metrics["cells"][cid] = {"cell_px": c["cell_px"], "aspect": round(c["aspect"], 4),
                                 "rect": c["rect"], "coverage_mean": round(am["stats"]["coverage_mean"], 4),
                                 "coverage_bands_root_to_tip": am["coverage_bands_root_to_tip"],
                                 "strands": (am.get("generation") or {}).get("total_strands"),
                                 "generation": am.get("generation")}
    metrics["materials"] = {k: mspec[k] for k in ("card_v09", "v11", "mahogany_v1")}

    # ================================================================ locks (standalone)
    lock_objs = {}
    for key in ("c", "s", "spiral"):
        cfg = dict(spec["locks"][key])
        cell = cfg.pop("cell")
        coll = _coll(scene, f"LIB · {key.upper()} Lock")
        card = L.lock_card(key, **cfg)
        rib = card["ribbon"]
        rect = cells[cell]["rect"]
        uv = lab.grid_uvs(rib["us"], card["t"], rect, AS, uu_crop=(0.03, 0.97), vv_crop=(0.015, 0.985))
        ob = _mesh_obj(f"LIB {key.upper()}-Lock", rib["verts"], rib["faces"], uv, coll, mats["mahogany_v1"])
        ob.location = LOCK_PLACE[key]
        lock_objs[key] = ob
        Pw = card["guide"] + np.array(LOCK_PLACE[key])
        size = Pw.max(axis=0) - Pw.min(axis=0)
        arc = float(lab.arclen(card["guide"])[-1])
        metrics["resources"][f"{key}_lock"] = {
            "name": f"{key.upper()}-Lock", "cards": 1, "verts": len(rib["verts"]),
            "tris": sum(len(f) - 2 for f in rib["faces"]), "rows": int(card["params"]["rows"]),
            "cols": int(card["params"]["cols"]), "profile": "arc",
            "local_size_xyz": [round(float(v), 4) for v in size], "guide_arc_length": round(arc, 4),
            "params": {k: (round(v, 5) if isinstance(v, float) else v) for k, v in card["params"].items()},
            "cell": cell, "texture_px": [cells[cell]["cell_px"][0], cells[cell]["cell_px"][1]],
        }

    # ================================================================ braid (real 3-strand plait)
    bspec = dict(spec["braid"])
    axis_pts = []
    for xy in bspec["axis_xy"]:
        hit, nor, idx, dist = bvh.ray_cast(Vector((float(xy[0]), float(xy[1]), 1.8)), Vector((0.0, 0.0, -1.0)))
        hit = np.array(hit, dtype=np.float64); nor = np.array(nor, dtype=np.float64)
        if np.dot(nor, hit - HEAD_CENTER) < 0:
            nor = -nor
        axis_pts.append(hit + nor * float(bspec["axis_lift"]))
    bpar = {k: bspec[k] for k in ("lane", "step_len", "depth", "width", "thickness", "end_taper",
                                 "end_width_floor", "end_converge", "phase0", "row_spacing") if k in bspec}
    bpar["n_hint"] = tuple(bspec["n_hint"])
    braid = L.braid_strands(np.asarray(axis_pts), **bpar)
    coll_braid = _coll(scene, "LIB · Braid (Elara)")
    rect_b = cells[bspec["cell"]]["rect"]
    braid_objs = []
    for k, st in enumerate(braid["strands"]):
        rib = st["ribbon"]
        uv = lab.grid_uvs(rib["us"], st["s"], rect_b, AS, flip_u=bool(bspec["flip_us"][k]),
                          uu_crop=tuple(bspec["u_crop"]), vv_crop=tuple(bspec["v_crop"]))
        ob = _mesh_obj(f"LIB Braid · {st['name']}", rib["verts"], rib["faces"], uv, coll_braid, mats["mahogany_v1"])
        braid_objs.append(ob)
    allC = np.concatenate([s["C"] for s in braid["strands"]], axis=0)
    bsize = allC.max(axis=0) - allC.min(axis=0)
    metrics["resources"]["braid"] = {
        "name": "Braid (3-strand plait)", "cards": 3,
        "verts": sum(len(o.data.vertices) for o in braid_objs),
        "tris": sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in braid_objs),
        "rows": int(braid["axis"]["rows"]), "cols": int(bpar.get("cols", 5)), "profile": "arc",
        "axis_length": round(float(braid["axis"]["L"]), 4),
        "strand_arc_lengths": [round(float(lab.arclen(s["C"])[-1]), 4) for s in braid["strands"]],
        "bbox_xyz": [round(float(v), 4) for v in bsize],
        "params": {k: (round(v, 5) if isinstance(v, float) else v) for k, v in bpar.items() if k != "n_hint"},
        "cell": bspec["cell"], "texture_px": list(cells[bspec["cell"]]["cell_px"]),
        "braid_pattern": "3-strand plait: lane waveform [0,0,1,2,2,1] (period 6 steps), strands phased +2/+4 steps; top strand alternates outer-over-middle",
    }

    # ================================================================ hairline strip v2
    hspec = spec["hairline"]
    coll_h = _coll(scene, "LIB · Hairline (Elara)")
    Cwt = np.asarray(hspec["crown_target"], dtype=np.float64)
    hl_objs = []
    for c in hspec["cards"]:
        rect = cells[c["cell"]]["rect"]
        d0, d1 = c["d"]; rows, cols = int(c["rows"]), int(c["cols"])
        us = np.linspace(-1.0, 1.0, cols)
        hn = lab.profile("ridge", us)
        et = float(c.get("end_taper", 0.0))
        grid = np.zeros((rows, cols, 3), dtype=np.float64)
        for j in range(cols):
            u = j / float(cols - 1)
            dj = d0 + (d1 - d0) * u
            p0 = scalp_project(hairline_sample(dj), 0.0)[0]
            dirv = Cwt - p0; dirv = dirv / max(float(np.linalg.norm(dirv)), 1e-9)
            dscale = 1.0 if et <= 0 else (0.58 + 0.42 * float(lab.smoothstep(0.0, et, u) * lab.smoothstep(0.0, et, 1.0 - u)))
            depth = float(c["depth"]) * dscale
            p1 = scalp_project(p0 + dirv * depth, 0.0)[0]
            _, n0 = scalp_project(p0, 0.0)
            t0 = -float(hspec.get("root_extend", 0.0))
            ts = np.linspace(t0, 1.0, rows)
            for i in range(rows):
                tt = float(ts[i])
                if tt < 0.0:
                    q = p0 + (p0 - p1) * (-tt)
                    lift = 0.0014 + 0.0010 * (i / max(1.0, rows - 1.0))
                    grid[i, j, :] = q + n0 * lift
                else:
                    q = p0 * (1.0 - tt) + p1 * tt
                    loc, nor = scalp_project(q, 0.0)
                    lift = (float(c["base_lift"]) + (float(c["lift_end"]) - float(c["base_lift"])) * tt
                            + 0.0012 * math.sin(math.pi * tt) + float(c["ridge"]) * float(hn[j]))
                    grid[i, j, :] = loc + nor * max(lift, 0.0012)
        verts = grid.reshape(-1, 3)
        faces = []
        for i in range(rows - 1):
            for j in range(cols - 1):
                a = i * cols + j
                faces.append((a, a + cols, a + cols + 1, a + 1))
        vs = np.linspace(0.0, 1.0, rows)
        uv = lab.grid_uvs(us, vs, rect, AS, flip_u=bool(c["flip_u"]), uu_crop=tuple(hspec["u_crop"]),
                          vv_crop=tuple(hspec["v_crop"]))
        ob = _mesh_obj(f"LIB Hairline · {c['name']}", verts, faces, uv, coll_h, mats["mahogany_v1_hairline"])
        hl_objs.append(ob)
    allH = np.concatenate([np.array([o.data.vertices[i].co[:] for i in range(len(o.data.vertices))]) for o in hl_objs], axis=0)
    hsize = allH.max(axis=0) - allH.min(axis=0)
    metrics["resources"]["hairline"] = {
        "name": "Hairline strip v2", "cards": len(hl_objs),
        "verts": sum(len(o.data.vertices) for o in hl_objs),
        "tris": sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in hl_objs),
        "arc_span": [round(float(min(c["d"][0] for c in hspec["cards"])), 3), round(float(max(c["d"][1] for c in hspec["cards"])), 3)],
        "depth_range": [min(c["depth"] for c in hspec["cards"]), max(c["depth"] for c in hspec["cards"])],
        "bbox_xyz": [round(float(v), 4) for v in hsize],
        "cards_params": hspec["cards"], "cells": sorted({c["cell"] for c in hspec["cards"]}),
        "root_extend": hspec["root_extend"],
    }

    # ================================================================ lights (lab set, fixed)
    coll_l = _coll(scene, "LIB · Lights & Camera")
    _area(scene, coll_l, "LIB Key", (1.35, -3.0, 2.05), (0.0, -1.38, 0.80), 72.0, 1.4, (1.0, 0.97, 0.93))
    _area(scene, coll_l, "LIB Fill", (-1.55, -2.55, 0.95), (0.0, -1.40, 0.75), 18.0, 2.0, (0.85, 0.92, 1.0))
    _area(scene, coll_l, "LIB Rim Right", (1.05, 0.15, 1.55), (0.0, -1.22, 0.85), 70.0, 0.7, (1.0, 0.86, 0.74))
    _area(scene, coll_l, "LIB Rim Left", (-0.95, 0.25, 1.35), (0.0, -1.22, 0.80), 48.0, 0.6, (1.0, 0.90, 0.80))
    _area(scene, coll_l, "LIB Top", (0.20, -0.55, 2.25), (0.0, -1.20, 1.00), 42.0, 1.0, (1.0, 0.96, 0.92))
    _area(scene, coll_l, "LIB Lock Key", (-0.9, -3.0, 2.2), (-1.2, -1.05, 0.7), 95.0, 1.6, (1.0, 0.97, 0.93))
    _area(scene, coll_l, "LIB Lock Rim", (0.2, 0.2, 1.9), (-1.2, -1.05, 0.7), 70.0, 0.8, (1.0, 0.88, 0.78))

    # default camera & save
    cd = bpy.data.cameras.new("LibCam"); cd.lens = 50
    cam = bpy.data.objects.new("LibCam", cd); coll_l.objects.link(cam)
    cam.location = (-1.2, -3.3, 0.82)
    cam.rotation_euler = (Vector((-1.15, -1.05, 0.68)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    for o in list(bpy.context.view_layer.objects):
        try:
            o.select_set(False)
        except Exception:
            pass
    bpy.context.view_layer.objects.active = None
    out = REVIEW / "hair_lib_0.7.1.blend"
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
    (REVIEW / "library_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("[lib] saved", out)
    for k, r in metrics["resources"].items():
        print(f"[lib] {k:10s} cards={r['cards']} verts={r['verts']} tris={r['tris']} " +
              (f"size={r.get('local_size_xyz') or r.get('bbox_xyz')} " if r.get("local_size_xyz") or r.get("bbox_xyz") else "") +
              (f"arc={r.get('guide_arc_length') or r.get('axis_length')}" if r.get("guide_arc_length") or r.get("axis_length") else ""))


if __name__ == "__main__":
    main()
