"""Hair Lab materials (Blender-side): atlas card material, experimental dual-lobe, clay, scalp."""

from __future__ import annotations

import bpy


def _tex(nodes, links, uv_out, path, cs, loc, *, repeat=False):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = cs
    n = nodes.new("ShaderNodeTexImage")
    n.image = img
    n.location = loc
    n.interpolation = "Linear"
    n.extension = "REPEAT" if repeat else "CLIP"
    links.new(uv_out, n.inputs["Vector"])
    return n


def _fresh_material(name):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)
    return mat, nodes, links


def _atlas_textures(nodes, links, atlas_dir, *, maps=("color", "ao", "specular", "normal", "tangent")):
    tc = nodes.new("ShaderNodeTexCoord"); tc.location = (-1700, 0)
    out = {}
    locs = {"color": (-1400, 420), "ao": (-1400, 140), "specular": (-1400, -140), "normal": (-1400, -420),
            "tangent": (-1400, -700), "flow": (-1400, -980), "alpha": (-1400, 700)}
    cs = {"color": "sRGB"}
    for m in maps:
        out[m] = _tex(nodes, links, tc.outputs["UV"], atlas_dir / f"atlas_{m}.png", cs.get(m, "Non-Color"), locs[m])
    return out


def _tangent_basis(nodes, links, nrm_tex, tang_tex, *, strength=0.95, rotate_rad=0.0):
    """Normal map + flow-rotated tangent.

    Returns ``(normal_out, tangent_out, bitangent_out)`` where the tangent is
    the flow-mapped tangent (optionally rotated around the normal by
    ``rotate_rad``) and bitangent = normalize(N x T).
    """
    import math

    nm = nodes.new("ShaderNodeNormalMap"); nm.location = (-900, -420)
    nm.inputs["Strength"].default_value = strength
    links.new(nrm_tex.outputs["Color"], nm.inputs["Color"])
    tangent_node = nodes.new("ShaderNodeTangent"); tangent_node.location = (-1250, -760)
    tangent_node.direction_type = "UV_MAP"
    tangent_node.uv_map = "UVMap"
    cross_b = nodes.new("ShaderNodeVectorMath"); cross_b.operation = "CROSS_PRODUCT"; cross_b.location = (-1000, -900)
    links.new(nm.outputs["Normal"], cross_b.inputs[0])
    links.new(tangent_node.outputs["Tangent"], cross_b.inputs[1])
    dec = nodes.new("ShaderNodeVectorMath"); dec.operation = "MULTIPLY_ADD"; dec.location = (-1250, -620)
    dec.inputs[1].default_value = (2.0, 2.0, 2.0)
    dec.inputs[2].default_value = (-1.0, -1.0, -1.0)
    links.new(tang_tex.outputs["Color"], dec.inputs[0])
    sep = nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-1030, -620)
    links.new(dec.outputs["Vector"], sep.inputs["Vector"])
    sc_t = nodes.new("ShaderNodeVectorMath"); sc_t.operation = "SCALE"; sc_t.location = (-800, -700)
    links.new(tangent_node.outputs["Tangent"], sc_t.inputs[0])
    links.new(sep.outputs["X"], sc_t.inputs["Scale"])
    sc_b = nodes.new("ShaderNodeVectorMath"); sc_b.operation = "SCALE"; sc_b.location = (-800, -860)
    links.new(cross_b.outputs["Vector"], sc_b.inputs[0])
    links.new(sep.outputs["Y"], sc_b.inputs["Scale"])
    t_add = nodes.new("ShaderNodeVectorMath"); t_add.operation = "ADD"; t_add.location = (-600, -780)
    links.new(sc_t.outputs["Vector"], t_add.inputs[0])
    links.new(sc_b.outputs["Vector"], t_add.inputs[1])
    t0 = nodes.new("ShaderNodeVectorMath"); t0.operation = "NORMALIZE"; t0.location = (-400, -780)
    links.new(t_add.outputs["Vector"], t0.inputs[0])
    b0 = nodes.new("ShaderNodeVectorMath"); b0.operation = "NORMALIZE"; b0.location = (-200, -980)
    b0c = nodes.new("ShaderNodeVectorMath"); b0c.operation = "CROSS_PRODUCT"; b0c.location = (-400, -980)
    links.new(nm.outputs["Normal"], b0c.inputs[0])
    links.new(t0.outputs["Vector"], b0c.inputs[1])
    links.new(b0c.outputs["Vector"], b0.inputs[0])
    t_out = t0.outputs["Vector"]
    if abs(rotate_rad) > 1e-6:
        t1 = nodes.new("ShaderNodeVectorMath"); t1.operation = "SCALE"; t1.location = (0, -700)
        links.new(t0.outputs["Vector"], t1.inputs[0]); t1.inputs["Scale"].default_value = math.cos(rotate_rad)
        b1 = nodes.new("ShaderNodeVectorMath"); b1.operation = "SCALE"; b1.location = (0, -900)
        links.new(b0.outputs["Vector"], b1.inputs[0]); b1.inputs["Scale"].default_value = math.sin(rotate_rad)
        add_r = nodes.new("ShaderNodeVectorMath"); add_r.operation = "ADD"; add_r.location = (180, -800)
        links.new(t1.outputs["Vector"], add_r.inputs[0]); links.new(b1.outputs["Vector"], add_r.inputs[1])
        rot = nodes.new("ShaderNodeVectorMath"); rot.operation = "NORMALIZE"; rot.location = (360, -800)
        links.new(add_r.outputs["Vector"], rot.inputs[0])
        t_out = rot.outputs["Vector"]
    return nm.outputs["Normal"], t_out, b0.outputs["Vector"]


