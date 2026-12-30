"""Fast analytic CPU rasterizer (preview / draft engine only).

Cell convention:
    - Card space: X right, Y up (root at bottom -> tip at top), Z toward camera.
    - Internal buffers use row 0 = bottom (Y=0); output images are written with
      row 0 = top (PNG convention) by finalize.py.
    - All maps are coherent with each other because they come from the same g-buffer:
        color (RGBA sRGB, soft alpha)   color_cutout (RGBA sRGB, cutout alpha)
        alpha (gray)                    normal (RGB 16-bit, OpenGL +Y)
        depth (gray 16-bit, 0.5 plane)  flow (RGB 8-bit, RG=0.5+0.5*tangent)
        tangent (RGB 8-bit, 0.5+0.5*(tx,ty,0))
        root (gray, 0 root -> 1 tip)    strand_id / clump_id (gray)
        ao (gray, 1 open)               specular / translucency (gray)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .finalize import box_blur2d, dilate_nearest, finalize_maps
from .lashes import StrandSet, smoothstep


# --------------------------------------------------------------------------- #
# render
# --------------------------------------------------------------------------- #
def render_cell(
    strandset: StrandSet,
    cell_w: int,
    cell_h: int,
    supersample: int = 2,
    bleed_h: float = 0.035,
    cutout: tuple[float, float] = (0.10, 0.50),
    ao_strength: float = 0.62,
    fallback_rgb=(0.62, 0.52, 0.45),
    data_bleed_h: float = 0.004,
) -> dict:
    """Render a StrandSet into final maps (top-down, PNG-ready)."""
    cell_w = int(cell_w)
    cell_h = int(cell_h)
    ss = int(max(1, supersample))
    Ht, Wt = cell_h, cell_w
    Hs, Ws = Ht * ss, Wt * ss
    A = Wt / float(Ht)
    if abs(A - float(strandset.aspect)) > 1e-3:
        raise ValueError(
            f"Cell aspect ({A:.4f}) does not match the StrandSet aspect ({strandset.aspect:.4f}). "
            "Generate strands with aspect=cell_w/cell_h."
        )
    scale = float(Hs)  # H units -> supersampled px

    pts = strandset.points.astype(np.float32, copy=False)
    rad = strandset.radius.astype(np.float32, copy=False)
    fade = strandset.alpha_prof.astype(np.float32, copy=False)
    N, S = rad.shape
    tpar = strandset.t.astype(np.float32, copy=False)
    root_col = strandset.root_col.astype(np.float32, copy=False)
    tip_col = strandset.tip_col.astype(np.float32, copy=False)
    color_pow = float(strandset.color_pow)

    alpha = np.zeros((Hs, Ws), dtype=np.float32)
    prgb = np.zeros((Hs, Ws, 3), dtype=np.float32)
    zbuf = np.full((Hs, Ws), -1.0, dtype=np.float32)
    wn = np.zeros((Hs, Ws, 3), dtype=np.float32)
    wt = np.zeros((Hs, Ws, 2), dtype=np.float32)
    wdepth = np.zeros((Hs, Ws), dtype=np.float32)
    wroot = np.zeros((Hs, Ws), dtype=np.float32)
    wid = np.zeros((Hs, Ws), dtype=np.float32)
    wclump = np.zeros((Hs, Ws), dtype=np.float32)
    wacross = np.zeros((Hs, Ws), dtype=np.float32)

    order = np.argsort(pts[:, :, 2].mean(axis=1), kind="stable")
    n_segments = 0

    for i in order:
        P = pts[i]
        R = rad[i]
        F = fade[i]
        col_r = root_col[i]
        col_t = tip_col[i]
        sid = float(strandset.strand_id[i])
        cid = float(strandset.clump_id[i])

        px = P[:, 0].astype(np.float64) * scale
        py = P[:, 1].astype(np.float64) * scale
        rpx = R.astype(np.float64) * scale

        for k in range(S - 1):
            ax, ay = px[k], py[k]
            bx, by = px[k + 1], py[k + 1]
            ra, rb = rpx[k], rpx[k + 1]
            dx, dy = bx - ax, by - ay
            L = math.hypot(dx, dy)
            if L < 1e-9:
                continue
            tx, ty = dx / L, dy / L
            nx, ny = -ty, tx
            rmax = max(ra, rb)
            c0 = max(int(math.floor(min(ax, bx) - rmax - 1.5)), 0)
            c1 = min(int(math.ceil(max(ax, bx) + rmax + 1.5)), Ws - 1)
            r0 = max(int(math.floor(min(ay, by) - rmax - 1.5)), 0)
            r1 = min(int(math.ceil(max(ay, by) + rmax + 1.5)), Hs - 1)
            if c1 < c0 or r1 < r0:
                continue
            n_segments += 1

            cols = np.arange(c0, c1 + 1, dtype=np.float64) + 0.5
            rows = np.arange(r0, r1 + 1, dtype=np.float64) + 0.5
            X = cols[None, :] - ax
            Y = rows[:, None] - ay
            s = X * tx + Y * ty
            d = X * nx + Y * ny
            u = np.clip(s / L, 0.0, 1.0)
            r = ra + (rb - ra) * u
            r_safe = np.maximum(r, 1e-4)
            if k == S - 2:
                capd = np.sqrt(np.maximum(0.0, s - L) ** 2 + d * d)
                dist = np.where(s > L, capd, np.abs(d))
                along = s >= 0.0
            else:
                dist = np.abs(d)
                along = (s >= 0.0) & (s <= L)
            a = np.clip(r + 0.5 - dist, 0.0, 1.0)
            a = np.where(along, a, 0.0)
            af = a * (F[k] + (F[k + 1] - F[k]) * u)
            mask = af > 0.002
            if not mask.any():
                continue

            sl = (slice(r0, r1 + 1), slice(c0, c1 + 1))
            af32 = af.astype(np.float32)
            tp = np.power(np.clip(u, 0.0, 1.0), color_pow)
            col = col_r[None, None, :] * (1.0 - tp[..., None]) + col_t[None, None, :] * tp[..., None]

            sub_a = alpha[sl]
            sub_prgb = prgb[sl]
            alpha[sl] = sub_a * (1.0 - af32) + af32
            prgb[sl] = sub_prgb * (1.0 - af32)[..., None] + col.astype(np.float32) * af32[..., None]

            # ---- winner buffers (frontmost strand with coverage) ----
            zvals = (P[k, 2] + (P[k + 1, 2] - P[k, 2]) * u).astype(np.float32)
            sub_z = zbuf[sl]
            wm = mask & (af > 0.012) & (zvals > sub_z)
            if wm.any():
                across = np.clip(d / r_safe, -1.0, 1.0)
                czz = np.sqrt(np.maximum(0.0, 1.0 - across * across))
                sub_z[wm] = zvals[wm]
                wnn = wn[sl]
                wnn[..., 0][wm] = (across * nx)[wm]
                wnn[..., 1][wm] = (across * ny)[wm]
                wnn[..., 2][wm] = czz[wm]
                wtt = wt[sl]
                wtt[..., 0][wm] = tx
                wtt[..., 1][wm] = ty
                wdepth[sl][wm] = np.clip(zvals, 0.0, 1.0)[wm]
                wroot[sl][wm] = np.clip(u, 0.0, 1.0)[wm]
                wid[sl][wm] = sid
                wclump[sl][wm] = cid
                wacross[sl][wm] = across[wm]

    # ------------------------------------------------------------------ #
    # downsample + map construction
    # ------------------------------------------------------------------ #
    def down2(a):
        return a.reshape(Ht, ss, Wt, ss).mean(axis=(1, 3), dtype=np.float64).astype(np.float32)

    def down2c(a):
        return a.reshape(Ht, ss, Wt, ss, a.shape[-1]).mean(axis=(1, 3), dtype=np.float64).astype(np.float32)

    alpha_d = np.clip(down2(alpha), 0.0, 1.0)
    prgb_d = down2c(prgb)
    valid_ss = (zbuf > -0.5).astype(np.float32)
    vcnt = down2(valid_ss)
    valid = vcnt > 0.0
    inv = np.where(vcnt > 0, 1.0 / np.maximum(vcnt, 1e-6), 0.0).astype(np.float32)

    def data_avg(arr, ch=None):
        if arr.ndim == 3:
            return down2c(arr * valid_ss[..., None]) * inv[:, :, None]
        return down2(arr * valid_ss) * inv

    nrm = data_avg(wn)
    tng = data_avg(wt)
    depth_d = np.clip(data_avg(wdepth), 0.0, 1.0)
    root_d = np.clip(data_avg(wroot), 0.0, 1.0)
    id_d = np.clip(data_avg(wid), 0.0, 1.0)
    clump_d = np.clip(data_avg(wclump), 0.0, 1.0)
    across_d = np.clip(data_avg(wacross), -1.0, 1.0)

    # linear color -> sRGB (in finalize)
    rgb_lin = prgb_d / np.maximum(alpha_d, 1e-6)[..., None]

    # AO / translucency / specular: density heuristics (fast engine only)
    r_ao = max(2, int(round(0.022 * Ht)))
    dens = box_blur2d(alpha_d, r_ao, passes=2)
    ao_d = 1.0 - ao_strength * smoothstep(0.16, 0.62, dens).astype(np.float32)
    ao_d = np.clip(ao_d, 0.30, 1.0)
    transl_d = np.clip(dens * 0.92, 0.0, 1.0)

    prof = np.sqrt(np.maximum(0.0, 1.0 - across_d * across_d))
    var = 0.72 + 0.56 * id_d
    spec_d = np.clip(
        0.62 * (0.28 + 0.72 * prof) * (1.0 - 0.38 * root_d) * var * (0.55 + 0.45 * ao_d),
        0.0, 1.0,
    ).astype(np.float32)

    res = finalize_maps(
        np.clip(alpha_d, 0.0, 1.0)[::-1],
        rgb_lin=np.clip(rgb_lin, 0.0, 1.0)[::-1],
        normal=nrm[::-1],
        tangent=tng[::-1],
        depth=depth_d[::-1],
        root=root_d[::-1],
        strand_id=id_d[::-1],
        clump_id=clump_d[::-1],
        ao=ao_d[::-1],
        specular=spec_d[::-1],
        translucency=transl_d[::-1],
        valid=valid[::-1],
        bleed_h=bleed_h,
        data_bleed_h=data_bleed_h,
        cutout=cutout,
        fallback_rgb=fallback_rgb,
        extra_stats={
            "supersample": ss,
            "segments_rasterized": int(n_segments),
        },
    )
    res["aspect"] = A
    return res
