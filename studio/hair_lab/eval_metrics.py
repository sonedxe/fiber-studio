"""Hair Lab v0.9 — evaluation metrics (plain Python, PIL + numpy).

Run from the repository root:
    python3 studio/hair_lab/eval_metrics.py

Reads the lab renders, hair masks (eval/mask_*.png) and baked atlas / metrics,
writes review/hair_lab/eval/eval_metrics.json and prints a compact summary.
"""

from __future__ import annotations

import colorsys
import json
from pathlib import Path

import numpy as np
from PIL import Image

LAB = Path(__file__).resolve().parent
TOOL_ROOT = LAB.parents[1]
REV = TOOL_ROOT / "review" / "hair_lab"
EVAL = REV / "eval"
REF = TOOL_ROOT / "ref" / "ref-damiane.jpeg"


def _lum(px):
    return 0.2126 * px[:, 0] + 0.7152 * px[:, 1] + 0.0722 * px[:, 2]


def stats_from_pixels(px, label=""):
    px = np.asarray(px, dtype=np.float64)
    if px.size == 0:
        return None
    mean = px.mean(axis=0)
    h, s, v = colorsys.rgb_to_hsv(*(mean / 255.0))
    lum = _lum(px)
    return {
        "label": label, "n_px": int(len(px)),
        "mean_rgb": [round(float(x), 1) for x in mean],
        "hsv_deg": [round(float(h * 360.0), 1), round(float(s), 3), round(float(v), 3)],
        "lum_p10": round(float(np.percentile(lum, 10)), 1),
        "lum_p50": round(float(np.percentile(lum, 50)), 1),
        "lum_p90": round(float(np.percentile(lum, 90)), 1),
        "lum_p99": round(float(np.percentile(lum, 99)), 1),
        "frac_lum_gt_170": round(float((lum > 170).mean()), 4),
        "frac_lum_gt_220": round(float((lum > 220).mean()), 4),
    }


def stats_image(path, mask=None, label=""):
    arr = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)
    px = arr[mask] if mask is not None else arr.reshape(-1, 3)
    return stats_from_pixels(px, label)


