"""Hair Library 0.7.1 (experimental) — metrics: texture/albedo numbers + render statistics for the material comparison.

Run from the repository root:  python3 studio/hair_lib/lib_metrics.py
Updates review/hair_lib/library_metrics.json.
"""

from __future__ import annotations

import colorsys
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOL = HERE.parents[1]
REV = TOOL / "review" / "hair_lib"
REND = REV / "renders"


def srgb_to_lin(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


def fg_stats(path):
    im = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)
    h, w, _ = im.shape
    corners = np.concatenate([im[:20, :20].reshape(-1, 3), im[:20, -20:].reshape(-1, 3), im[-20:, :20].reshape(-1, 3)])
    bg = np.median(corners, axis=0)
    m = np.abs(im - bg).sum(-1) > 18
    px = im[m]
    mean = px.mean(0)
    hh, ss, vv = colorsys.rgb_to_hsv(*(mean / 255.0))
    lum = 0.2126 * px[:, 0] + 0.7152 * px[:, 1] + 0.0722 * px[:, 2]
    return {
        "n_px": int(len(px)), "fg_frac": round(float(m.mean()), 4),
        "mean_rgb": [round(float(x), 1) for x in mean],
        "hsv_deg": [round(float(hh * 360), 1), round(float(ss), 3), round(float(vv), 3)],
        "lum_p10": round(float(np.percentile(lum, 10)), 1), "lum_p50": round(float(np.percentile(lum, 50)), 1),
        "lum_p90": round(float(np.percentile(lum, 90)), 1), "lum_p99": round(float(np.percentile(lum, 99)), 1),
        "frac_lum_gt_170": round(float((lum > 170).mean()), 4),
    }


def main():
    metrics = json.loads((REV / "library_metrics.json").read_text(encoding="utf-8"))
    layout = json.loads((REV / "atlas" / "atlas_layout.json").read_text(encoding="utf-8"))
    atlas = np.asarray(Image.open(REV / "atlas" / "atlas_color.png").convert("RGBA"), dtype=np.float64) / 255.0
    spec = json.loads((HERE / "lib_spec.json").read_text(encoding="utf-8"))
    # baked albedo reference (mean linear colour of the lock cells)
    lin_means = []
    for cid in ("c_lock", "s_lock", "spiral_lock"):
        x, y, w, h = layout["cells"][cid]["rect"]
        sub = atlas[y:y + h, x:x + w]
        m = sub[..., 3] > 0.38
        lin_means.append(srgb_to_lin(sub[..., :3][m]).mean(axis=0))
    baked_lin = np.mean(lin_means, axis=0)
    metrics["baked_albedo_lock_cells"] = {"linear_mean": [round(float(v), 4) for v in baked_lin],
                                          "srgb_mean": [round(float(v), 1) for v in lin_to_srgb(baked_lin) * 255]}
    prof = {}
    for pid in ("card_v09", "v11", "mahogany_v1"):
        tint = np.asarray(spec["materials"][pid]["albedo"]["channel_tint"], dtype=np.float64)
        eff = baked_lin * tint
        srgb = lin_to_srgb(eff) * 255
        hh, ss, vv = colorsys.rgb_to_hsv(*(srgb / 255.0))
        prof[pid] = {"albedo_channel_tint": [float(t) for t in tint],
                     "effective_albedo_srgb": [round(float(v), 1) for v in srgb],
                     "effective_albedo_hsv": [round(float(hh * 360), 1), round(float(ss), 3), round(float(vv), 3)],
                     "lighting": spec["materials"][pid]["lighting"]}
    metrics["material_profiles"] = prof
    stats = {
        "card_v09": fg_stats(REND / "mat_c_front_v09.png"),
        "v11": fg_stats(REND / "mat_c_front_v11.png"),
        "mahogany_v1": fg_stats(REND / "lock_c_front_tex.png"),
        "clay": fg_stats(REND / "lock_c_front_clay.png"),
    }
    metrics["material_render_stats_cl_front"] = stats
    ref = {"mean_rgb": [50.2, 42.5, 36.1], "hsv_deg": [27.1, 0.28, 0.197], "lum_p50": 37.9, "lum_p90": 75.2,
           "lum_p99": 113.2, "frac_lum_gt_170": 0.0}
    metrics["reference_hair_from_eval"] = ref
    (REV / "library_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    for pid, st in stats.items():
        print(f"[mat-render] {pid:12s} RGB {st['mean_rgb']} HSV {st['hsv_deg']} p50/p90/p99 {st['lum_p50']}/{st['lum_p90']}/{st['lum_p99']} >170 {100 * st['frac_lum_gt_170']:.1f}%")
    for pid, p in prof.items():
        print(f"[albedo] {pid:12s} tint {p['albedo_channel_tint']} -> effective albedo sRGB {p['effective_albedo_srgb']} HSV {p['effective_albedo_hsv']}")
    print("[metrics] updated", REV / "library_metrics.json")


if __name__ == "__main__":
    main()
