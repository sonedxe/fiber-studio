"""Build the game-ready card wig on the Fiber Studio salon mannequin.

Builds a 100% hair-card hairstyle (no curves): layered tapered ribbon cards
with alpha-tested textures from Fiber Studio's card presets
(``hair_clump_straight``, ``hair_clump_wavy``, ``hair_wisps``, ``hair_baby``
and the tiling ``hair_braid_band``). Each card is 3 vertices across with an
outward bulge, per-card vertex tint and UVs running root -> tip.

Design numbers (LOD0, seed 771):
    821 cards, 43,496 triangles  (hero card-hair budget 20k-60k tris)
    LOD1: 417 cards, 14,928 tris  (gameplay)
    LOD2: 223 cards,  6,240 tris  (crowd / far)
    5 UV-mapped 4K Fiber Studio texture sets, 0 strand curves
    leaf-profile ribbons, shingled crown, braided crown of 3 tiling ribbons

Run inside Blender on a scene with the mannequin (``studio/salon_showcase.blend``
or any scene using the same mannequin ellipsoid):

    blender -b studio/salon_showcase.blend --python studio/build_card_wig.py -- \
        --lights --lods --save studio/salon_showcase.blend

The mannequin frame constants (HX, HY, HZ, RX, RY, RZ) define the head the wig
is groomed on; change them (or the guide functions) to fit another head.
"""

from __future__ import annotations

import argparse
import json
import math
import random as pyrandom
import sys
import time
from pathlib import Path

import bpy
import numpy as np

TOOL_ROOT = Path(__file__).resolve().parents[1]
TOOL_ROOT = Path(__file__).resolve().parents[1]
TEX_ROOT = TOOL_ROOT / "library" / "hair"

HX, HY, HZ = -0.30, 0.03, 1.17
RX, RY, RZ = 0.078, 0.093, 0.116
TWO_PI = 2.0 * math.pi
ZC = HZ + 0.074
_ur = (ZC - HZ) / RZ
_SR = math.sqrt(1.0 - _ur * _ur)
AX_B = RX * _SR + 0.021
AY_B = RY * _SR + 0.021
N_TW = 15.0

CARD_TEX = {
    "straight": "hair_clump_straight",
    "wavy": "hair_clump_wavy",
    "wisps": "hair_wisps",
    "baby": "hair_baby",
    "braid": "hair_braid_band",
}
PIGMENT = (0.70, 1.00, 1.06)


