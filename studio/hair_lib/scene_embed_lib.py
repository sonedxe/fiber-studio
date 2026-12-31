"""Embed the Hair Library (0.7.1 experimental) into the CURRENT Blender scene (salon showcase).
NOT applied to the showcase: the salon scene is kept as the original wig-only showroom.

Idempotent: removes previous lab/library stations (v0.9 / earlier names) and rebuilds the 0.7.1 library stations from
review/hair_lib/atlas + studio/hair_lib/lib_spec.json:

  HAIR LIB 0.7.1 · Elara
    - card bust (right):  Elara copy + refined hairline strip v2 (5 cards) + real 3-strand braid v1,
                          material LIB · Mahogany v1 (salon-compensated pigment);
    - clay twin (left):   same geometry in neutral clay (modifiers baked, no shrinkwrap leak);
  HAIR LIB 0.7.1 · Swatches (wall)
    - C-lock, S-lock, Spiral lock hanging as product swatches on the wall (mahogany v1).

Run inside Blender (or via the Blender MCP execute_blender_code tool):
    exec(compile(open("/abs/.../studio/hair_lib/scene_embed_lib.py").read(),
                 ".../scene_embed_lib.py", "exec"), {"__name__": "__main__", "__file__": ".../scene_embed_lib.py"})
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

HEAD_CENTER = np.array([-0.006, -1.17, 0.70])
COLL_NAME = "HAIR LIB 0.7.1 · Elara"
SWATCH_COLL = "HAIR LIB 0.7.1 · Swatches"
CAMS_NAME = "HAIR LIB 0.7.1 · Cameras & Light"
ROOT_NAME = "HL Lib · Root"
CLAY_ROOT_NAME = "HL Lib · Clay Root"
CARD = dict(S=0.28, X=-0.605, Y=0.03, Z=0.905)
CLAY = dict(S=0.26, X=-0.855, Y=0.03, Z=0.905)
AX, AY, AZ = 0.0, -1.17, -0.29
SWATCH_SCALE = 0.34
SWATCH_POS = {"c": (-1.055, 0.47, 1.63), "s": (-0.855, 0.47, 1.63), "spiral": (-0.655, 0.47, 1.63)}

# profile pigments for the salon (brighter lights): mahogany lab tint (0.38,0.80,0.92) * ~0.14
SALON_TINT = {"mahogany_v1": (0.042, 0.098, 0.130), "card_v09": (0.108, 0.150, 0.198), "v11": (0.078, 0.135, 0.160)}


def _coll(scene, name):
    old = bpy.data.collections.get(name)
    if old is not None:
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def _mesh_obj(name, verts, faces, uv_v, coll, mat, live=True):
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
    if live:
        ob["hl_live"] = True
    return ob


def _solid(name, rgb, rough=0.58):
    mat, nodes, links = M._fresh_material(name)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (300, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (0, 0)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat.use_fake_user = True
    return mat


def _profile_mat(name, atlas_dir, tint, lighting, alpha):
    mat = M.make_card_material(name, atlas_dir, alpha_threshold=alpha, pigment=tuple(tint),
                               normal_strength=lighting["normal_strength"], rough_min=lighting["rough_min"],
                               rough_max=lighting["rough_max"], coat=lighting["coat"],
                               coat_roughness=lighting["coat_roughness"], spec_level=lighting["spec_level"],
                               anisotropy=lighting["anisotropy"])
    mat.use_fake_user = True
    return mat


def _hairline_cards(spec, cells, AS, coll, mat, suffix=""):
    hspec = spec["hairline"]
    Cwt = np.asarray(hspec["crown_target"], dtype=np.float64)
    _, bo, bp = _scalp_tools()
    objs = []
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
            p0 = bo(bp(dj), 0.0)[0]
            dirv = Cwt - p0; dirv = dirv / max(float(np.linalg.norm(dirv)), 1e-9)
            dscale = 1.0 if et <= 0 else (0.58 + 0.42 * float(lab.smoothstep(0.0, et, u) * lab.smoothstep(0.0, et, 1.0 - u)))
            depth = float(c["depth"]) * dscale
            p1 = bo(p0 + dirv * depth, 0.0)[0]
            _, n0 = bo(p0, 0.0)
            t0 = -float(hspec.get("root_extend", 0.0))
            ts = np.linspace(t0, 1.0, rows)
            for i in range(rows):
                tt = float(ts[i])
                if tt < 0.0:
                    q = p0 + (p0 - p1) * (-tt)
                    grid[i, j, :] = q + n0 * (0.0014 + 0.0010 * (i / max(1.0, rows - 1.0)))
                else:
                    q = p0 * (1.0 - tt) + p1 * tt
                    loc, nor = bo(q, 0.0)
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
        ob = _mesh_obj(f"HL Lib · Hairline {c['name']}", verts, faces, uv, coll, mat)
        objs.append(ob)
    return objs


_CACHE = {}


def _scalp_tools():
    """BVH + projection against Elara's scalp (uses the card bust's appended m-scalp)."""
    if "bvh" in _CACHE:
        return _CACHE["bvh"], _CACHE["proj"], _CACHE["pts"]
    scalp = _CACHE["scalp"]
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

    def proj(p, lift=0.0):
        loc, nor, idx, dist = bvh.find_nearest(Vector([float(x) for x in p]))
        loc = np.array(loc, dtype=np.float64); nor = np.array(nor, dtype=np.float64)
        if np.dot(nor, loc - HEAD_CENTER) < 0:
            nor = -nor
        return loc + nor * lift, nor

    def samp(d):
        return np.array([np.interp(d, ds, dense[:, k]) for k in range(3)], dtype=np.float64)

    _CACHE.update(bvh=bvh, proj=proj, pts=samp, scalp=scalp)
    return bvh, proj, samp


def hairline_sample_fn():
    _scalp_tools()
    return (_CACHE["pts"],)


def _braid_objs(spec, cells, AS, coll, mat):
    bspec = dict(spec["braid"])
    bvh, proj, _ = _scalp_tools()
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
    rect = cells[bspec["cell"]]["rect"]
    objs = []
    for k, st in enumerate(braid["strands"]):
        rib = st["ribbon"]
        uv = lab.grid_uvs(rib["us"], st["s"], rect, AS, flip_u=bool(bspec["flip_us"][k]),
                          uu_crop=tuple(bspec["u_crop"]), vv_crop=tuple(bspec["v_crop"]))
        objs.append(_mesh_obj(f"HL Lib · Braid {k + 1}", rib["verts"], rib["faces"], uv, coll, mat))
    return objs


def embed(save=False):
    scene = bpy.context.scene
    spec = L.load_spec()
    atlas_dir = L.ATLAS_DIR
    layout = json.loads((atlas_dir / "atlas_layout.json").read_text(encoding="utf-8"))
    AS = layout["atlas_size"]; cells = layout["cells"]
    mspec = spec["materials"]
    ARCH = mspec["alpha_threshold"]; HA = mspec["hairline_alpha_threshold"]
    studio = TOOL_ROOT / "studio"

    # ---------------- cleanup previous stations (v0.9 / v1.0 names) & their helpers
    for nm in ("HAIR LAB v0.9 · Elara", "HAIR LAB v0.9 · Cameras & Light", COLL_NAME, SWATCH_COLL, CAMS_NAME):
        old = bpy.data.collections.get(nm)
        if old is not None:
            for o in list(old.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(old)
    for o in list(bpy.data.objects):
        if o.name.startswith(("HL Live ·", "HL Lib ·")):
            bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.materials):
        if m.name.startswith(("HL ", "LIB ")) and m.users <= 1:
            bpy.data.materials.remove(m)
    _CACHE.clear()

    coll = _coll(scene, COLL_NAME)
    swatch_coll = _coll(scene, SWATCH_COLL)
    clight = _coll(scene, CAMS_NAME)

    # ---------------- materials (profile materials + salon-compensated tints)
    atlas_images = []
    mats = {}
    labels = {"card_v09": "Card v0.9", "v11": "V11", "mahogany_v1": "Mahogany v1"}
    for pid in ("card_v09", "v11", "mahogany_v1"):
        mats[pid] = _profile_mat(f"LIB · {labels[pid]}", atlas_dir, SALON_TINT[pid], mspec[pid]["lighting"], ARCH)
        mats[pid + "_hairline"] = _profile_mat(f"LIB · {labels[pid]} · hairline", atlas_dir, SALON_TINT[pid],
                                               mspec[pid]["lighting"], HA)
    for m in mats.values():
        atlas_images += [n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    mat_clay = M.make_clay_material("LIB Clay")
    cb = next(n for n in mat_clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    cb.inputs["Base Color"].default_value = (0.045, 0.047, 0.050, 1.0); cb.inputs["Roughness"].default_value = 0.55
    mat_skin = _solid("LIB Skin", (0.075, 0.058, 0.050), 0.58)
    mat_scalp = _solid("LIB Scalp", (0.006, 0.003, 0.0022), 0.62)
    mat_card = mats["mahogany_v1"]
    mat_hl = mats["mahogany_v1_hairline"]

    # ---------------- append Elara head + scalp
    with bpy.data.libraries.load(str(lab.ELARA_BLEND), link=False) as (df, dt):
        dt.objects = [n for n in ("m-head", "m-scalp") if n in df.objects]
    loaded = [o for o in dt.objects if o is not None]
    head = next(o for o in loaded if o.name.startswith("m-head"))
    scalp = next(o for o in loaded if o.name.startswith("m-scalp"))
    for o in loaded:
        o["hl_live"] = True
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
        o.hide_render = False; o.hide_viewport = False; o.hide_set(False)
    _CACHE["scalp"] = scalp
    scalp.data.materials.clear(); scalp.data.materials.append(mat_scalp)
    head.data.materials.clear(); head.data.materials.append(mat_skin)

    # ---------------- hairline v2 + braid v1 on Elara (card bust)
    hair_objs = _hairline_cards(spec, cells, AS, coll, mat_hl) + _braid_objs(spec, cells, AS, coll, mat_card)

    # ---------------- roots: card bust + clay twin
    def root_loc(place):
        s = place["S"]
        return (place["X"] - s * AX, place["Y"] - s * AY, place["Z"] - s * AZ)

    root = bpy.data.objects.new(ROOT_NAME, None)
    root.empty_display_type = "PLAIN_AXES"; root.empty_display_size = 0.05
    root.location = root_loc(CARD); root.scale = (CARD["S"],) * 3
    coll.objects.link(root); root["hl_live"] = True
    for o in loaded + hair_objs:
        o.parent = root
        o.matrix_parent_inverse.identity()

    clay_root = bpy.data.objects.new(CLAY_ROOT_NAME, None)
    clay_root.empty_display_type = "PLAIN_AXES"; clay_root.empty_display_size = 0.05
    clay_root.location = root_loc(CLAY); clay_root.scale = (CLAY["S"],) * 3
    coll.objects.link(clay_root); clay_root["hl_live"] = True
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    for child in list(root.children):
        ev = child.evaluated_get(dg)
        mesh = bpy.data.meshes.new_from_object(ev, depsgraph=dg)
        mesh.name = "HL Lib Clay Mesh · " + child.name
        mesh.materials.clear(); mesh.materials.append(mat_clay)
        dup = bpy.data.objects.new("HL Lib Clay · " + child.name, mesh)
        dup["hl_live"] = True
        coll.objects.link(dup)
        dup.location = child.location; dup.rotation_euler = child.rotation_euler; dup.scale = child.scale
        dup.parent = clay_root; dup.matrix_parent_inverse.identity()

    # ---------------- wall swatches: C / S / Spiral locks (mahogany v1)
    swatches = []
    for key in ("c", "s", "spiral"):
        cfg = dict(spec["locks"][key]); cell = cfg.pop("cell")
        card = L.lock_card(key, **cfg)
        rib = card["ribbon"]; rect = cells[cell]["rect"]
        uv = lab.grid_uvs(rib["us"], card["t"], rect, AS, uu_crop=(0.03, 0.97), vv_crop=(0.015, 0.985))
        ob = _mesh_obj(f"HL Lib · Swatch {key.upper()}-Lock", rib["verts"], rib["faces"], uv, swatch_coll, mat_card)
        ob.location = SWATCH_POS[key]
        ob.scale = (SWATCH_SCALE,) * 3
        swatches.append(ob)

    # ---------------- light + cameras
    card_head = Vector((CARD["X"], CARD["Y"], CARD["Z"] + CARD["S"] * (0.70 + 0.29)))
    ld = bpy.data.lights.new("HL Lib · Lab Key", "AREA"); ld.energy = 5.0; ld.size = 0.7; ld.color = (1.0, 0.95, 0.90)
    lkey = bpy.data.objects.new("HL Lib · Lab Key", ld); clight.objects.link(lkey); lkey["hl_live"] = True
    lkey.location = (card_head.x - 0.55, card_head.y - 1.05, card_head.z + 0.42)
    lkey.rotation_euler = (card_head - lkey.location).to_track_quat("-Z", "Y").to_euler()

    def add_cam(name, target, loc, lens):
        cd = bpy.data.cameras.new(name); cd.lens = float(lens)
        cam = bpy.data.objects.new(name, cd); clight.objects.link(cam); cam["hl_live"] = True
        cam.location = loc
        cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
        return cam

    add_cam("HL Lib · LabCam", (card_head.x + 0.01, card_head.y, card_head.z - 0.005),
            (card_head.x + 0.50, card_head.y - 1.02, card_head.z + 0.13), 70)
    eval_target = Vector(((CARD["X"] + CLAY["X"]) * 0.5, 0.02, 1.165))
    add_cam("HL Lib · EvalCam", eval_target, (-0.375, -1.164, 1.378), 68)
    add_cam("HL Lib · SwatchCam", (-0.855, 0.47, 1.515), (-0.60, -0.82, 1.565), 70)
    shot = bpy.data.objects.get("ShotCam")
    if shot is not None:
        shot.location = (-0.28, -2.62, 1.19)
        shot.rotation_euler = (Vector((-0.26, 0.05, 1.13)) - shot.location).to_track_quat("-Z", "Y").to_euler()
        shot.data.lens = 58.0

    # atlas images: relative to studio/
    for im in set(atlas_images):
        if im is not None and im.filepath:
            p = Path(bpy.path.abspath(im.filepath))
            if p.exists():
                try:
                    im.filepath = bpy.path.relpath(str(p), start=str(studio))
                except Exception:
                    pass

    # viewport: frame the wall swatches + both busts
    vt = Vector((-0.85, 0.18, 1.34))
    vf = Vector((-0.55, -1.25, 1.52))
    for w in bpy.context.window_manager.windows:
        for area in w.screen.areas:
            if area.type == "VIEW_3D":
                sp = area.spaces.active
                sp.shading.type = "MATERIAL"
                r3d = sp.region_3d
                if r3d is not None:
                    r3d.view_perspective = "PERSP"
                    r3d.view_location = vt
                    r3d.view_distance = 1.08
                    r3d.view_rotation = (vt - vf).to_track_quat("-Z", "Y")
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
        print("[embed-v1] redraw:", e)
    if save:
        bpy.ops.wm.save_mainfile()
    print(f"[embed-v1] card bust {len(loaded) + len(hair_objs)} objs | hairline+braid {len(hair_objs)} | swatches {len(swatches)} | clay twin {len(clay_root.children)}")


if __name__ == "__main__":
    embed()
