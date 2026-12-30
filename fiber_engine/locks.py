"""Procedural hair lock generator for hair cards.

Designed for vertical strips (aspect 0.25; root at the bottom -> tip at the
top). Produces straight and wavy locks, loose wisps and baby hairs using the
same StrandSet interface as lashes/brows.
"""

from __future__ import annotations

import numpy as np

from .color import hex_to_linear
from .lashes import DEG, StrandSet, _integrate_trajectory, smoothstep
from .profiles import pchip_profile, sample_density

LOCK_DEFAULTS = {
    "count": 175,
    "x_start": 0.04,
    "x_end": 0.96,
    "density": [[0.0, 0.85], [0.25, 1.0], [0.75, 1.0], [1.0, 0.85]],
    "root_y": 0.014,
    "root_line": [[0.0, 0.0], [1.0, 0.0]],
    "root_jitter_y": 0.007,
    "length": 0.94,
    "length_profile": [[0.0, 0.58], [0.12, 0.83], [0.35, 0.97], [0.6, 1.0], [0.85, 0.93], [1.0, 0.70]],
    "length_random": 0.12,
    "lean_profile": [[0.0, -2.5], [0.5, 0.0], [1.0, 2.5]],
    "lean_jitter_deg": 3.5,
    "curl_deg": 0.0,
    "curl_profile": [[0.0, 0.8], [0.5, 1.0], [1.0, 1.1]],
    "curl_pow": 1.5,
    "curl_random": 0.25,
    "wave_amp": 0.006,
    "wave_cycles": 0.35,
    "wave_phase_base": 0.7,
    "wave_phase_jitter": 3.14159,
    "wave_amp_random": 0.25,
    "wave_cycles_random": 0.12,
    "clump_count": 3,
    "clump_strength": 0.35,
    "clump_pow": 1.5,
    "lock_taper": 0.45,
    "lock_taper_pow": 1.4,
    "root_thickness": 0.0085,
    "tip_ratio": 0.30,
    "taper_pow": 1.15,
    "thickness_random": 0.22,
    "root_fade": 0.015,
    "tip_fade": 0.04,
    "opacity": 1.0,
    "depth_spread": 0.34,
    "depth_slope": 0.04,
    "strays": 12,
    "stray_length": 0.9,
    "stray_thickness": 0.55,
    "stray_wave_mul": 1.7,
    "stray_jitter_deg": 6.0,
    "points": 32,
}

LOCK_COLOR_DEFAULTS = {
    "root": "#7d6c5a",
    "tip": "#c1b099",
    "t_pow": 1.05,
    "value_variation": 0.22,
    "hue_variation": 0.05,
}


def _params(recipe: dict):
    shape = dict(LOCK_DEFAULTS)
    shape.update(recipe.get("shape", {}))
    color = dict(LOCK_COLOR_DEFAULTS)
    color.update(recipe.get("color", {}))
    return shape, color


