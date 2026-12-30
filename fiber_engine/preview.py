"""Preview sheets (compositing over backgrounds and map contact grids)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .pngio import write_png


def _resize_nearest(img: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    H, W = img.shape[:2]
    ys = np.clip((np.arange(new_h) + 0.5) * H / new_h, 0, H - 1).astype(np.int32)
    xs = np.clip((np.arange(new_w) + 0.5) * W / new_w, 0, W - 1).astype(np.int32)
    return img[ys][:, xs]


def _downsample_box(img: np.ndarray, k: int) -> np.ndarray:
    if k <= 1:
        return img
    H, W = img.shape[:2]
    if H % k == 0 and W % k == 0:
        if img.ndim == 2:
            return img.reshape(H // k, k, W // k, k).mean(axis=(1, 3)).astype(np.uint8)
        return img.reshape(H // k, k, W // k, k, img.shape[2]).mean(axis=(1, 3)).astype(np.uint8)
    return img[::k, ::k].copy()


def _to_u8(arr: np.ndarray) -> np.ndarray:
    if arr.dtype == np.uint8:
        return arr
    if arr.dtype == np.uint16:
        return (arr.astype(np.float32) / 257.0 + 0.5).astype(np.uint8)
    return np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _gray_to_rgb(g: np.ndarray) -> np.ndarray:
    g = _to_u8(g)
    if g.ndim == 2:
        return np.stack([g, g, g], axis=-1)
    return g


def _gradient_bg(h: int, w: int, top, bottom) -> np.ndarray:
    t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    top = np.asarray(top, dtype=np.float32)[None, None, :]
    bottom = np.asarray(bottom, dtype=np.float32)[None, None, :]
    bg = top * (1.0 - t) + bottom * t
    return np.broadcast_to(bg, (h, w, 3)).astype(np.float32)


def composite_over(rgba: np.ndarray, bg) -> np.ndarray:
    """Composite RGBA uint8 (top-down) over a background (color or HxWx3 array)."""
    rgba = rgba.astype(np.float32)
    a = rgba[..., 3:4] / 255.0
    rgb = rgba[..., :3]
    if isinstance(bg, np.ndarray):
        bgf = bg.astype(np.float32)
    else:
        bgf = np.asarray(bg, dtype=np.float32)[None, None, :]
    out = rgb * a + bgf * (1.0 - a)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


SKIN_TOP = (216, 189, 172)
SKIN_BOTTOM = (183, 148, 132)
DARK = (22, 18, 15)
LIGHT = (238, 233, 227)

MAP_PREVIEW_ORDER = ["alpha", "normal", "depth", "flow", "root", "ao", "specular", "translucency", "tangent", "strand_id", "clump_id"]


def make_variant_previews(res: dict, out_dir, base: str) -> list[str]:
    """Write preview.png / preview_cutout.png / preview_maps.png from the available maps."""
    out_dir = Path(out_dir)
    maps = res["maps"]
    aspect = float(res["aspect"])
    panel_w = 1600
    panel_h = int(round(panel_w / aspect))
    if panel_h > 1600:  # vertical strips (1:4 hair): cap height at 1600 px
        panel_h = 1600
        panel_w = max(64, int(round(panel_h * aspect)))
    skin = _gradient_bg(panel_h, panel_w, SKIN_TOP, SKIN_BOTTOM)
    made = []

    def fit(img, w=panel_w, h=panel_h):
        return _resize_nearest(img, w, h)

    color_src = maps.get("color")
    if color_src is None:
        color_src = maps.get("color_cutout")
    if color_src is not None:
        p_color = fit(color_src)
        sheet = np.concatenate([composite_over(p_color, skin), composite_over(p_color, DARK)], axis=0)
        write_png(out_dir / "preview.png", sheet)
        made.append("preview.png")

    cut_src = maps.get("color_cutout")
    if cut_src is not None:
        c_cut = fit(cut_src)
        sheet_cut = np.concatenate([composite_over(c_cut, skin), composite_over(c_cut, DARK)], axis=0)
        write_png(out_dir / "preview_cutout.png", sheet_cut)
        made.append("preview_cutout.png")

    avail = [k for k in MAP_PREVIEW_ORDER if k in maps]
    if avail:
        pw = 800
        ph = int(round(pw / aspect))
        if ph > 1600:
            ph = 1600
            pw = max(64, int(round(ph * aspect)))
        rows = [avail[i : i + 2] for i in range(0, len(avail), 2)]
        grid_rows = []
        for pair in rows:
            a = _gray_to_rgb(fit(maps[pair[0]], pw, ph))
            if len(pair) > 1:
                b = _gray_to_rgb(fit(maps[pair[1]], pw, ph))
            else:
                b = np.zeros_like(a)
            grid_rows.append(np.concatenate([a, b], axis=1))
        grid = np.concatenate(grid_rows, axis=0)
        write_png(out_dir / "preview_maps.png", grid)
        made.append("preview_maps.png")
    return made


def make_atlas_preview(maps: dict, out_path) -> bool:
    color = maps.get("color")
    if color is None:
        color = maps.get("color_cutout")
    if color is None:
        return False
    H, W = color.shape[:2]
    k = max(1, int(np.ceil(W / 700.0)))
    dark = composite_over(color, DARK)
    light = composite_over(color, _gradient_bg(H, W, SKIN_TOP, SKIN_BOTTOM))
    a = _downsample_box(dark, k)
    b = _downsample_box(light, k)
    sheet = np.concatenate([a, b], axis=1)
    write_png(out_path, sheet)
    return True
