"""Shared final stage: bleed + PNG encoding (8/16-bit) + stats.

Used by both engines:
    - raster.py        (fast analytic CPU approximation; preview only)
    - render_cycles.py (real Blender/Cycles render; final bake)

Input convention: arrays with row 0 at the top (PNG orientation), Y up in
vectors (OpenGL +Y), straight (non-premultiplied) sRGB color.
"""

from __future__ import annotations

import numpy as np

from .color import linear_to_srgb
from .lashes import smoothstep

NEUTRAL_DATA = np.array([0.0, 0.0, 1.0, 0.0, 0.0, 0.5, 0.0, 0.5, 0.5, 1.0, 0.0, 0.0], dtype=np.float32)


# --------------------------------------------------------------------------- #
# image utilities
# --------------------------------------------------------------------------- #
def _box1d(a: np.ndarray, r: int, axis: int) -> np.ndarray:
    if r <= 0:
        return a
    a = np.moveaxis(a, axis, 0)
    n = a.shape[0]
    pad = [(r, r)] + [(0, 0)] * (a.ndim - 1)
    ap = np.pad(a, pad, mode="edge").astype(np.float64)
    cs = np.concatenate([np.zeros((1,) + ap.shape[1:]), np.cumsum(ap, axis=0)], axis=0)
    out = (cs[2 * r + 1 : 2 * r + 1 + n] - cs[0:n]) / float(2 * r + 1)
    return np.moveaxis(out.astype(np.float32), 0, axis)


def box_blur2d(a: np.ndarray, r: int, passes: int = 2) -> np.ndarray:
    out = a.astype(np.float32)
    for _ in range(passes):
        out = _box1d(out, r, 0)
        out = _box1d(out, r, 1)
    return out


def _neighbor_idx(cur: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """out[y, x] = cur[y+dy, x+dx] (-1 outside bounds)."""
    H, W = cur.shape
    out = np.full_like(cur, -1)
    if dy >= 0:
        yd, ys = slice(0, H - dy), slice(dy, H)
    else:
        yd, ys = slice(-dy, H), slice(0, H + dy)
    if dx >= 0:
        xd, xs = slice(0, W - dx), slice(dx, W)
    else:
        xd, xs = slice(-dx, W), slice(0, W + dx)
    out[yd, xd] = cur[ys, xs]
    return out


def dilate_nearest(vals: np.ndarray, valid: np.ndarray, iterations: int) -> tuple[np.ndarray, np.ndarray]:
    """Nearest-neighbour dilation by index propagation.

    vals: (H, W, C) float32; valid: (H, W) bool. Returns (out, have_mask).
    Unreached pixels stay 0 (the caller applies defaults).
    """
    H, W, C = vals.shape
    idx = np.full((H, W), -1, dtype=np.int32)
    ok = np.flatnonzero(valid.ravel())
    idx.ravel()[ok] = ok
    cur = idx
    shifts = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))
    for _ in range(int(iterations)):
        need = cur < 0
        if not need.any():
            break
        new = cur.copy()
        for dy, dx in shifts:
            if not need.any():
                break
            nb = _neighbor_idx(cur, dy, dx)
            take = need & (nb >= 0)
            if take.any():
                new[take] = nb[take]
                need[take] = False
        if np.array_equal(new, cur):
            break
        cur = new
    have = cur >= 0
    out = np.zeros_like(vals)
    flat = vals.reshape(-1, C)
    out[have] = flat[cur[have]]
    return out, have


