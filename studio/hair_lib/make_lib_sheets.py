"""Hair Library 0.7.1 (experimental) — comparison sheets (Pillow).

Run from the repository root:  python3 studio/hair_lib/make_lib_sheets.py
Outputs in review/hair_lib/:
  library_locks_sheet.png          C / S / Spiral locks: clay + textured, front / side / 3-4
  library_braid_hairline_sheet.png 3-strand braid + refined hairline: clay + textured, 3 views
  library_material_sheet.png       material comparison on identical geometry (clay, v0.9, V11, mahogany v1)
  library_sheet.png                master sheet (all of the above)
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
TOOL = HERE.parents[1]
REV = TOOL / "review" / "hair_lib"
REND = REV / "renders"

BG = (15, 15, 17)
PANEL = (24, 24, 27)
TITLE = (240, 238, 232)
DIM = (172, 168, 160)
LABEL = (233, 227, 214)
ACCENT = (242, 222, 180)
GREEN = (140, 205, 140)
AMBER = (238, 190, 95)

M = json.loads((REV / "library_metrics.json").read_text(encoding="utf-8"))


def font(size, bold=False):
    for c in (("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"),
              "/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(c, size)
        except Exception:
            pass
    return ImageFont.load_default()


def img(name, w, h, crop=None):
    im = Image.open(REND / f"{name}.png").convert("RGB")
    if crop:
        im = im.crop(crop)
    return im.resize((w, h), Image.LANCZOS)


def tag(dr, x, y, text, fnt, fg=LABEL, bg=(16, 16, 18)):
    bb = dr.textbbox((0, 0), text, font=fnt)
    dr.rectangle((x - 4, y - 3, x + bb[2] + 4, y + bb[3] + 4), fill=bg)
    dr.text((x, y), text, font=fnt, fill=fg)


# --------------------------------------------------------------------------- locks section
def draw_locks(dr, sheet, x0, y0, w=212, h=253):
    keys = [("c", "C-LOCK", "c_lock"), ("s", "S-LOCK", "s_lock"), ("spiral", "SPIRAL / RINGLET", "spiral_lock")]
    views = [("front", "front"), ("side", "side"), ("34", "3/4")]
    cols = [("clay", "CLAY"), ("tex", "MAHOGANY v1")]
    for r, (k, title, cid) in enumerate(keys):
        y = y0 + r * (h + 76)
        res = M["resources"][f"{k}_lock"]
        p = res["params"]
        line1 = f"{title}  ·  {res['verts']} v / {res['tris']} t  ·  {res['cards']} card  ·  {res['rows']}×{res['cols']} arc ribbon"
        line2 = (f"length {p['length']}  width {p['width']}  curl {p['curl']}  thickness {p['thickness']}  tip_taper {p['tip_taper']}"
                 + (f"  turns {p['turns']}" if "turns" in p else "")
                 + f"  ·  arc {res['guide_arc_length']}  ·  size {res['local_size_xyz'][0]}×{res['local_size_xyz'][1]}×{res['local_size_xyz'][2]}")
        dr.text((x0, y - 20), line1, font=font(14, True), fill=ACCENT)
        dr.text((x0, y - 2), line2, font=font(11), fill=DIM)
        ci = 0
        for pass_key, plab in cols:
            for vk, vlab in views:
                cx = x0 + ci * (w + 8)
                sheet.paste(img(f"lock_{k}_{vk}_{pass_key}", w, h), (cx, y))
                dr.rectangle((cx - 1, y - 1, cx + w, y + h), outline=(56, 56, 60))
                tag(dr, cx + 5, y + h - 19, f"{plab} · {vlab}", font(10, True), fg=(232, 228, 220) if pass_key == "clay" else ACCENT)
                ci += 1
    return y0 + 3 * (h + 76)


def locks_sheet(metrics=M):
    W, H = 212, 253
    total_w = 18 * 2 + 6 * W + 5 * 8
    y_first = 112
    total_h = y_first + 3 * (H + 76) + 22
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((18, 14), "Fiber Studio Hair Library 0.7.1 (exp.) · LOCK SHAPES — geometry (clay) and textured (mahogany v1), front / side / 3-4", font=font(20, True), fill=TITLE)
    dr.text((18, 44), "Three geometrically distinct lock cards from the same generator: lock_guide(shape, length, width, curl, thickness, tip_taper, rows, cols[, turns]) → arc ribbon + cell-shaped UV.", font=font(12), fill=DIM)
    dr.text((18, 62), "Columns: clay front · clay side · clay 3/4 | mahogany v1 front · side · 3/4.   Same camera / lights / exposure per column pair; textures from the 0.7.1 atlas (cells c_lock, s_lock, spiral_lock).", font=font(12), fill=DIM)
    draw_locks(dr, sheet, 18, y_first)
    out = REV / "library_locks_sheet.png"
    sheet.save(out)
    print("[sheet] saved", out, sheet.size)
    return sheet


# --------------------------------------------------------------------------- braid + hairline
def draw_braid_hairline(dr, sheet, x0, y0, w=212, h=253):
    rows = [
        ("BRAID — real 3-strand plait", "braid", ["front", "34", "top"], ["front", "3/4", "top"], "braid"),
        ("HAIRLINE STRIP v2 — 5 overlapping cards on Elara's scalp", "hairline", ["front", "34", "side"], ["front", "3/4", "side"], "hairline"),
    ]
    for r, (title, stem, views, vlabels, rkey) in enumerate(rows):
        y = y0 + r * (h + 80)
        res = M["resources"][rkey]
        if rkey == "braid":
            l1 = f"{title}  ·  {res['cards']} cards ({res['rows']}×{res['cols']} arc ribbons)  ·  {res['verts']} v / {res['tris']} t  ·  axis {res['axis_length']}"
            l2 = (f"lane {res['params']['lane']}  step {res['params']['step_len']}  depth {res['params']['depth']}  width {res['params']['width']}  "
                  f"end_taper {res['params']['end_taper']}  ·  strand arcs {res['strand_arc_lengths']}")
        else:
            l1 = f"{title}  ·  {res['cards']} cards  ·  {res['verts']} v / {res['tris']} t  ·  arc span {res['arc_span']}  ·  depth {res['depth_range']}  ·  cells {res['cells']}"
            l2 = ("staggered depths 0.112 / 0.130 / 0.146  ·  lifts 2.2→6.2 mm  ·  root rows ~7–9 mm onto skin  ·  end-taper on outer cards  ·  hairline StrandSet v2 (irregular clumps, staggered tips)")
        dr.text((x0, y - 20), l1, font=font(14, True), fill=ACCENT)
        dr.text((x0, y - 2), l2, font=font(11), fill=DIM)
        ci = 0
        for pass_key in ("clay", "tex"):
            for vk, vlab in zip(views, vlabels):
                cx = x0 + ci * (w + 8)
                sheet.paste(img(f"{stem}_{vk}_{pass_key}", w, h), (cx, y))
                dr.rectangle((cx - 1, y - 1, cx + w, y + h), outline=(56, 56, 60))
                lab = f"{'CLAY' if pass_key == 'clay' else 'MAHOGANY v1'} · {vlab}"
                tag(dr, cx + 5, y + h - 19, lab, font(10, True), fg=(232, 228, 220) if pass_key == "clay" else ACCENT)
                ci += 1
    return y0 + 2 * (h + 80)


def braid_hairline_sheet():
    W, H = 212, 253
    total_w = 18 * 2 + 6 * W + 5 * 8
    y_first = 114
    total_h = y_first + 2 * (H + 80) + 20
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((18, 14), "Fiber Studio Hair Library 0.7.1 (exp.) · BRAID (rebuilt as a real 3-strand plait) and refined HAIRLINE STRIP", font=font(20, True), fill=TITLE)
    dr.text((18, 44), "Braid: outer strands alternate crossing OVER the middle (lane waveform 0,0,1,2,2,1 per 6 steps, depth period 3): chevron weave, true over/under, ends narrowed for hiding.", font=font(12), fill=DIM)
    dr.text((18, 62), "Columns: clay front · clay 3/4 · clay side/top | mahogany v1 front · 3/4 · side/top.   Hairline: 5 overlapping staggered cards, irregular clumps, staggered tips (v2 cells).", font=font(12), fill=DIM)
    draw_braid_hairline(dr, sheet, 18, y_first)
    out = REV / "library_braid_hairline_sheet.png"
    sheet.save(out)
    print("[sheet] saved", out, sheet.size)


# --------------------------------------------------------------------------- material sheet
def draw_material(dr, sheet, x0, y0, w=252, h=300):
    stats = M["material_render_stats_cl_front"]
    prof = M["material_profiles"]
    cols = [
        ("CLAY · geometry only", "lock_c_front_clay.png", None),
        ("CARD v0.9 (baseline)", "mat_c_front_v09.png", stats["card_v09"]),
        ("V11 (eval candidate)", "mat_c_front_v11.png", stats["v11"]),
        ("MAHOGANY v1 (calibrated)", "lock_c_front_tex.png", stats["mahogany_v1"]),
    ]
    rows = [
        ("C-LOCK · front · identical geometry, camera, lights & exposure", cols),
        ("HAIRLINE STRIP · front · same profiles (hairline alpha 0.16)", [
            ("CLAY", "hairline_front_clay.png", None),
            ("CARD v0.9", "mat_hairline_front_v09.png", None),
            ("V11", "mat_hairline_front_v11.png", None),
            ("MAHOGANY v1", "hairline_front_tex.png", None),
        ]),
    ]
    for r, (rtitle, cl) in enumerate(rows):
        y = y0 + r * (h + 92)
        dr.text((x0, y - 24), rtitle, font=font(14, True), fill=ACCENT)
        for i, (clab, fn, st) in enumerate(cl):
            cx = x0 + i * (w + 10)
            im = img(fn[:-4], w, h)
            if r == 1:
                im = Image.open(REND / fn).convert("RGB").crop((0, 40, 620, 420)).resize((w, h), Image.LANCZOS)
            sheet.paste(im, (cx, y))
            dr.rectangle((cx - 1, y - 1, cx + w, y + h), outline=(56, 56, 60))
            tag(dr, cx + 6, y + 6, clab, font(11, True), fg=(232, 228, 220) if r == 0 else (255, 255, 255), bg=(16, 16, 18))
            if st:
                tag(dr, cx + 6, y + h - 38,
                    f"RGB {st['mean_rgb'][0]:.0f},{st['mean_rgb'][1]:.0f},{st['mean_rgb'][2]:.0f}  H{st['hsv_deg'][0]:.0f} S{st['hsv_deg'][1]:.2f} V{st['hsv_deg'][2]:.2f}",
                    font(10), fg=(235, 232, 226))
                tag(dr, cx + 6, y + h - 20,
                    f"p50 {st['lum_p50']:.0f}  p90 {st['lum_p90']:.0f}  p99 {st['lum_p99']:.0f}  >170: {100 * st['frac_lum_gt_170']:.1f}%",
                    font(10), fg=(235, 232, 226))
    return y0 + 2 * (h + 92)


def material_sheet():
    w, h = 252, 300
    dr_x = 18
    total_w = dr_x * 2 + 4 * w + 3 * 10
    y_first = 252
    total_h = y_first + 2 * (h + 92) + 58
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((dr_x, 12), "Hair Library 0.7.1 (exp.) · MATERIAL PROFILES — albedo separated from lighting", font=font(19, True), fill=TITLE)
    dr.text((dr_x, 40), "Same geometry, camera, lights and exposure. Profile = data in lib_spec.json (materials.<name>.albedo + .lighting):", font=font(11), fill=DIM)
    dr.text((dr_x, 56), "albedo.channel_tint × baked albedo map   |   lighting: roughness range, coat, specular level, anisotropy, normal strength (never touches the generator).", font=font(11), fill=DIM)
    prof = M["material_profiles"]
    y = 82
    for pid in ("card_v09", "v11", "mahogany_v1"):
        p = prof[pid]; l = p["lighting"]
        dr.text((dr_x, y), f"{pid:12s}  tint {p['albedo_channel_tint']}  →  effective albedo sRGB {p['effective_albedo_srgb']} (HSV {p['effective_albedo_hsv']})", font=font(11, True), fill=LABEL)
        dr.text((dr_x + 14, y + 15), f"lighting: rough {l['rough_min']}–{l['rough_max']} · coat {l['coat']} · spec {l['spec_level']} · aniso {l['anisotropy']} · normal {l['normal_strength']}", font=font(10), fill=DIM)
        y += 34
    ref = M["reference_hair_from_eval"]
    st = M["material_render_stats_cl_front"]
    dr.text((dr_x, y + 4), f"Reference hair (local ref screenshot, from eval): mean RGB {ref['mean_rgb']} · HSV {ref['hsv_deg']} · p90 {ref['lum_p90']} · p99 {ref['lum_p99']} · >170: 0.0 %", font=font(11), fill=ACCENT)
    dr.text((dr_x, y + 22), f"Measured on the C-lock render: mahogany v1 = RGB {st['mahogany_v1']['mean_rgb'][0]:.0f},{st['mahogany_v1']['mean_rgb'][1]:.0f},{st['mahogany_v1']['mean_rgb'][2]:.0f}, H {st['mahogany_v1']['hsv_deg'][0]:.0f}°, S {st['mahogany_v1']['hsv_deg'][1]:.2f}, V {st['mahogany_v1']['hsv_deg'][2]:.2f}, p99 {st['mahogany_v1']['lum_p99']:.0f}, >170 {100 * st['mahogany_v1']['frac_lum_gt_170']:.1f} %", font=font(11), fill=ACCENT)
    draw_material(dr, sheet, dr_x, y_first)
    fy = total_h - 44
    dr.text((dr_x, fy), "Findings: v0.9 = copper (H 14°, S 0.31, V 0.40, px>170 2.7 %); V11 = calmer (H 17°, S 0.26, V 0.36) but still bright;", font=font(11), fill=DIM)
    dr.text((dr_x, fy + 16), "mahogany v1 darkens the albedo (tint 0.38/0.80/0.92) and calms gloss (rough 0.58–0.30, no coat, spec 0.45, aniso 0.65) → H 22°, S 0.22, V 0.28, p99 168, >170 0.9 %.", font=font(11), fill=DIM)
    out = REV / "library_material_sheet.png"
    sheet.save(out)
    print("[sheet] saved", out, sheet.size)


# --------------------------------------------------------------------------- master
def master_sheet():
    W, H = 178, 212
    pad = 18
    col_w = 6 * W + 5 * 8
    total_w = pad * 2 + col_w
    # estimate height
    y = 96
    h_locks = 3 * (H + 72)
    y_braid = y + h_locks
    h_bh = 2 * (H + 76)
    y_mat = y_braid + h_bh
    total_h = y_mat + H + 62
    sheet = Image.new("RGB", (total_w, total_h), BG)
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 12), "Fiber Studio Hair Library 0.7.1 (experimental) — comparison sheet", font=font(22, True), fill=TITLE)
    dr.text((pad, 42), "Locks (C / S / Spiral), real 3-strand braid, refined hairline strip and material profiles · clay (geometry) + mahogany v1 (texture) · front / side / 3-4", font=font(12), fill=DIM)
    dr.text((pad, 60), "All resources deterministic: studio/hair_lib/lib_core.py + lib_spec.json → bake_lib.py → build_lib_scene.py → render_lib.py → make_lib_sheets.py", font=font(11), fill=(150, 148, 142))
    # locks
    keys = [("c", "C-LOCK", "c_lock"), ("s", "S-LOCK", "s_lock"), ("spiral", "SPIRAL / RINGLET", "spiral_lock")]
    for r, (k, title, cid) in enumerate(keys):
        yy = y + r * (H + 72)
        res = M["resources"][f"{k}_lock"]; p = res["params"]
        dr.text((pad, yy - 20), f"{title}  ·  {res['verts']} v / {res['tris']} t  ·  {res['rows']}×{res['cols']} arc  ·  len {p['length']}  width {p['width']}  curl {p['curl']}  thick {p['thickness']}  tip {p['tip_taper']}" + (f"  turns {p['turns']}" if "turns" in p else ""), font=font(12, True), fill=ACCENT)
        ci = 0
        for pk in ("clay", "tex"):
            for vk, vl in (("front", "front"), ("side", "side"), ("34", "3/4")):
                cx = pad + ci * (W + 8)
                sheet.paste(img(f"lock_{k}_{vk}_{pk}", W, H), (cx, yy))
                dr.rectangle((cx - 1, yy - 1, cx + W, yy + H), outline=(56, 56, 60))
                tag(dr, cx + 4, yy + H - 17, f"{'clay' if pk == 'clay' else 'mahogany v1'} · {vl}", font(9, True), fg=(230, 226, 218) if pk == "clay" else ACCENT)
                ci += 1
    # braid + hairline
    for r, (title, stem, views, rkey) in enumerate([
        ("BRAID · real 3-strand plait", "braid", ["front", "34", "top"], "braid"),
        ("HAIRLINE STRIP v2 · 5 staggered cards", "hairline", ["front", "34", "side"], "hairline")]):
        yy = y_braid + r * (H + 76)
        res = M["resources"][rkey]
        if rkey == "braid":
            det = f"{res['cards']} cards ({res['rows']}×{res['cols']}) · {res['verts']} v / {res['tris']} t · axis {res['axis_length']} · lane {res['params']['lane']} step {res['params']['step_len']} depth {res['params']['depth']} width {res['params']['width']}"
        else:
            det = f"{res['cards']} cards · {res['verts']} v / {res['tris']} t · arc span {res['arc_span']} · depths {[c['depth'] for c in res['cards_params']]} · 2 cells (irregular clumps, staggered tips)"
        dr.text((pad, yy - 20), f"{title}  ·  {det}", font=font(12, True), fill=ACCENT)
        ci = 0
        for pk in ("clay", "tex"):
            for vk in views:
                cx = pad + ci * (W + 8)
                sheet.paste(img(f"{stem}_{vk}_{pk}", W, H), (cx, yy))
                dr.rectangle((cx - 1, yy - 1, cx + W, yy + H), outline=(56, 56, 60))
                tag(dr, cx + 4, yy + H - 17, f"{'clay' if pk == 'clay' else 'mahogany v1'} · {vk}", font(9, True), fg=(230, 226, 218) if pk == "clay" else ACCENT)
                ci += 1
    # material compare (C-lock front + hairline front)
    stats = M["material_render_stats_cl_front"]
    mcols = [("CLAY", "lock_c_front_clay.png", None), ("CARD v0.9", "mat_c_front_v09.png", stats["card_v09"]),
             ("V11", "mat_c_front_v11.png", stats["v11"]), ("MAHOGANY v1", "lock_c_front_tex.png", stats["mahogany_v1"]),
             ("HAIRLINE · v0.9", "mat_hairline_front_v09.png", None), ("HAIRLINE · MAHOGANY v1", "hairline_front_tex.png", None)]
    ym = y_mat
    dr.text((pad, ym - 22), "MATERIAL PROFILES on identical geometry (C-lock front; hairline front) · same camera, lights, exposure · albedo channel_tint separated from lighting params", font=font(12, True), fill=ACCENT)
    for i, (clab, fn, st) in enumerate(mcols):
        cx = pad + i * (W + 8)
        if "hairline" in fn:
            im = Image.open(REND / fn).convert("RGB").crop((0, 70, 620, 380)).resize((W, H), Image.LANCZOS)
        else:
            im = img(fn[:-4], W, H)
        sheet.paste(im, (cx, ym))
        dr.rectangle((cx - 1, ym - 1, cx + W, ym + H), outline=(56, 56, 60))
        tag(dr, cx + 4, ym + 4, clab, font(9, True), fg=(232, 228, 220))
        if st:
            tag(dr, cx + 4, ym + H - 32, f"RGB {st['mean_rgb'][0]:.0f},{st['mean_rgb'][1]:.0f},{st['mean_rgb'][2]:.0f} H{st['hsv_deg'][0]:.0f} S{st['hsv_deg'][1]:.2f}", font(8), fg=(235, 232, 226))
            tag(dr, cx + 4, ym + H - 17, f"p90 {st['lum_p90']:.0f} p99 {st['lum_p99']:.0f} >170 {100 * st['frac_lum_gt_170']:.1f}%", font(8), fg=(235, 232, 226))
    dr.text((pad, total_h - 22), "Reference hair target (local ref, eval): RGB 50,43,36 · H 27° S 0.28 V 0.20 · p90 75 p99 113 · >170 0.0 %.  v0.9 copper/bright → V11 calmer → mahogany v1 dark chestnut, soft highlights. Metrics: review/hair_lib/library_metrics.json", font=font(10), fill=DIM)
    out = REV / "library_sheet.png"
    sheet.save(out)
    print("[sheet] saved", out, sheet.size)


if __name__ == "__main__":
    locks_sheet()
    braid_hairline_sheet()
    material_sheet()
    master_sheet()