def make_card_material(name, atlas_dir, *, alpha_threshold=0.38, pigment=(0.80, 0.75, 0.72),
                       normal_strength=0.95, rough_min=0.26, rough_max=0.06, coat=0.18,
                       coat_roughness=0.12, spec_level=0.75, anisotropy=0.93):
    """Fiber Studio card material driven by the lab atlas (same graph idea as v0.8)."""
    mat, nodes, links = _fresh_material(name)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (1100, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (760, 0)
    links.new(bsdf.outputs[0], out.inputs["Surface"])
    T = _atlas_textures(nodes, links, atlas_dir)

    vm_p = nodes.new("ShaderNodeVectorMath"); vm_p.operation = "MULTIPLY"; vm_p.location = (-720, 440)
    vm_p.inputs[1].default_value = tuple(pigment)
    links.new(T["color"].outputs["Color"], vm_p.inputs[0])
    ao_mr = nodes.new("ShaderNodeMapRange"); ao_mr.location = (-1000, 200)
    ao_mr.inputs["From Min"].default_value = 0.0
    ao_mr.inputs["From Max"].default_value = 1.0
    ao_mr.inputs["To Min"].default_value = 0.25
    ao_mr.inputs["To Max"].default_value = 1.0
    links.new(T["ao"].outputs["Color"], ao_mr.inputs["Value"])
    vm2 = nodes.new("ShaderNodeVectorMath"); vm2.operation = "MULTIPLY"; vm2.location = (-480, 420)
    links.new(vm_p.outputs["Vector"], vm2.inputs[0])
    links.new(ao_mr.outputs["Result"], vm2.inputs[1])
    links.new(vm2.outputs["Vector"], bsdf.inputs["Base Color"])

    gt = nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.location = (430, 260)
    gt.inputs[1].default_value = float(alpha_threshold)
    links.new(T["color"].outputs["Alpha"], gt.inputs[0])
    links.new(gt.outputs[0], bsdf.inputs["Alpha"])

    r_mr = nodes.new("ShaderNodeMapRange"); r_mr.location = (-700, -140)
    r_mr.inputs["From Min"].default_value = 0.0
    r_mr.inputs["From Max"].default_value = 1.0
    r_mr.inputs["To Min"].default_value = float(rough_min)
    r_mr.inputs["To Max"].default_value = float(rough_max)
    links.new(T["specular"].outputs["Color"], r_mr.inputs["Value"])
    links.new(r_mr.outputs["Result"], bsdf.inputs["Roughness"])

    n_out, t_out, _ = _tangent_basis(nodes, links, T["normal"], T["tangent"], strength=normal_strength)
    links.new(n_out, bsdf.inputs["Normal"])
    links.new(t_out, bsdf.inputs["Tangent"])

    bsdf.inputs["Anisotropic"].default_value = float(anisotropy)
    bsdf.inputs["Anisotropic Rotation"].default_value = 0.0
    bsdf.inputs["Coat Weight"].default_value = float(coat)
    bsdf.inputs["Coat Roughness"].default_value = float(coat_roughness)
    bsdf.inputs["Specular IOR Level"].default_value = float(spec_level)
    bsdf.inputs["IOR"].default_value = 1.45
    mat.use_fake_user = True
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


def make_dual_lobe_material(name, atlas_dir, *, alpha_threshold=0.38, pigment=(0.98, 1.25, 1.55),
                            normal_strength=0.85, lobe1_angle=0.22, lobe2_angle=-0.12,
                            primary=(0.97, 0.94, 0.89), primary_gain=0.065, diffuse_gain=0.92,
                            secondary_gain=0.20):
    """Experimental Kajiya-Kay-style dual-lobe card shader (diffuse + 2 anisotropic lobes).

    Uses the baked atlas colour/alpha/AO/specular/normal/tangent maps.  The two
    anisotropic lobes use tangents rotated +-around the card normal to separate
    the sharp primary (white) highlight from the wider tinted secondary lobe.
    """
    mat, nodes, links = _fresh_material(name)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (1400, 0)
    T = _atlas_textures(nodes, links, atlas_dir)

    # base colour: colour * pigment * AO
    vm_p = nodes.new("ShaderNodeVectorMath"); vm_p.operation = "MULTIPLY"; vm_p.location = (-760, 440)
    vm_p.inputs[1].default_value = tuple(pigment)
    links.new(T["color"].outputs["Color"], vm_p.inputs[0])
    ao_mr = nodes.new("ShaderNodeMapRange"); ao_mr.location = (-1000, 200)
    ao_mr.inputs["To Min"].default_value = 0.30
    ao_mr.inputs["To Max"].default_value = 1.0
    links.new(T["ao"].outputs["Color"], ao_mr.inputs["Value"])
    base = nodes.new("ShaderNodeVectorMath"); base.operation = "MULTIPLY"; base.location = (-520, 420)
    links.new(vm_p.outputs["Vector"], base.inputs[0])
    links.new(ao_mr.outputs["Result"], base.inputs[1])

    # alpha
    gt = nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.location = (430, 420)
    gt.inputs[1].default_value = float(alpha_threshold)
    links.new(T["color"].outputs["Alpha"], gt.inputs[0])

    # normal & tangents
    n_out, t0_out, b0_out = _tangent_basis(nodes, links, T["normal"], T["tangent"], strength=normal_strength)
    # rotated tangents for lobe 1 / lobe 2
    import math

    def rotated(angle, loc):
        c = nodes.new("ShaderNodeVectorMath"); c.operation = "SCALE"; c.location = loc
        links.new(t0_out, c.inputs[0]); c.inputs["Scale"].default_value = math.cos(angle)
        s = nodes.new("ShaderNodeVectorMath"); s.operation = "SCALE"; s.location = (loc[0], loc[1] - 150)
        links.new(b0_out, s.inputs[0]); s.inputs["Scale"].default_value = math.sin(angle)
        a = nodes.new("ShaderNodeVectorMath"); a.operation = "ADD"; a.location = (loc[0] + 180, loc[1] - 60)
        links.new(c.outputs["Vector"], a.inputs[0]); links.new(s.outputs["Vector"], a.inputs[1])
        nn = nodes.new("ShaderNodeVectorMath"); nn.operation = "NORMALIZE"; nn.location = (loc[0] + 340, loc[1] - 60)
        links.new(a.outputs["Vector"], nn.inputs[0])
        return nn.outputs["Vector"]

    t1 = rotated(lobe1_angle, (-200, -700))
    t2 = rotated(lobe2_angle, (-200, -1000))

    # roughness from specular map
    def rough_range(lo, hi, loc):
        mr = nodes.new("ShaderNodeMapRange"); mr.location = loc
        mr.inputs["To Min"].default_value = lo
        mr.inputs["To Max"].default_value = hi
        links.new(T["specular"].outputs["Color"], mr.inputs["Value"])
        return mr.outputs["Result"]

    r1 = rough_range(0.16, 0.28, (-500, -180))
    r2 = rough_range(0.34, 0.50, (-500, -340))

    # diffuse
    diff = nodes.new("ShaderNodeBsdfDiffuse"); diff.location = (420, 260)
    d_col = nodes.new("ShaderNodeVectorMath"); d_col.operation = "SCALE"; d_col.location = (150, 320)
    links.new(base.outputs["Vector"], d_col.inputs[0]); d_col.inputs["Scale"].default_value = float(diffuse_gain)
    links.new(d_col.outputs["Vector"], diff.inputs["Color"])
    diff.inputs["Roughness"].default_value = 0.55
    links.new(n_out, diff.inputs["Normal"])

    # lobe 1: primary white anisotropic
    a1 = nodes.new("ShaderNodeBsdfAnisotropic"); a1.location = (420, 20)
    a1.inputs["Color"].default_value = (primary[0] * primary_gain, primary[1] * primary_gain, primary[2] * primary_gain, 1.0)
    a1.inputs["Anisotropy"].default_value = 0.65
    a1.inputs["Rotation"].default_value = 0.0
    links.new(r1, a1.inputs["Roughness"])
    links.new(n_out, a1.inputs["Normal"])
    links.new(t1, a1.inputs["Tangent"])

    # lobe 2: wider tinted secondary
    a2 = nodes.new("ShaderNodeBsdfAnisotropic"); a2.location = (420, -260)
    a2_col = nodes.new("ShaderNodeVectorMath"); a2_col.operation = "SCALE"; a2_col.location = (150, -220)
    links.new(base.outputs["Vector"], a2_col.inputs[0]); a2_col.inputs["Scale"].default_value = float(secondary_gain)
    links.new(a2_col.outputs["Vector"], a2.inputs["Color"])
    a2.inputs["Anisotropy"].default_value = 0.45
    a2.inputs["Rotation"].default_value = 0.0
    links.new(r2, a2.inputs["Roughness"])
    links.new(n_out, a2.inputs["Normal"])
    links.new(t2, a2.inputs["Tangent"])

    add1 = nodes.new("ShaderNodeAddShader"); add1.location = (720, 160)
    links.new(diff.outputs[0], add1.inputs[0]); links.new(a1.outputs[0], add1.inputs[1])
    add2 = nodes.new("ShaderNodeAddShader"); add2.location = (880, 60)
    links.new(add1.outputs[0], add2.inputs[0]); links.new(a2.outputs[0], add2.inputs[1])

    trans = nodes.new("ShaderNodeBsdfTransparent"); trans.location = (880, 320)
    mix = nodes.new("ShaderNodeMixShader"); mix.location = (1120, 120)
    links.new(gt.outputs[0], mix.inputs[0])
    links.new(trans.outputs[0], mix.inputs[1])
    links.new(add2.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    mat.use_fake_user = True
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


def make_clay_material(name="HL Clay"):
    mat, nodes, links = _fresh_material(name)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (300, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (0, 0)
    bsdf.inputs["Base Color"].default_value = (0.42, 0.43, 0.45, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat.use_fake_user = True
    return mat


def make_scalp_material(name="HL Scalp"):
    mat, nodes, links = _fresh_material(name)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (300, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (0, 0)
    bsdf.inputs["Base Color"].default_value = (0.030, 0.016, 0.011, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.60
    bsdf.inputs["Specular IOR Level"].default_value = 0.30
    links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat
