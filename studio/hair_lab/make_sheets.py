"""Compose Hair Lab review sheets from the rendered passes + atlas maps (Pillow).

Run from the repository root:  python3 studio/hair_lab/make_sheets.py
Writes review/hair_lab/prototype_sheet.png, overview_sheet.png, atlas_maps_sheet.png
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

LAB = Path(__file__).resolve().parent
TOOL_ROOT = LAB.parents[1]
REVIEW = TOOL_ROOT / "review" / "hair_lab"
RENDERS = REVIEW / "renders"
ATLAS = REVIEW / "atlas"

BG = (16, 16, 18)
TITLE = (240, 238, 232)
DIM = (172, 168, 160)
LABEL = (233, 227, 214)
ACCENT = (242, 222, 180)


def _font(size, bold=False):
    for c in (("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"),
              "/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(c, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _fit(path, w, h):
    im = Image.open(path).convert("RGB")
    return im.resize((w, h), Image.LANCZOS)


def prototype_sheet():
    metrics = json.loads((REVIEW / "lab_metrics.json").read_text(encoding="utf-8"))
    st = metrics["stations"]
    rows = [
        ("A · CURL LOCK", "A_curl_clay.png", "A_curl_tex.png", "A_curl_dual.png",
         f"hero lock 26×5 + secondary 20×5 + wisp 12×3 arc ribbons · {st['A_curl_lock']['verts']} v / {st['A_curl_lock']['tris']} t · cells curl_a (aspect 0.12) + curl_b (0.13)"),
        ("B · HAIRLINE STRIP", "B_hairline_clay.png", "B_hairline_tex.png", "B_hairline_dual.png",
         f"3 cards conformed to Elara's real scalp boundary loop · {st['B_hairline']['verts']} v / {st['B_hairline']['tris']} t · cells hairline_a/b (aspect 1.9): 990 / 935 strands, coverage root → mid → tip ≈ 0.29 → 0.50 → 0.21"),
        ("C · BRAID SEGMENT", "C_braid_clay.png", "C_braid_tex.png", "C_braid_dual.png",
         f"3 helical bundle ribbons, 46×5 arc each, 2.10 twists, true over/under depth · {st['C_braid_segment']['verts']} v / {st['C_braid_segment']['tris']} t · cell bundle_a (0.10)"),
    ]
    W, H = 380, 450
    pad, gap, head, cap, foot = 20, 12, 86, 68, 58
    total_w = pad * 2 + W * 3 + gap * 2
    row_h = H + cap + 8
    total_h = head + row_h * 3 + foot
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 14), "Fiber Studio · Hair Lab v0.9 — three base resources on a copy of Elara's head", font=_font(22, True), fill=TITLE)
    dr.text((pad, 46), "Columns: geometry only (clay)  |  atlas card material (Principled + flow anisotropy + coat)  |  experimental dual-lobe (diffuse + 2 anisotropic lobes).", font=_font(13), fill=DIM)
    col_titles = ["CLAY · geometry / silhouette", "ATLAS CARD MATERIAL", "EXPERIMENTAL DUAL-LOBE"]
    for c, t in enumerate(col_titles):
        dr.text((pad + c * (W + gap), head - 24), t, font=_font(13, True), fill=DIM)
    y = head
    for title, clay, tex, dual, caption in rows:
        for c, fn in enumerate((clay, tex, dual)):
            im = _fit(RENDERS / fn, W, H)
            sheet.paste(im, (pad + c * (W + gap), y))
            dr.rectangle((pad + c * (W + gap) - 1, y - 1, pad + c * (W + gap) + W, y + H), outline=(58, 58, 62))
        dr.text((pad, y + H + 6), title, font=_font(14, True), fill=ACCENT)
        dr.text((pad, y + H + 26), caption, font=_font(12), fill=LABEL)
        y += row_h
    dr.text((pad, total_h - foot + 14), f"Total prototype hair: {metrics['total_hair']['objects']} objects / {metrics['total_hair']['verts']} verts / {metrics['total_hair']['tris']} tris. Renders: Cycles CPU, 760×900, 48 spp + denoise. Outputs local (review/ gitignored).", font=_font(12), fill=DIM)
    out = REVIEW / "prototype_sheet.png"
    sheet.save(out)
    print("[sheets] saved", out, sheet.size)


def overview_sheet():
    names = [("all_clay.png", "CLAY · all three resources in place"), ("all_tex.png", "ATLAS CARD MATERIAL"),
             ("all_dual.png", "EXPERIMENTAL DUAL-LOBE"), ("all_front_tex.png", "CARD MATERIAL · front view")]
    W, H = 400, 474
    pad, gap, head = 18, 12, 62
    sheet = Image.new("RGB", (pad * 2 + W * 2 + gap, head + (H + 34) * 2 + 30), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 14), "Hair Lab v0.9 — curl lock + hairline strip + braid segment on Elara (copy)", font=_font(21, True), fill=TITLE)
    for i, (fn, cap) in enumerate(names):
        cx = pad + (i % 2) * (W + gap)
        cy = head + (i // 2) * (H + 34)
        sheet.paste(_fit(RENDERS / fn, W, H), (cx, cy))
        dr.rectangle((cx - 1, cy - 1, cx + W, cy + H), outline=(58, 58, 62))
        dr.text((cx, cy + H + 6), cap, font=_font(13, True), fill=ACCENT)
    out = REVIEW / "overview_sheet.png"
    sheet.save(out)
    print("[sheets] saved", out, sheet.size)


def atlas_sheet():
    layout = json.loads((ATLAS / "atlas_layout.json").read_text(encoding="utf-8"))
    AS = layout["atlas_size"][0]
    color = Image.open(ATLAS / "atlas_color.png").convert("RGBA")
    bg = Image.new("RGBA", color.size, (196, 182, 168, 255))
    comp = Image.alpha_composite(bg, color).convert("RGB")
    alpha = Image.open(ATLAS / "atlas_alpha.png").convert("L").convert("RGB")
    nrm = Image.open(ATLAS / "atlas_normal.png")
    import numpy as np
    na = np.asarray(nrm)
    if na.dtype != np.uint8:
        na = (na.astype(np.float32) / 65535.0 * 255.0).astype(np.uint8)
    nrm_img = Image.fromarray(na).convert("RGB")
    flow = Image.open(ATLAS / "atlas_flow.png").convert("RGB")
    panels = [(comp, "atlas color (over beige) + cells"), (alpha, "atlas alpha"), (nrm_img, "atlas normal"), (flow, "atlas flow / tangent")]
    P = 640
    pad, gap, head = 18, 12, 54
    sheet = Image.new("RGB", (pad * 2 + P * 2 + gap, head + (P + 26) * 2 + 10), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 14), "Hair Lab v0.9 — 2048² atlas: 5 groom-baked cells (3 locks, 2 hairline strips)", font=_font(20, True), fill=TITLE)
    for i, (im, cap) in enumerate(panels):
        cx = pad + (i % 2) * (P + gap)
        cy = head + (i // 2) * (P + 26)
        sheet.paste(im.resize((P, P), Image.LANCZOS), (cx, cy))
        dr.text((cx, cy + P + 4), cap, font=_font(12), fill=ACCENT)
    # cell labels on the colour panel (scaled coords)
    sc = P / float(AS)
    for cid, c in layout["cells"].items():
        x, y, w, h = c["rect"]
        box = [pad + x * sc, head + y * sc, pad + (x + w) * sc, head + (y + h) * sc]
        dr.rectangle(box, outline=(255, 220, 150))
        dr.text((box[0] + 4, box[1] + 4), cid, font=_font(12, True), fill=(255, 240, 210))
    out = REVIEW / "atlas_maps_sheet.png"
    sheet.save(out)
    print("[sheets] saved", out, sheet.size)


if __name__ == "__main__":
    prototype_sheet()
    overview_sheet()
    atlas_sheet()
