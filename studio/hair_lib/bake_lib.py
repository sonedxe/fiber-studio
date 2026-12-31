"""Hair Library 0.7.1 (experimental) — bake the cell textures with Fiber Studio's Cycles baker and pack the atlas.

Run from the repository root with plain Python 3 (NumPy + the Blender worker):

    python3 studio/hair_lib/bake_lib.py [--out review/hair_lib] [--only c_lock,...]

Outputs under review/hair_lib/ (gitignored):
  cells/<cell>/<cell>_<map>.png + <cell>_maps.npz + meta.json
  atlas/atlas_<map>.png + atlas_layout.json + atlas_metrics.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

LAB_DIR = Path(__file__).resolve().parent
TOOL_ROOT = LAB_DIR.parents[1]
for p in (str(TOOL_ROOT), str(LAB_DIR), str(TOOL_ROOT / "studio" / "hair_lab")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fiber_engine.bake import SUFFIX_ORDER  # noqa: E402
from fiber_engine.color import hex_to_srgb  # noqa: E402
from fiber_engine.pngio import write_png  # noqa: E402
from fiber_engine.render_cycles import render_cell_cycles  # noqa: E402
from studio.hair_lab import core as lab  # noqa: E402
from studio.hair_lib import lib_core as L  # noqa: E402

FALLBACK_MIX = 0.35 * hex_to_srgb("#24110b") + 0.65 * hex_to_srgb("#75371f")


def bake_cell(cid: str, cfg: dict, out_root: Path):
    x, y, w, h = cfg["rect"]
    eff_aspect = w / float(h)
    if abs(eff_aspect - cfg["aspect"]) / cfg["aspect"] > 0.02:
        raise ValueError(f"{cid}: rect aspect {eff_aspect:.4f} != spec {cfg['aspect']}")
    if cfg["kind"] == "lock":
        ss = lab.lock_strandset(int(cfg["seed"]), eff_aspect, **cfg.get("shape", {}))
    elif cfg["kind"] == "hairline":
        ss = L.hairline_strandset_v2(eff_aspect, seed=int(cfg["seed"]), **cfg.get("params", {}))
    else:
        raise ValueError(cfg["kind"])
    cell_dir = out_root / "cells" / cid
    cell_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    res = render_cell_cycles(
        ss, w, h, bleed_h=0.03, data_bleed_h=0.0015, cutout=(0.10, 0.50),
        fallback_rgb=tuple(float(c) for c in FALLBACK_MIX),
        samples=16, ao_samples=64, ao_node_samples=16,
        ao_dist_h=0.03 if cfg["kind"] == "lock" else 0.05,
        ao_div=8, ao_blur_px=2.0, render_scale=2, min_radius_px=0.35, z_depth=0.05,
    )
    secs = time.time() - t0
    maps = res["maps"]
    for suffix in SUFFIX_ORDER:
        write_png(cell_dir / f"{cid}_{suffix}.png", maps[suffix])
    np.savez_compressed(cell_dir / f"{cid}_maps.npz", **{k: maps[k] for k in SUFFIX_ORDER})
    bands = lab.band_coverage(maps["alpha"], bands=8, threshold=0.38)
    meta = {"id": cid, "kind": cfg["kind"], "cell_px": [w, h], "aspect": eff_aspect, "rect": [x, y, w, h],
            "seed": int(cfg["seed"]), "generation": ss.meta, "stats": res["stats"],
            "bake_seconds": round(secs, 2), "coverage_bands_root_to_tip": [round(b, 4) for b in bands]}
    (cell_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[bake] {cid:12s} {w}x{h} strands={ss.meta.get('total_strands', len(ss.points)):4d} "
          f"cov={res['stats']['coverage_mean']:.3f} bands={['%.2f' % b for b in bands]} ({secs:.1f}s)", flush=True)
    return meta


def pack_atlas(spec: dict, out_root: Path, ids):
    AW, AH = spec["atlas"]["size"]
    maps_needed = {
        "color": ("atlas_color.png", np.uint8, 4, None),
        "alpha": ("atlas_alpha.png", np.uint8, 1, 0),
        "normal": ("atlas_normal.png", np.uint16, 3, None),
        "ao": ("atlas_ao.png", np.uint8, 1, 255),
        "specular": ("atlas_specular.png", np.uint8, 1, 0),
        "tangent": ("atlas_tangent.png", np.uint8, 3, 128),
        "flow": ("atlas_flow.png", np.uint8, 3, 128),
        "depth": ("atlas_depth.png", np.uint16, 1, None),
    }
    atlas = {}
    for key, (fname, dtype, ch, bg) in maps_needed.items():
        shape = (AH, AW) if ch == 1 else (AH, AW, ch)
        arr = np.zeros(shape, dtype=dtype)
        if bg is not None:
            arr[...] = bg
        atlas[key] = arr
    atlas["color"][..., 0] = int(round(FALLBACK_MIX[0] * 255))
    atlas["color"][..., 1] = int(round(FALLBACK_MIX[1] * 255))
    atlas["color"][..., 2] = int(round(FALLBACK_MIX[2] * 255))
    atlas["color"][..., 3] = 0
    atlas["normal"][...] = 32768
    atlas["normal"][..., 2] = 65535
    atlas["depth"][...] = 32768
    cells_meta, metrics = {}, {}
    for cid in ids:
        cfg = spec["atlas"]["cells"][cid]
        x, y, w, h = cfg["rect"]
        cell_dir = out_root / "cells" / cid
        with np.load(cell_dir / f"{cid}_maps.npz") as z:
            for key, (fname, dtype, ch, bg) in maps_needed.items():
                src = z[key]
                if ch == 1 and src.ndim == 3:
                    src = src[..., 0]
                atlas[key][y:y + h, x:x + w] = src.astype(dtype)
        meta = json.loads((cell_dir / "meta.json").read_text(encoding="utf-8"))
        cells_meta[cid] = {"rect": [x, y, w, h], "aspect": w / float(h), "cell_px": [w, h]}
        metrics[cid] = {k: meta.get(k) for k in ("kind", "stats", "bake_seconds", "generation",
                                                 "coverage_bands_root_to_tip")}
    atlas_dir = out_root / "atlas"
    atlas_dir.mkdir(parents=True, exist_ok=True)
    for key, (fname, dtype, ch, bg) in maps_needed.items():
        write_png(atlas_dir / fname, atlas[key])
    used = sum(c["rect"][2] * c["rect"][3] for c in cells_meta.values())
    layout = {"schema": "fiber_studio.hair_lib_atlas/1", "atlas_size": [AW, AH], "cells": cells_meta,
              "usage": {"used_px": used, "total_px": AW * AH, "ratio": used / float(AW * AH)},
              "maps": {k: v[0] for k, v in maps_needed.items()}}
    (atlas_dir / "atlas_layout.json").write_text(json.dumps(layout, indent=2), encoding="utf-8")
    (atlas_dir / "atlas_metrics.json").write_text(json.dumps(
        {"atlas_size": [AW, AH], "usage": layout["usage"], "cells": metrics}, indent=2), encoding="utf-8")
    print(f"[bake] atlas {AW}x{AH} -> {atlas_dir} cells={list(cells_meta)} used={used / (AW * AH):.1%}", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=str(LAB_DIR / "lib_spec.json"))
    ap.add_argument("--out", default=str(L.REVIEW))
    ap.add_argument("--only", default="")
    ap.add_argument("--pack", action="store_true")
    args = ap.parse_args(argv)
    spec = L.load_spec(args.spec)
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    all_ids = list(spec["atlas"]["cells"].keys())
    ids = [s.strip() for s in args.only.split(",") if s.strip()] or all_ids
    if not args.pack:
        for cid in ids:
            bake_cell(cid, spec["atlas"]["cells"][cid], out_root)
    if args.pack or len(ids) == len(all_ids):
        pack_atlas(spec, out_root, all_ids)


if __name__ == "__main__":
    raise SystemExit(main())