def main():
    out = {}

    # ---------------- reference hair patches (local ref, never published)
    ref = np.asarray(Image.open(REF).convert("RGB"), dtype=np.float64)
    patches = {
        "top_braid_crown": (60, 15, 420, 150),
        "right_curls": (330, 420, 455, 600),
        "top_between_braid_hairline": (150, 150, 330, 200),
    }
    out["reference"] = {k: stats_from_pixels(ref[y0:y1, x0:x1].reshape(-1, 3), k) for k, (x0, y0, x1, y1) in patches.items()}
    # hair-only estimate: crown/braid + right curls (left side patch contains foliage bleed)
    comb = np.concatenate([ref[15:150, 60:420].reshape(-1, 3), ref[420:600, 330:455].reshape(-1, 3)])
    out["reference"]["hair_combined"] = stats_from_pixels(comb, "hair_combined")
    for k, v in out["reference"].items():
        print(f"[ref] {k:30s} RGB {v['mean_rgb']} HSV {v['hsv_deg']} p50/p90/p99 {v['lum_p50']}/{v['lum_p90']}/{v['lum_p99']} >170 {100 * v['frac_lum_gt_170']:.1f}%")

    # ---------------- masks & render passes
    canonical = {
        "A": {"clay": REV / "renders" / "A_curl_clay.png", "card": REV / "renders" / "A_curl_tex.png",
              "dual": REV / "renders" / "A_curl_dual.png", "candidate_V11": EVAL / "mat_A_V11_cand_warm2.png"},
        "B": {"clay": REV / "renders" / "B_hairline_clay.png", "card": REV / "renders" / "B_hairline_tex.png",
              "dual": REV / "renders" / "B_hairline_dual.png", "candidate_V11": EVAL / "mat_B_V11_cand_warm2.png"},
        "C": {"clay": REV / "renders" / "C_braid_clay.png", "card": REV / "renders" / "C_braid_tex.png",
              "dual": REV / "renders" / "C_braid_dual.png", "candidate_V11": EVAL / "mat_C_V11_cand_warm2.png"},
    }
    out["renders"] = {}
    for res, passes in canonical.items():
        m = np.asarray(Image.open(EVAL / f"mask_{res}.png").convert("RGBA"))[..., 3] > 127
        out["renders"][res] = {"mask_frac": round(float(m.mean()), 4)}
        for pname, p in passes.items():
            if p.exists():
                st = stats_image(p, m, f"{res}_{pname}")
                out["renders"][res][pname] = st
                print(f"[{res}] {pname:14s} RGB {st['mean_rgb']} HSV {st['hsv_deg']} p50/p90/p99 {st['lum_p50']}/{st['lum_p90']}/{st['lum_p99']} >170 {100 * st['frac_lum_gt_170']:.1f}%")

    # ---------------- material diagnosis variants on A
    maskA = np.asarray(Image.open(EVAL / "mask_A.png").convert("RGBA"))[..., 3] > 127
    variants = {}
    for p in sorted(EVAL.glob("mat_A_*.png")):
        name = p.stem.replace("mat_A_", "")
        st = stats_image(p, maskA, name)
        variants[name] = st
        print(f"[mat] {name:26s} RGB {st['mean_rgb']} H {st['hsv_deg'][0]:.1f} S {st['hsv_deg'][1]:.2f} V {st['hsv_deg'][2]:.2f} p90 {st['lum_p90']} p99 {st['lum_p99']} >170 {100 * st['frac_lum_gt_170']:.1f}%")
    out["material_variants_curl"] = variants

    # ---------------- atlas / texture metrics
    atlas_im = np.asarray(Image.open(REV / "atlas" / "atlas_color.png").convert("RGBA"), dtype=np.float64)
    layout = json.loads((REV / "atlas" / "atlas_layout.json").read_text(encoding="utf-8"))
    am = json.loads((REV / "atlas" / "atlas_metrics.json").read_text(encoding="utf-8"))
    out["atlas"] = {"size": layout["atlas_size"], "usage": layout["usage"], "cells": {}}
    for cid, c in layout["cells"].items():
        x, y, w, h = c["rect"]
        sub = atlas_im[y:y + h, x:x + w]
        cov = sub[..., 3] > 0.38 * 255
        px = sub[..., :3][cov] / 255.0
        mean_srgb = px.mean(axis=0) * 255.0
        hh, ss, vv = colorsys.rgb_to_hsv(*(mean_srgb / 255.0))
        meta = am["cells"].get(cid, {})
        out["atlas"]["cells"][cid] = {
            "rect": c["rect"], "aspect": round(c["aspect"], 4),
            "coverage_mean": round(meta.get("stats", {}).get("coverage_mean", 0.0), 4),
            "coverage_bands_root_to_tip": meta.get("coverage_bands_bottom_to_top"),
            "strands": (meta.get("generation") or {}).get("total_strands"),
            "color_mean_srgb": [round(float(v), 1) for v in mean_srgb],
            "color_mean_hsv": [round(float(hh * 360.0), 1), round(float(ss), 3), round(float(vv), 3)],
        }
        print(f"[atlas] {cid:10s} cov {out['atlas']['cells'][cid]['coverage_mean']:.3f} sRGB {out['atlas']['cells'][cid]['color_mean_srgb']} HSV {out['atlas']['cells'][cid]['color_mean_hsv']}")

    # ---------------- geometry metrics
    lm = json.loads((REV / "lab_metrics.json").read_text(encoding="utf-8"))
    out["geometry"] = {
        "A_curl_lock": {k: lm["stations"]["A_curl_lock"][k] for k in ("cards", "verts", "tris")},
        "B_hairline": {k: lm["stations"]["B_hairline"][k] for k in ("cards", "verts", "tris")},
        "C_braid_segment": {k: lm["stations"]["C_braid_segment"][k] for k in ("cards", "verts", "tris")},
        "total": lm["total_hair"],
    }
    out["material_variants_definition"] = json.loads((EVAL / "material_variants.json").read_text(encoding="utf-8"))

    (EVAL / "eval_metrics.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("[metrics] wrote", EVAL / "eval_metrics.json")


if __name__ == "__main__":
    main()