def smoothstep(a, b, x):
    x = np.asarray(x, dtype=np.float64)
    t = np.clip((x - a) / (b - a) if b != a else (x >= a).astype(float), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def base_radii(z):
    z = np.asarray(z, dtype=np.float64)
    zref = np.maximum(z, HZ - 0.55 * RZ)
    u = np.clip((zref - HZ) / RZ, -1.0, 1.0)
    s = np.sqrt(np.maximum(1e-4, 1.0 - u * u))
    return RX * s, RY * s


def surf_base(phi, z, clearance):
    rx, ry = base_radii(z)
    x = HX + (rx + clearance) * np.sin(phi)
    y = HY - (ry + clearance) * np.cos(phi)
    return np.stack([x, y, z], axis=-1)


def _interp3(P, s_grid, s):
    x = np.interp(s, s_grid, P[:, 0])
    y = np.interp(s, s_grid, P[:, 1])
    z = np.interp(s, s_grid, P[:, 2])
    return np.stack([x, y, z], axis=-1)


def _norm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def card_width_profile(q):
    """Leaf/flame card silhouette: narrow root, full body, tapered tip."""
    q = np.asarray(q, dtype=np.float64)
    return 0.40 + 0.60 * smoothstep(0.0, 0.32, q) * (1.0 - 0.36 * smoothstep(0.60, 1.0, q))


# --------------------------------------------------------------------------- #
# guides (silhouette curves on which card ribbons are placed)
# --------------------------------------------------------------------------- #
def make_lower_guides(prng):
    n_guides = 44
    phis = np.linspace(0.56, TWO_PI - 0.56, n_guides)
    z_start = ZC + 0.008
    s_grid = np.linspace(0.0, 1.0, 40)
    guides = []
    for phi0 in phis:
        phi0 = float(phi0 + prng.uniform(-0.03, 0.03))
        z_tip = prng.uniform(0.930, 1.015)
        L = z_start - z_tip
        lift = prng.uniform(0.007, 0.016)
        flare = prng.uniform(0.008, 0.022)
        wamp = prng.uniform(0.007, 0.015)
        wcyc = prng.uniform(1.08, 1.62)
        phase = 0.5 + 0.35 * math.sin(1.4 * phi0) + prng.uniform(-0.4, 0.4)
        twamp = prng.uniform(0.035, 0.08)
        sweep = prng.uniform(-0.16, 0.16)
        z = z_start - L * s_grid
        env = smoothstep(0.04, 0.18, s_grid)
        cl = 0.0105 + lift * smoothstep(0.0, 0.30, s_grid) + flare * s_grid ** 1.3 + wamp * np.sin(TWO_PI * wcyc * s_grid + phase) * env
        phi = phi0 + sweep * s_grid + twamp * np.cos(TWO_PI * wcyc * s_grid + phase + 0.6) * env
        P = surf_base(phi, z, cl)
        T = _norm(np.gradient(P, axis=0))
        Rh = _norm(np.stack([P[:, 0] - HX, P[:, 1] - HY, np.zeros(len(P))], axis=-1))
        Sd = _norm(np.cross(T, Rh))
        guides.append(dict(P=P, T=T, Rh=Rh, Sd=Sd, Sg=s_grid, phi0=phi0, z_start=z_start, L=L, wamp=wamp, wcyc=wcyc, phase=phase))
    return guides


def make_top_guides(prng):
    guides = []
    ys = np.linspace(-0.036, 0.085, 13)
    s_grid = np.linspace(0.0, 1.0, 28)
    for y0 in ys:
        qy = max(0.05, 1.0 - ((y0 - HY) / RY) ** 2)
        q = math.sqrt(qy)
        ax = RX * q
        az = RZ * q
        dyb = (y0 - HY) / AY_B
        x_b = AX_B * math.sqrt(max(0.03, 1.0 - dyb * dyb))
        for side in (-1, 1):
            cl_end = prng.uniform(0.015, 0.021)
            ratio = min(0.995, max(0.05, x_b / (ax + cl_end)))
            psi_x = math.asin(ratio)
            cz = (ZC - 0.006 - HZ) / (az + cl_end)
            psi_z = math.acos(min(0.995, max(0.05, cz))) if cz > 0 else 1.4
            psi_end = min(psi_x, psi_z)
            lift = prng.uniform(0.009, 0.016)
            psi = psi_end * smoothstep(0.0, 1.0, s_grid)
            cl = 0.003 + lift * smoothstep(0.15, 1.0, s_grid)
            wamp = prng.uniform(0.0, 0.0025)
            ph0 = prng.uniform(0, 3)
            xx = HX + side * ((ax + cl) * np.sin(psi) + wamp * np.sin(TWO_PI * 1.4 * s_grid + ph0) * s_grid)
            yy = y0 + 0.006 * np.sin(np.pi * s_grid) * side * 0.2
            zz = HZ + (az + cl) * np.cos(psi)
            P = np.stack([xx, yy, zz], axis=-1)
            nrm = _norm(np.stack([P[:, 0] - HX, P[:, 1] - HY, P[:, 2] - HZ], axis=-1))
            T = _norm(np.gradient(P, axis=0))
            E = np.array([0.0, 1.0, 0.0])[None, :] - T * T[:, 1:2]
            E = _norm(E)
            guides.append(dict(P=P, T=T, N=nrm, E=E, Sg=s_grid, side=side, y0=y0))
    return guides


# --------------------------------------------------------------------------- #
# card mesh builder (3 verts across, smooth, per-card tint vertex color)
# --------------------------------------------------------------------------- #
class CardMesh:
    def __init__(self, key: str):
        self.key = key
        self.verts: list[tuple[float, float, float]] = []
        self.faces: list[tuple[int, int, int, int]] = []
        self.loops_uv: list[tuple[float, float]] = []
        self.colors: list[tuple[float, float, float, float]] = []
        self.n_cards = 0
        self._n = 0

    def add(self, P, N_out, Sd, widths, bulge, u_crop, v_crop, flip_u, tint, v_values=None):
        R = len(P)
        w = np.asarray(widths, dtype=np.float64)
        if w.ndim == 0:
            w = np.full(R, float(w))
        bg = np.asarray(bulge, dtype=np.float64)
        if bg.ndim == 0:
            bg = np.full(R, float(bg))
        base = self._n
        for i in range(R):
            c = P[i]
            left = c - Sd[i] * (w[i] * 0.5)
            mid = c + N_out[i] * bg[i]
            right = c + Sd[i] * (w[i] * 0.5)
            self.verts.extend([tuple(left), tuple(mid), tuple(right)])
            self.colors.extend([(tint[0], tint[1], tint[2], 1.0)] * 3)
        self._n += 3 * R
        ul, ur = u_crop
        if flip_u:
            ul, ur = ur, ul
        um = (ul + ur) * 0.5
        if v_values is None:
            v_values = np.linspace(v_crop[0], v_crop[1], R)
        for i in range(R - 1):
            a0, a1, a2 = base + i * 3, base + i * 3 + 1, base + i * 3 + 2
            b0, b1, b2 = base + (i + 1) * 3, base + (i + 1) * 3 + 1, base + (i + 1) * 3 + 2
            va, vb = float(v_values[i]), float(v_values[i + 1])
            for (p0, p1, q1, q0, ua, ub) in ((a0, a1, b1, b0, ul, um), (a1, a2, b2, b1, um, ur)):
                self.faces.append((p0, p1, q1, q0))
                self.loops_uv.extend([(ua, va), (ub, va), (ub, vb), (ua, vb)])
        self.n_cards += 1

    def build(self, name: str, mat, coll):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update()
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        uvl = mesh.uv_layers.new(name="UVMap")
        uvl.data.foreach_set("uv", np.asarray(self.loops_uv, dtype=np.float32).reshape(-1))
        col = mesh.color_attributes.new(name="tint", type="FLOAT_COLOR", domain="POINT")
        col.data.foreach_set("color", np.asarray(self.colors, dtype=np.float32).reshape(-1))
        mesh.materials.append(mat)
        mesh.update()
        ob = bpy.data.objects.new(name, mesh)
        coll.objects.link(ob)
        return ob


def _card_tint(rng, mean=1.0, spread=0.06):
    t = float(np.clip(rng.normal(mean, spread), 0.20, 1.25))
    e = float(rng.uniform(-1.0, 1.0))
    return (t * (1.0 + 0.03 * e), t * (1.0 + 0.004 * e), t * (1.0 - 0.035 * e))


# --------------------------------------------------------------------------- #
# materials
# --------------------------------------------------------------------------- #
def make_card_material(name, rid, tex_dir, repeat=False):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (1100, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (760, 0)
    links.new(bsdf.outputs[0], out.inputs["Surface"])
    uv = nodes.new("ShaderNodeTexCoord"); uv.location = (-1500, 0)

    def tex(suffix, cs, loc):
        p = tex_dir / f"{rid}_{suffix}.png"
        img = bpy.data.images.get(f"{rid}_{suffix}.png") or bpy.data.images.load(str(p), check_existing=True)
        img.colorspace_settings.name = cs
        n = nodes.new("ShaderNodeTexImage"); n.image = img; n.location = loc
        n.interpolation = "Linear"; n.extension = "REPEAT" if repeat else "CLIP"
        links.new(uv.outputs["UV"], n.inputs["Vector"])
        return n

    color_n = tex("color", "sRGB", (-1200, 420))
    ao_n = tex("ao", "Non-Color", (-1200, 140))
    spec_n = tex("specular", "Non-Color", (-1200, -140))
    nrm_n = tex("normal", "Non-Color", (-1200, -420))
    tang_n = tex("tangent", "Non-Color", (-1200, -700))

    # Base color = color * per-card tint * pigment * ao
    attr = nodes.new("ShaderNodeAttribute"); attr.attribute_name = "tint"; attr.location = (-980, 560)
    vm1 = nodes.new("ShaderNodeVectorMath"); vm1.operation = "MULTIPLY"; vm1.location = (-720, 440)
    links.new(color_n.outputs["Color"], vm1.inputs[0])
    links.new(attr.outputs["Color"], vm1.inputs[1])
    vm_p = nodes.new("ShaderNodeVectorMath"); vm_p.operation = "MULTIPLY"; vm_p.location = (-540, 440)
    vm_p.inputs[1].default_value = PIGMENT
    links.new(vm1.outputs["Vector"], vm_p.inputs[0])
    ao_mr = nodes.new("ShaderNodeMapRange"); ao_mr.location = (-920, 200)
    ao_mr.inputs["From Min"].default_value = 0.0
    ao_mr.inputs["From Max"].default_value = 1.0
    ao_mr.inputs["To Min"].default_value = 0.18
    ao_mr.inputs["To Max"].default_value = 1.0
    links.new(ao_n.outputs["Color"], ao_mr.inputs["Value"])
    vm2 = nodes.new("ShaderNodeVectorMath"); vm2.operation = "MULTIPLY"; vm2.location = (-360, 420)
    links.new(vm_p.outputs["Vector"], vm2.inputs[0])
    links.new(ao_mr.outputs["Result"], vm2.inputs[1])
    links.new(vm2.outputs["Vector"], bsdf.inputs["Base Color"])

    # Alpha: alpha-tested coverage (game-style masked card, no ghost film on wisps)
    gt = nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.location = (430, 260)
    gt.inputs[1].default_value = 0.38
    links.new(color_n.outputs["Alpha"], gt.inputs[0])
    links.new(gt.outputs[0], bsdf.inputs["Alpha"])

    # Roughness from specular mask
    r_mr = nodes.new("ShaderNodeMapRange"); r_mr.location = (-620, -140)
    r_mr.inputs["From Min"].default_value = 0.0
    r_mr.inputs["From Max"].default_value = 1.0
    r_mr.inputs["To Min"].default_value = 0.34
    r_mr.inputs["To Max"].default_value = 0.07
    links.new(spec_n.outputs["Color"], r_mr.inputs["Value"])
    links.new(r_mr.outputs["Result"], bsdf.inputs["Roughness"])

    # Normal map
    nm = nodes.new("ShaderNodeNormalMap"); nm.location = (-620, -420)
    nm.inputs["Strength"].default_value = 0.80
    links.new(nrm_n.outputs["Color"], nm.inputs["Color"])
    links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    # Tangent = decode(tangent map) in the UV tangent frame
    tangent_node = nodes.new("ShaderNodeTangent"); tangent_node.location = (-900, -700)
    tangent_node.direction_type = "UV_MAP"
    tangent_node.uv_map = "UVMap"
    geo = nodes.new("ShaderNodeNewGeometry"); geo.location = (-900, -860)
    cross_b = nodes.new("ShaderNodeVectorMath"); cross_b.operation = "CROSS_PRODUCT"; cross_b.location = (-620, -760)
    links.new(geo.outputs["Normal"], cross_b.inputs[0])
    links.new(tangent_node.outputs["Tangent"], cross_b.inputs[1])
    dec = nodes.new("ShaderNodeVectorMath"); dec.operation = "MULTIPLY_ADD"; dec.location = (-900, -560)
    dec.inputs[1].default_value = (2.0, 2.0, 2.0)
    dec.inputs[2].default_value = (-1.0, -1.0, -1.0)
    links.new(tang_n.outputs["Color"], dec.inputs[0])
    sep = nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-680, -560)
    links.new(dec.outputs["Vector"], sep.inputs["Vector"])
    sc_t = nodes.new("ShaderNodeVectorMath"); sc_t.operation = "SCALE"; sc_t.location = (-420, -680)
    links.new(tangent_node.outputs["Tangent"], sc_t.inputs[0])
    links.new(sep.outputs["X"], sc_t.inputs["Scale"])
    sc_b = nodes.new("ShaderNodeVectorMath"); sc_b.operation = "SCALE"; sc_b.location = (-420, -840)
    links.new(cross_b.outputs["Vector"], sc_b.inputs[0])
    links.new(sep.outputs["Y"], sc_b.inputs["Scale"])
    t_add = nodes.new("ShaderNodeVectorMath"); t_add.operation = "ADD"; t_add.location = (-200, -760)
    links.new(sc_t.outputs["Vector"], t_add.inputs[0])
    links.new(sc_b.outputs["Vector"], t_add.inputs[1])
    t_norm = nodes.new("ShaderNodeVectorMath"); t_norm.operation = "NORMALIZE"; t_norm.location = (0, -760)
    links.new(t_add.outputs["Vector"], t_norm.inputs[0])
    links.new(t_norm.outputs["Vector"], bsdf.inputs["Tangent"])

    bsdf.inputs["Anisotropic"].default_value = 0.93
    bsdf.inputs["Anisotropic Rotation"].default_value = 0.0
    bsdf.inputs["Coat Weight"].default_value = 0.20
    bsdf.inputs["Coat Roughness"].default_value = 0.12
    bsdf.inputs["Specular IOR Level"].default_value = 0.75
    bsdf.inputs["IOR"].default_value = 1.45
    try:
        mat.surface_render_method = "DITHERED"
    except Exception:
        pass
    for attr_name, val in (("use_backface_culling", False), ("use_transparent_shadow", True)):
        try:
            setattr(mat, attr_name, val)
        except Exception:
            pass
    return mat


def make_solid_material(name, rgb, rough=0.65, spec=0.35):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    return mat


# --------------------------------------------------------------------------- #
# cap / braid core
# --------------------------------------------------------------------------- #
def clear_old_wig():
    for o in list(bpy.data.objects):
        if o.name.startswith(("Hair · ", "Hair Cards · ", "Card Hair · ", "Card Wig · ")) or o.name == "Wig Cap":
            bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.materials):
        if m.name.startswith(("FS · Hair", "FS Cards", "FS · Braid")):
            bpy.data.materials.remove(m)
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)


