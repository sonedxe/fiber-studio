"""Embed the Hair Lab v0.9 result + evaluation twin into the CURRENT Blender scene (salon showcase).

Idempotent: removes any previous "HAIR LAB v0.9 · Elara" station(s) and rebuilds them
from the lab atlas + lab_spec.json:

  - copy of Elara's head + scalp (appended from models/elara/elara.blend, never saved there),
  - HAIR LAB v0.9 resources: A curl lock, B hairline strip, C braid segment;
  - TWO busts on the salon counter left of the v0.8 wig stand:
      * "HL Live · Root"       CARD material (tuned per eval: darker/less saturated pigment, calmer gloss)
      * "HL Live · Clay Root"  CLAY twin (same geometry, neutral gray) for geometry comparison;
  - LabCam (close-up, card bust) + EvalCam (both busts) + ShotCam framing the whole counter,
  - "HL Live · Lab Key" area light for the new station (5 W),
  - moves the 3D viewport view to the two busts so the result is visible immediately.

Run inside Blender (also via the Blender MCP execute_blender_code tool):

    exec(compile(open("/abs/path/studio/hair_lab/scene_embed.py").read(),
                 ".../scene_embed.py", "exec"), {"__name__": "__main__", "__file__": ".../scene_embed.py"})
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
TOOL_ROOT = LAB.parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
if str(LAB.parent) not in sys.path:
    sys.path.insert(0, str(LAB.parent))

import core  # noqa: E402
import materials as M  # noqa: E402

HEAD_CENTER = np.array([-0.006, -1.17, 0.70])
COLL_NAME = "HAIR LAB v0.9 · Elara"
CAMS_NAME = "HAIR LAB v0.9 · Cameras & Light"
ROOT_NAME = "HL Live · Root"
CLAY_ROOT_NAME = "HL Live · Clay Root"

# card bust / clay twin placement on the counter (world)
CARD = dict(S=0.28, X=-0.605, Y=0.03, Z=0.905)
CLAY = dict(S=0.26, X=-0.855, Y=0.03, Z=0.905)
# Elara anchor: head-centre x/y, bust bottom z
AX, AY, AZ = 0.0, -1.17, -0.29

# Tuned material for the salon (eval V11 recipe, pigment compensated for the brighter salon lights)
TUNED = dict(pigment=(0.075, 0.135, 0.19), rough_min=0.56, rough_max=0.30, coat=0.0,
             coat_roughness=0.15, spec_level=0.45, anisotropy=0.55)


def _new_coll(name):
    old = bpy.data.collections.get(name)
    if old is not None:
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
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
    ob["hl_live"] = True
    return ob


def _solid_material(name, rgb, rough=0.58):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (300, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (0, 0)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat.use_fake_user = True
    return mat


def _root_loc(place):
    s = place["S"]
    return (place["X"] - s * AX, place["Y"] - s * AY, place["Z"] - s * AZ)


def embed(save=False):
    scene = bpy.context.scene
    review = core.REVIEW_DIR
    atlas_dir = review / "atlas"
    layout = json.loads((atlas_dir / "atlas_layout.json").read_text(encoding="utf-8"))
    AS = layout["atlas_size"]
    cells = layout["cells"]
    spec = core.load_spec()
    mspec = spec["materials"]
    studio = TOOL_ROOT / "studio"

    # ---------------------------------------------------------------- cleanup previous embed
    for nm in (COLL_NAME, CAMS_NAME):
        old = bpy.data.collections.get(nm)
        if old is not None:
            for o in list(old.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(old)
    for nm in (ROOT_NAME, CLAY_ROOT_NAME, "HL Live · LabCam", "HL Live · EvalCam", "HL Live · Lab Key"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.materials):
        if m.name in ("HL Card", "HL Card Hairline", "HL DualLobe", "HL DualLobe Hairline", "HL Clay", "HL Scalp",
                      "HL Skin") and m.users <= 1:
            bpy.data.materials.remove(m)

    coll = _new_coll(COLL_NAME)
    clight = _new_coll(CAMS_NAME)

    # ---------------------------------------------------------------- append Elara head + scalp
    with bpy.data.libraries.load(str(core.ELARA_BLEND), link=False) as (df, dt):
        dt.objects = [n for n in ("m-head", "m-scalp") if n in df.objects]
    loaded = [o for o in dt.objects if o is not None]
    head = next(o for o in loaded if o.name.startswith("m-head"))
    scalp = next(o for o in loaded if o.name.startswith("m-scalp"))
    for o in loaded:
        o["hl_live"] = True
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
        o.hide_render = False
        o.hide_viewport = False
        o.hide_set(False)

    # ---------------------------------------------------------------- materials
    atlas_images = []
    common = dict(pigment=TUNED["pigment"], normal_strength=mspec["normal_strength"],
                  rough_min=TUNED["rough_min"], rough_max=TUNED["rough_max"], coat=TUNED["coat"],
                  coat_roughness=TUNED["coat_roughness"], spec_level=TUNED["spec_level"],
                  anisotropy=TUNED["anisotropy"])
    mat_card = M.make_card_material("HL Card", atlas_dir, alpha_threshold=mspec["alpha_threshold"], **common)
    mat_hairline = M.make_card_material("HL Card Hairline", atlas_dir,
                                        alpha_threshold=mspec["hairline_alpha_threshold"], **common)
    M.make_dual_lobe_material("HL DualLobe", atlas_dir, alpha_threshold=mspec["alpha_threshold"],
                              pigment=TUNED["pigment"], normal_strength=mspec["normal_strength"],
                              primary_gain=0.065, diffuse_gain=0.92, secondary_gain=0.20)
    M.make_dual_lobe_material("HL DualLobe Hairline", atlas_dir, alpha_threshold=mspec["hairline_alpha_threshold"],
                              pigment=TUNED["pigment"], normal_strength=mspec["normal_strength"],
                              primary_gain=0.065, diffuse_gain=0.92, secondary_gain=0.20)
    mat_clay = M.make_clay_material()
    mat_scalp = _solid_material("HL Scalp", (0.006, 0.003, 0.0022), 0.62)
    mat_skin = _solid_material("HL Skin", (0.075, 0.058, 0.050), 0.58)
    # clay twin: darker neutral gray so the forms read under the bright salon lights
    clay_bsdf = next(n for n in mat_clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    clay_bsdf.inputs["Base Color"].default_value = (0.045, 0.047, 0.050, 1.0)
    clay_bsdf.inputs["Roughness"].default_value = 0.55
    for m in (mat_card, mat_hairline):
        m.use_fake_user = True
        atlas_images += [n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    scalp.data.materials.clear()
    scalp.data.materials.append(mat_scalp)
    head.data.materials.clear()
    head.data.materials.append(mat_skin)

    # ---------------------------------------------------------------- scalp boundary + BVH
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

    live_objs = []

    # ================================================================ A · curl lock
    for key in ("main", "secondary", "wisp"):
        c = spec["curl_lock"][key]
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
        live_objs.append(_add_mesh_object(f"HL A · {key}", rib["verts"], rib["faces"], uv, coll, mat_card, "A", "HL Card"))

    # ================================================================ B · hairline cards
    h_spec = spec["hairline"]
    Cwt = np.asarray(h_spec["crown_target"], dtype=np.float64)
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
        uv = core.grid_uvs(us_b, vs, rect, AS, flip_u=bool(c.get("flip_u", False)),
                           uu_crop=tuple(h_spec["u_crop"]), vv_crop=tuple(h_spec["v_crop"]))
        live_objs.append(_add_mesh_object(f"HL B · Hairline {c['name']}", verts, faces, uv, coll, mat_hairline, "B",
                                          "HL Card Hairline"))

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
    axis = core.resample(core.catmull_rom(np.asarray(axis_pts, dtype=np.float64), n_per_seg=24), 180)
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
    saa = np.linspace(0.0, 1.0, len(axis))
    rows_b, cols_b = int(br["rows"]), int(br["cols"])
    et = float(br["end_taper"])
    floor = float(br["end_width_floor"])
    t_b = np.linspace(0.0, 1.0, rows_b)
    width_factor = floor + (1.0 - floor) * core.smoothstep(0.0, et, t_b) * core.smoothstep(0.0, et, 1.0 - t_b)
    for k in range(3):
        phi = core.TWO_PI * float(br["twists"]) * saa + core.TWO_PI * k / 3.0 + float(br["phase0"])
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
        uv = core.grid_uvs(rib["us"], t_b, rect, AS, flip_u=bool(br["flip_us"][k]),
                           uu_crop=tuple(br["u_crop"]), vv_crop=tuple(br["v_crop"]))
        live_objs.append(_add_mesh_object(f"HL C · Braid bundle {k + 1}", rib["verts"], rib["faces"], uv, coll,
                                          mat_card, "C", "HL Card"))

    # ---------------------------------------------------------------- roots: card bust + clay twin
    root = bpy.data.objects.new(ROOT_NAME, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.05
    root.location = _root_loc(CARD)
    root.scale = (CARD["S"],) * 3
    coll.objects.link(root)
    root["hl_live"] = True
    for o in loaded + live_objs:
        o.parent = root
        o.matrix_parent_inverse.identity()

    clay_root = bpy.data.objects.new(CLAY_ROOT_NAME, None)
    clay_root.empty_display_type = "PLAIN_AXES"
    clay_root.empty_display_size = 0.05
    clay_root.location = _root_loc(CLAY)
    clay_root.scale = (CLAY["S"],) * 3
    coll.objects.link(clay_root)
    clay_root["hl_live"] = True
    clay_objs = []
    bpy.context.view_layer.update()
    dg2 = bpy.context.evaluated_depsgraph_get()
    for child in list(root.children):
        # bake the evaluated mesh (modifiers applied) so the clay twin never re-evaluates
        # modifiers whose targets still point at the card bust (e.g. scalp Shrinkwrap -> m-head)
        ev = child.evaluated_get(dg2)
        mesh = bpy.data.meshes.new_from_object(ev, depsgraph=dg2)
        mesh.name = "HL Clay Twin Mesh · " + child.name
        mesh.materials.clear()
        mesh.materials.append(mat_clay)
        dup = bpy.data.objects.new("HL Clay Twin · " + child.name, mesh)
        dup["hl_live"] = True
        coll.objects.link(dup)
        dup.location = child.location
        dup.rotation_euler = child.rotation_euler
        dup.scale = child.scale
        dup.parent = clay_root
        dup.matrix_parent_inverse.identity()
        dup.hide_render = False
        dup.hide_viewport = False
        clay_objs.append(dup)

    # ---------------------------------------------------------------- lab light + cameras
    card_head = Vector((CARD["X"], CARD["Y"], CARD["Z"] + CARD["S"] * (0.70 + 0.29)))
    clay_head = Vector((CLAY["X"], CLAY["Y"], CLAY["Z"] + CLAY["S"] * (0.70 + 0.29)))
    ld = bpy.data.lights.new("HL Live · Lab Key", "AREA")
    ld.energy = 5.0
    ld.size = 0.7
    ld.color = (1.0, 0.95, 0.90)
    lkey = bpy.data.objects.new("HL Live · Lab Key", ld)
    clight.objects.link(lkey)
    lkey.location = (card_head.x - 0.55, card_head.y - 1.05, card_head.z + 0.42)
    lkey.rotation_euler = (card_head - lkey.location).to_track_quat("-Z", "Y").to_euler()
    lkey["hl_live"] = True

    def add_cam(name, target, loc, lens):
        cd = bpy.data.cameras.new(name)
        cd.lens = float(lens)
        cam = bpy.data.objects.new(name, cd)
        clight.objects.link(cam)
        cam.location = loc
        cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam["hl_live"] = True
        return cam

    add_cam("HL Live · LabCam", (card_head.x + 0.01, card_head.y, card_head.z - 0.005),
            (card_head.x + 0.50, card_head.y - 1.02, card_head.z + 0.13), 70)
    eval_target = Vector(((CARD["X"] + CLAY["X"]) * 0.5, 0.02, 1.165))
    add_cam("HL Live · EvalCam", eval_target, (-0.375, -1.164, 1.378), 68)
    shot = bpy.data.objects.get("ShotCam")
    if shot is not None:
        shot.location = (-0.24, -2.55, 1.16)
        shot.rotation_euler = (Vector((-0.22, 0.05, 1.12)) - shot.location).to_track_quat("-Z", "Y").to_euler()
        shot.data.lens = 58.0

    # atlas images: keep them resolvable from studio/
    for im in set(atlas_images):
        if im is not None and im.filepath:
            p = Path(bpy.path.abspath(im.filepath))
            if p.exists():
                try:
                    im.filepath = bpy.path.relpath(str(p), start=str(studio))
                except Exception:
                    pass

    # ---------------------------------------------------------------- viewport: look at the two lab busts
    view_target = Vector((-0.73, 0.02, 1.17))
    view_from = Vector((-0.56, -1.02, 1.31))
    for w in bpy.context.window_manager.windows:
        for area in w.screen.areas:
            if area.type == "VIEW_3D":
                sp = area.spaces.active
                sp.shading.type = "MATERIAL"
                r3d = sp.region_3d
                if r3d is not None:
                    r3d.view_perspective = "PERSP"
                    r3d.view_location = view_target
                    r3d.view_distance = 0.78
                    r3d.view_rotation = (view_target - view_from).to_track_quat("-Z", "Y")
            area.tag_redraw()

    for o in list(bpy.context.view_layer.objects):
        try:
            o.select_set(False)
        except Exception:
            pass
    bpy.context.view_layer.objects.active = None
    try:
        bpy.context.view_layer.update()
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
    except Exception as e:
        print("[embed] redraw:", e)

    if save:
        bpy.ops.wm.save_mainfile()
    print(f"[embed] card bust root {tuple(round(v, 3) for v in root.location)} s={CARD['S']} | clay twin root "
          f"{tuple(round(v, 3) for v in clay_root.location)} s={CLAY['S']} | hair objs {len(live_objs)} (+{len(clay_objs)} clay dup)")
    return root


if __name__ == "__main__":
    embed()
