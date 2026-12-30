"""Generate the map reference images in docs/ (development tool).

Requires Pillow + NumPy. The 512 vs 1024 comparison also needs Blender
(Cycles) because it bakes the same lash recipe at both sizes into a temporary
folder. The engine and the add-on themselves do NOT depend on Pillow.

Usage (from the repository root, after baking the library):
    python3 docs/make_reference.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
LIB = TOOL / "library"
if str(TOOL) not in sys.path:
    sys.path.insert(0, str(TOOL))

BG = (18, 18, 20)
TITLE = (240, 238, 232)
LABEL = (233, 227, 214)
DIM = (170, 168, 162)
SUB = (200, 196, 188)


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


def _load_rgba(path):
    return Image.open(path).convert("RGBA")


def _comp(rgba: Image.Image, bg):
    if isinstance(bg, tuple):
        base = Image.new("RGBA", rgba.size, bg + (255,))
    else:
        base = bg
        if base.size != rgba.size:
            base = base.crop((0, 0, rgba.width, rgba.height))
    return Image.alpha_composite(base, rgba).convert("RGB")


def _grad(h, w, top, bottom):
    t = np.linspace(0, 1, h)[:, None, None]
    arr = np.asarray(top, dtype=np.float32)[None, None, :] * (1 - t) + np.asarray(bottom, dtype=np.float32)[None, None, :] * t
    return Image.fromarray(np.broadcast_to(arr, (h, w, 3)).astype(np.uint8), "RGB").convert("RGBA")


def _u8(img: Image.Image, mode: str = "RGB") -> Image.Image:
    if img.mode in ("I;16", "I"):
        arr = np.asarray(img).astype(np.float32) / 257.0
        arr = np.clip(arr + 0.5, 0, 255).astype(np.uint8)
        return Image.fromarray(arr, "L").convert(mode)
    return img.convert(mode)


def _zoom(im: Image.Image, k: int) -> Image.Image:
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


def make_map_reference():
    d = LIB / "lashes" / "lash_upper_natural"
    name = "lash_upper_natural"
    crop = (760, 0, 1900, 512)
    PW, PH = 720, int(round(720 * 512 / (crop[2] - crop[0])))
    skin = _grad(512, 2048, (216, 189, 172), (183, 148, 132))
    panels = []
    color = _load_rgba(d / f"{name}_color.png")
    panels.append(("Color + alpha (over skin tone)", _comp(color.crop(crop), skin).resize((PW, PH), Image.LANCZOS)))
    panels.append(("Color + alpha (over dark background)", _comp(color.crop(crop), (22, 18, 15)).resize((PW, PH), Image.LANCZOS)))
    panels.append(("Alpha — soft coverage (white = hair)", _u8(Image.open(d / f"{name}_alpha.png")).crop(crop).convert("RGB").resize((PW, PH), Image.LANCZOS)))
    nrm = _u8(Image.open(d / f"{name}_normal.png")).crop(crop).convert("RGB").resize((PW, PH), Image.LANCZOS)
    panels.append(("Normal — Cycles render of hair curves (Geometry.Normal, OpenGL +Y, 16-bit)", nrm))
    dep = _u8(Image.open(d / f"{name}_depth.png")).crop(crop).convert("RGB").resize((PW, PH), Image.LANCZOS)
    panels.append(("Depth — 0.5 = card plane, >0.5 toward camera", dep))
    flw = Image.open(d / f"{name}_flow.png").convert("RGB").crop(crop).resize((PW, PH), Image.LANCZOS)
    panels.append(("Flow — strand direction (R=tx, G=ty)", flw))
    root = _u8(Image.open(d / f"{name}_root.png")).crop(crop).convert("RGB").resize((PW, PH), Image.LANCZOS)
    panels.append(("Root → tip — 0 at the root, 1 at the tip", root))
    ao = _u8(Image.open(d / f"{name}_ao.png")).crop(crop).convert("RGB").resize((PW, PH), Image.LANCZOS)
    panels.append(("Occlusion (AO) — ray-traced in Cycles at clump scale (1 = open)", ao))
    spec = _u8(Image.open(d / f"{name}_specular.png")).crop(crop).convert("RGB").resize((PW, PH), Image.LANCZOS)
    panels.append(("Specular — derived mask (tube highlight, stronger at the root)", spec))
    tr = _u8(Image.open(d / f"{name}_translucency.png")).crop(crop).convert("RGB").resize((PW, PH), Image.LANCZOS)
    panels.append(("Translucency — derived mask (smoothed alpha density)", tr))

    f_title = _font(26)
    f_label = _font(19)
    f_small = _font(15)
    pad, gap, label_h = 24, 18, 54
    rows = (len(panels) + 1) // 2
    W = pad * 2 + PW * 2 + gap
    top_h = 96
    H = top_h + rows * (PH + label_h + 14) + pad
    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 18), "Fiber Studio · Maps of a variant (example: lash_upper_natural, 2048×512)", font=f_title, fill=TITLE)
    dr.text((pad, 56), "Baked with real Cycles hair curves (2× supersampling): normal, clump AO, depth, color, alpha, flow, root and IDs come from the render. Central-outer crop.", font=f_small, fill=DIM)
    for i, (label, img) in enumerate(panels):
        r, c = divmod(i, 2)
        x = pad + c * (PW + gap)
        y = top_h + r * (PH + label_h + 14)
        dr.text((x, y), label, font=f_label, fill=LABEL)
        sheet.paste(img, (x, y + label_h - 24))
    out = HERE / "map-reference.png"
    sheet.save(out)
    print("[docs] ->", out, sheet.size)


def make_normal_zoom():
    d = LIB / "lashes" / "lash_upper_natural"
    name = "lash_upper_natural"
    crop = (980, 230, 1280, 430)  # 300x200
    scale = 3
    skin = _grad(512, 2048, (216, 189, 172), (183, 148, 132))
    color = _comp(_load_rgba(d / f"{name}_color.png").crop(crop), skin.crop(crop))
    alpha = _u8(Image.open(d / f"{name}_alpha.png")).crop(crop).convert("RGB")
    nrm = _u8(Image.open(d / f"{name}_normal.png")).crop(crop).convert("RGB")
    color, alpha, nrm = _zoom(color, scale), _zoom(alpha, scale), _zoom(nrm, scale)
    W = color.width * 3 + 4 * 20
    H = color.height + 110
    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)
    f1, f2 = _font(22), _font(15)
    dr.text((20, 12), "×3 zoom (real pixels): Color · Alpha · Normal — lash_upper_natural", font=f1, fill=TITLE)
    for i, (lab, im) in enumerate((("Color over skin", color), ("Alpha (coverage)", alpha), ("Normal (OpenGL +Y)", nrm))):
        x = 20 + i * (color.width + 20)
        dr.text((x, 48), lab, font=f2, fill=SUB)
        sheet.paste(im, (x, 72))
    out = HERE / "normal-zoom.png"
    sheet.save(out)
    print("[docs] ->", out, sheet.size)


def _alpha_bbox(alpha_path: Path, thresh: int = 24):
    arr = np.asarray(Image.open(alpha_path).convert("L"))
    ys, xs = np.nonzero(arr > thresh)
    if len(xs) == 0:
        h, w = arr.shape
        return 0, 0, w, h
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def make_normal_512_vs_1024():
    """Same card-space zone baked at 512 and 1024 px height, shown at the same size."""
    from fiber_engine.bake import bake_variant, load_recipe

    recipe = load_recipe("lash_lower_natural")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bake_variant(recipe, tmp / "h512", cell_h=512, selected_maps=["normal"], write_previews=False, backend="cycles")
        bake_variant(recipe, tmp / "h1024", cell_h=1024, selected_maps=["normal"], write_previews=False, backend="cycles")
        n512 = _u8(Image.open(tmp / "h512" / "lash_lower_natural_normal.png"))
        n1024 = _u8(Image.open(tmp / "h1024" / "lash_lower_natural_normal.png"))
    w512, h512 = n512.size  # 1024x512
    # pick a 384x192 crop inside the dense strand area of the 512 px cell
    crop_w, crop_h = 384, 192
    arr = np.asarray(n512).astype(np.float32)
    covered = np.abs(arr[..., 0] - 128) + np.abs(arr[..., 1] - 128) > 24
    best, best_score = (0, 0), -1.0
    for y in range(0, h512 - crop_h + 1, 16):
        for x in range(0, w512 - crop_w + 1, 16):
            cov = float(covered[y:y + crop_h, x:x + crop_w].mean())
            score = -abs(cov - 0.22)  # a mix of strands and background reads best
            if score > best_score:
                best, best_score = (x, y), score
    x0, y0 = best
    left = _zoom(n512.crop((x0, y0, x0 + crop_w, y0 + crop_h)), 2)
    right = n1024.crop((x0 * 2, y0 * 2, (x0 + crop_w) * 2, (y0 + crop_h) * 2))

    pad, gap, top_h, label_h = 24, 22, 92, 34
    W = pad * 2 + left.width + right.width + gap
    H = top_h + label_h + left.height + pad
    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)
    f1, f2, f3 = _font(22), _font(17), _font(14)
    dr.text((pad, 16), "Normal rendered with Cycles on real hair curves (2× supersampling) · same zone, same display size", font=f1, fill=TITLE)
    dr.text((pad, 54), "lash_lower_natural · nearest-neighbour zoom to show real pixels", font=f3, fill=SUB)
    dr.text((pad, top_h - 4), "Baked at 512 px height (1024×512) — shown ×2", font=f2, fill=LABEL)
    dr.text((pad + left.width + gap, top_h - 4), "Baked at 1024 px height (2048×1024) — shown 1:1", font=f2, fill=LABEL)
    y_img = top_h + label_h
    sheet.paste(left, (pad, y_img))
    sheet.paste(right, (pad + left.width + gap, y_img))
    out = HERE / "normal-512-vs-1024.png"
    sheet.save(out)
    print("[docs] ->", out, sheet.size)


def make_normal_silhouette():
    d = LIB / "lashes" / "lash_upper_natural"
    name = "lash_upper_natural"
    crop = (980, 230, 1300, 430)  # 320x200
    scale = 2
    alpha = _zoom(_u8(Image.open(d / f"{name}_alpha.png")).crop(crop).convert("RGB"), scale)
    nrm = _zoom(_u8(Image.open(d / f"{name}_normal.png")).crop(crop).convert("RGB"), scale)
    pad, gap, label_h = 22, 18, 34
    W = pad * 2 + alpha.width + nrm.width + gap
    H = 78 + label_h + alpha.height + pad
    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)
    f1, f2 = _font(21), _font(16)
    dr.text((pad, 14), "Normal silhouette follows the rendered alpha (×2 nearest zoom)", font=f1, fill=TITLE)
    dr.text((pad, 62), "Rendered Alpha (silhouette)", font=f2, fill=LABEL)
    dr.text((pad + alpha.width + gap, 62), "Cycles Normal (hair curves) — matches the silhouette", font=f2, fill=LABEL)
    y_img = 78 + label_h - 6
    sheet.paste(alpha, (pad, y_img))
    sheet.paste(nrm, (pad + alpha.width + gap, y_img))
    out = HERE / "normal-cycles-silhouette.png"
    sheet.save(out)
    print("[docs] ->", out, sheet.size)


if __name__ == "__main__":
    make_map_reference()
    make_normal_zoom()
    make_normal_silhouette()
    make_normal_512_vs_1024()