def build_scalp_cap(coll, mat, res=(48, 14, 56, 16)):
    """Scalp cap: full dome above the braid line, open at the face below it."""
    eps = 0.0045
    th_cut = math.acos(max(-0.99, min(0.99, (ZC - 0.004 - HZ) / RZ)))

    def patch(phis, thetas):
        verts, faces = [], []
        nphi, nth = len(phis), len(thetas)
        for th in thetas:
            st, ct = math.sin(th), math.cos(th)
            for ph in phis:
                verts.append((HX + (RX + eps) * st * math.sin(ph), HY - (RY + eps) * st * math.cos(ph), HZ + (RZ + eps) * ct))
        for i in range(nth - 1):
            for j in range(nphi - 1):
                a = i * nphi + j
                faces.append((a, a + 1, a + nphi + 1, a + nphi))
        return verts, faces

    n1, m1, n2, m2 = res
    v1, f1 = patch(np.linspace(0.0, TWO_PI, n1), np.linspace(0.035, th_cut, m1))
    v2, f2 = patch(np.linspace(0.52, TWO_PI - 0.52, n2), np.linspace(th_cut, 2.02, m2))
    off = len(v1)
    verts = v1 + v2
    faces = f1 + [(a + off, b + off, c + off, d + off) for (a, b, c, d) in f2]
    me = bpy.data.meshes.new("Card Wig · Scalp Cap")
    me.from_pydata(verts, [], faces)
    me.update()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.materials.append(mat)
    ob = bpy.data.objects.new("Card Wig · Scalp Cap", me)
    coll.objects.link(ob)
    return ob


