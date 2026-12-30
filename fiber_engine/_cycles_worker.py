"""Real render worker using Blender hair Curves + Cycles (run with `blender -b -P`).

Instead of custom tube meshes, every strand becomes a **native Blender hair
curve** (`bpy.data.hair_curves`): Cycles renders it as a smooth round 3D fiber
(`cycles_curves.shape = 'THICK'`), with real antialiasing and native hair nodes
(`Hair Info`, `Geometry.Normal`).

Job JSON:
    strands      .npz with the frozen StrandSet
    width/height final cell resolution (px)
    render_scale integer supersampling (2 = render at double size, box reduce)
    samples      samples per pixel for emission passes (color, normal, ...)
    ao_samples   camera samples for the AO pass
    ao_node_samples  AO rays per sample (ShaderNodeAmbientOcclusion)
    ao_dist_h    occlusion distance as a fraction of cell height
    ao_div       AO resolution divisor (8 = 1/8)
    ao_blur_px   AO smoothing radius in low-resolution pixels (2)
    min_radius_px minimum visible radius (final cell px)
    z_depth      depth scale (z_card -> scene px)
    seed         Cycles seed

Passes (all rendered by Cycles; 16-bit RGBA PNG, Raw):
    normal  : Geometry.Normal of the curve -> 0.5 + 0.5*n
    color   : Col attribute (root->tip color) -> linear emission
    flow    : Flow attribute (XY tangent) -> emission
    pack    : R = Hair Info Intercept (root->tip), G = Hair Info Random (strand ID),
              B = Clump attribute (clump ID)
    depth   : Camera Data View Z Depth normalized (0.5 = plane)
    ao      : ShaderNodeAmbientOcclusion (ray-traced in Cycles) at 1/ao_div resolution,
              coverage-weighted smoothed + bilinear upsample (clump AO)

The worker reduces supersampling with coverage-weighted averaging and writes
`passes.npz` (target resolution, float32, top-down) + `meta.json`.
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np


# --------------------------------------------------------------------------- #
# hair curves construction
# --------------------------------------------------------------------------- #
def _build_hair_curves(strands: dict, width: int, height: int, z_depth: float, min_radius_px: float):
    pts = strands["points"].astype(np.float64)          # (N, S, 3) H units
    rad = strands["radius"].astype(np.float64)          # (N, S)
    fade = strands["alpha_prof"].astype(np.float64)     # (N, S)
    N, S = rad.shape
    target = strands["t"].astype(np.float64)
    root_col = strands["root_col"].astype(np.float64)
    tip_col = strands["tip_col"].astype(np.float64)
    color_pow = float(strands["color_pow"])
    cid = strands["clump_id"].astype(np.float64)

    P = np.empty((N, S, 3), dtype=np.float32)
    P[..., 0] = pts[..., 0] * height
    P[..., 1] = pts[..., 1] * height
    P[..., 2] = (pts[..., 2] - 0.5) * height * z_depth

    # per-point radius: real strand taper; ends do not collapse to zero
    r_eff = rad * height * np.power(np.clip(fade, 0.0, 1.0), 0.35)
    if min_radius_px > 0.0:
        r_eff = np.maximum(r_eff, min_radius_px)
    r_eff = np.maximum(r_eff, 1e-3)

    # per-point 3D tangent -> normalized XY flow (x right, y up)
    T = np.empty((N, S, 3), dtype=np.float64)
    T[:, 1:-1] = pts[:, 2:] - pts[:, :-2]
    T[:, 0] = pts[:, 1] - pts[:, 0]
    T[:, -1] = pts[:, -1] - pts[:, -2]
    tx = T[..., 0]
    ty = T[..., 1]
    fl = np.maximum(np.hypot(tx, ty), 1e-9)
    flow = np.stack([0.5 + 0.5 * tx / fl, 0.5 + 0.5 * ty / fl], axis=-1)  # (N, S, 2)

    # per-point root->tip color
    tp = np.power(np.clip(target, 0.0, 1.0), color_pow)
    col = root_col[:, None, :] * (1.0 - tp[None, :, None]) + tip_col[:, None, :] * tp[None, :, None]
    col = np.clip(col, 0.0, 1.0)

    flow_rgba = np.concatenate([
        flow, np.ones((N, S, 1)), np.ones((N, S, 1)),
    ], axis=-1).astype(np.float32)
    col_rgba = np.concatenate([col, np.ones((N, S, 1))], axis=-1).astype(np.float32)
    clump_vals = np.repeat(cid[:, None], S, axis=1).astype(np.float32)

    return {
        "positions": P, "radius": r_eff.astype(np.float32),
        "col": col_rgba, "flow": flow_rgba, "clump": clump_vals,
        "segments": S, "n_curves": N,
    }


def _make_curves_object(geo, name="FS_HairCurves"):
    cu = bpy.data.hair_curves.new(name)
    S = int(geo["segments"])
    N = int(geo["n_curves"])
    cu.add_curves([S] * N)
    cu.points.foreach_set("position", np.ascontiguousarray(geo["positions"], dtype=np.float32).reshape(-1))
    cu.points.foreach_set("radius", np.ascontiguousarray(geo["radius"], dtype=np.float32).reshape(-1))
    a_col = cu.attributes.new("Col", "FLOAT_COLOR", "POINT")
    a_col.data.foreach_set("color", np.ascontiguousarray(geo["col"], dtype=np.float32).reshape(-1))
    a_flow = cu.attributes.new("Flow", "FLOAT_COLOR", "POINT")
    a_flow.data.foreach_set("color", np.ascontiguousarray(geo["flow"], dtype=np.float32).reshape(-1))
    a_clump = cu.attributes.new("Clump", "FLOAT", "POINT")
    a_clump.data.foreach_set("value", np.ascontiguousarray(geo["clump"], dtype=np.float32).reshape(-1))
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob, cu


# --------------------------------------------------------------------------- #
# materials / passes
# --------------------------------------------------------------------------- #
def _new_mat(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    for node in list(nt.nodes):
        nt.nodes.remove(node)
    return mat, nt


def _read_png_float(path):
    img = bpy.data.images.load(str(path))
    try:
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape(h, w, 4)[::-1].copy()  # top-down
    finally:
        bpy.data.images.remove(img)
    return arr


def _downsample(rgb, alpha, S, height, width):
    """Coverage-weighted SxS box downsample -> (straight rgb, mean alpha)."""
    if S <= 1:
        return rgb.astype(np.float32), alpha.astype(np.float32)
    C = rgb.shape[-1]
    prem = (rgb * alpha[..., None]).reshape(height, S, width, S, C).sum(axis=(1, 3))
    asum = alpha.reshape(height, S, width, S).sum(axis=(1, 3))
    a_out = asum / float(S * S)
    rgb_out = np.where(asum[..., None] > 1e-8, prem / np.maximum(asum[..., None], 1e-8), 0.0)
    return rgb_out.astype(np.float32), a_out.astype(np.float32)


def _box_blur2d(a, radius, passes=2):
    """Separable box blur with edge replication (float32)."""
    if radius <= 0:
        return a.astype(np.float32)
    out = a.astype(np.float32)
    k = 2 * radius + 1
    for _ in range(passes):
        for axis in (0, 1):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (radius, radius)
            ap = np.pad(out, pad, mode="edge")
            cs = np.cumsum(ap, axis=axis, dtype=np.float64)
            zero_shape = list(cs.shape); zero_shape[axis] = 1
            cs = np.concatenate([np.zeros(zero_shape, dtype=np.float64), cs], axis=axis)
            if axis == 0:
                out = ((cs[k:k + out.shape[0]] - cs[:out.shape[0]]) / k).astype(np.float32)
            else:
                out = ((cs[:, k:k + out.shape[1]] - cs[:, :out.shape[1]]) / k).astype(np.float32)
    return out


def _upsample_bilinear(arr, out_h, out_w):
    """Upsample (h, w) -> (out_h, out_w) with bilinear interpolation."""
    h, w = arr.shape[:2]
    if h == out_h and w == out_w:
        return arr.astype(np.float32)
    ys = (np.arange(out_h, dtype=np.float64) + 0.5) * h / out_h - 0.5
    xs = (np.arange(out_w, dtype=np.float64) + 0.5) * w / out_w - 0.5
    ys = np.clip(ys, 0.0, h - 1.0)
    xs = np.clip(xs, 0.0, w - 1.0)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (ys - y0).astype(np.float32)
    fx = (xs - x0).astype(np.float32)
    a = arr.astype(np.float32)
    top = a[y0][:, x0] * (1.0 - fx)[None, :] + a[y0][:, x1] * fx[None, :]
    bot = a[y1][:, x0] * (1.0 - fx)[None, :] + a[y1][:, x1] * fx[None, :]
    return (top * (1.0 - fy)[:, None] + bot * fy[:, None]).astype(np.float32)


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main():
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("usage: blender -b -P _cycles_worker.py -- job.json")
    job_path = Path(argv[argv.index("--") + 1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    work = job_path.parent
    width = int(job["width"])
    height = int(job["height"])
    S = max(1, min(int(job.get("render_scale", 2)), 4))
    Wr, Hr = width * S, height * S
    z_depth = float(job.get("z_depth", 0.05))
    samples = int(job.get("samples", 16))
    ao_samples = int(job.get("ao_samples", 64))
    ao_node_samples = int(job.get("ao_node_samples", 16))
    ao_dist_h = float(job.get("ao_dist_h", 0.03))
    ao_div = max(1, int(job.get("ao_div", 8)))
    denoise_ao = bool(job.get("denoise_ao", False))
    min_radius = float(job.get("min_radius_px", 0.35)) * S
    seed = int(job.get("seed", 0))
    cam_z = 2000.0
    wanted = list(job.get("passes") or ["normal", "color", "flow", "pack", "depth", "ao"])

    t_all = time.time()
    timings = {}
    t0 = time.time()
    strands = np.load(job["strands"])
    geo = _build_hair_curves(
        {k: strands[k] for k in strands.files}, Wr, Hr, z_depth, min_radius_px=min_radius
    )
    timings["geometry"] = round(time.time() - t0, 3)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.seed = seed
    scene.cycles.use_animated_seed = False
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.cycles.max_bounces = 0
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = Wr
    scene.render.resolution_y = Hr
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "16"
    scene.render.image_settings.compression = 15
    scene.view_settings.view_transform = "Raw"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.threads_mode = "AUTO"
    try:
        scene.cycles_curves.shape = "THICK"
        scene.cycles_curves.subdivisions = 2
    except Exception as exc:
        print("cycles_curves:", exc)

    ob, cu = _make_curves_object(geo)
    mat, nt = _new_mat("FS_Material")
    cu.materials.append(mat)

    cam_data = bpy.data.cameras.new("FSCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = float(max(Wr, Hr))
    cam_data.clip_start = 1.0
    cam_data.clip_end = 10000.0
    cam = bpy.data.objects.new("FSCam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (Wr / 2.0, Hr / 2.0, cam_z)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    scene.camera = cam

    # unlit world (only emission / AO node passes need it)
    world = bpy.data.worlds.new("FSWorld")
    world.use_nodes = True
    scene.world = world
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Strength"].default_value = 0.0

    out = {}

    def render_simple(name, builder, pass_samples, denoise=False):
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        # builder adds nodes to the node tree and connects to the output
        _build_and_link(nt, builder)
        scene.cycles.samples = int(pass_samples)
        scene.cycles.use_denoising = bool(denoise)
        path = work / f"pass_{name}.png"
        scene.render.filepath = str(path)
        t1 = time.time()
        bpy.ops.render.render(write_still=True)
        timings[f"render_{name}"] = round(time.time() - t1, 3)
        return _read_png_float(path)

    def store_rgb(name, arr):
        rgb, a = _downsample(arr[..., :3], arr[..., 3], S, height, width)
        out[name] = rgb
        if "alpha" not in out:
            out["alpha"] = a

    if "normal" in wanted:
        arr = render_simple("normal", _build_normal, samples)
        store_rgb("normal", arr)
    if "color" in wanted:
        arr = render_simple("color", lambda nt_: _build_attr_emission(nt_, "Col"), samples)
        store_rgb("color_lin", arr)
    if "flow" in wanted:
        arr = render_simple("flow", lambda nt_: _build_attr_emission(nt_, "Flow"), samples)
        store_rgb("flow_rgb", arr)
    if "pack" in wanted:
        arr = render_simple("pack", _build_pack, samples)
        store_rgb("pack_rgb", arr)
    if "depth" in wanted:
        arr = render_simple("depth", lambda nt_: _build_depth(nt_, cam_z, Hr, z_depth), samples)
        d_rgb, a = _downsample(arr[..., :1], arr[..., 3], S, height, width)
        out["depth"] = d_rgb[..., 0]
        if "alpha" not in out:
            out["alpha"] = a
    if "ao" in wanted:
        # Ray-traced clump-scale AO: rendered at low resolution (1/ao_div)
        # to average occlusion across fibers, then bilinearly upsampled (smooth AO).
        dist = max(1.0, ao_dist_h * Hr)
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        _build_ao(nt, dist, ao_node_samples)
        aw = max(4, int(round(width / float(ao_div))))
        ah = max(4, int(round(height / float(ao_div))))
        scene.render.resolution_x = aw
        scene.render.resolution_y = ah
        scene.cycles.samples = int(ao_samples)
        scene.cycles.use_denoising = bool(denoise_ao)
        path = work / "pass_ao.png"
        scene.render.filepath = str(path)
        t1 = time.time()
        bpy.ops.render.render(write_still=True)
        timings["render_ao"] = round(time.time() - t1, 3)
        arr = _read_png_float(path)
        rgb = arr[..., :3]
        al = arr[..., 3]
        # Smooth clump-scale AO: coverage-weighted average at low resolution
        # (fills gaps from neighbours and blurs fiber-to-fiber variation) + upsample.
        ao_blur = float(job.get("ao_blur_px", 2.0))
        num = _box_blur2d(rgb[..., 0] * al, int(round(ao_blur)), passes=2) if ao_blur > 0 else rgb[..., 0] * al
        den = _box_blur2d(al, int(round(ao_blur)), passes=2) if ao_blur > 0 else al
        low = np.where(den > 1e-4, num / np.maximum(den, 1e-6), 1.0).astype(np.float32)
        out["ao"] = _upsample_bilinear(low, height, width)
        timings["ao_low_res"] = [aw, ah]
        scene.render.resolution_x = Wr
        scene.render.resolution_y = Hr

    out_npz = work / "passes.npz"
    np.savez_compressed(out_npz, **{k: np.asarray(v, dtype=np.float32) for k, v in out.items()})
    timings["total"] = round(time.time() - t_all, 3)
    meta = {
        "passes": wanted,
        "engine": "curves",
        "width": width,
        "height": height,
        "render_scale": S,
        "render_size": [Wr, Hr],
        "curves": int(geo["n_curves"]),
        "segments": int(geo["segments"]),
        "samples": samples,
        "ao_samples": ao_samples,
        "ao_node_samples": ao_node_samples,
        "ao_dist_h": ao_dist_h,
        "ao_div": ao_div,
        "ao_blur_px": float(job.get("ao_blur_px", 2.0)),
        "denoise_ao": denoise_ao,
        "min_radius_px": float(job.get("min_radius_px", 0.35)),
        "timings": timings,
    }
    (work / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- #
# node builders (add nodes to the node tree and connect to Material Output)
# --------------------------------------------------------------------------- #
def _fresh_tree(nt):
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    return out_node


def _build_normal(nt):
    out = _fresh_tree(nt)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "MULTIPLY_ADD"
    vm.inputs[1].default_value = (0.5, 0.5, 0.5)
    vm.inputs[2].default_value = (0.5, 0.5, 0.5)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(geo.outputs["Normal"], vm.inputs[0])
    nt.links.new(vm.outputs["Vector"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def _build_attr_emission(nt, attr_name):
    out = _fresh_tree(nt)
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = attr_name
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(at.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def _build_pack(nt):
    out = _fresh_tree(nt)
    comb = nt.nodes.new("ShaderNodeCombineColor")
    hi = nt.nodes.new("ShaderNodeHairInfo")
    nt.links.new(hi.outputs["Intercept"], comb.inputs[0])
    nt.links.new(hi.outputs["Random"], comb.inputs[1])
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "Clump"
    nt.links.new(at.outputs["Fac"], comb.inputs[2])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(comb.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def _build_depth(nt, cam_z, height, z_depth):
    out = _fresh_tree(nt)
    cd = nt.nodes.new("ShaderNodeCameraData")
    sub = nt.nodes.new("ShaderNodeMath")
    sub.operation = "SUBTRACT"
    sub.inputs[0].default_value = cam_z
    nt.links.new(cd.outputs["View Z Depth"], sub.inputs[1])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 1.0 / (height * z_depth)
    nt.links.new(sub.outputs[0], mul.inputs[0])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    add.use_clamp = True
    add.inputs[1].default_value = 0.5
    nt.links.new(mul.outputs[0], add.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(add.outputs[0], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def _build_ao(nt, distance, node_samples):
    out = _fresh_tree(nt)
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    try:
        ao.samples = int(node_samples)
    except Exception:
        pass
    ao.inputs["Distance"].default_value = float(distance)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(ao.outputs["AO"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def _build_and_link(nt, builder):
    builder(nt)


if __name__ == "__main__":
    main()
