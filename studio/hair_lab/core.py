"""Hair Lab — isolated, reusable helpers for groom-driven hair cards (local prototype).

This package is a prototype layer on top of Fiber Studio: it does NOT replace
the engine, presets or add-on.  It provides:

  - deterministic guide / spline / frame helpers (numpy only);
  - a card-ribbon builder with a rounded, tucked cross-section (5 columns);
  - atlas helpers (UV rect mapping, pixel slicing, band-coverage metrics);
  - StrandSet builders for the prototype cells:
      * dense lock / bundle cells reusing ``fiber_engine.locks``;
      * a custom hairline strip (sparse staggered roots -> dense upper body).

The three lab resources (curl lock, hairline strip, braid segment) are built
from these helpers by ``bake_atlas.py`` + ``build_lab.py``.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

TWO_PI = 2.0 * math.pi
LAB_DIR = Path(__file__).resolve().parent
TOOL_ROOT = LAB_DIR.parents[1]
REVIEW_DIR = TOOL_ROOT / "review" / "hair_lab"
ELARA_BLEND = TOOL_ROOT.parents[1] / "models" / "elara" / "elara.blend"


# --------------------------------------------------------------------------- #
# curves & frames
# --------------------------------------------------------------------------- #
def catmull_rom(points, n_per_seg: int = 16, closed: bool = False, alpha: float = 0.5) -> np.ndarray:
    """Centripetal Catmull-Rom spline through ``points`` (K, 3)."""
    P = np.asarray(points, dtype=np.float64)
    if closed:
        P = np.vstack([P[-1], P, P[0], P[1]])
    else:
        P = np.vstack([2.0 * P[0] - P[1], P, 2.0 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        t0 = 0.0
        t1 = t0 + max(float(np.linalg.norm(p1 - p0)), 1e-9) ** alpha
        t2 = t1 + max(float(np.linalg.norm(p2 - p1)), 1e-9) ** alpha
        t3 = t2 + max(float(np.linalg.norm(p3 - p2)), 1e-9) ** alpha
        for k in range(n_per_seg):
            t = t1 + (t2 - t1) * k / n_per_seg
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    out.append(P[-2] if not closed else P[1])
    return np.asarray(out, dtype=np.float64)


def arclen(P: np.ndarray) -> np.ndarray:
    P = np.asarray(P, dtype=np.float64)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    return np.concatenate([[0.0], np.cumsum(seg)])


def resample(P: np.ndarray, n: int) -> np.ndarray:
    """Resample polyline to ``n`` points evenly spaced by arc length."""
    P = np.asarray(P, dtype=np.float64)
    s = arclen(P)
    t = np.linspace(0.0, s[-1], int(n))
    return np.stack([np.interp(t, s, P[:, k]) for k in range(3)], axis=-1)


def _smooth(A: np.ndarray, passes: int = 1) -> np.ndarray:
    out = np.asarray(A, dtype=np.float64).copy()
    for _ in range(passes):
        if len(out) < 3:
            return out
        sm = out.copy()
        sm[1:-1] = 0.25 * out[:-2] + 0.5 * out[1:-1] + 0.25 * out[2:]
        out = sm
    return out


def frames(P, n_hint=(0.0, -1.0, 0.0)):
    """Tangent / normal / binormal frames along a polyline.

    ``N`` is ``n_hint`` projected perpendicular to the tangent (smoothed a
    little so consecutive normals do not flip), ``B = T x N``.
    """
    P = np.asarray(P, dtype=np.float64)
    T = np.gradient(P, axis=0)
    T = T / np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    h = np.asarray(n_hint, dtype=np.float64)
    h = h / max(float(np.linalg.norm(h)), 1e-9)
    N = h[None, :] - T * np.sum(h[None, :] * T, axis=1, keepdims=True)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    bad = ln[:, 0] < 1e-5
    if bad.any():
        alt = np.array([0.0, 0.0, 1.0]) if abs(h[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
        N2 = alt[None, :] - T * np.sum(alt[None, :] * T, axis=1, keepdims=True)
        N[bad] = N2[bad]
        ln = np.linalg.norm(N, axis=1, keepdims=True)
    N = N / np.maximum(ln, 1e-9)
    N = _smooth(N, 2)
    N = N - T * np.sum(N * T, axis=1, keepdims=True)
    N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    B = np.cross(T, N)
    return T, N, B


# --------------------------------------------------------------------------- #
# cross-section profiles & card ribbons
# --------------------------------------------------------------------------- #
def profile(name: str, u: np.ndarray) -> np.ndarray:
    """Normalised cross-section offset for ``u in [-1, 1]``.

    - ``arc``: rounded, tube-like section whose edges tuck behind the guide
      (positive = toward the card normal, negative = behind the guide line);
    - ``ridge``: convex cambered card (edges on the guide line);
    - ``flat``: planar.
    """
    u = np.asarray(u, dtype=np.float64)
    if name == "arc":
        return np.sqrt(np.maximum(0.0, 1.0 - (0.96 * u) ** 2)) - 0.34 * u ** 2
    if name == "ridge":
        return np.sqrt(np.maximum(0.0, 1.0 - u * u))
    if name == "flat":
        return np.zeros_like(u)
    raise ValueError(f"unknown profile {name!r}")


def ribbon(P, T, N, B, halfw, depth, *, cols=5, profile_name="arc", hw_profile=None):
    """Card ribbon geometry.

    P, T, N, B : (R, 3) guide path and frames (N = card normal, B = across).
    halfw      : (R,) or scalar half-width.
    depth      : (R,) or scalar cross-section depth.
    hw_profile : optional (R,) multiplier applied to half-width.
    Returns dict(verts (R*C,3), faces quads (index tuples), grid (R,C,3), rows, cols, us).
    """
    P = np.asarray(P, dtype=np.float64)
    R = len(P)
    halfw = np.broadcast_to(np.asarray(halfw, dtype=np.float64), (R,)).copy()
    if hw_profile is not None:
        halfw = halfw * np.asarray(hw_profile, dtype=np.float64)
    depth = np.broadcast_to(np.asarray(depth, dtype=np.float64), (R,))
    us = np.linspace(-1.0, 1.0, cols)
    hn = profile(profile_name, us)
    grid = np.zeros((R, cols, 3), dtype=np.float64)
    for j, u in enumerate(us):
        grid[:, j, :] = P + B * (u * halfw)[:, None] + N * (depth * hn[j])[:, None]
    faces = []
    for i in range(R - 1):
        for j in range(cols - 1):
            a = i * cols + j
            faces.append((a, a + cols, a + cols + 1, a + 1))
    return dict(verts=grid.reshape(-1, 3), grid=grid, faces=faces, us=us, rows=R, cols=cols)


def interp_profile(knots, t):
    """Piecewise-linear profile from [[t, value], ...] knots."""
    k = np.asarray(knots, dtype=np.float64)
    return np.interp(np.asarray(t, dtype=np.float64), k[:, 0], k[:, 1])


# --------------------------------------------------------------------------- #
# atlas helpers
# --------------------------------------------------------------------------- #
def atlas_uv(rect, uu, vv, atlas_size):
    """Map card UV ``(uu across 0..1, vv root->tip 0..1)`` into an atlas rect.

    ``rect`` = (x, y, w, h) in pixels, top-left origin (image space).
    Returns (u, v) in Blender UV space (v up).
    """
    x, y, w, h = rect
    AW, AH = atlas_size
    u = (x + np.asarray(uu, dtype=np.float64) * w) / float(AW)
    v = 1.0 - (y + (1.0 - np.asarray(vv, dtype=np.float64)) * h) / float(AH)
    return u, v


def grid_uvs(us, vs, rect, atlas_size, *, flip_u=False, uu_crop=(0.0, 1.0), vv_crop=(0.0, 1.0)):
    """Per-vertex atlas UVs for a regular (R, C) grid.

    us : (C,) values in [-1, 1] across; vs : (R,) values in [0, 1] root -> tip.
    Returns (R*C, 2) in vertex order i*C + j.
    """
    us = np.asarray(us, dtype=np.float64)
    vs = np.asarray(vs, dtype=np.float64)
    uu = (us + 1.0) * 0.5
    if flip_u:
        uu = 1.0 - uu
    uu = uu_crop[0] + (uu_crop[1] - uu_crop[0]) * uu
    vv = vv_crop[0] + (vv_crop[1] - vv_crop[0]) * vs
    U, V = np.meshgrid(uu, vv)  # (R, C)
    ua, va = atlas_uv(rect, U, V, atlas_size)
    return np.stack([ua.reshape(-1), va.reshape(-1)], axis=-1)


# --------------------------------------------------------------------------- #
# StrandSet builders (numpy only; fiber_engine imported lazily)
# --------------------------------------------------------------------------- #
def hairline_strandset(aspect: float, seed: int = 1001, *, n_main: int = 660, n_baby: int = 220,
                       n_edge: int = 110, thickness: float = 0.0024, n_clumps: int = 10,
                       root_top: float = 0.42, tip_min: float = 0.88, clump_pull: float = 0.38,
                       baby_len=(0.05, 0.26), edge_len=(0.03, 0.15)):
    """Hairline strip cell: sparse staggered roots at the bottom edge -> dense top.

    Cell space: X in [0, aspect], Y in [0, 1]; root edge at Y = 0 (image bottom),
    hair grows toward +Y.  Three strand families:
      * main hairs: roots spread through Y = 0.02 .. root_top, tips reach near
        the top, pulled toward a few soft clump centres;
      * baby hairs: short fine strands rooted right at the edge;
      * edge fuzz: very short fine strays for an irregular hairline border.
    """
    from fiber_engine.lashes import StrandSet
    from fiber_engine.color import hex_to_linear

    rng = np.random.default_rng(int(seed))
    A = float(aspect)
    S = 30
    t = np.linspace(0.0, 1.0, S)
    margin = 0.006
    cx = np.linspace(0.05 * A, 0.95 * A, n_clumps)
    clump_ids = rng.random(n_clumps)

    root_col = hex_to_linear("#24110b")
    tip_col = hex_to_linear("#75371f")
    col_root, col_tip, clump_all, thick_all, alpha_all, pts_all, sid_all = [], [], [], [], [], [], []

    def add_strand(x0, dx_end, y0, length, thick, amp, cyc, ph, zoff, clump):
        yv = y0 + length * t
        xv = x0 + dx_end * t ** 1.15 + amp * np.sin(TWO_PI * cyc * t + ph) * t
        xv = np.clip(xv, margin, A - margin)
        z = np.clip(0.5 + zoff + 0.05 * (t - 0.5), 0.05, 0.95)
        pts_all.append(np.stack([xv, yv, z], axis=-1))
        r = 0.5 * thick * (0.36 + 0.64 * np.power(1.0 - t, 1.15))
        thick_all.append(np.maximum(r, 0.0004))
        a = _smoothstep(0.0, 0.04, t) * (1.0 - _smoothstep(0.88, 1.0, t))
        alpha_all.append(a)
        v = 1.0 + 0.24 * (2.0 * rng.random() - 1.0)
        h = 1.0 + 0.06 * (2.0 * rng.random() - 1.0)
        col_root.append(root_col * v * np.array([h, 1.0, 2.0 - h]))
        col_tip.append(tip_col * v * np.array([h, 1.0, 2.0 - h]))
        clump_all.append(clump)
        sid_all.append(rng.random())

    # main hairs (roots spread 0.02 .. root_top, tips near the top)
    for _ in range(n_main):
        c = int(rng.integers(0, n_clumps))
        x0 = cx[c] + rng.normal(0.0, 0.020 * A) + rng.uniform(-0.030 * A, 0.030 * A)
        x0 = float(np.clip(x0, margin + 0.008 * A, A - margin - 0.008 * A))
        y0 = 0.022 + root_top * rng.random() ** 1.2
        y_tip = tip_min + (0.988 - tip_min) * rng.random()
        length = max(0.10, y_tip - y0)
        dx_end = (cx[c] - x0) * clump_pull + rng.normal(0.0, 0.012 * A)
        add_strand(x0, dx_end, y0, length, thickness * rng.uniform(0.70, 1.16),
                   0.010 * A * rng.uniform(0.25, 1.25), rng.uniform(0.45, 0.95),
                   rng.uniform(0.0, TWO_PI), 0.16 * rng.uniform(-0.6, 0.6), clump_ids[c])

    # baby hairs at the edge (rooted right at the hairline border)
    for _ in range(n_baby):
        x0 = rng.uniform(0.012 * A, 0.988 * A)
        y0 = 0.002 + 0.030 * rng.random() ** 1.5
        length = baby_len[0] + (baby_len[1] - baby_len[0]) * rng.random()
        add_strand(x0, rng.normal(0.0, 0.028 * A), y0, length, thickness * rng.uniform(0.40, 0.66),
                   0.007 * A * rng.uniform(0.2, 1.0), rng.uniform(0.5, 1.1),
                   rng.uniform(0.0, TWO_PI), 0.10 * rng.uniform(-0.6, 0.6), rng.random())

    # edge fuzz / strays
    for _ in range(n_edge):
        x0 = rng.uniform(0.010 * A, 0.990 * A)
        y0 = 0.001 + 0.014 * rng.random()
        length = edge_len[0] + (edge_len[1] - edge_len[0]) * rng.random() ** 1.3
        add_strand(x0, rng.normal(0.0, 0.040 * A), y0, length, thickness * rng.uniform(0.28, 0.48),
                   0.010 * A * rng.uniform(0.3, 1.2), rng.uniform(0.5, 1.3),
                   rng.uniform(0.0, TWO_PI), 0.22 * rng.uniform(-0.8, 0.8), rng.random())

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
        meta={"generator": "hairline_strip", "main": n_main, "baby": n_baby, "edge": n_edge,
              "total_strands": int(n), "clumps": n_clumps},
    )


def _smoothstep(a, b, x):
    x = np.asarray(x, dtype=np.float64)
    t = np.clip((x - a) / (b - a) if b != a else (x >= a).astype(float), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


DENSE_COLOR = {"root": "#24110b", "tip": "#75371f", "t_pow": 1.15, "value_variation": 0.26, "hue_variation": 0.06}


def lock_recipe(seed: int, aspect: float, **overrides) -> dict:
    """Recipe for fiber_engine.locks.generate_lock_strands tuned for a lab cell."""
    shape = {
        "count": 300, "x_start": 0.06, "x_end": 0.94, "root_y": 0.012, "root_jitter_y": 0.008,
        "density": [[0.0, 0.92], [0.2, 1.0], [0.8, 1.0], [1.0, 0.92]],
        "length": 0.965,
        "length_profile": [[0.0, 0.70], [0.15, 0.90], [0.40, 0.98], [0.65, 1.0], [0.85, 0.94], [1.0, 0.76]],
        "length_random": 0.14,
        "lean_profile": [[0.0, -1.8], [0.5, 0.0], [1.0, 1.8]], "lean_jitter_deg": 1.6,
        "curl_deg": 0.0, "curl_random": 0.2,
        "wave_amp": 0.010, "wave_cycles": 0.85, "wave_phase_base": 0.7,
        "wave_phase_jitter": 0.55, "wave_amp_random": 0.30, "wave_cycles_random": 0.12,
        "clump_count": 6, "clump_strength": 0.46, "clump_pow": 1.5,
        "lock_taper": 0.30, "lock_taper_pow": 1.7,
        "root_thickness": 0.0026, "tip_ratio": 0.34, "taper_pow": 1.1, "thickness_random": 0.28,
        "root_fade": 0.012, "tip_fade": 0.05,
        "strays": 16, "stray_length": 0.86, "stray_thickness": 0.5,
        "stray_wave_mul": 1.5, "stray_jitter_deg": 3.0,
        "depth_spread": 0.35, "depth_slope": 0.04, "points": 36,
    }
    shape.update(overrides)
    shape = {k: v for k, v in shape.items() if v is not None}
    return {"seed": int(seed), "kind": "hair_lock", "cell": {"aspect": float(aspect)}, "shape": shape,
            "color": dict(DENSE_COLOR)}


def lock_strandset(seed: int, aspect: float, **overrides):
    from fiber_engine.locks import generate_lock_strands
    return generate_lock_strands(lock_recipe(seed, aspect, **overrides), aspect=aspect)


def smoothstep(a, b, x):
    """Public smoothstep (scalar or array)."""
    return _smoothstep(a, b, x)


# --------------------------------------------------------------------------- #
# spec & metrics
# --------------------------------------------------------------------------- #
def load_spec(path: str | Path | None = None) -> dict:
    p = Path(path) if path else LAB_DIR / "lab_spec.json"
    return json.loads(p.read_text(encoding="utf-8"))


def band_coverage(alpha, bands: int = 8, threshold: float = 0.38) -> list[float]:
    """Fraction of covered pixels per horizontal band, bottom -> top.

    ``alpha`` may be uint8/uint16/float (H,W) or (H,W,C); values are normalised.
    """
    a = np.asarray(alpha, dtype=np.float32)
    if a.ndim == 3:
        a = a[..., -1]
    a = a / (65535.0 if a.max() > 255 else (255.0 if a.max() > 1.0 else 1.0))
    m = a > threshold
    rows = m.mean(axis=1)
    H = len(rows)
    out = []
    for b in range(bands):
        # image rows are top-down: band 0 = bottom rows (root edge / root side of the cell)
        r0, r1 = int(round(H * (bands - 1 - b) / bands)), int(round(H * (bands - b) / bands))
        out.append(float(rows[r0:r1].mean()))
    return out