def build_braid_core(coll, mat, nseg=72, nside=8):
    r_core = 0.0078
    verts = []
    for i in range(nseg):
        u = i / nseg
        th = TWO_PI * u
        P = np.array([HX + AX_B * math.sin(th), HY - AY_B * math.cos(th), ZC + 0.003 * math.sin(2 * th + 0.4)])
        P2 = np.array([HX + AX_B * math.sin(th + 0.02), HY - AY_B * math.cos(th + 0.02), ZC + 0.003 * math.sin(2 * (th + 0.02) + 0.4)])
        T = P2 - P; T /= np.linalg.norm(T)
        R = np.array([math.sin(th), -math.cos(th), 0.0])
        B = np.cross(R, T); B /= np.linalg.norm(B)
        for j in range(nside):
            a = TWO_PI * j / nside
            p = P + r_core * (math.cos(a) * R * 1.18 + math.sin(a) * B * 0.92)
            verts.append(tuple(p))
    faces = []
    for i in range(nseg):
        i2 = (i + 1) % nseg
        for j in range(nside):
            j2 = (j + 1) % nside
            faces.append((i * nside + j, i2 * nside + j, i2 * nside + j2, i * nside + j2))
    me = bpy.data.meshes.new("Card Wig · Braid Core")
    me.from_pydata(verts, [], faces)
    me.update()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.materials.append(mat)
    ob = bpy.data.objects.new("Card Wig · Braid Core", me)
    coll.objects.link(ob)
    return ob


# --------------------------------------------------------------------------- #
# braid (3 braided strand ribbons + dark core & flyaway wisps)
# --------------------------------------------------------------------------- #
def add_braid(cards, rng, coll, core_mat, rows_twist=16, n_wisps=18, core_res=(72, 8)):
    build_braid_core(coll, core_mat, *core_res)
    n_rows = int(round(N_TW * rows_twist))
    us = np.linspace(0.0, 1.0, n_rows + 1)
    th = TWO_PI * us
    P_ring = np.stack([HX + AX_B * np.sin(th), HY - AY_B * np.cos(th), ZC + 0.003 * np.sin(2 * th + 0.4)], axis=-1)
    T_ring = _norm(np.gradient(P_ring, axis=0))
    R_rad = np.stack([np.sin(th), -np.cos(th), np.zeros_like(th)], axis=-1)
    B_vec = _norm(np.cross(R_rad, T_ring))
    RO = 0.0084
    w_base = 0.0270
    u_span = 0.90
    for k in range(3):
        phase = TWO_PI * k / 3.0
        wobble = 0.10 * np.sin(2 * TWO_PI * us + 1.3 * k + 0.4)
        phi = TWO_PI * N_TW * us + phase + wobble
        E = np.cos(phi)[:, None] * B_vec + np.sin(phi)[:, None] * R_rad
        E = _norm(E)
        C = P_ring + RO * E
        Tc = _norm(np.gradient(C, axis=0))
        E = _norm(E - Tc * np.sum(E * Tc, axis=1, keepdims=True))
        S = _norm(np.cross(Tc, E))
        widths = w_base * (1.0 + 0.055 * np.sin(TWO_PI * 3.0 * us + 1.7 * k))
        bulge = 0.0058 * (1.0 + 0.05 * np.cos(TWO_PI * 2.0 * us + 0.9 * k))
        seg = np.linalg.norm(np.diff(C, axis=0), axis=1)
        arc = np.concatenate([[0.0], np.cumsum(seg)])
        # one full texture pass (v 0..1) covers L_tex in world units along the strand
        L_tex = 4.0 * (w_base / u_span)
        v_row = arc / L_tex + 0.31 * k
        tint = _card_tint(rng, 0.31 + 0.02 * k, 0.04)
        cards["braid"].add(C, E, S, widths, bulge, (0.05, 0.95), (0.0, 1.0), False, tint, v_values=v_row)

    # wispy flyaways escaping the braid
    def ring_p(u):
        t = TWO_PI * (u % 1.0)
        return np.array([HX + AX_B * math.sin(t), HY - AY_B * math.cos(t), ZC + 0.003 * math.sin(2 * t + 0.4)])

    for j in range(n_wisps):
        u0 = float(rng.uniform(0.0, 1.0))
        P0 = ring_p(u0) + np.array([0.0, 0.0, float(rng.uniform(-0.004, 0.006))])
        th0 = TWO_PI * u0
        outv = np.array([math.sin(th0), -math.cos(th0), 0.0])
        tang = np.array([-outv[1], outv[0], 0.0])
        rows = 8
        t = np.linspace(0.0, 1.0, rows)
        Lf = float(rng.uniform(0.03, 0.08))
        outw = float(rng.uniform(0.008, 0.030))
        drift = float(rng.uniform(-0.10, 0.10))
        phase = float(rng.uniform(0, TWO_PI))
        amp = float(rng.uniform(0.002, 0.006))
        freq = float(rng.uniform(0.8, 1.6))
        Pc = P0[None, :] + (outw * t + amp * np.sin(TWO_PI * freq * t + phase) * t)[:, None] * outv[None, :]
        Pc += (drift * t + 0.004 * np.sin(TWO_PI * 1.1 * t + phase) * t)[:, None] * tang[None, :]
        Pc[:, 2] -= Lf * t ** 1.05
        Tc = _norm(np.gradient(Pc, axis=0))
        Nc = np.broadcast_to(outv[None, :], Pc.shape) - Tc * (np.zeros(rows))[:, None]
        Nc = _norm(np.broadcast_to(outv[None, :], Pc.shape) - Tc * np.sum(np.broadcast_to(outv[None, :], Pc.shape) * Tc, axis=1, keepdims=True))
        Sc = _norm(np.cross(Tc, Nc))
        w_mid = max(0.007, float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum()) * 0.17)
        cards["wisps"].add(Pc, Nc, Sc, w_mid * (1.0 - 0.35 * t), w_mid * 0.05, (0.0, 1.0), (0.0, 0.985), bool(rng.integers(0, 2)), _card_tint(rng, 0.44, 0.06))