# --------------------------------------------------------------------------- #
# finalization
# --------------------------------------------------------------------------- #
def finalize_maps(
    alpha: np.ndarray,
    *,
    rgb_srgb: np.ndarray | None = None,
    rgb_lin: np.ndarray | None = None,
    normal: np.ndarray | None = None,
    tangent: np.ndarray | None = None,
    depth: np.ndarray | None = None,
    root: np.ndarray | None = None,
    strand_id: np.ndarray | None = None,
    clump_id: np.ndarray | None = None,
    ao: np.ndarray | None = None,
    specular: np.ndarray | None = None,
    translucency: np.ndarray | None = None,
    valid: np.ndarray | None = None,
    bleed_h: float = 0.035,
    data_bleed_h: float = 0.0015,
    cutout: tuple[float, float] = (0.10, 0.50),
    fallback_rgb=(0.62, 0.52, 0.45),
    extra_stats: dict | None = None,
) -> dict:
    """Build the 13 final maps from top-down buffers (row 0 = top).

    - `alpha`: coverage 0..1 (H, W).
    - `rgb_srgb` or `rgb_lin` (H, W, 3), straight alpha. `rgb_lin` is converted to sRGB.
    - `normal`: vectors (x right, y up, z toward camera), not normalized.
    - `tangent`: (tx, ty) with y up.
    - `depth`: 0..1 (0.5 = plane). `root`: 0 root -> 1 tip. `strand_id`, `clump_id`: 0..1.
    - `ao`: 1 = open. `specular`, `translucency`: 0..1 (None -> 0).
    - `valid`: pixel data mask (alpha > 0 by default).
    """
    Wt = int(alpha.shape[1])
    Ht = int(alpha.shape[0])
    A = Wt / float(Ht)
    alpha = np.clip(np.asarray(alpha, dtype=np.float32), 0.0, 1.0)
    if valid is None:
        valid = alpha > 0.0
    else:
        valid = np.asarray(valid, dtype=bool)

    def _full(val, default, ch=None):
        if val is None:
            shape = (Ht, Wt) if ch is None else (Ht, Wt, ch)
            return np.full(shape, default, dtype=np.float32)
        return np.asarray(val, dtype=np.float32)

    if rgb_srgb is None:
        if rgb_lin is None:
            rgb_srgb = np.zeros((Ht, Wt, 3), dtype=np.float32)
        else:
            rgb_srgb = linear_to_srgb(np.clip(np.asarray(rgb_lin, dtype=np.float32), 0.0, 1.0)).astype(np.float32)
    rgb_srgb = np.clip(np.asarray(rgb_srgb, dtype=np.float32), 0.0, 1.0)

    nrm = _full(normal, 0.0, 3)
    nrm = nrm.copy()
    nrm[..., 2] = np.where(normal is None, 1.0, nrm[..., 2])

    nlen = np.linalg.norm(nrm, axis=2, keepdims=True)
    nrm = nrm / np.maximum(nlen, 1e-6)
    nrm[..., 2] = np.where(nlen[..., 0] < 1e-5, 1.0, nrm[..., 2])
    nrm[..., 0] = np.where(nlen[..., 0] < 1e-4, 0.0, nrm[..., 0])
    nrm[..., 1] = np.where(nlen[..., 0] < 1e-4, 0.0, nrm[..., 1])

    if tangent is None:
        tng = np.zeros((Ht, Wt, 2), dtype=np.float32)
    else:
        tng = np.asarray(tangent, dtype=np.float32).copy()
        tlen = np.linalg.norm(tng, axis=2)
        tng = tng / np.maximum(tlen[..., None], 1e-6)
        tng = np.where((tlen > 0.02)[..., None], tng, 0.0)

    depth_d = np.clip(_full(depth, 0.5), 0.0, 1.0)
    root_d = np.clip(_full(root, 0.0), 0.0, 1.0)
    id_d = np.clip(_full(strand_id, 0.5), 0.0, 1.0)
    clump_d = np.clip(_full(clump_id, 0.5), 0.0, 1.0)
    ao_d = np.clip(_full(ao, 1.0), 0.0, 1.0)
    spec_d = np.clip(_full(specular, 0.0), 0.0, 1.0)
    transl_d = np.clip(_full(translucency, 0.0), 0.0, 1.0)

    # ------------------------------------------------------------------ #
    # bleed: long dilation for color, short for data maps
    # ------------------------------------------------------------------ #
    bleed_px = max(1, int(round(float(bleed_h) * Ht)))
    data_bleed_px = max(1, int(round(float(data_bleed_h) * Ht)))

    col_stack = rgb_srgb.astype(np.float32)
    col_stack[~valid] = 0.0
    col_out, col_have = dilate_nearest(col_stack, valid, bleed_px)
    fb = np.asarray(fallback_rgb, dtype=np.float32)
    col_out[~col_have] = fb
    rgb_out = np.clip(col_out, 0.0, 1.0)

    data_stack = np.stack([
        nrm[..., 0], nrm[..., 1], nrm[..., 2],
        tng[..., 0], tng[..., 1],
        depth_d, root_d, id_d, clump_d, ao_d, spec_d, transl_d,
    ], axis=-1).astype(np.float32)
    data_stack[~valid] = 0.0
    dout, dhave = dilate_nearest(data_stack, valid, data_bleed_px)
    dout[~dhave] = NEUTRAL_DATA

    # AO: smooth clump-scale occlusion map; internal gaps between strands are
    # also filled (up to ~1.2% of H) to avoid white slashes inside the silhouette
    # when viewing the map alone or filtering mipmaps.
    ao_fill_px = max(data_bleed_px * 2, int(round(0.012 * Ht)))
    ao_fill, ao_have = dilate_nearest(ao_d[..., None], valid, ao_fill_px)
    ao_filled = np.where(ao_have, ao_fill[..., 0], 1.0).astype(np.float32)
    dout[..., 9] = ao_filled

    nrm_out = dout[..., 0:3]
    nl = np.linalg.norm(nrm_out, axis=-1, keepdims=True)
    nrm_out = np.where(nl > 1e-4, nrm_out / np.maximum(nl, 1e-6), np.array([0.0, 0.0, 1.0], dtype=np.float32))
    tng_out = dout[..., 3:5]
    tl = np.linalg.norm(tng_out, axis=-1, keepdims=True)
    tng_out = np.where(tl > 1e-4, tng_out / np.maximum(tl, 1e-6), 0.0)
    depth_out = np.clip(dout[..., 5], 0.0, 1.0)
    root_out = np.clip(dout[..., 6], 0.0, 1.0)
    id_out = np.clip(dout[..., 7], 0.0, 1.0)
    clump_out = np.clip(dout[..., 8], 0.0, 1.0)
    ao_out = np.clip(dout[..., 9], 0.0, 1.0)
    spec_out = np.clip(dout[..., 10], 0.0, 1.0)
    transl_out = np.clip(dout[..., 11], 0.0, 1.0)

    # ------------------------------------------------------------------ #
    # final encoding (top-down)
    # ------------------------------------------------------------------ #
    def u8(x):
        return np.clip(np.rint(np.asarray(x) * 255.0), 0, 255).astype(np.uint8)

    def u16(x):
        return np.clip(np.rint(np.asarray(x) * 65535.0), 0, 65535).astype(np.uint16)

    alpha8 = u8(alpha)
    rgb8 = u8(rgb_out)
    lo, hi = float(cutout[0]), float(cutout[1])
    a_cut = smoothstep(lo, hi, alpha).astype(np.float32)
    alpha_cut8 = u8(a_cut)

    flow_rgb = np.stack([
        0.5 + 0.5 * tng_out[..., 0],
        0.5 + 0.5 * tng_out[..., 1],
        np.ones_like(tng_out[..., 0]),
    ], axis=-1)
    tangent_rgb = np.stack([
        0.5 + 0.5 * tng_out[..., 0],
        0.5 + 0.5 * tng_out[..., 1],
        np.full_like(tng_out[..., 0], 0.5),
    ], axis=-1)
    normal_rgb = 0.5 + 0.5 * nrm_out

    maps = {
        "alpha": alpha8,
        "color": np.concatenate([rgb8, alpha8[..., None]], axis=-1),
        "color_cutout": np.concatenate([rgb8, alpha_cut8[..., None]], axis=-1),
        "normal": u16(normal_rgb),
        "depth": u16(depth_out),
        "flow": u8(flow_rgb),
        "tangent": u8(tangent_rgb),
        "root": u8(root_out),
        "strand_id": u8(id_out),
        "clump_id": u8(clump_out),
        "ao": u8(ao_out),
        "specular": u8(spec_out),
        "translucency": u8(transl_out),
    }

    ys, xs = np.nonzero(alpha8 > 2)
    if ys.size:
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    else:
        bbox = [0, 0, 0, 0]
    stats = {
        "cell_size": [Wt, Ht],
        "bleed_px": bleed_px,
        "data_bleed_px": data_bleed_px,
        "coverage_mean": float(alpha.mean()),
        "coverage_max": float(alpha.max()),
        "alpha_bbox_px_topdown": bbox,
        "cutout": [lo, hi],
        "valid_after_bleed": float(col_have.mean()),
    }
    if extra_stats:
        stats.update(extra_stats)

    aux = {
        "alpha_f": alpha,
        "acut_f": a_cut,
        "rgb_f": rgb_out,
        "normal_f": nrm_out,
        "depth_f": depth_out,
        "tangent_f": tng_out,
        "ao_f": ao_out,
        "spec_f": spec_out,
        "transl_f": transl_out,
        "root_f": root_out,
    }
    return {"maps": maps, "stats": stats, "aux": aux, "aspect": A}
