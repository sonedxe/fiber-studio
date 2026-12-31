"""Generate the showcase sheets in docs/ (development tool).

Needs Pillow + NumPy and a baked library/ folder (run the CLI bake first).
Outputs:
    docs/results.png        gallery of all 16 variants (Cycles bakes, incl. card presets)
    docs/maps-detail.png    ×2 zoom of real map pixels for lash / brow / hair

Usage (from the repository root):
    python3 docs/make_showcase.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
LIB = TOOL / "library"

BG = (18, 18, 20)
TITLE = (240, 238, 232)
LABEL = (233, 227, 214)
DIM = (170, 168, 162)
SUB = (200, 196, 188)

LASHES_UPPER = ["lash_upper_natural", "lash_upper_dense", "lash_upper_wispy"]
LASHES_LOWER = ["lash_lower_natural", "lash_lower_sparse"]
BROWS = ["brow_natural", "brow_soft", "brow_dense", "brow_straight"]
HAIR = ["hair_lock_straight", "hair_lock_wavy", "hair_clump_straight", "hair_clump_wavy", "hair_wisps", "hair_baby", "hair_braid_band"]


def _font(size: int):
    for cand in ("/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                 "/System/Library/Fonts/Helvetica.ttc",
                 "/Library/Fonts/Arial.ttf",
                 "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(cand, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _grad(h, w, top, bottom):
    t = np.linspace(0, 1, h)[:, None, None]
    arr = np.asarray(top, dtype=np.float32)[None, None, :] * (1 - t) + np.asarray(bottom, dtype=np.float32)[None, None, :] * t
    return Image.fromarray(np.broadcast_to(arr, (h, w, 3)).astype(np.uint8), "RGB").convert("RGBA")


def _comp(rgba: Image.Image, bg) -> Image.Image:
    if isinstance(bg, tuple):
        base = Image.new("RGBA", rgba.size, bg + (255,))
    else:
        base = bg.crop((0, 0, rgba.width, rgba.height)) if bg.size != rgba.size else bg
    return Image.alpha_composite(base, rgba).convert("RGB")


def _u8(img: Image.Image, mode: str = "RGB") -> Image.Image:
    if img.mode in ("I;16", "I"):
        arr = np.asarray(img).astype(np.float32) / 257.0
        arr = np.clip(arr + 0.5, 0, 255).astype(np.uint8)
        return Image.fromarray(arr, "L").convert(mode)
    return img.convert(mode)


def _skin_preview(rid: str, family: str) -> Image.Image:
    """Top (skin) half of the baked preview.png — color + alpha over a skin gradient."""
    p = LIB / family / rid / "preview.png"
    im = Image.open(p).convert("RGB")
    w, h = im.size
    return im.crop((0, 0, w, h // 2))


def _fit(im: Image.Image, w: int, h: int) -> Image.Image:
    return im.resize((w, h), Image.LANCZOS)


def make_results():
    W = 1800
    pad, gap = 24, 20
    col3 = (W - 2 * pad - 2 * gap) // 3
    col4 = (W - 2 * pad - 3 * gap) // 4
    f_title, f_sub = _font(30), _font(17)
    f_sec, f_sec_dim, f_small, f_id = _font(24), _font(17), _font(17), _font(15)

    # Pre-compute heights
    upper_h = round(col3 / 4)          # 4:1
    lower_w = col3                     # 2:1 -> height col3/2
    lower_h = round(lower_w / 2)
    brow_h = round(col4 / 4)
    hair_h = 620
    hair_w = round(hair_h / 4)

    y_title = 26
    y = 106
    y_lash_head = y
    y += 40
    y_lash_u = y
    y += upper_h + 26
    y_lash_l = y
    y += lower_h + 26
    y_brow_head = y
    y += 40
    y_brow = y
    y += brow_h + 26
    y_hair_head = y
    y += 40
    y_hair = y
    H = y_hair + hair_h + 34

    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, y_title), "Fiber Studio v0.7 · Example results (16 variants)", font=f_title, fill=TITLE)
    dr.text((pad, y_title + 44), "Real Blender hair curves + Cycles · 2× supersampling · ray-traced clump AO · color + alpha previews over skin", font=f_sub, fill=DIM)

    # ---- lashes
    dr.text((pad, y_lash_head), "Lashes", font=f_sec, fill=TITLE)
    dr.text((pad + 92, y_lash_head + 6), "2048×512 (upper) · 1024×512 (lower)", font=f_sec_dim, fill=DIM)
    for i, rid in enumerate(LASHES_UPPER):
        x = pad + i * (col3 + gap)
        sheet.paste(_fit(_skin_preview(rid, "lashes"), col3, upper_h), (x, y_lash_u))
        dr.text((x, y_lash_u + upper_h + 5), rid, font=f_id, fill=DIM)
    for i, rid in enumerate(LASHES_LOWER):
        x = pad + i * (col3 + gap)
        sheet.paste(_fit(_skin_preview(rid, "lashes"), col3, lower_h), (x, y_lash_l))
        dr.text((x, y_lash_l + lower_h + 5), rid, font=f_id, fill=DIM)

    # ---- brows
    dr.text((pad, y_brow_head), "Brows", font=f_sec, fill=TITLE)
    dr.text((pad + 84, y_brow_head + 6), "2048×512", font=f_sec_dim, fill=DIM)
    for i, rid in enumerate(BROWS):
        x = pad + i * (col4 + gap)
        sheet.paste(_fit(_skin_preview(rid, "brows"), col4, brow_h), (x, y_brow))
        dr.text((x, y_brow + brow_h + 5), rid, font=f_id, fill=DIM)

    # ---- hair
    dr.text((pad, y_hair_head), "Hair", font=f_sec, fill=TITLE)
    dr.text((pad + 66, y_hair_head + 6), "1024×4096 locks, card clumps & braid band · 512×2048 wisps / baby", font=f_sec_dim, fill=DIM)
    for i, rid in enumerate(HAIR):
        x = pad + i * (hair_w + gap)
        sheet.paste(_fit(_skin_preview(rid, "hair"), hair_w, hair_h), (x, y_hair))
        dr.text((x, y_hair + hair_h + 5), rid, font=f_id, fill=DIM)

    # ---- notes on the right
    nx = pad + len(HAIR) * (hair_w + gap) + 18
    ny = y_hair + 6
    notes = [
        ("Each variant folder contains:", True),
        ("preview.png · preview_cutout.png", False),
        ("preview_maps.png · manifest.json", False),
        ("", False),
        ("2K atlases per mode in library/atlases/:", True),
        ("lashes_atlas_2k · brows_atlas_2k · hair_atlas_2k", False),
        ("", False),
        ("13 maps per variant:", True),
        ("color · color_cutout · alpha · normal", False),
        ("depth · flow · tangent · root", False),
        ("strand_id · clump_id · ao", False),
        ("specular · translucency", False),
        ("", False),
        ("Baked with Cycles hair curves (2× supersampling)", True),
        ("and ray-traced clump-scale AO.", False),
        ("", False),
        ("v0.7 card presets:", True),
        ("hair_clump_straight · hair_clump_wavy", False),
        ("hair_braid_band (tiling, for braids/wraps)", False),
    ]
    for line, strong in notes:
        if line:
            dr.text((nx, ny), line, font=f_small, fill=SUB if strong else DIM)
        ny += 24 if line else 12

    out = HERE / "results.png"
    sheet.save(out)
    print("[docs] ->", out, sheet.size)


def _best_crop(rid: str, family: str, cw: int, ch: int, target_cov: float) -> tuple[int, int]:
    """Pick a deterministic crop with a balanced amount of strands."""
    a = Image.open(LIB / family / rid / f"{rid}_alpha.png").convert("L")
    arr = np.asarray(a)
    h, w = arr.shape
    mask = arr > 32
    best, best_score = (0, 0), 1e9
    ys = np.linspace(0, h - ch, 17).astype(int)
    xs = np.linspace(0, w - cw, 21).astype(int)
    for y in ys:
        for x in xs:
            cov = float(mask[y:y + ch, x:x + cw].mean())
            # prefer a balanced coverage; nudge away from the extreme borders
            score = abs(cov - target_cov)
            if score < best_score:
                best, best_score = (int(x), int(y)), score
    return best


def make_maps_detail():
    rows = [
        ("Lash · lash_upper_natural", "lashes", "lash_upper_natural", 0.16),
        ("Brow · brow_natural", "brows", "brow_natural", 0.30),
        ("Hair · hair_lock_wavy", "hair", "hair_lock_wavy", 0.42),
    ]
    cw, ch, zoom = 180, 100, 2
    tw, th = cw * zoom, ch * zoom
    gap, pad = 16, 28
    W = pad * 2 + 5 * tw + 4 * gap
    top_h = 112
    row_label_h = 34
    col_label_h = 28
    row_h = row_label_h + th + col_label_h + 16
    H = top_h + len(rows) * row_h + pad
    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)
    f_title, f_sub, f_row, f_col = _font(28), _font(16), _font(21), _font(15)
    dr.text((pad, 18), "Fiber Studio v0.5 · Map detail (×2 zoom, real pixels)", font=f_title, fill=TITLE)
    dr.text((pad, 62), "Baked from hair curves + Cycles (2× supersampling): no AO speckles, no broken strands. Crops around 180×100 px upscaled ×2 (nearest).", font=f_sub, fill=DIM)
    cols = ["Alpha", "Color (over skin)", "Normal", "Occlusion (AO)", "Color cutout"]
    y = top_h
    for row_label, family, rid, cov in rows:
        d = LIB / family / rid
        x0, y0 = _best_crop(rid, family, cw, ch, cov)
        box = (x0, y0, x0 + cw, y0 + ch)
        dr.text((pad, y), row_label, font=f_row, fill=LABEL)
        y += row_label_h
        alpha = _u8(Image.open(d / f"{rid}_alpha.png")).crop(box).convert("RGB")
        color = Image.open(d / f"{rid}_color.png").convert("RGBA").crop(box)
        skin = _grad(ch, cw, (216, 189, 172), (183, 148, 132))
        color = _comp(color, skin)
        nrm = _u8(Image.open(d / f"{rid}_normal.png")).crop(box).convert("RGB")
        ao = _u8(Image.open(d / f"{rid}_ao.png")).crop(box).convert("RGB")
        cut = Image.open(d / f"{rid}_color_cutout.png").convert("RGBA").crop(box)
        cut = _comp(cut, skin)
        for i, (lab, im) in enumerate(zip(cols, (alpha, color, nrm, ao, cut))):
            x = pad + i * (tw + gap)
            up = im.resize((tw, th), Image.NEAREST)
            sheet.paste(up, (x, y))
            dr.text((x, y + th + 5), lab, font=f_col, fill=SUB)
        y += th + col_label_h + 16
    out = HERE / "maps-detail.png"
    sheet.save(out)
    print("[docs] ->", out, sheet.size)


if __name__ == "__main__":
    make_results()
    make_maps_detail()