# --------------------------------------------------------------------------- #
# main builder
# --------------------------------------------------------------------------- #
def _lod_params(lod):
    if lod == 0:
        return dict(
            base_n=2, body_n=3, outer_n=2, hero=True, wisp=True,
            top_spec=((0.0, 0.0, 0.55, 0.95, 4, 0.0005, 0.0010),
                      (0.12, 0.26, 0.45, 0.62, 4, 0.0012, 0.0032),
                      (0.42, 0.58, 0.34, 0.50, 3, 0.0018, 0.0042)),
            fringe_n=14, framing_n=5, tendril_n=14, baby_n=32, fly_n=34,
            braid_twist=16, braid_wisps=18, core_res=(72, 8), cap_res=(48, 14, 56, 16), rm=1.0, braid=True, top=True,
        )
    if lod == 1:
        return dict(
            base_n=1, body_n=2, outer_n=1, hero=True, wisp=False,
            top_spec=((0.0, 0.0, 0.58, 0.95, 3, 0.0005, 0.0010),
                      (0.16, 0.34, 0.45, 0.62, 2, 0.0014, 0.0036)),
            fringe_n=7, framing_n=3, tendril_n=8, baby_n=14, fly_n=14,
            braid_twist=9, braid_wisps=8, core_res=(44, 6), cap_res=(32, 9, 36, 10), rm=0.62, braid=True, top=True,
        )
    return dict(
        base_n=1, body_n=1, outer_n=0, hero=True, wisp=False,
        top_spec=((0.0, 0.0, 0.62, 0.95, 2, 0.0005, 0.0010),
                  (0.25, 0.45, 0.42, 0.60, 1, 0.0016, 0.0038)),
        fringe_n=0, framing_n=0, tendril_n=0, baby_n=0, fly_n=6,
        braid_twist=5, braid_wisps=4, core_res=(28, 5), cap_res=(24, 6, 28, 7), rm=0.45, braid=True, top=True,
    )