def _guide_traj(p_g: float, shape: dict, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean trajectory of a guide lock (no per-strand noise)."""
    length = float(shape["length"]) * float(pchip_profile(shape["length_profile"], np.array([p_g]))[0])
    lean = float(pchip_profile(shape["lean_profile"], np.array([p_g]))[0])
    wave_amp = float(shape["wave_amp"])
    wave_cycles = float(shape["wave_cycles"])
    phase = float(shape["wave_phase_base"])
    # relative guide root (X is recomputed later); return displacements
    x, y = _integrate_trajectory(0.0, 0.0, length, lean, 0.0, float(shape["curl_pow"]), wave_amp, wave_cycles, phase, t)
    return x, y


def generate_lock_strands(recipe: dict, aspect: float | None = None) -> StrandSet:
    shape, colcfg = _params(recipe)
    cell = recipe.get("cell", {})
    A = float(aspect if aspect is not None else cell.get("aspect", 0.25))
    S = int(shape.get("points", 32))
    t = np.linspace(0.0, 1.0, S)
    rng = np.random.default_rng(int(recipe.get("seed", 1)))

    count = int(shape["count"])
    if count < 1:
        raise ValueError("count must be >= 1")
    p = sample_density(rng, shape["density"], count)
    X0 = float(shape["x_start"]) * A
    X1 = float(shape["x_end"]) * A
    Xc = 0.5 * (X0 + X1)
    x_roots = X0 + p * (X1 - X0)
    root_line = pchip_profile(shape["root_line"], p) if shape.get("root_line") else 0.0

    length_curve = pchip_profile(shape["length_profile"], p)
    lean_curve = pchip_profile(shape["lean_profile"], p)

    lr = rng.random(count)
    sr = rng.random(count)
    cr = rng.random(count)
    wr = rng.random(count)
    wc = rng.random(count)
    wp = rng.random(count)
    yr = rng.random(count)
    yj = rng.random(count)
    jump = rng.random(count)

    # ------------------------- clump guides -------------------------
    G = max(1, int(round(shape.get("clump_count", 3))))
    if G == 1:
        guide_ps = np.array([0.5])
    else:
        guide_ps = np.linspace(0.06, 0.94, G)
    guides = []
    for g in range(G):
        p_g = float(guide_ps[g])
        dx, dy = _guide_traj(p_g, shape, t)
        gx_root = X0 + p_g * (X1 - X0)
        gy_line = float(pchip_profile(shape["root_line"], np.array([p_g]))[0]) if shape.get("root_line") else 0.0
        gy_root = max(0.004, float(shape["root_y"]) + gy_line)
        guides.append((gx_root + dx, gy_root + dy))
    guide_clump_ids = rng.random(G)

    # ------------------------- main trajectories -------------------------
    P = np.zeros((count, S, 2), dtype=np.float64)
    clump_ids = np.zeros(count, dtype=np.float64)
    strength = float(shape["clump_strength"])
    cpow = float(shape["clump_pow"])
    phase_base = float(shape["wave_phase_base"])
    phase_jitter = float(shape["wave_phase_jitter"])
    for i in range(count):
        length_i = float(shape["length"]) * float(length_curve[i]) * (1.0 + float(shape["length_random"]) * (2.0 * lr[i] - 1.0))
        length_i = max(0.03, length_i)
        lean_i = float(lean_curve[i]) + float(shape["lean_jitter_deg"]) * (2.0 * sr[i] - 1.0)
        curl_i = float(shape["curl_deg"]) * (1.0 + float(shape["curl_random"]) * (2.0 * cr[i] - 1.0))
        wamp = float(shape["wave_amp"]) * (1.0 + float(shape["wave_amp_random"]) * (2.0 * wr[i] - 1.0))
        wcyc = float(shape["wave_cycles"]) * (1.0 + float(shape["wave_cycles_random"]) * (2.0 * wc[i] - 1.0))
        phase = phase_base + phase_jitter * (2.0 * wp[i] - 1.0)
        y_root_i = max(0.004, float(shape["root_y"]) + float(root_line[i]) + float(shape["root_jitter_y"]) * (2.0 * yr[i] - 1.0))
        x, y = _integrate_trajectory(x_roots[i], y_root_i, length_i, lean_i, curl_i, float(shape["curl_pow"]), wamp, wcyc, phase, t)
        P[i, :, 0] = x
        P[i, :, 1] = y
        # nearest guide in X
        g = int(np.argmin(np.abs(guide_ps - p[i])))
        clump_ids[i] = guide_clump_ids[g]
        if strength > 0.0:
            w = strength * np.power(t, cpow)
            P[i, :, 0] = P[i, :, 0] * (1.0 - w) + guides[g][0] * w
            P[i, :, 1] = P[i, :, 1] * (1.0 - w) + guides[g][1] * w

    # ------------------------- lock taper -------------------------
    lock_taper = float(shape["lock_taper"])
    taper_pow = float(shape["lock_taper_pow"])
    if lock_taper > 0.0:
        factor = 1.0 - lock_taper * np.power(t, taper_pow)
        P[:, :, 0] = Xc + (P[:, :, 0] - Xc) * factor[None, :]

    # ------------------------- stray strands / flyaways -------------------------
    n_strays = int(shape.get("strays", 0))
    stray_rnd = np.zeros(max(n_strays, 0))
    if n_strays > 0:
        Ps = np.zeros((n_strays, S, 2), dtype=np.float64)
        for j in range(n_strays):
            pj = float(0.20 + 0.60 * rng.random())
            xj = X0 + pj * (X1 - X0)
            yj_root = max(0.004, float(shape["root_y"]) + float(rng.uniform(-1, 1)) * float(shape["root_jitter_y"]))
            len_j = float(shape["length"]) * float(pchip_profile(shape["length_profile"], np.array([pj]))[0]) * float(shape["stray_length"]) * (0.75 + 0.4 * rng.random())
            lean_j = float(shape["lean_profile"] and pchip_profile(shape["lean_profile"], np.array([pj]))[0]) + float(shape["stray_jitter_deg"]) * (2.0 * rng.random() - 1.0)
            wamp = float(shape["wave_amp"]) * float(shape["stray_wave_mul"]) * (0.7 + 0.6 * rng.random())
            wcyc = float(shape["wave_cycles"]) * (0.8 + 0.4 * rng.random())
            phase = 2.0 * np.pi * rng.random()
            x, y = _integrate_trajectory(xj, yj_root, max(0.03, len_j), lean_j, float(shape["curl_deg"]) * (0.6 + 0.8 * rng.random()), float(shape["curl_pow"]), wamp, wcyc, phase, t)
            Ps[j, :, 0] = x
            Ps[j, :, 1] = y
            stray_rnd[j] = rng.random()
        P_all = np.concatenate([P, Ps], axis=0)
        stray_clump = rng.random(n_strays)
        clump_ids = np.concatenate([clump_ids, stray_clump])
        n_total = count + n_strays
    else:
        P_all = P
        n_total = count

    # ------------------------- cell bounds -------------------------
    margin_x, y_min, y_max = 0.008, 0.004, 0.992
    clipped = 0
    for i in range(n_total):
        rx, ry = P_all[i, 0, 0], P_all[i, 0, 1]
        xs = P_all[i, :, 0].copy()
        ys = P_all[i, :, 1].copy()
        dxp = xs[1:] - rx
        dyp = ys[1:] - ry
        scale = 1.0
        pos = dxp > 1e-9
        if pos.any():
            scale = min(scale, float(((A - margin_x) - rx) / dxp[pos].max()))
        neg = dxp < -1e-9
        if neg.any():
            scale = min(scale, float((margin_x - rx) / dxp[neg].min()))
        posy = dyp > 1e-9
        if posy.any():
            scale = min(scale, float((y_max - ry) / dyp[posy].max()))
        negy = dyp < -1e-9
        if negy.any():
            scale = min(scale, float((y_min - ry) / dyp[negy].min()))
        if scale < 0.999:
            clipped += 1
            P_all[i, :, 0] = rx + (xs - rx) * scale
            P_all[i, :, 1] = ry + (ys - ry) * scale

    # ------------------------- thickness, alpha, color -------------------------
    tt = t[None, :]
    thick_root = np.empty(n_total, dtype=np.float64)
    for i in range(n_total):
        if i < count:
            thick_root[i] = float(shape["root_thickness"]) * (1.0 + float(shape["thickness_random"]) * (2.0 * jump[i] - 1.0))
        else:
            thick_root[i] = float(shape["root_thickness"]) * float(shape["stray_thickness"]) * (0.7 + 0.6 * stray_rnd[i - count])
    thick_root = np.maximum(thick_root, 0.0004)
    tip_ratio = float(shape["tip_ratio"])
    shape_factor = tip_ratio + (1.0 - tip_ratio) * np.power(1.0 - tt, float(shape["taper_pow"]))
    radius = (0.5 * thick_root[:, None] * shape_factor).astype(np.float32)

    fade_in = smoothstep(0.0, float(shape["root_fade"]), tt)
    tf = float(shape["tip_fade"])
    fade_out = 1.0 - smoothstep(1.0 - tf, 1.0, tt) if tf > 0.0 else 1.0
    alpha_prof = np.ascontiguousarray(np.broadcast_to(fade_in * fade_out * float(shape["opacity"]), (n_total, S))).astype(np.float32)

    root_lin = hex_to_linear(colcfg["root"])
    tip_lin = hex_to_linear(colcfg["tip"])
    vv, hv = float(colcfg["value_variation"]), float(colcfg["hue_variation"])
    val = 1.0 + vv * (2.0 * rng.random(n_total) - 1.0)
    temp = 1.0 + hv * (2.0 * rng.random(n_total) - 1.0)
    root_col = root_lin[None, :] * val[:, None] * np.stack([temp, np.ones(n_total), 2.0 - temp], axis=1)
    tip_col = tip_lin[None, :] * val[:, None] * np.stack([temp, np.ones(n_total), 2.0 - temp], axis=1)

    z0 = 0.5 + float(shape["depth_spread"]) * (rng.random(n_total) - 0.5)
    z_slope = float(shape["depth_slope"]) * (2.0 * rng.random(n_total) - 1.0)
    z_pts = np.clip(z0[:, None] + z_slope[:, None] * (tt - 0.5), 0.02, 0.98)

    points = np.zeros((n_total, S, 3), dtype=np.float32)
    points[:, :, 0:2] = P_all.astype(np.float32)
    points[:, :, 2] = z_pts.astype(np.float32)

    strand_ids = rng.random(n_total)
    return StrandSet(
        points=points, t=t.astype(np.float32), radius=radius, alpha_prof=alpha_prof,
        root_col=root_col.astype(np.float32), tip_col=tip_col.astype(np.float32),
        color_pow=float(colcfg["t_pow"]), strand_id=strand_ids.astype(np.float32),
        clump_id=clump_ids.astype(np.float32), aspect=A, kind="hair_lock",
        meta={
            "count_strands": int(count), "count_strays": int(n_strays), "total_strands": int(n_total),
            "guides": int(G), "clipped_by_bounds": int(clipped),
        },
    )
