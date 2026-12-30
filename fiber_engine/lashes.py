"""Procedural lash generator (upper / lower strips) in cell space.

Coordinate convention (H units = cell height):
    X: 0..A (A = aspect = cell width/height), to the right
    Y: 0..1, root (0) -> tip (1), upward
    Z: depth 0..1; 0.5 = card plane, >0.5 toward the camera

Each strand is returned as a polyline of S points with radius, opacity profile,
root/tip colors, ids and metadata. The render backends turn this into PNG maps.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .color import hex_to_linear

DEG = np.pi / 180.0


def smoothstep(e0: float, e1: float, x):
    x = np.asarray(x, dtype=np.float64)
    if e1 <= e0:
        return (x >= e1).astype(np.float64)
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


SHAPE_DEFAULTS = {
    # root distribution
    "count": 150,
    "x_start": 0.02,          # fraction of cell width
    "x_end": 0.86,            # fraction of cell width (margin for the outer fan)
    "density": [[0.0, 0.8], [0.3, 1.0], [0.85, 1.0], [1.0, 0.85]],
    "root_y": 0.035,
    "root_line": [[0.0, 0.0], [1.0, 0.0]],
    "root_jitter_y": 0.006,
    # length
    "length": 0.80,
    "length_profile": [[0.0, 0.45], [0.35, 0.82], [0.68, 1.0], [0.88, 0.9], [1.0, 0.72]],
    "length_random": 0.15,
    # direction / curl (degrees)
    "lean_profile": [[0.0, -5.0], [0.35, 6.0], [0.7, 17.0], [1.0, 30.0]],
    "lean_jitter_deg": 6.0,
    "curl_deg": 26.0,
    "curl_profile": [[0.0, 0.85], [0.5, 1.0], [1.0, 1.1]],
    "curl_pow": 1.45,
    "curl_random": 0.22,
    # waviness
    "wave_amp": 0.004,
    "wave_cycles": 0.55,
    # clumping
    "clump_size": 4,
    "clump_strength": 0.34,
    "clump_pow": 1.65,
    # thickness (root diameter as a fraction of H)
    "root_thickness": 0.0105,
    "tip_ratio": 0.14,
    "taper_pow": 1.45,
    "thickness_random": 0.16,
    # opacity
    "root_fade": 0.055,
    "tip_fade": 0.015,
    "opacity": 1.0,
    # depth
    "depth_spread": 0.26,
    "depth_slope": 0.05,
    # stray hairs
    "strays": 0,
    "stray_length": 0.34,
    "stray_thickness": 0.55,
    "stray_jitter_deg": 16.0,
    # sampling
    "points": 28,
}

COLOR_DEFAULTS = {
    "root": "#150e0b",
    "tip": "#31201a",
    "t_pow": 1.1,
    "value_variation": 0.16,
    "hue_variation": 0.05,
}


@dataclass
class StrandSet:
    points: np.ndarray          # (N, S, 3) float32 in H units
    t: np.ndarray               # (S,) 0..1
    radius: np.ndarray          # (N, S) float32 in H units (radius)
    alpha_prof: np.ndarray      # (N, S) float32 0..1
    root_col: np.ndarray        # (N, 3) linear
    tip_col: np.ndarray         # (N, 3) linear
    color_pow: float
    strand_id: np.ndarray       # (N,) 0..1
    clump_id: np.ndarray        # (N,) 0..1
    aspect: float
    kind: str
    meta: dict = field(default_factory=dict)


def _params(recipe: dict) -> tuple[dict, dict]:
    shape = dict(SHAPE_DEFAULTS)
    shape.update(recipe.get("shape", {}))
    color = dict(COLOR_DEFAULTS)
    color.update(recipe.get("color", {}))
    return shape, color


def _integrate_trajectory(x_root, y_root, length, lean_deg, curl_deg, curl_pow, wave_amp, wave_cycles, wave_phase, t):
    th = lean_deg * DEG + curl_deg * DEG * np.power(np.clip(t, 0.0, 1.0), curl_pow)
    dx = np.sin(th)
    dy = np.cos(th)
    dt = np.diff(t)
    cx = np.concatenate([[0.0], np.cumsum(0.5 * (dx[1:] + dx[:-1]) * dt)])
    cy = np.concatenate([[0.0], np.cumsum(0.5 * (dy[1:] + dy[:-1]) * dt)])
    x = x_root + length * cx
    y = y_root + length * cy
    if wave_amp:
        w = wave_amp * np.sin(2.0 * np.pi * wave_cycles * t + wave_phase) * np.power(np.clip(t, 0.0, 1.0), 0.7)
        # displacement perpendicular to the base direction (lean)
        lr = lean_deg * DEG
        x = x + w * np.cos(lr)
        y = y - w * np.sin(lr)
    return x, y


def generate_lash_strands(recipe: dict, aspect: float | None = None) -> StrandSet:
    """Convert a lash recipe JSON into a StrandSet ready to render."""
    shape, colcfg = _params(recipe)
    cell = recipe.get("cell", {})
    A = float(aspect if aspect is not None else cell.get("aspect", 4.0))
    S = int(shape.get("points", 28))
    if S < 4:
        raise ValueError("points must be >= 4")
    t = np.linspace(0.0, 1.0, S)
    rng = np.random.default_rng(int(recipe.get("seed", 1)))

    # ------------------------- root sampling -------------------------
    count = int(shape["count"])
    if count < 1:
        raise ValueError("count must be >= 1")
    from .profiles import pchip_profile, sample_density

    p = sample_density(rng, shape["density"], count)
    X0 = shape["x_start"] * A
    X1 = shape["x_end"] * A
    x_roots = X0 + p * (X1 - X0)
    root_line = pchip_profile(shape["root_line"], p) if shape.get("root_line") else 0.0

    length_curve = pchip_profile(shape["length_profile"], p)
    lean_curve = pchip_profile(shape["lean_profile"], p)
    curl_curve = pchip_profile(shape["curl_profile"], p)

    xr = rng.random(count)
    yr = rng.random(count)
    zr = rng.random(count)
    lr = rng.random(count)
    cr = rng.random(count)
    wr = rng.random(count)
    wc = rng.random(count)
    wp = rng.random(count)
    tr = rng.random(count)
    sr = rng.random(count)
    thr = rng.random(count)
    hr = rng.random(count)

    # ------------------------- base trajectories -------------------------
    P = np.zeros((count, S, 2), dtype=np.float64)
    meta_params = []
    for i in range(count):
        length_i = float(shape["length"]) * float(length_curve[i]) * (1.0 + shape["length_random"] * (2.0 * lr[i] - 1.0))
        length_i = max(0.02, length_i)
        lean_i = float(lean_curve[i]) + shape["lean_jitter_deg"] * (2.0 * sr[i] - 1.0)
        curl_i = float(shape["curl_deg"]) * float(curl_curve[i]) * (1.0 + shape["curl_random"] * (2.0 * cr[i] - 1.0))
        y_root_i = shape["root_y"] + float(root_line[i]) + shape["root_jitter_y"] * (2.0 * yr[i] - 1.0)
        y_root_i = max(0.004, y_root_i)
        wave_amp_i = shape["wave_amp"] * (0.55 + 0.9 * wr[i])
        wave_cyc_i = shape["wave_cycles"] * (0.75 + 0.5 * wc[i])
        x, y = _integrate_trajectory(
            x_roots[i], y_root_i, length_i, lean_i, curl_i, shape["curl_pow"],
            wave_amp_i, wave_cyc_i, 2.0 * np.pi * wp[i], t,
        )
        P[i, :, 0] = x
        P[i, :, 1] = y
        meta_params.append({"length": length_i, "lean": lean_i, "curl": curl_i, "y_root": y_root_i})

    # ------------------------- clumping -------------------------
    clump_size = max(1, int(round(shape["clump_size"])))
    strength = float(shape["clump_strength"])
    clump_pow = float(shape["clump_pow"])
    clump_ids = np.zeros(count, dtype=np.float64)
    clump_index = np.zeros(count, dtype=np.int32)
    n_clumps = 0
    if clump_size == 1 or strength <= 0.0:
        for i in range(count):
            clump_index[i] = i
            clump_ids[i] = rng.random()
        n_clumps = count
    else:
        offset = int(rng.integers(0, clump_size))
        bounds = [0]
        if 0 < offset < count:
            bounds.append(offset)
            cur = offset + clump_size
        else:
            cur = clump_size
        while cur < count:
            bounds.append(cur)
            cur += clump_size
        bounds.append(count)
        bounds = sorted(set(bounds))
        for g in range(len(bounds) - 1):
            a, b = bounds[g], bounds[g + 1]
            if a >= b:
                continue
            cid = rng.random()
            guide = (a + b - 1) // 2
            Pg = P[guide].copy()
            for i in range(a, b):
                w = strength * np.power(t, clump_pow)[:, None]
                P[i] = P[i] * (1.0 - w) + Pg * w
                clump_index[i] = n_clumps
                clump_ids[i] = cid
            n_clumps += 1

    # ------------------------- strays -------------------------
    n_strays = int(shape.get("strays", 0))
    stray_params = []
    if n_strays > 0:
        P_st = np.zeros((n_strays, S, 2), dtype=np.float64)
        for j in range(n_strays):
            pj = float(rng.random())
            x_root_j = X0 + pj * (X1 - X0)
            length_j = float(shape["length"]) * float(pchip_profile(shape["length_profile"], np.array([pj]))[0]) * shape["stray_length"] * (0.6 + 0.8 * rng.random())
            lean_j = float(pchip_profile(shape["lean_profile"], np.array([pj]))[0]) + shape["stray_jitter_deg"] * (2.0 * rng.random() - 1.0)
            curl_j = float(shape["curl_deg"]) * (0.6 + 0.8 * rng.random())
            y_root_j = max(0.004, shape["root_y"] + float(rng.uniform(-1, 1)) * shape["root_jitter_y"])
            x, y = _integrate_trajectory(
                x_root_j, y_root_j, length_j, lean_j, curl_j, shape["curl_pow"],
                shape["wave_amp"] * (1.0 + rng.random()), shape["wave_cycles"] * (0.9 + 0.6 * rng.random()),
                2.0 * np.pi * rng.random(), t,
            )
            P_st[j, :, 0] = x
            P_st[j, :, 1] = y
            stray_params.append({"length": length_j, "lean": lean_j, "curl": curl_j, "y_root": y_root_j})
        P_all = np.concatenate([P, P_st], axis=0)
        stray_clump_ids = rng.random(n_strays)
        clump_ids = np.concatenate([clump_ids, stray_clump_ids])
        stray_strand_extra = rng.random(n_strays)
        # extend random parameter arrays with strays
        n_total = count + n_strays
        # strays are thinner and softer
        root_x_all = np.concatenate([x_roots, P_st[:, 0, 0]])
        clump_index = np.concatenate([clump_index, np.arange(n_clumps, n_clumps + n_strays, dtype=np.int32)])
        n_clumps += n_strays
    else:
        P_all = P
        n_total = count
        root_x_all = x_roots
        stray_strand_extra = np.zeros(0)

    # ------------------------- cell bounds (safety) -------------------------
    margin_x = 0.010
    y_min = 0.004
    y_max = 0.992
    clipped = 0
    for i in range(n_total):
        rx = P_all[i, 0, 0]
        ry = P_all[i, 0, 1]
        xs = P_all[i, :, 0].copy()
        ys = P_all[i, :, 1].copy()
        scale = 1.0
        dxp = xs[1:] - rx
        dyp = ys[1:] - ry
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
    thick_root = np.empty(n_total, dtype=np.float64)
    tip_ratio = float(shape["tip_ratio"])
    taper_pow = float(shape["taper_pow"])
    tt = t[None, :]
    shape_factor = tip_ratio + (1.0 - tip_ratio) * np.power(1.0 - tt, taper_pow)

    for i in range(n_total):
        if i < count:
            thick_root[i] = shape["root_thickness"] * (1.0 + shape["thickness_random"] * (2.0 * thr[i] - 1.0))
        else:
            thick_root[i] = shape["root_thickness"] * shape["stray_thickness"] * (0.75 + 0.5 * stray_strand_extra[i - count])
    thick_root = np.maximum(thick_root, 0.0004)
    radius = (0.5 * thick_root[:, None] * shape_factor).astype(np.float32)

    fade_in = smoothstep(0.0, float(shape["root_fade"]), tt)
    tf = float(shape["tip_fade"])
    fade_out = 1.0 - smoothstep(1.0 - tf, 1.0, tt) if tf > 0.0 else 1.0
    alpha_prof = np.ascontiguousarray(
        np.broadcast_to(fade_in * fade_out * float(shape["opacity"]), (n_total, S))
    ).astype(np.float32)

    root_lin = hex_to_linear(colcfg["root"])
    tip_lin = hex_to_linear(colcfg["tip"])
    vv = float(colcfg["value_variation"])
    hv = float(colcfg["hue_variation"])
    val = 1.0 + vv * (2.0 * rng.random(n_total) - 1.0)
    temp = 1.0 + hv * (2.0 * rng.random(n_total) - 1.0)
    root_col = root_lin[None, :] * val[:, None] * np.stack([temp, np.ones(n_total), 2.0 - temp], axis=1)
    tip_col = tip_lin[None, :] * val[:, None] * np.stack([temp, np.ones(n_total), 2.0 - temp], axis=1)

    # ------------------------- depth -------------------------
    z0 = 0.5 + shape["depth_spread"] * (rng.random(n_total) - 0.5)
    z_slope = shape["depth_slope"] * (2.0 * rng.random(n_total) - 1.0)
    z_pts = np.clip(z0[:, None] + z_slope[:, None] * (tt - 0.5), 0.02, 0.98)

    points = np.zeros((n_total, S, 3), dtype=np.float32)
    points[:, :, 0:2] = P_all.astype(np.float32)
    points[:, :, 2] = z_pts.astype(np.float32)

    strand_ids = rng.random(n_total)
    return StrandSet(
        points=points,
        t=t.astype(np.float32),
        radius=radius,
        alpha_prof=alpha_prof,
        root_col=root_col.astype(np.float32),
        tip_col=tip_col.astype(np.float32),
        color_pow=float(colcfg["t_pow"]),
        strand_id=strand_ids.astype(np.float32),
        clump_id=clump_ids.astype(np.float32),
        aspect=A,
        kind=str(recipe.get("kind", "lash_upper")),
        meta={
            "count_lashes": int(count),
            "count_strays": int(n_strays),
            "total_strands": int(n_total),
            "clumps": int(n_clumps),
            "clipped_by_bounds": int(clipped),
        },
    )