def build_all(scene=None, seed=771, verbose=True, tex_sources=None, with_braid=True, with_fringe=True, with_top=True,
              lod=0, coll=None, clear=True):
    t_start = time.time()
    scene = scene or bpy.context.scene
    if coll is None:
        coll = bpy.data.collections.get("WIG · Mannequin & Hair Cards") or scene.collection
    if clear:
        clear_old_wig()
    P = _lod_params(lod)
    rm = P["rm"]

    def RS(n):
        return max(5, int(round(n * rm)))

    rng = np.random.default_rng(seed + 100 + 1000 * lod)
    prng = pyrandom.Random(seed + 1000 * lod)

    src = {k: (CARD_TEX[k], TEX_ROOT / CARD_TEX[k]) for k in CARD_TEX}
    if tex_sources:
        src.update(tex_sources)
    cards = {k: CardMesh(k) for k in CARD_TEX}
    mats = {k: make_card_material(f"FS Cards · {k.title()}", src[k][0], src[k][1], repeat=(k == "braid")) for k in CARD_TEX}

    # scalp cap (hides gaps between card roots; dark hair base)
    build_scalp_cap(coll, make_solid_material("FS Cards · Scalp", (0.017, 0.0065, 0.0035), rough=0.62, spec=0.25), res=P["cap_res"])

    # ================================================================== lower hair
    for gi, g in enumerate(make_lower_guides(prng)):
        Sg = g["Sg"]

        def lower_card(a0, a1, b0, s_max, wf, texture, rows, jr=0.0022, jt=0.0020, tint_mean=0.42,
                       wave_extra=0.0, roll=0.0, width_factor=0.205, bulge_f=0.10):
            s = np.linspace(0.0, s_max, rows)
            Pp = _interp3(g["P"], Sg, s)
            Rh = _norm(_interp3(g["Rh"], Sg, s))
            T = _norm(_interp3(g["T"], Sg, s))
            Sd = _norm(np.cross(T, Rh))
            q = s / max(s_max, 1e-6)
            p1, p2 = float(rng.uniform(0, TWO_PI)), float(rng.uniform(0, TWO_PI))
            a = a0 * (0.38 + 0.62 * q ** 0.85) + a1 * q ** 1.45 + jr * np.sin(TWO_PI * 1.25 * s + p1) * smoothstep(0.03, 0.16, s)
            b = b0 * (0.50 + 0.60 * q ** 0.9) + jt * np.sin(TWO_PI * 1.05 * s + p2) * smoothstep(0.03, 0.16, s)
            p3 = float(rng.uniform(0, TWO_PI))
            extra = wave_extra * np.sin(TWO_PI * (1.15 * s) + p1 + 0.7) * smoothstep(0.05, 0.25, s)
            lat = (0.0018 * np.sin(TWO_PI * 0.95 * s + p3) + 0.0010 * np.sin(TWO_PI * 1.7 * s + p1)) * smoothstep(0.05, 0.25, s)
            Pc = Pp + (a + extra)[:, None] * Rh + (b + lat)[:, None] * Sd
            Tc = _norm(np.gradient(Pc, axis=0))
            Nc = Rh.copy()
            if abs(roll) > 1e-6:
                ca, sa = math.cos(roll), math.sin(roll)
                Nc = _norm(Nc * ca - _norm(np.cross(Tc, Nc)) * sa)
            Sc = _norm(np.cross(Tc, Nc))
            arc = float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum())
            prof = card_width_profile(q)
            w_mid = arc * width_factor * wf
            widths = w_mid * prof
            bulge = w_mid * bulge_f
            tint = _card_tint(rng, tint_mean)
            cards[texture].add(Pc, Nc, Sc, widths, bulge, (0.04, 0.96), (0.02, 0.985), bool(rng.integers(0, 2)), tint)

        # base (closes gaps and covers the scalp cap)
        base_sbs = (-1.0, 1.0) if P["base_n"] >= 2 else (0.0,)
        for sb in base_sbs:
            lower_card(0.002 + rng.uniform(0, 0.003), rng.uniform(0.002, 0.007), sb * rng.uniform(0.003, 0.007),
                       s_max=rng.uniform(0.84, 1.0), wf=rng.uniform(1.06, 1.16) if P["base_n"] < 2 else rng.uniform(1.02, 1.10),
                       texture="straight" if rng.random() < 0.66 else "wavy",
                       rows=RS(18), jr=0.0018, jt=0.0018, tint_mean=0.27 + rng.uniform(0.0, 0.03), roll=rng.uniform(-0.08, 0.08))
        # body
        sb_list = (-1.0, 0.0, 1.0) if P["body_n"] >= 3 else ((-1.0, 1.0) if P["body_n"] == 2 else (0.0,))
        for sb0 in sb_list:
            sb = sb0 + rng.uniform(-0.25, 0.25)
            lower_card(0.004 + rng.uniform(0, 0.007), rng.uniform(0.006, 0.016), sb * rng.uniform(0.006, 0.011),
                       s_max=rng.uniform(0.80, 1.0), wf=rng.uniform(0.96, 1.08) if P["body_n"] < 3 else rng.uniform(0.92, 1.04),
                       texture="straight" if rng.random() < 0.58 else "wavy", rows=RS(18), width_factor=0.215 if P["body_n"] < 3 else 0.205,
                       jr=0.0024, jt=0.0022, tint_mean=rng.uniform(0.31, 0.42), roll=rng.uniform(-0.15, 0.15))
        # outer
        for oi in range(P["outer_n"]):
            texture = "wisps" if rng.random() < 0.08 else ("straight" if rng.random() < 0.5 else "wavy")
            wf = rng.uniform(0.76, 0.94) if texture != "wisps" else rng.uniform(0.95, 1.15)
            lower_card(rng.uniform(0.008, 0.018), rng.uniform(0.012, 0.026), rng.uniform(-0.012, 0.012),
                       s_max=rng.uniform(0.70, 1.0), wf=wf, texture=texture, rows=RS(16),
                       jr=0.0032, jt=0.0028, tint_mean=rng.uniform(0.36, 0.48),
                       wave_extra=rng.uniform(0.0015, 0.0045), roll=rng.uniform(-0.22, 0.22))
        # hero clump
        if P["hero"]:
            lower_card(rng.uniform(0.012, 0.022), rng.uniform(0.014, 0.030), rng.uniform(-0.014, 0.014),
                       s_max=rng.uniform(0.80, 1.0), wf=rng.uniform(0.78, 0.94) if lod > 0 else rng.uniform(0.72, 0.86),
                       texture="straight" if rng.random() < 0.50 else "wavy", rows=RS(16),
                       jr=0.0040, jt=0.0036, tint_mean=rng.uniform(0.40, 0.52),
                       wave_extra=rng.uniform(0.002, 0.0055), roll=rng.uniform(-0.26, 0.26))
        # thin wisps accent
        if P["wisp"]:
            lower_card(rng.uniform(0.006, 0.016), rng.uniform(0.020, 0.040), rng.uniform(-0.016, 0.016),
                       s_max=rng.uniform(0.62, 0.95), wf=rng.uniform(1.0, 1.25), texture="wisps", rows=RS(10),
                       jr=0.004, jt=0.003, tint_mean=rng.uniform(0.42, 0.56), wave_extra=rng.uniform(0.002, 0.005),
                       roll=rng.uniform(-0.35, 0.35), width_factor=0.22)

    # ================================================================== top sweep (shingled)
    if with_top and P["top"]:
        for g in make_top_guides(prng):
            Sg = g["Sg"]
            for s0_lo, s0_hi, sp_lo, sp_hi, ncards, lift_lo, lift_hi in P["top_spec"]:
                for ci in range(ncards):
                    s0 = float(rng.uniform(s0_lo, s0_hi)) if s0_hi > s0_lo else 0.0
                    s1 = min(0.985, s0 + float(rng.uniform(sp_lo, sp_hi)))
                    if s1 - s0 < 0.18:
                        s1 = min(0.99, s0 + 0.18)
                    rows = max(6, int(round((12 * (s1 - s0) + 4) * rm)))
                    s = np.linspace(s0, s1, rows)
                    Pp = _interp3(g["P"], Sg, s)
                    N = _norm(_interp3(g["N"], Sg, s))
                    E = _norm(_interp3(g["E"], Sg, s))
                    q = (s - s0) / max(s1 - s0, 1e-6)
                    e_off = rng.uniform(-0.0055, 0.0055) + rng.uniform(-0.0025, 0.0025) * q
                    n_off = rng.uniform(lift_lo, lift_hi) + rng.uniform(0.0006, 0.0024) * q
                    p1 = float(rng.uniform(0, TWO_PI))
                    jitter = 0.0007 * np.sin(TWO_PI * 1.3 * q + p1) * smoothstep(0.05, 0.25, q)
                    Pc = Pp + (e_off + jitter)[:, None] * E + n_off[:, None] * N
                    Tc = _norm(np.gradient(Pc, axis=0))
                    roll = rng.uniform(-0.16, 0.16)
                    ca, sa = math.cos(roll), math.sin(roll)
                    Nc = _norm(N * ca - _norm(np.cross(Tc, N)) * sa)
                    Sc = _norm(np.cross(Tc, Nc))
                    arc = float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum())
                    texture = "straight" if rng.random() < 0.55 else "wavy"
                    w_mid = arc * rng.uniform(0.17, 0.21) * (1.18 if lod > 0 else 1.0)
                    prof = card_width_profile(q)
                    tint = _card_tint(rng, 0.28 if s0 == 0.0 else float(rng.uniform(0.31, 0.44)))
                    cards[texture].add(Pc, Nc, Sc, w_mid * prof, w_mid * 0.13, (0.04, 0.96), (0.02, 0.985), bool(rng.integers(0, 2)), tint)

    # ================================================================== fringe (curtain under the braid)
    if with_fringe and P["fringe_n"] > 0:
        for side in (-1.0, 1.0):
            for i in range(P["fringe_n"]):
                phi0 = side * float(rng.uniform(0.18, 0.44))
                z0 = ZC + 0.004 + float(rng.uniform(-0.002, 0.002))
                Lf = float(rng.uniform(0.065, 0.105))
                sweep = side * float(rng.uniform(0.10, 0.30))
                wamp = float(rng.uniform(0.005, 0.013))
                wf = float(rng.uniform(0.8, 1.4))
                wp = float(rng.uniform(0, TWO_PI))
                off0 = float(rng.uniform(0.0060, 0.0095))
                rows = RS(12)
                t = np.linspace(0.0, 1.0, rows)
                z = z0 - Lf * (0.55 * t + 0.45 * t ** 1.25)
                phi = phi0 + sweep * smoothstep(0.10, 1.0, t) + wamp * np.sin(TWO_PI * wf * t + wp) * t
                cl = off0 + 0.0015 * np.sin(np.pi * t) + 0.0016 * t
                Pc = surf_base(phi, z, cl)
                Tc = _norm(np.gradient(Pc, axis=0))
                Rh = _norm(np.stack([Pc[:, 0] - HX, Pc[:, 1] - HY, np.zeros(len(Pc))], axis=-1))
                Nc = Rh
                Sc = _norm(np.cross(Tc, Nc))
                arc = float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum())
                r = rng.random()
                texture = "straight" if r < 0.35 else ("wavy" if r < 0.75 else "wisps")
                w_mid = arc * (0.26 if texture != "wisps" else 0.30) * (1.15 if lod > 0 else 1.0)
                prof = card_width_profile(t)
                cards[texture].add(Pc, Nc, Sc, w_mid * prof, w_mid * 0.06, (0.04, 0.96), (0.02, 0.985), bool(rng.integers(0, 2)), _card_tint(rng, float(rng.uniform(0.35, 0.47))))

        # inner face-framing cards along the opening edges
        for side in (-1.0, 1.0):
            for i in range(P["framing_n"]):
                phi0 = side * float(rng.uniform(0.60, 0.72))
                z0 = ZC - 0.006 + float(rng.uniform(-0.003, 0.003))
                Lt = float(rng.uniform(0.17, 0.23))
                sweep = side * float(rng.uniform(0.02, 0.09))
                wamp = float(rng.uniform(0.0035, 0.0065))
                wcyc = float(rng.uniform(1.0, 1.4))
                wp = float(rng.uniform(0, TWO_PI))
                off0 = float(rng.uniform(0.0025, 0.0055))
                rows = RS(13)
                t = np.linspace(0.0, 1.0, rows)
                z = z0 - Lt * t
                env = smoothstep(0.04, 0.20, t)
                phi = phi0 + sweep * t + 0.025 * np.cos(TWO_PI * wcyc * t + wp) * env
                cl = off0 + 0.0045 * t + wamp * np.sin(TWO_PI * wcyc * t + wp) * env + 0.006 * t ** 2
                Pc = surf_base(phi, z, cl)
                Tc = _norm(np.gradient(Pc, axis=0))
                Rh = _norm(np.stack([Pc[:, 0] - HX, Pc[:, 1] - HY, np.zeros(len(Pc))], axis=-1))
                Nc = Rh
                Sc = _norm(np.cross(Tc, Nc))
                arc = float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum())
                texture = "straight" if rng.random() < 0.55 else "wavy"
                w_mid = arc * 0.15 * (1.2 if lod > 0 else 1.0)
                prof = card_width_profile(t)
                cards[texture].add(Pc, Nc, Sc, w_mid * prof, w_mid * 0.055, (0.04, 0.96), (0.02, 0.985), bool(rng.integers(0, 2)), _card_tint(rng, float(rng.uniform(0.36, 0.49))))

    # ================================================================== face-framing tendrils
    for k in range(P["tendril_n"]):
        side = -1.0 if k % 2 == 0 else 1.0
        phi0 = side * float(rng.uniform(0.62, 1.0))
        z0 = ZC - 0.008 + float(rng.uniform(-0.004, 0.004))
        Lt = float(rng.uniform(0.16, 0.25))
        sweep = side * float(rng.uniform(0.05, 0.22))
        wamp = float(rng.uniform(0.004, 0.010))
        wcyc = float(rng.uniform(1.0, 1.5))
        wp = float(rng.uniform(0, TWO_PI))
        off0 = float(rng.uniform(0.004, 0.010))
        rows = RS(13)
        t = np.linspace(0.0, 1.0, rows)
        z = z0 - Lt * t
        env = smoothstep(0.05, 0.22, t)
        phi = phi0 + sweep * t + 0.04 * np.cos(TWO_PI * wcyc * t + wp) * env
        cl = off0 + 0.006 * t + wamp * np.sin(TWO_PI * wcyc * t + wp) * env + 0.008 * t ** 2
        Pc = surf_base(phi, z, cl)
        Tc = _norm(np.gradient(Pc, axis=0))
        Rh = _norm(np.stack([Pc[:, 0] - HX, Pc[:, 1] - HY, np.zeros(len(Pc))], axis=-1))
        Nc = Rh
        Sc = _norm(np.cross(Tc, Nc))
        arc = float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum())
        texture = "wisps" if rng.random() < 0.55 else "straight"
        w_mid = arc * (0.20 if texture == "wisps" else 0.185) * (1.15 if lod > 0 else 1.0)
        prof = card_width_profile(t)
        cards[texture].add(Pc, Nc, Sc, w_mid * prof, w_mid * 0.055, (0.04, 0.96), (0.02, 0.985), bool(rng.integers(0, 2)), _card_tint(rng, float(rng.uniform(0.36, 0.49))))

    # ================================================================== baby hairs
    for k in range(P["baby_n"]):
        side = -1.0 if k % 2 == 0 else 1.0
        phi0 = side * float(rng.uniform(0.20, 0.82))
        z0 = HZ + float(rng.uniform(0.044, 0.068))
        sweep = side * float(rng.uniform(0.08, 0.28))
        drop = float(rng.uniform(0.011, 0.030))
        rows = RS(7)
        t = np.linspace(0.0, 1.0, rows)
        z = z0 - drop * t
        phi = phi0 + sweep * (t ** 1.25)
        cl = 0.0014 + 0.0018 * np.sin(np.pi * t)
        Pc = surf_base(phi, z, cl)
        Tc = _norm(np.gradient(Pc, axis=0))
        Rh = _norm(np.stack([Pc[:, 0] - HX, Pc[:, 1] - HY, np.zeros(len(Pc))], axis=-1))
        Nc = Rh
        Sc = _norm(np.cross(Tc, Nc))
        arc = float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum())
        texture = "baby" if rng.random() < 0.70 else "wisps"
        w_mid = max(0.008, arc * (0.22 if texture == "baby" else 0.30))
        cards[texture].add(Pc, Nc, Sc, w_mid * (0.92 - 0.25 * t), w_mid * 0.05, (0.04, 0.96), (0.02, 0.985), bool(rng.integers(0, 2)), _card_tint(rng, float(rng.uniform(0.38, 0.52))))

    # ================================================================== flyaway wisps
    for k in range(P["fly_n"]):
        phi0 = float(rng.uniform(0.80, TWO_PI - 0.80))
        z0 = HZ + float(rng.uniform(0.06, 0.62)) * RZ
        off0 = float(rng.uniform(0.012, 0.032))
        Lf = float(rng.uniform(0.055, 0.13))
        wamp = float(rng.uniform(0.004, 0.012))
        wf = float(rng.uniform(0.9, 1.7))
        wp = float(rng.uniform(0, TWO_PI))
        outw = float(rng.uniform(0.014, 0.038))
        drift = float(rng.uniform(-0.3, 0.3))
        rows = RS(9)
        t = np.linspace(0.0, 1.0, rows)
        z = z0 - Lf * t
        phi = phi0 + drift * t + 0.05 * np.sin(TWO_PI * wf * 0.6 * t + wp) * t
        cl = off0 + outw * t ** 1.4 + wamp * np.sin(TWO_PI * wf * t + wp) * t
        Pc = surf_base(phi, z, cl)
        Tc = _norm(np.gradient(Pc, axis=0))
        Rh = _norm(np.stack([Pc[:, 0] - HX, Pc[:, 1] - HY, np.zeros(len(Pc))], axis=-1))
        Nc = Rh
        Sc = _norm(np.cross(Tc, Nc))
        arc = float(np.linalg.norm(np.diff(Pc, axis=0), axis=1).sum())
        w_mid = max(0.007, arc * 0.17)
        cards["wisps"].add(Pc, Nc, Sc, w_mid * (1.0 - 0.35 * t) if rows > 2 else w_mid * 0.8, w_mid * 0.05, (0.0, 1.0), (0.0, 0.985), bool(rng.integers(0, 2)), _card_tint(rng, float(rng.uniform(0.42, 0.57))))

    # ================================================================== braid
    if with_braid and P["braid"]:
        core_mat = make_solid_material("FS Cards · Braid Core", (0.020, 0.0075, 0.004), rough=0.55, spec=0.3)
        add_braid(cards, rng, coll, core_mat, rows_twist=P["braid_twist"], n_wisps=P["braid_wisps"], core_res=P["core_res"])

    # ================================================================== build meshes
    objs = {}
    for key, cm in cards.items():
        if cm.n_cards == 0:
            continue
        ob = cm.build(f"Card Hair · {key.title()}", mats[key], coll)
        objs[key] = ob
        if verbose:
            print(f"[cards] {key:9s} cards={cm.n_cards:4d} verts={len(cm.verts):6d} tris={sum(len(f) - 2 for f in cm.faces):6d}")
    total_tris = sum(sum(len(f) - 2 for f in cm.faces) for cm in cards.values())
    total_cards = sum(cm.n_cards for cm in cards.values())
    if verbose:
        print(f"[cards] TOTAL cards={total_cards} tris={total_tris}  ({time.time() - t_start:.1f}s)")
    return dict(objects=objs, cards=total_cards, tris=total_tris)


