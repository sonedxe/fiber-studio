"""Hair Lab v0.9 — evaluation sheets (geometry clay, material passes, material tests, decisions).

Run from the repository root:  python3 studio/hair_lab/eval_sheets.py
Outputs (review/hair_lab/eval/):
  eval_geometry_clay.png, eval_material_passes.png, eval_material_tests.png, eval_decisions.png
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

LAB = Path(__file__).resolve().parent
TOOL_ROOT = LAB.parents[1]
REV = TOOL_ROOT / "review" / "hair_lab"
EVAL = REV / "eval"
REND = REV / "renders"

BG = (16, 16, 18)
PANEL = (26, 26, 29)
TITLE = (240, 238, 232)
DIM = (172, 168, 160)
LABEL = (233, 227, 214)
ACCENT = (242, 222, 180)
GREEN = (140, 205, 140)
AMBER = (238, 190, 95)
RED = (235, 120, 110)


def _font(size, bold=False):
    for c in (("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"),
              "/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(c, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _img(path, w, h, crop=None):
    im = Image.open(path).convert("RGB")
    if crop is not None:
        im = im.crop(crop)
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    return im


def _paste_frame(dr, x, y, im):
    sheet = None
    dr.rectangle((x - 1, y - 1, x + im.size[0], y + im.size[1]), outline=(58, 58, 62))


def _tag(dr, x, y, text, fnt, fg=LABEL, bg=(0, 0, 0)):
    bb = dr.textbbox((0, 0), text, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    dr.rectangle((x - 4, y - 3, x + tw + 4, y + th + 5), fill=bg)
    dr.text((x, y), text, font=fnt, fill=fg)


M = json.loads((EVAL / "eval_metrics.json").read_text(encoding="utf-8"))


def geometry_sheet():
    rows = [
        ("A · CURL LOCK — arc 5-column ribbons (hero 26×5, secondary 20×5, wisp 12×3) · 266 v / 396 t",
         [("clay_A_34.png", "3/4 view"), ("clay_A_front.png", "front view"), ("clay_A_side.png", "side profile")]),
        ("B · HAIRLINE STRIP — 3 cards conformed to Elara's scalp boundary (10-11 rows × 5 cols) · 155 v / 224 t",
         [("clay_B_front.png", "front"), ("clay_B_34.png", "3/4"), ("clay_B_side.png", "side"), ("clay_B_macro.png", "macro · root edge")]),
        ("C · BRAID SEGMENT — 3 helical bundle ribbons 46×5, 2.10 twists · 690 v / 1080 t",
         [("clay_C_34.png", "3/4"), ("clay_C_front.png", "front"), ("clay_C_top.png", "top"), ("clay_C_side.png", "side")]),
    ]
    W, H = 300, 355
    cols = 4
    pad, gap, head, cap = 18, 10, 74, 44
    total_w = pad * 2 + cols * W + (cols - 1) * gap
    total_h = head + sum(H + cap for _ in rows) + 16
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 14), "Hair Lab v0.9 evaluation · GEOMETRY ONLY (neutral clay material, fixed lab lights, 760×900, 48 spp)", font=_font(21, True), fill=TITLE)
    dr.text((pad, 44), "No texture, no bump, no anisotropy: what the card geometry alone contributes (volume, curvature, silhouette, depth ordering).", font=_font(13), fill=DIM)
    y = head
    for title, views in rows:
        dr.text((pad, y), title, font=_font(13, True), fill=ACCENT)
        y += 22
        for i, (fn, lab) in enumerate(views):
            x = pad + i * (W + gap)
            im = _img(EVAL / fn, W, H)
            sheet.paste(im, (x, y))
            dr.rectangle((x - 1, y - 1, x + W, y + H), outline=(58, 58, 62))
            _tag(dr, x + 6, y + H - 22, lab, _font(12, True), fg=(235, 232, 225), bg=(20, 20, 22))
        y += H + cap
    out = EVAL / "eval_geometry_clay.png"
    sheet.save(out)
    print("[eval-sheet] saved", out, sheet.size)


def material_passes_sheet():
    rows = [
        ("A · CURL LOCK", "A_curl", "CamA 3/4"),
        ("B · HAIRLINE STRIP", "B_hairline", "CamB front"),
        ("C · BRAID SEGMENT", "C_braid", "CamC 3/4"),
    ]
    cols = [("CLAY · geometry only", "clay"), ("CARD MATERIAL v0.9", "card"), ("DUAL-LOBE (experimental)", "dual"),
            ("CANDIDATE · tuned card (V11)", "candidate_V11")]
    W, H = 285, 338
    pad, gap, head, cap = 18, 10, 96, 30
    total_w = pad * 2 + 4 * W + 3 * gap
    total_h = head + len(rows) * (H + cap + 22) + 26
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 14), "Hair Lab v0.9 evaluation · MATERIAL PASSES (identical geometry, camera, lights and exposure)", font=_font(21, True), fill=TITLE)
    dr.text((pad, 44), "Card v0.9 = Principled + flow anisotropy 0.85 + coat 0.10, roughness 0.32–0.10, pigment (0.98,1.25,1.55). Candidate V11 = pigment (0.70,1.10,1.30), roughness 0.50–0.22, coat 0.05, anisotropy 0.78.", font=_font(12), fill=DIM)
    dr.text((pad, 62), "Hair-pixel stats (render mean RGB · HSV hue/sat/value · % pixels with luminance > 170):  reference hair ≈ RGB 50,43,36 · H 27 · S 0.28 · V 0.20 · >170: 0.0 %", font=_font(12), fill=DIM)
    y = head
    for rtitle, stem, camlab in rows:
        dr.text((pad, y), f"{rtitle}  ·  {camlab}", font=_font(13, True), fill=ACCENT)
        y += 20
        res = stem[0]
        for i, (clab, key) in enumerate(cols):
            x = pad + i * (W + gap)
            if key == "clay":
                p = REND / f"{stem}_clay.png"
            elif key == "card":
                p = REND / f"{stem}_tex.png"
            elif key == "dual":
                p = REND / f"{stem}_dual.png"
            else:
                p = EVAL / f"mat_{res}_V11_cand_warm2.png"
            if p.exists():
                sheet.paste(_img(p, W, H), (x, y))
                dr.rectangle((x - 1, y - 1, x + W, y + H), outline=(58, 58, 62))
                st = M["renders"].get(res, {}).get(key)
                if st:
                    txt = f"RGB {st['mean_rgb'][0]:.0f},{st['mean_rgb'][1]:.0f},{st['mean_rgb'][2]:.0f}  H{st['hsv_deg'][0]:.0f} S{st['hsv_deg'][1]:.2f} V{st['hsv_deg'][2]:.2f}  >170 {100 * st['frac_lum_gt_170']:.1f}%"
                    _tag(dr, x + 4, y + 4, clab, _font(11, True), fg=(235, 232, 225), bg=(20, 20, 22))
                    _tag(dr, x + 4, y + H - 20, txt, _font(10), fg=(225, 222, 214), bg=(20, 20, 22))
        y += H + cap + 22
    out = EVAL / "eval_material_passes.png"
    sheet.save(out)
    print("[eval-sheet] saved", out, sheet.size)


def material_tests_sheet():
    st = M["material_variants_curl"]
    crop = (300, 70, 560, 770)
    row1 = [("card v0.9 (reference)", "card"),
            ("V1 · anisotropy 0.85→0", "V1_aniso0"),
            ("V2 · roughness 0.55–0.26", "V2_rough"),
            ("V3 · coat 0.10→0", "V3_nocoat"),
            ("V4 · pigment → neutral", "V4_pig_neutral")]
    row2 = [("V2b · roughness 0.60–0.32", "V2b_rough_hi"),
            ("V4b · pigment → chestnut", "V4b_pig_chestnut"),
            ("V11 · candidate (tuned card)", "V11_cand_warm2"),
            ("dual-lobe (as shipped)", "dual")]
    paths = {k: (REND / "A_curl_tex.png" if k == "card" else (REND / "A_curl_dual.png" if k == "dual" else EVAL / f"mat_A_{k}.png"))
             for _, k in row1 + row2}
    W, H = 176, 472
    pad, gap, head = 18, 10, 96
    cols = 5
    total_w = pad * 2 + cols * W + (cols - 1) * gap
    total_h = head + 2 * (H + 62) + 74
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 14), "Hair Lab v0.9 evaluation · MATERIAL DIAGNOSIS on the curl lock (one variable changed per test)", font=_font(20, True), fill=TITLE)
    dr.text((pad, 42), "Same geometry, camera (CamA), lights and exposure. Each V-test changes ONE parameter of HL Card. Cropped to the lock; stats over the hair mask.", font=_font(12), fill=DIM)
    dr.text((pad, 60), "Reference hair target (local ref screenshot): RGB ≈ 50,43,36 · hue ≈ 27° · sat ≈ 0.28 · value ≈ 0.20 · luminance p90 ≈ 75, p99 ≈ 113 · pixels >170: 0.0 %", font=_font(12), fill=ACCENT)

    def draw_row(items, y):
        for i, (lab, key) in enumerate(items):
            x = pad + i * (W + gap)
            sheet.paste(_img(paths[key], W, H, crop=crop), (x, y))
            dr.rectangle((x - 1, y - 1, x + W, y + H), outline=(58, 58, 62))
            dr.text((x, y + H + 4), lab, font=_font(11, True), fill=LABEL if key != "V11_cand_warm2" else GREEN)
            s = st.get(key) or (M["renders"]["A"].get("dual") if key == "dual" else M["renders"]["A"].get("card"))
            if s:
                dr.text((x, y + H + 20), f"RGB {s['mean_rgb'][0]:.0f},{s['mean_rgb'][1]:.0f},{s['mean_rgb'][2]:.0f}  H{s['hsv_deg'][0]:.0f} S{s['hsv_deg'][1]:.2f}", font=_font(10), fill=DIM)
                dr.text((x, y + H + 34), f"p90 {s['lum_p90']:.0f} p99 {s['lum_p99']:.0f} · >170 {100 * s['frac_lum_gt_170']:.1f}%", font=_font(10), fill=DIM)

    y = head
    dr.text((pad, y - 16), "ISOLATE — one variable each (from the shipped v0.9 card material)", font=_font(12, True), fill=ACCENT)
    draw_row(row1, y)
    y += H + 70
    dr.text((pad, y - 16), "CORRECT — targeted fixes found by the isolation tests", font=_font(12, True), fill=ACCENT)
    draw_row(row2, y)
    dr.text((pad, total_h - 30), "Findings: anisotropy 0 & coat 0 barely change the image; roughness controls the harsh white streaks; the baked colour palette (S 0.74, hue 16°) + pigment lift is the source of the copper cast.", font=_font(11), fill=DIM)
    out = EVAL / "eval_material_tests.png"
    sheet.save(out)
    print("[eval-sheet] saved", out, sheet.size)


def decisions_sheet():
    rows = [
        ("A · CURL LOCK", "A_curl", "REQUIERE AJUSTES", AMBER,
         ["Geometry OK: 5-col arc ribbon reads volumetric in clay (3/4, front, side profile); not a flat ribbon.",
          "Texture: dense cells (cov 0.78) fine, but the baked palette is saturated orange (H 16°, S 0.74) and only 2 shared cells exist.",
          "Material was the main failure: v0.9 pigment + gloss → copper (H 15.6°, S 0.34, >170: 3.9% vs ref 0%). Tuned V11 → H 18.2°, S 0.27, >170: 2.0%.",
          "Next: desaturate the baked palette + add 3-4 distinct curl-shape cells; adopt tuned material."]),
        ("B · HAIRLINE STRIP", "B_hairline", "REQUIERE AJUSTES", AMBER,
         ["Geometry: 3 cards conform to the real scalp boundary; root rows overlap the forehead by ~7-9 mm; clay shows plain plates (alpha does the transition).",
          "Texture: root→mid→tip coverage 0.29→0.50→0.20 with 990 strands incl. baby/edge hairs; reads as combed hair, not a visor.",
          "Issues: straight card ends at the temple, top edge visible without overlap, clump spacing slightly regular; v0.9 material too bright (>170: 5.4%).",
          "Next: overlap neighbours / stagger strip lengths, soften top edge; tuned material (V11 >170: 0.9%)."]),
        ("C · BRAID SEGMENT", "C_braid", "APROBADO (con condiciones)", GREEN,
         ["Geometry: 3 helical bundle ribbons show real 3D interweave and depth from 3/4, front, top and side.",
          "Texture: bundle cell cov 0.77, strands follow each bundle; UV coherent; over/under occlusion reads.",
          "Issues: bundle ends are cut/tapered abruptly (must be tucked under adjacent hair in use); v0.9 material too glossy/copper (fixed by V11).",
          "Verdict: base technique approved; use with tuned material and hidden ends."]),
    ]
    W, H = 250, 296
    pad, gap, head = 18, 10, 84
    col_title_w = 250
    text_w = 470
    total_w = pad * 2 + 3 * W + 3 * gap + text_w
    total_h = head + len(rows) * (H + 46) + 20
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 14), "Hair Lab v0.9 evaluation · DECISIONS per resource", font=_font(21, True), fill=TITLE)
    dr.text((pad, 44), "Decision after separate geometry (clay), texture and material passes. Same geometry/camera/lights for all passes.", font=_font(12), fill=DIM)
    for i, t in enumerate(("CLAY", "CARD MATERIAL v0.9", "CANDIDATE V11 (tuned card)")):
        dr.text((pad + i * (W + gap), head - 20), t, font=_font(12, True), fill=DIM)
    y = head
    for rtitle, stem, decision, color, lines in rows:
        res = stem[0]
        imgs = [REND / f"{stem}_clay.png", REND / f"{stem}_tex.png", EVAL / f"mat_{res}_V11_cand_warm2.png"]
        for i, p in enumerate(imgs):
            x = pad + i * (W + gap)
            sheet.paste(_img(p, W, H), (x, y))
            dr.rectangle((x - 1, y - 1, x + W, y + H), outline=(58, 58, 62))
        tx = pad + 3 * (W + gap) + 6
        dr.text((tx, y), rtitle, font=_font(14, True), fill=LABEL)
        dr.rounded_rectangle((tx, y + 22, tx + 250, y + 48), 6, outline=color, width=2)
        dr.text((tx + 8, y + 27), decision, font=_font(13, True), fill=color)
        yy = y + 58
        f = _font(11)
        for ln in lines:
            # wrap text to ~ 66 chars
            words = ln.split()
            cur = ""
            for w in words:
                if len(cur) + len(w) + 1 > 70:
                    dr.text((tx, yy), cur, font=f, fill=(215, 212, 205))
                    yy += 15
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            if cur:
                dr.text((tx, yy), cur, font=f, fill=(215, 212, 205))
                yy += 18
            yy += 2
        y += H + 46
    out = EVAL / "eval_decisions.png"
    sheet.save(out)
    print("[eval-sheet] saved", out, sheet.size)


if __name__ == "__main__":
    geometry_sheet()
    material_passes_sheet()
    material_tests_sheet()
    decisions_sheet()
