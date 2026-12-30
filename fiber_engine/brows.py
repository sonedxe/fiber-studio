"""Procedural eyebrow generator (brow strip in cell space).

Same convention as lashes: X right (toward the tail), Y up (root at the bottom
-> tip at the top), Z depth (0.5 = card plane).
Hairs grow inside a variable-thickness band, stand upright in the inner area
and turn outward/downward toward the tail; upper hairs comb toward the centre
and lower hairs comb upward.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .color import hex_to_linear
from .lashes import DEG, SHAPE_DEFAULTS as _LASH_DEFAULTS, StrandSet, _integrate_trajectory, smoothstep
from .profiles import pchip_profile, sample_density

BROW_DEFAULTS = {
    "count": 750,
    "x_start": 0.04,           # fraction of cell width (brow inner end)
    "x_end": 0.95,             # fraction of cell width (tail)
    "density": [[0.0, 0.85], [0.18, 1.0], [0.7, 1.0], [1.0, 0.72]],
    "center_profile": [[0.0, 0.34], [0.25, 0.40], [0.55, 0.455], [0.72, 0.455], [0.9, 0.40], [1.0, 0.36]],
    "half_profile": [[0.0, 0.070], [0.18, 0.075], [0.45, 0.058], [0.72, 0.042], [0.9, 0.024], [1.0, 0.008]],
    "band_scale": 1.0,         # band thickness multiplier
    "arch": 0.0,               # extra arch offset (H units, + raises the centre)
    "flow_in_deg": 78.0,       # hair direction at the inner end (from +X)
    "flow_out_deg": 14.0,      # hair direction at the tail (from +X)
    "comb_deg": 20.0,          # how much upper/lower hairs comb toward the centre
    "length": 0.16,            # maximum length in H units
    "length_profile": [[0.0, 0.80], [0.15, 0.95], [0.35, 1.0], [0.7, 0.9], [0.9, 0.62], [1.0, 0.42]],
    "length_random": 0.25,
    "lean_jitter_deg": 9.0,
    "curl_deg": 16.0,
    "curl_profile": [[0.0, 0.8], [0.5, 1.0], [1.0, 1.1]],
    "curl_pow": 1.35,
    "curl_random": 0.35,
    "wave_amp": 0.003,
    "wave_cycles": 0.5,
    "root_thickness": 0.0050,
    "tip_ratio": 0.25,
    "taper_pow": 1.2,
    "thickness_random": 0.30,
    "root_fade": 0.08,
    "tip_fade": 0.10,
    "opacity": 1.0,
    "depth_spread": 0.30,
    "depth_slope": 0.03,
    "strays": 18,
    "stray_length": 0.70,
    "stray_thickness": 0.60,
    "stray_jitter_deg": 14.0,
    "points": 12,
    "seed_mix": 0,
}

BROW_COLOR_DEFAULTS = {
    "root": "#3a2a20",
    "tip": "#7a5f49",
    "t_pow": 1.0,
    "value_variation": 0.22,
    "hue_variation": 0.05,
}


def _params(recipe: dict):
    shape = dict(BROW_DEFAULTS)
    shape.update(recipe.get("shape", {}))
    color = dict(BROW_COLOR_DEFAULTS)
    color.update(recipe.get("color", {}))
    return shape, color


def generate_brow_strands(recipe: dict, aspect: float | None = None) -> StrandSet:
    shape, colcfg = _params(recipe)
    cell = recipe.get("cell", {})
    A = float(aspect if aspect is not None else cell.get("aspect", 4.0))
    S = int(shape.get("points", 12))
    t = np.linspace(0.0, 1.0, S)
    rng = np.random.default_rng(int(recipe.get("seed", 1)) + int(shape.get("seed_mix", 0)))

    count = int(shape["count"])
    if count < 1:
        raise ValueError("count must be >= 1")
    p = sample_density(rng, shape["density"], count)
    X0 = float(shape["x_start"]) * A
    X1 = float(shape["x_end"]) * A
    x_roots = X0 + p * (X1 - X0)

    center = pchip_profile(shape["center_profile"], p)
    arch = float(shape["arch"])
    center = center + arch * np.exp(-((p - 0.6) / 0.32) ** 2)
    half = pchip_profile(shape["half_profile"], p) * float(shape["band_scale"])
    half = np.maximum(half, 0.004)

    v = rng.uniform(-1.0, 1.0, count)  # -1 bottom (lower edge) .. +1 top (upper edge)
    y_roots = center + v * half

    fi, fo = float(shape["flow_in_deg"]), float(shape["flow_out_deg"])
    flow_pts = [[0.0, fi], [0.33, fi * 0.80 + fo * 0.20], [0.66, fi * 0.35 + fo * 0.65], [1.0, fo]]
    flow = pchip_profile(flow_pts, p)
    comb = float(shape["comb_deg"])
    length_curve = pchip_profile(shape["length_profile"], p)
    curl_curve = pchip_profile(shape["curl_profile"], p)

    lr = rng.random(count)
    sr = rng.random(count)
    cr = rng.random(count)
    wr = rng.random(count)
    wc = rng.random(count)
    wp = rng.random(count)
    tr = rng.random(count)
    thr = rng.random(count)

    P = np.zeros((count, S, 2), dtype=np.float64)
    for i in range(count):
        theta_x = float(flow[i]) - comb * float(v[i]) + float(shape["lean_jitter_deg"]) * (2.0 * sr[i] - 1.0)
        theta_x = float(np.clip(theta_x, -20.0, 140.0))
        lean_i = 90.0 - theta_x  # lean from +Y toward +X (_integrate_trajectory convention)
        length_i = float(shape["length"]) * float(length_curve[i]) * (1.0 + float(shape["length_random"]) * (2.0 * lr[i] - 1.0))
        length_i = max(0.02, length_i)
        curl_i = float(shape["curl_deg"]) * float(curl_curve[i]) * (1.0 + float(shape["curl_random"]) * (2.0 * cr[i] - 1.0))
        x, y = _integrate_trajectory(
            x_roots[i], y_roots[i], length_i, lean_i, curl_i, float(shape["curl_pow"]),
            float(shape["wave_amp"]) * (0.5 + 0.9 * wr[i]), float(shape["wave_cycles"]) * (0.7 + 0.6 * wc[i]),
            2.0 * np.pi * wp[i], t,
        )
        P[i, :, 0] = x
        P[i, :, 1] = y

    # ------------------------- stray hairs -------------------------
    n_strays = int(shape.get("strays", 0))
    stray_extra = np.zeros(max(n_strays, 0))
    if n_strays > 0:
        Ps = np.zeros((n_strays, S, 2), dtype=np.float64)
        for j in range(n_strays):
            pj = float(rng.random())
            vj = float(rng.uniform(0.15, 1.0))  # bias toward the upper edge
            xj = X0 + pj * (X1 - X0)
            cj = float(pchip_profile(shape["center_profile"], np.array([pj]))[0]) + arch * float(np.exp(-((pj - 0.6) / 0.32) ** 2))
            hj = float(pchip_profile(shape["half_profile"], np.array([pj]))[0]) * float(shape["band_scale"])
            yj = cj + vj * hj
            fj = float(pchip_profile(flow_pts, np.array([pj]))[0])
            tx = fj - comb * vj + float(shape["stray_jitter_deg"]) * (2.0 * rng.random() - 1.0)
            len_j = float(shape["length"]) * float(pchip_profile(shape["length_profile"], np.array([pj]))[0]) * float(shape["stray_length"]) * (0.7 + 0.5 * rng.random())
            x, y = _integrate_trajectory(
                xj, yj, max(0.015, len_j), 90.0 - tx, float(shape["curl_deg"]) * (0.7 + 0.6 * rng.random()),
                float(shape["curl_pow"]), float(shape["wave_amp"]) * 1.5, float(shape["wave_cycles"]), 2.0 * np.pi * rng.random(), t,
            )
            Ps[j, :, 0] = x
            Ps[j, :, 1] = y
            stray_extra[j] = rng.random()
        P_all = np.concatenate([P, Ps], axis=0)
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
            thick_root[i] = float(shape["root_thickness"]) * (1.0 + float(shape["thickness_random"]) * (2.0 * thr[i] - 1.0))
        else:
            thick_root[i] = float(shape["root_thickness"]) * float(shape["stray_thickness"]) * (0.75 + 0.5 * stray_extra[i - count])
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
    clump_ids = rng.random(n_total)  # each hair is its own "clump" in brows
    return StrandSet(
        points=points, t=t.astype(np.float32), radius=radius, alpha_prof=alpha_prof,
        root_col=root_col.astype(np.float32), tip_col=tip_col.astype(np.float32),
        color_pow=float(colcfg["t_pow"]), strand_id=strand_ids.astype(np.float32),
        clump_id=clump_ids.astype(np.float32), aspect=A, kind="brow",
        meta={"count_hairs": int(count), "count_strays": int(n_strays), "total_strands": int(n_total), "clipped_by_bounds": int(clipped)},
    )
