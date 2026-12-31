"""Hair Lab scene builder — three isolated card resources on a copy of Elara's head.

Run inside Blender (factory startup; elara.blend is only appended from, never saved):

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
        --python studio/hair_lab/build_lab.py

Builds, from ``lab_spec.json`` + the baked atlas in ``review/hair_lab/atlas``:

  A · curl lock  — hero lock (26x5 arc ribbon) + secondary lock + wisp, from 3D guides
                   beside Elara's left cheek;
  B · hairline   — 3 cards conformed to Elara's real scalp boundary loop (forehead hairline);
  C · braid      — 3 helical bundle ribbons (46x5 arc ribbons) interwoven on an axis over
                   the crown;

and saves ``review/hair_lab/hair_lab.blend`` (local, gitignored) + ``lab_metrics.json``.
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

LAB = Path(__file__).resolve().parent
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
if str(LAB.parent) not in sys.path:
    sys.path.insert(0, str(LAB.parent))

import core  # noqa: E402
import materials as M  # noqa: E402

HEAD_CENTER = np.array([-0.006, -1.17, 0.70])


def _new_coll(scene, name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def _add_mesh_object(name, verts, faces, uv_v, coll, mat, station, mat_key):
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
    ob["hl_station"] = station
    ob["hl_mat"] = mat_key
    return ob


def _place_camera(scene, name, target, direction, frame_height, lens=70.0):
    cam_d = bpy.data.cameras.new(name)
    cam_d.lens = float(lens)
    cam_d.sensor_width = 36.0
    cam_d.sensor_fit = "AUTO"
    cam = bpy.data.objects.new(name, cam_d)
    scene.collection.objects.link(cam)
    fov = 2.0 * math.atan(18.0 / float(lens))
    dist = (frame_height * 0.5) / math.tan(fov * 0.5)
    d = np.asarray(direction, dtype=np.float64)
    d = d / np.linalg.norm(d)
    loc = np.asarray(target, dtype=np.float64) + d * dist
    cam.location = tuple(float(x) for x in loc)
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def _add_area_light(scene, coll, name, loc, target, energy, size, color=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = float(energy)
    ld.size = float(size)
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


def main():
    spec = core.load_spec()
    review = core.REVIEW_DIR
    atlas_dir = review / "atlas"
    layout = json.loads((atlas_dir / "atlas_layout.json").read_text(encoding="utf-8"))
    AS = layout["atlas_size"]
    cells = layout["cells"]
    mspec = spec["materials"]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    world = bpy.data.worlds.new("HL World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.040, 0.046, 0.055, 1.0)
    bg.inputs[1].default_value = 1.0

    # ---------------------------------------------------------------- Elara copy (append only)
    with bpy.data.libraries.load(str(core.ELARA_BLEND), link=False) as (df, dt):
        dt.objects = [n for n in ("m-head", "m-scalp") if n in df.objects]
    for ob in dt.objects:
        if ob is not None:
            scene.collection.objects.link(ob)
    head = scene.objects["m-head"]
    scalp = scene.objects["m-scalp"]
    for ob in (head, scalp):
        ob.hide_render = False
        ob.hide_viewport = False
    head_mats = [m.name if m else None for m in head.data.materials]
    head_has_img = False
    for m in head.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is not None and (
                        n.image.packed_file is not None or Path(bpy.path.abspath(n.image.filepath)).exists()):
                    head_has_img = True
    if not head_has_img:
        # fallback skin material if the packed albedo could not be appended
        fb = bpy.data.materials.get("HL Skin Fallback") or bpy.data.materials.new("HL Skin Fallback")
        fb.use_nodes = True
        b = next(n for n in fb.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (0.50, 0.385, 0.335, 1.0)
        b.inputs["Roughness"].default_value = 0.58
        head.data.materials.clear()
        head.data.materials.append(fb)

    # ---------------------------------------------------------------- scalp data (evaluated, world space)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    eo = scalp.evaluated_get(dg)
    me = eo.to_mesh()
    V = np.array([list(eo.matrix_world @ v.co) for v in me.vertices], dtype=np.float64)
    polys = [tuple(p.vertices) for p in me.polygons]
    bvh = BVHTree.FromPolygons([tuple(v) for v in V], polys)
    ec = defaultdict(int)
    for p in me.polygons:
        vs = list(p.vertices)
        for i in range(len(vs)):
            a, b = vs[i], vs[(i + 1) % len(vs)]
            ec[(min(a, b), max(a, b))] += 1
    bedges = [e for e, c in ec.items() if c == 1]
    adj = defaultdict(list)
    for a, b in bedges:
        adj[a].append(b)
        adj[b].append(a)
    start = min(adj, key=lambda v: V[v][2])
    loop = [start]
    prev, cur = None, start
    while True:
        nxts = [n for n in adj[cur] if n != prev]
        if not nxts:
            break
        nxt = nxts[0]
        if nxt == start:
            break
        loop.append(nxt)
        prev, cur = cur, nxt
    Ploop = V[loop]
    i0 = int(np.argmin(Ploop[:, 1]))
    Ploop = np.roll(Ploop, -i0, axis=0)
    n_loop = len(Ploop)
    eo.to_mesh_clear()

    K = 12
    seg = [Ploop[(n_loop + i) % n_loop] for i in range(-K, 0)] + [Ploop[i % n_loop] for i in range(0, K + 1)]
    dense = core.catmull_rom(np.asarray(seg), n_per_seg=10)
    j0 = int(np.argmin(np.linalg.norm(dense - Ploop[0], axis=1)))
    ds = core.arclen(dense)
    ds = ds - ds[j0]

    def hairline_sample(d):
        return np.array([np.interp(d, ds, dense[:, k]) for k in range(3)], dtype=np.float64)

    def scalp_project(p, lift=0.0):
        loc, nor, idx, dist = bvh.find_nearest(Vector([float(x) for x in p]))
        loc = np.array(loc, dtype=np.float64)
        nor = np.array(nor, dtype=np.float64)
        if np.dot(nor, loc - HEAD_CENTER) < 0:
            nor = -nor
        return loc + nor * lift, nor

    # ---------------------------------------------------------------- materials
    scalp_mat = M.make_scalp_material()
    scalp.data.materials.clear()
    scalp.data.materials.append(scalp_mat)

    mat_card = M.make_card_material("HL Card", atlas_dir, alpha_threshold=mspec["alpha_threshold"],
                                    pigment=tuple(mspec["pigment"]), normal_strength=mspec["normal_strength"],
                                    rough_min=mspec["rough_min"], rough_max=mspec["rough_max"],
                                    coat=mspec["coat"], coat_roughness=mspec["coat_roughness"],
                                    spec_level=mspec["spec_level"], anisotropy=mspec["anisotropy"])
    mat_hairline = M.make_card_material("HL Card Hairline", atlas_dir,
                                        alpha_threshold=mspec["hairline_alpha_threshold"],
                                        pigment=tuple(mspec["pigment"]), normal_strength=mspec["normal_strength"],
                                        rough_min=mspec["rough_min"], rough_max=mspec["rough_max"],
                                        coat=mspec["coat"], coat_roughness=mspec["coat_roughness"],
                                        spec_level=mspec["spec_level"], anisotropy=mspec["anisotropy"])
    M.make_dual_lobe_material("HL DualLobe", atlas_dir, alpha_threshold=mspec["alpha_threshold"],
                              pigment=tuple(mspec["pigment"]), normal_strength=mspec["normal_strength"])
    M.make_dual_lobe_material("HL DualLobe Hairline", atlas_dir, alpha_threshold=mspec["hairline_alpha_threshold"],
                              pigment=tuple(mspec["pigment"]), normal_strength=mspec["normal_strength"])
    M.make_clay_material()

    collA = _new_coll(scene, "HL · A Curl Lock")
    collB = _new_coll(scene, "HL · B Hairline")
    collC = _new_coll(scene, "HL · C Braid")

    metrics = {"stations": {}, "atlas": str(atlas_dir)}

    # ================================================================ A · curl lock
    a_spec = spec["curl_lock"]
    a_objs = []
    for key in ("main", "secondary", "wisp"):
        c = a_spec[key]
        rect = cells[c["cell"]]["rect"]
        curve = core.catmull_rom(np.asarray(c["guides"], dtype=np.float64), n_per_seg=20)
        rows = int(c["rows"])
        P = core.resample(curve, rows)
        T, N, B = core.frames(P, c["normal_hint"])
        t = np.linspace(0.0, 1.0, rows)
        hw = core.interp_profile(c["width_profile"], t) * float(c["half_width"])
        depth = hw * float(c["depth"])
        rib = core.ribbon(P, T, N, B, hw, depth, cols=int(c["cols"]), profile_name=c["profile"])
        uv = core.grid_uvs(rib["us"], t, rect, AS, flip_u=bool(c.get("flip_u", False)),
                           uu_crop=(0.03, 0.97), vv_crop=tuple(c.get("v_crop", (0.0, 1.0))))
        ob = _add_mesh_object(f"HL A · {key}", rib["verts"], rib["faces"], uv, collA, mat_card, "A", "HL Card")
        a_objs.append(ob)

    # ================================================================ B · hairline cards
    h_spec = spec["hairline"]
    Cwt = np.asarray(h_spec["crown_target"], dtype=np.float64)
    b_objs = []
    us_b = None
    for c in h_spec["cards"]:
        rect = cells[c["cell"]]["rect"]
        d0, d1 = c["d"]
        rows, cols = int(c["rows"]), int(c["cols"])
        us_b = np.linspace(-1.0, 1.0, cols)
        hn = core.profile("ridge", us_b)
        grid = np.zeros((rows, cols, 3), dtype=np.float64)
        for j in range(cols):
            u = j / float(cols - 1)
            dj = d0 + (d1 - d0) * u
            p0 = scalp_project(hairline_sample(dj), 0.0)[0]
            dirv = Cwt - p0
            dirv = dirv / max(float(np.linalg.norm(dirv)), 1e-9)
            depth = float(c["depth"])
            p1 = scalp_project(p0 + dirv * depth, 0.0)[0]
            _, n0 = scalp_project(p0, 0.0)
            t0 = -float(h_spec.get("root_extend", 0.0))
            ts = np.linspace(t0, 1.0, rows)
            for i in range(rows):
                tt = float(ts[i])
                if tt < 0.0:
                    # a few mm below the scalp boundary, resting on the forehead skin
                    q = p0 + (p0 - p1) * (-tt)
                    loc = q
                    lift = 0.0014 + 0.0010 * (i / max(1.0, rows - 1.0))
                    grid[i, j, :] = loc + n0 * lift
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
        uv = core.grid_uvs(us_b, vs, rect, AS, flip_u=bool(c.get("flip_u", False)),
                           uu_crop=tuple(h_spec["u_crop"]), vv_crop=tuple(h_spec["v_crop"]))
        ob = _add_mesh_object(f"HL B · Hairline {c['name']}", verts, faces, uv, collB, mat_hairline, "B",
                              "HL Card Hairline")
        b_objs.append(ob)

    # ================================================================ C · braid segment
    br = spec["braid"]
    axis_pts = []
    for xy in br["axis_xy"]:
        hit, nor, idx, dist = bvh.ray_cast(Vector((float(xy[0]), float(xy[1]), 1.8)), Vector((0.0, 0.0, -1.0)))
        if hit is None:
            raise RuntimeError(f"braid axis ray missed the scalp at {xy}")
        hit = np.array(hit, dtype=np.float64)
        nor = np.array(nor, dtype=np.float64)
        if np.dot(nor, hit - HEAD_CENTER) < 0:
            nor = -nor
        axis_pts.append(hit + nor * float(br["axis_lift"]))
    axis_dense = core.catmull_rom(np.asarray(axis_pts, dtype=np.float64), n_per_seg=24)
    axis = core.resample(axis_dense, 180)
    saa = np.linspace(0.0, 1.0, len(axis))
    T_a = np.gradient(axis, axis=0)
    T_a = T_a / np.maximum(np.linalg.norm(T_a, axis=1, keepdims=True), 1e-9)
    hint = axis - HEAD_CENTER[None, :]
    N_a = hint - T_a * np.sum(hint * T_a, axis=1, keepdims=True)
    N_a = N_a / np.maximum(np.linalg.norm(N_a, axis=1, keepdims=True), 1e-9)
    N_a = core._smooth(N_a, 4)
    N_a = N_a - T_a * np.sum(N_a * T_a, axis=1, keepdims=True)
    N_a = N_a / np.maximum(np.linalg.norm(N_a, axis=1, keepdims=True), 1e-9)
    B_a = np.cross(T_a, N_a)

    r_h = float(br["helix_radius"])
    r_b = float(br["bundle_radius"])
    twists = float(br["twists"])
    phase0 = float(br["phase0"])
    rows_b, cols_b = int(br["rows"]), int(br["cols"])
    et = float(br["end_taper"])
    floor = float(br["end_width_floor"])
    t_b = np.linspace(0.0, 1.0, rows_b)
    width_factor = floor + (1.0 - floor) * core.smoothstep(0.0, et, t_b) * core.smoothstep(0.0, et, 1.0 - t_b)
    c_objs = []
    for k in range(3):
        phi = core.TWO_PI * twists * saa + core.TWO_PI * k / 3.0 + phase0
        C_k = axis + r_h * (np.cos(phi)[:, None] * N_a + np.sin(phi)[:, None] * B_a)
        Rn_k = np.cos(phi)[:, None] * N_a + np.sin(phi)[:, None] * B_a
        S_k = core.arclen(C_k)
        target = np.linspace(S_k[0], S_k[-1], rows_b)
        Cr = np.stack([np.interp(target, S_k, C_k[:, d]) for d in range(3)], axis=-1)
        Rnr = np.stack([np.interp(target, S_k, Rn_k[:, d]) for d in range(3)], axis=-1)
        T_k = np.gradient(Cr, axis=0)
        T_k = T_k / np.maximum(np.linalg.norm(T_k, axis=1, keepdims=True), 1e-9)
        Rnr = Rnr - T_k * np.sum(Rnr * T_k, axis=1, keepdims=True)
        Rnr = Rnr / np.maximum(np.linalg.norm(Rnr, axis=1, keepdims=True), 1e-9)
        B_k = np.cross(T_k, Rnr)
        hw_b = r_b * float(br["bundle_halfwidth"]) * width_factor
        depth_b = r_b * float(br["bundle_depth"]) * width_factor
        rib = core.ribbon(Cr, T_k, Rnr, B_k, hw_b, depth_b, cols=cols_b, profile_name=br["profile"])
        rect = cells[br["cell"]]["rect"]
        flip = bool(br["flip_us"][k])
        uv = core.grid_uvs(rib["us"], t_b, rect, AS, flip_u=flip, uu_crop=tuple(br["u_crop"]),
                           vv_crop=tuple(br["v_crop"]))
        ob = _add_mesh_object(f"HL C · Braid bundle {k + 1}", rib["verts"], rib["faces"], uv, collC, mat_card,
                              "C", "HL Card")
        c_objs.append(ob)

    # ================================================================ lights & cameras
    lcoll = _new_coll(scene, "HL · Lights")
    _add_area_light(scene, lcoll, "HL Key", (1.35, -3.0, 2.05), (0.0, -1.38, 0.80), 72.0, 1.4, (1.0, 0.97, 0.93))
    _add_area_light(scene, lcoll, "HL Fill", (-1.55, -2.55, 0.95), (0.0, -1.40, 0.75), 18.0, 2.0, (0.85, 0.92, 1.0))
    _add_area_light(scene, lcoll, "HL Rim Right", (1.05, 0.15, 1.55), (0.0, -1.22, 0.85), 70.0, 0.7, (1.0, 0.86, 0.74))
    _add_area_light(scene, lcoll, "HL Rim Left", (-0.95, 0.25, 1.35), (0.0, -1.22, 0.80), 48.0, 0.6, (1.0, 0.90, 0.80))
    _add_area_light(scene, lcoll, "HL Top", (0.20, -0.55, 2.25), (0.0, -1.20, 1.00), 42.0, 1.0, (1.0, 0.96, 0.92))

    cams = {}
    cams["CamA"] = _place_camera(scene, "CamA", (0.27, -1.475, 0.575), (0.62, -1.0, 0.12), 0.86, 70.0)
    cams["CamA_front"] = _place_camera(scene, "CamA_front", (0.24, -1.47, 0.60), (0.20, -1.0, 0.05), 0.86, 70.0)
    cams["CamB"] = _place_camera(scene, "CamB", (0.0, -1.48, 0.905), (0.14, -1.0, 0.10), 0.46, 70.0)
    cams["CamB_side"] = _place_camera(scene, "CamB_side", (0.10, -1.42, 0.895), (0.85, -1.0, 0.14), 0.48, 70.0)
    cams["CamC"] = _place_camera(scene, "CamC", (-0.03, -1.26, 1.045), (-0.42, -1.0, 0.62), 0.62, 65.0)
    cams["CamC_front"] = _place_camera(scene, "CamC_front", (-0.04, -1.25, 1.04), (0.10, -1.0, 0.38), 0.62, 65.0)
    cams["CamAll"] = _place_camera(scene, "CamAll", (0.02, -1.33, 0.76), (0.72, -1.0, 0.22), 1.25, 55.0)
    cams["CamAll_front"] = _place_camera(scene, "CamAll_front", (0.0, -1.38, 0.74), (0.10, -1.0, 0.12), 1.25, 55.0)
    scene.camera = cams["CamAll"]

    # ---------------------------------------------------------------- metrics
    def station_stats(objs):
        v = sum(len(o.data.vertices) for o in objs)
        t = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
        return {"objects": len(objs), "verts": v, "tris": t}

    metrics["stations"] = {
        "A_curl_lock": {**station_stats(a_objs), "cards": len(a_objs),
                        "detail": {o.name: [len(o.data.vertices), sum(len(p.vertices) - 2 for p in o.data.polygons)] for o in a_objs}},
        "B_hairline": {**station_stats(b_objs), "cards": len(b_objs),
                       "detail": {o.name: [len(o.data.vertices), sum(len(p.vertices) - 2 for p in o.data.polygons)] for o in b_objs}},
        "C_braid_segment": {**station_stats(c_objs), "cards": len(c_objs),
                            "detail": {o.name: [len(o.data.vertices), sum(len(p.vertices) - 2 for p in o.data.polygons)] for o in c_objs}},
    }
    metrics["total_hair"] = {
        "objects": len(a_objs) + len(b_objs) + len(c_objs),
        "verts": sum(len(o.data.vertices) for o in a_objs + b_objs + c_objs),
        "tris": sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in a_objs + b_objs + c_objs),
    }
    metrics["head"] = {"head_materials": head_mats, "head_has_texture": bool(head_has_img),
                       "scalp_verts_eval": int(len(V)), "hairline_loop_len": int(n_loop),
                       "hairline_d_range": [float(ds.min()), float(ds.max())],
                       "axis_length": float(core.arclen(axis)[-1])}
    metrics["lights"] = {o.name: [o.location[:], o.data.energy] for o in lcoll.objects}
    metrics["cameras"] = {k: list(v.location) for k, v in cams.items()}

    # deselect everything and save
    for o in list(bpy.context.view_layer.objects):
        try:
            o.select_set(False)
        except Exception:
            pass
    bpy.context.view_layer.objects.active = None
    out = review / "hair_lab.blend"
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
    (review / "lab_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("[lab] saved", out)
    print("[lab] metrics", json.dumps(metrics["total_hair"]), json.dumps(metrics["stations"]))
    print("[lab] head", json.dumps(metrics["head"]))


if __name__ == "__main__":
    main()