def build_lods(scene, seed=771, lods=(1, 2), prefix="Card Wig · LOD", tex_sources=None):
    """Create hidden LOD collections (LOD1 mid, LOD2 far) next to the main wig."""
    results = {}
    for lod in lods:
        name = f"{prefix}{lod}"
        old = bpy.data.collections.get(name)
        if old is not None:
            for o in list(old.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(old)
        coll = bpy.data.collections.new(name)
        scene.collection.children.link(coll)
        res = build_all(scene, seed=seed, verbose=False, tex_sources=tex_sources, lod=lod, coll=coll, clear=False)
        coll.hide_render = True
        coll.hide_viewport = True
        results[lod] = {"cards": res["cards"], "tris": res["tris"], "collection": name}
    return results


def boost_hair_lights(scene=None):
    """Raise the salon rim/kicker lights so card sheen reads (optional)."""
    scene = scene or bpy.context.scene
    for name, energy in (("Light · Hair Kicker", 290.0), ("Light · Hair Rim Right", 170.0), ("Light · Rim Hair", 190.0)):
        ob = scene.objects.get(name)
        if ob is not None and ob.type == "LIGHT":
            ob.data.energy = energy
    try:
        scene.eevee.use_raytracing = False
        scene.eevee.taa_samples = 64
        scene.eevee.taa_render_samples = 64
        scene.eevee.use_shadow_jitter_viewport = False
    except Exception:
        pass


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Build the Fiber Studio game-ready card wig on the active scene.")
    ap.add_argument("--seed", type=int, default=771, help="groom seed (default 771)")
    ap.add_argument("--no-braid", action="store_true", help="skip the braided crown")
    ap.add_argument("--no-fringe", action="store_true", help="skip fringe and inner face-framing cards")
    ap.add_argument("--no-top", action="store_true", help="skip crown/top sweep cards")
    ap.add_argument("--lights", action="store_true", help="raise the salon hair rim/kicker lights")
    ap.add_argument("--save", default="", help="save the .blend to this path")
    ap.add_argument("--stats", default="", help="write build stats as JSON")
    ap.add_argument("--lods", action="store_true", help="also build hidden LOD1/LOD2 collections for crowds")
    args = ap.parse_args(argv)

    scene = bpy.context.scene
    res = build_all(scene, seed=args.seed, with_braid=not args.no_braid, with_fringe=not args.no_fringe, with_top=not args.no_top)
    if args.lights:
        boost_hair_lights(scene)
    stats = {"cards": res["cards"], "tris": res["tris"], "objects": {k: len(o.data.polygons) for k, o in res["objects"].items()}, "seed": args.seed}
    if args.lods:
        stats["lods"] = build_lods(scene, seed=args.seed)
        for lod_key, lres in stats["lods"].items():
            print(f"[card-wig] LOD{lod_key}: {lres['cards']} cards, {lres['tris']} triangles ({lres['collection']}, hidden)")
    if args.stats:
        Path(args.stats).write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    if args.save:
        out = Path(args.save).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
        print("[card-wig] saved:", out)
    print(f"[card-wig] {res['cards']} cards, {res['tris']} triangles, objects: {list(res['objects'])}")


if __name__ == "__main__":
    main()
