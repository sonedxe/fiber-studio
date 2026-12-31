"""Hair Library 0.7.1 (experimental) core (numpy only, no bpy): lock shapes, real 3-strand braid, helpers.

Local space convention for lock shapes (a library piece you rotate/place yourself):
  root at the origin, the lock hangs toward -Z, its card face points to -Y
  (camera/front), lateral axis = X, depth/outward = Y.

Reuses ``studio.hair_lab.core`` (splines, frames, ribbon grids, atlas UVs, hairline StrandSet).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

TOOL_ROOT = Path(__file__).resolve().parents[2]
_LAB = TOOL_ROOT / "studio" / "hair_lab"
if str(_LAB) not in sys.path:
    sys.path.insert(0, str(_LAB))
import core as lab  # noqa: E402

TWO_PI = 2.0 * math.pi
LIB_DIR = Path(__file__).resolve().parent
REVIEW = TOOL_ROOT / "review" / "hair_lib"
LAB_REVIEW = TOOL_ROOT / "review" / "hair_lab"
ATLAS_DIR = REVIEW / "atlas"


# --------------------------------------------------------------------------- #
# generic helpers
# --------------------------------------------------------------------------- #
def frames_var(P, hints):
    """Frames along a polyline with a per-row normal hint (R, 3) or a single (3,)."""
    P = np.asarray(P, dtype=np.float64)
    R = len(P)
    T = np.gradient(P, axis=0)
    T = T / np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    H = np.asarray(hints, dtype=np.float64)
    if H.ndim == 1:
        H = np.broadcast_to(H[None, :], (R, 3)).copy()
    N = H - T * np.sum(H * T, axis=1, keepdims=True)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    bad = ln[:, 0] < 1e-5
    if bad.any():
        alt = np.array([0.0, -1.0, 0.0])
        N2 = alt[None, :] - T * np.sum(alt[None, :] * T, axis=1, keepdims=True)
        N[bad] = N2[bad]
        ln = np.linalg.norm(N, axis=1, keepdims=True)
    N = N / np.maximum(ln, 1e-9)
    N = lab._smooth(N, 2)
    N = N - T * np.sum(N * T, axis=1, keepdims=True)
    N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    B = np.cross(T, N)
    return T, N, B


def cosine_ease(a, b, f):
    """Cosine interpolation between a and b for f in [0, 1]."""
    return a + (b - a) * (0.5 - 0.5 * np.cos(np.pi * np.clip(f, 0.0, 1.0)))


# --------------------------------------------------------------------------- #
# lock shapes (C, S, spiral) — geometry only, cards are built from these guides
# --------------------------------------------------------------------------- #
LOCK_DEFAULTS = {
    "c": {"length": 0.62, "width": 0.086, "curl": 0.115, "thickness": 0.56, "tip_taper": 0.22, "rows": 26, "cols": 5},
    "s": {"length": 0.66, "width": 0.078, "curl": 0.080, "thickness": 0.54, "tip_taper": 0.20, "rows": 28, "cols": 5},
    "spiral": {"length": 0.52, "width": 0.062, "curl": 0.040, "thickness": 0.52, "tip_taper": 0.20, "rows": 40,
               "cols": 5, "turns": 1.85},
}


def lock_width_profile(t, *, tip_taper=0.20, swell_end=0.24, body=1.0, tip_start=0.62):
    """Consistent lock silhouette: narrow tucked root -> progressive body -> tapered tip."""
    t = np.asarray(t, dtype=np.float64)
    grow = lab.smoothstep(0.0, swell_end, t)
    root = 0.42 + (0.58 + 0.0) * grow
    taper = 1.0 - (1.0 - tip_taper) * lab.smoothstep(tip_start, 1.0, t) ** 1.15
    return root * taper * body


def lock_guide(shape: str, **overrides):
    """3D guide polyline (rows, 3) for a lock shape + resolved params.

    Parameters (all modifiable): length, width, curl, thickness, tip_taper, rows, cols;
    spiral also uses ``turns``.
    """
    shape = shape.lower()
    if shape not in LOCK_DEFAULTS:
        raise ValueError(f"unknown lock shape {shape!r}")
    p = dict(LOCK_DEFAULTS[shape])
    p.update({k: v for k, v in overrides.items() if v is not None})
    rows = int(p["rows"])
    t = np.linspace(0.0, 1.0, rows)
    L = float(p["length"])
    C = float(p["curl"])
    hint_radial = None
    if shape == "c":
        x = C * np.sin(np.pi * t) ** 0.92
        y = -0.16 * C * np.sin(np.pi * t)      # slight bow toward the viewer
        z = -L * t
        P = np.stack([x, y, z], axis=-1)
        hint = np.array([0.0, -1.0, 0.0])
    elif shape == "s":
        x = C * np.sin(TWO_PI * t)
        y = -0.10 * C * np.sin(TWO_PI * t + 0.5 * np.pi) * 0.6
        z = -L * t
        P = np.stack([x, y, z], axis=-1)
        hint = np.array([0.0, -1.0, 0.0])
    else:  # spiral / ringlet
        turns = float(p["turns"])
        theta = TWO_PI * turns * t ** 0.96
        R = C * (0.50 + 0.50 * lab.smoothstep(0.0, 0.28, t)) * (1.0 - 0.42 * lab.smoothstep(0.70, 1.0, t))
        x = R * np.sin(theta)
        y = -0.82 * R * (1.0 - np.cos(theta))
        z = -L * t
        P = np.stack([x, y, z], axis=-1)
        # helix axis is at (0, -0.82*R_mid); radial hint from the helix axis
        axis_x, axis_y = 0.0, -0.82 * C * 0.9
        radial = np.stack([x - axis_x, y - axis_y, np.zeros(rows)], axis=-1)
        # blend the radial hint toward the viewer so the coil ribbon never turns fully edge-on
        hint = radial * 0.80 + np.array([0.0, -1.0, 0.0]) * 0.55
    return P, p, hint


def lock_card(shape: str, **overrides):
    """Guide + ribbon card grid for a lock (UVs are filled by the caller with the cell rect)."""
    P, p, hint = lock_guide(shape, **overrides)
    rows = len(P)
    T, N, B = frames_var(P, hint)
    t = np.linspace(0.0, 1.0, rows)
    halfw = 0.5 * float(p["width"]) * lock_width_profile(t, tip_taper=float(p["tip_taper"]))
    depth = halfw * float(p["thickness"])
    rib = lab.ribbon(P, T, N, B, halfw, depth, cols=int(p["cols"]), profile_name="arc")
    return {"shape": shape, "params": p, "guide": P, "t": t, "halfw": halfw, "ribbon": rib, "frames": (T, N, B)}


# --------------------------------------------------------------------------- #
# real three-strand braid (plait): outer strands alternate crossing over the middle
# --------------------------------------------------------------------------- #
BRAID_DEFAULTS = {
    "lane": 0.0120,        # lane spacing: strands sit at -lane, 0, +lane
    "step_len": 0.0150,    # braid axis length per crossing step
    "depth": 0.0085,       # over/under height amplitude
    "width": 0.0230,       # strand ribbon width
    "thickness": 0.36,     # ribbon cross-section depth relative to half width
    "end_taper": 0.085,    # fraction of the length used to narrow the ends (hideable)
    "end_width_floor": 0.42,
    "end_converge": 0.72,  # lanes/depth shrink to this factor at the ends
    "phase0": 0.0,
    "row_spacing": 0.012,  # max axis spacing between card rows
}

# discrete 3-strand plait, left-to-right lane of strand A at integer crossing steps (period 6):
#   step: 0 1 2 3 4 5   -> A: 0 0 1 2 2 1   (0 = left lane, 1 = middle, 2 = right lane)
# B and C are the same waveform phase-shifted by +2 and +4 steps (right-over, left-over, ...).
_LANE_SEQ = np.array([0.0, 0.0, 1.0, 2.0, 2.0, 1.0])
# depth waveform (period 3, in units of depth): resting at edge (-0.65) -> crossing over (+1) -> pushed under
_Z_R = np.array([0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0])
_Z_V = np.array([-0.65, -0.40, 0.15, 0.95, 1.00, 0.15, -0.65])


def _lane_of(p):
    """Smooth lane coordinate (0..2) for continuous braid phase p (steps)."""
    p = np.asarray(p, dtype=np.float64)
    k = np.floor(p).astype(int)
    f = p - k
    k0 = k % 6
    k1 = (k + 1) % 6
    return cosine_ease(_LANE_SEQ[k0], _LANE_SEQ[k1], f)


def _depth_of(p):
    """Smooth over/under height (units of depth) for continuous braid phase p (steps)."""
    p = np.asarray(p, dtype=np.float64)
    r = np.mod(p, 3.0)
    out = np.empty_like(r)
    for i, rr in enumerate(r):
        k = int(np.searchsorted(_Z_R, rr, side="right")) - 1
        k = min(max(k, 0), len(_Z_R) - 2)
        f = (rr - _Z_R[k]) / (_Z_R[k + 1] - _Z_R[k])
        out[i] = cosine_ease(_Z_V[k], _Z_V[k + 1], f)
    return out


def braid_axis_frames(axis_pts, n_rows=None, *, n_hint=(0.0, 0.0, 1.0), row_spacing=0.012):
    """Dense axis, frames and row count for a braid following ``axis_pts`` (K, 3)."""
    dense = lab.catmull_rom(np.asarray(axis_pts, dtype=np.float64), n_per_seg=24)
    s_cum = lab.arclen(dense)
    L = float(s_cum[-1])
    rows = int(n_rows) if n_rows else max(20, int(round(L / float(row_spacing))) + 1)
    s = np.linspace(0.0, L, rows)
    A = np.stack([np.interp(s, s_cum, dense[:, k]) for k in range(3)], axis=-1)
    T = np.gradient(A, axis=0)
    T = T / np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    H = np.asarray(n_hint, dtype=np.float64)
    if H.ndim == 2:
        # per-control-point hints: interpolate along the axis arc length
        ctrl = np.asarray(axis_pts, dtype=np.float64)
        sc = lab.arclen(ctrl)
        Hr = np.stack([np.interp(s, sc, H[:, k]) for k in range(3)], axis=-1)
        N = Hr - T * np.sum(Hr * T, axis=1, keepdims=True)
    else:
        N = H[None, :] - T * np.sum(H[None, :] * T, axis=1, keepdims=True)
    N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    N = lab._smooth(N, 4)
    N = N - T * np.sum(N * T, axis=1, keepdims=True)
    N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    B = np.cross(T, N)
    return {"A": A, "T": T, "N": N, "B": B, "s": s, "L": L, "rows": rows}


def braid_strands(axis_pts, **overrides):
    """Three true braid strands as ribbon card specs (ribbon grids + frames) along an axis.

    Each returned strand dict has: name, phase, C (rows,3) centreline, ribbon (from lab.ribbon),
    halfw, t, s.  Geometry is a real 3-strand plait: outer strand alternates crossing OVER the
    middle strand, strands zig-zag between the three lanes (chevron pattern), with over/under depth.
    """
    p = dict(BRAID_DEFAULTS)
    p.update({k: v for k, v in overrides.items() if v is not None})
    n_hint = p.get("n_hint", (0.0, 0.0, 1.0))
    ax = braid_axis_frames(axis_pts, p.get("rows"), n_hint=n_hint, row_spacing=p["row_spacing"])
    A, T_a, N_a, B_a, s, L = ax["A"], ax["T"], ax["N"], ax["B"], ax["s"], ax["L"]
    rows = ax["rows"]
    lane = float(p["lane"])
    step_len = float(p["step_len"])
    depth = float(p["depth"])
    taper = float(p["end_taper"])
    floor = float(p["end_width_floor"])
    conv = float(p["end_converge"])
    phase0 = float(p["phase0"])
    # end factor: 0 at the very ends -> 1 inside; multiplies lanes/depth (converge) and width (floor)
    ends = lab.smoothstep(0.0, taper, s) * lab.smoothstep(0.0, taper, L - s)
    converge = conv + (1.0 - conv) * ends
    width_f = floor + (1.0 - floor) * ends
    base_phase = s / step_len + phase0
    strands = []
    for k in range(3):
        pk = base_phase + 2.0 * k
        lane_f = _lane_of(pk)                     # 0..2
        zf = _depth_of(pk)                        # -0.65..+1
        y = (lane_f - 1.0) * lane * converge
        z = zf * depth * converge
        C = A + B_a * y[:, None] + N_a * z[:, None]
        T_k = np.gradient(C, axis=0)
        T_k = T_k / np.maximum(np.linalg.norm(T_k, axis=1, keepdims=True), 1e-9)
        N_k = N_a - T_k * np.sum(N_a * T_k, axis=1, keepdims=True)
        N_k = N_k / np.maximum(np.linalg.norm(N_k, axis=1, keepdims=True), 1e-9)
        B_k = np.cross(T_k, N_k)
        B_k = B_k / np.maximum(np.linalg.norm(B_k, axis=1, keepdims=True), 1e-9)
        halfw = 0.5 * float(p["width"]) * width_f
        depth_k = halfw * float(p["thickness"])
        rib = lab.ribbon(C, T_k, N_k, B_k, halfw, depth_k, cols=int(p.get("cols", 5)), profile_name="arc")
        strands.append({"name": "strand_%d" % (k + 1), "phase": 2.0 * k, "C": C, "ribbon": rib, "T": T_k, "N": N_k,
                        "B": B_k, "halfw": halfw, "s": s / L, "s_arc": s, "lane_f": lane_f, "zf": zf})
    return {"params": p, "axis": ax, "strands": strands}


# --------------------------------------------------------------------------- #
# hairline strip v2 (less regular clumps, staggered tips) — deterministic StrandSet
# --------------------------------------------------------------------------- #
def hairline_strandset_v2(aspect: float, seed: int = 2001, *, n_main: int = 760, n_baby: int = 240,
                          n_edge: int = 120, thickness: float = 0.0023, n_clumps: int = 13,
                          root_top: float = 0.42, tip_min: float = 0.72, tip_max: float = 0.985,
                          clump_pull: float = 0.30, clump_jitter: float = 0.055):
    """Refined hairline strip cell.

    Differences vs v0.9:
      * clump centres are irregularly spaced (jittered) and weaker (clump_pull 0.30 vs 0.38) -> fewer
        visibly regular tufts;
      * strand tips end across a wide band (tip_min 0.72 .. 0.985) so the upper edge is staggered
        and sparse instead of a dense straight cut;
      * root edge: same sparse-main + baby + fuzz family mix, slightly finer.
    Cell space: X in [0, aspect], Y in [0, 1], roots at Y = 0.
    """
    from fiber_engine.lashes import StrandSet
    from fiber_engine.color import hex_to_linear

    rng = np.random.default_rng(int(seed))
    A = float(aspect)
    S = 30
    t = np.linspace(0.0, 1.0, S)
    margin = 0.006
    base_cx = np.linspace(0.05 * A, 0.95 * A, n_clumps)
    cx = np.clip(base_cx + rng.uniform(-clump_jitter * A, clump_jitter * A, n_clumps), 0.02 * A, 0.98 * A)
    clump_ids = rng.random(n_clumps)

    root_col = hex_to_linear("#24110b")
    tip_col = hex_to_linear("#75371f")
    col_root, col_tip, clump_all, thick_all, alpha_all, pts_all, sid_all = [], [], [], [], [], [], []

    def add_strand(x0, dx_end, y0, length, thick, amp, cyc, ph, zoff, clump, tip_fade=0.14):
        yv = y0 + length * t
        xv = x0 + dx_end * t ** 1.15 + amp * np.sin(TWO_PI * cyc * t + ph) * t
        xv = np.clip(xv, margin, A - margin)
        z = np.clip(0.5 + zoff + 0.05 * (t - 0.5), 0.05, 0.95)
        pts_all.append(np.stack([xv, yv, z], axis=-1))
        r = 0.5 * thick * (0.36 + 0.64 * np.power(1.0 - t, 1.15))
        thick_all.append(np.maximum(r, 0.0004))
        a = lab.smoothstep(0.0, 0.04, t) * (1.0 - lab.smoothstep(1.0 - tip_fade, 1.0, t))
        alpha_all.append(a)
        v = 1.0 + 0.24 * (2.0 * rng.random() - 1.0)
        h = 1.0 + 0.06 * (2.0 * rng.random() - 1.0)
        col_root.append(root_col * v * np.array([h, 1.0, 2.0 - h]))
        col_tip.append(tip_col * v * np.array([h, 1.0, 2.0 - h]))
        clump_all.append(clump)
        sid_all.append(rng.random())

    for _ in range(n_main):
        c = int(rng.integers(0, n_clumps))
        x0 = cx[c] + rng.normal(0.0, 0.024 * A) + rng.uniform(-0.032 * A, 0.032 * A)
        x0 = float(np.clip(x0, margin + 0.008 * A, A - margin - 0.008 * A))
        y0 = 0.022 + root_top * rng.random() ** 1.2
        y_tip = tip_min + (tip_max - tip_min) * rng.random()
        length = max(0.10, y_tip - y0)
        dx_end = (cx[c] - x0) * clump_pull + rng.normal(0.0, 0.012 * A)
        add_strand(x0, dx_end, y0, length, thickness * rng.uniform(0.68, 1.15),
                   0.010 * A * rng.uniform(0.25, 1.25), rng.uniform(0.45, 0.95),
                   rng.uniform(0.0, TWO_PI), 0.16 * rng.uniform(-0.6, 0.6), clump_ids[c])

    for _ in range(n_baby):
        x0 = rng.uniform(0.012 * A, 0.988 * A)
        y0 = 0.002 + 0.030 * rng.random() ** 1.5
        length = 0.05 + 0.23 * rng.random()
        add_strand(x0, rng.normal(0.0, 0.028 * A), y0, length, thickness * rng.uniform(0.40, 0.64),
                   0.007 * A * rng.uniform(0.2, 1.0), rng.uniform(0.5, 1.1),
                   rng.uniform(0.0, TWO_PI), 0.10 * rng.uniform(-0.6, 0.6), rng.random(), tip_fade=0.18)

    for _ in range(n_edge):
        x0 = rng.uniform(0.010 * A, 0.990 * A)
        y0 = 0.001 + 0.014 * rng.random()
        length = 0.03 + 0.13 * rng.random() ** 1.3
        add_strand(x0, rng.normal(0.0, 0.040 * A), y0, length, thickness * rng.uniform(0.28, 0.48),
                   0.010 * A * rng.uniform(0.3, 1.2), rng.uniform(0.5, 1.3),
                   rng.uniform(0.0, TWO_PI), 0.22 * rng.uniform(-0.8, 0.8), rng.random(), tip_fade=0.24)

    pts = np.asarray(pts_all, dtype=np.float32)
    n = len(pts)
    ymax = float(pts[:, :, 1].max())
    if ymax > 0.99:
        pts[:, :, 1] *= 0.99 / ymax
    return StrandSet(
        points=pts, t=t.astype(np.float32),
        radius=np.asarray(thick_all, dtype=np.float32),
        alpha_prof=np.asarray(alpha_all, dtype=np.float32),
        root_col=np.asarray(col_root, dtype=np.float32),
        tip_col=np.asarray(col_tip, dtype=np.float32),
        color_pow=1.15,
        strand_id=np.asarray(sid_all, dtype=np.float32),
        clump_id=np.asarray(clump_all, dtype=np.float32),
        aspect=A, kind="hair_lock",
        meta={"generator": "hairline_strip_v2", "main": n_main, "baby": n_baby, "edge": n_edge,
              "total_strands": int(n), "clumps": n_clumps, "clump_ids": [round(float(x), 4) for x in clump_ids]},
    )


# --------------------------------------------------------------------------- #
# spec
# --------------------------------------------------------------------------- #
def load_spec(path=None) -> dict:
    p = Path(path) if path else LIB_DIR / "lib_spec.json"
    return json.loads(p.read_text(encoding="utf-8"))
