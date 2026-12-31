"""Hair Lab — bake the prototype cells with Fiber Studio's Cycles baker and pack an atlas.

Run from the repository root with plain Python 3 (NumPy + the Blender worker):

    python3 studio/hair_lab/bake_atlas.py [--spec lab_spec.json] [--out review/hair_lab] [--only curl_a,...]

Outputs (all under review/hair_lab/, gitignored):
  cells/<cell>/<cell>_<map>.png + meta.json    individual cell maps (13 maps)
  atlas/atlas_<map>.png                        packed atlas (color, alpha, normal, tangent, ao, specular, flow, depth)
  atlas/atlas_layout.json                      pixel rects + UV rects + aspects for the card builder / material
  atlas/atlas_metrics.json                     strand counts, coverage, per-band coverage, bake time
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
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from fiber_engine.bake import MAP_SPECS, SUFFIX_ORDER  # noqa: E402
from fiber_engine.color import hex_to_linear, hex_to_srgb  # noqa: E402
from fiber_engine.pngio import write_png  # noqa: E402
from fiber_engine.render_cycles import render_cell_cycles  # noqa: E402
from studio.hair_lab import core  # noqa: E402

FALLBACK_MIX = 0.35 * hex_to_srgb("#24110b") + 0.65 * hex_to_srgb("#75371f")


def build_cell_strandset(cell_id: str, cfg: dict, aspect: float):
    if cfg["kind"] == "lock":
        ss = core.lock_strandset(int(cfg.get("seed", 1)), aspect, **cfg.get("shape", {}))
    elif cfg["kind"] == "hairline":
        ss = core.hairline_strandset(aspect, seed=int(cfg.get("seed", 1)), **cfg.get("params", {}))
    else:
        raise ValueError(f"unknown cell kind {cfg['kind']!r}")
    return ss


def bake_cell(cell_id: str, cfg: dict, out_root: Path, cell_scale: float = 1.0):
    x, y, w, h = cfg["rect"]
    if abs(cell_scale - 1.0) > 1e-6:
        w = max(8, int(round(w * cell_scale)))
        h = max(8, int(round(h * cell_scale)))
    aspect = cfg["aspect"]
    eff_aspect = w / float(h)
    if abs(eff_aspect - aspect) / aspect > 0.02:
        raise ValueError(f"{cell_id}: rect aspect {eff_aspect:.4f} does not match spec aspect {aspect:.4f}")
    ss = build_cell_strandset(cell_id, cfg, eff_aspect)
    cell_dir = out_root / "cells" / cell_id
    cell_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    res = render_cell_cycles(
        ss, w, h,
        bleed_h=0.03, data_bleed_h=0.0015, cutout=(0.10, 0.50),
        fallback_rgb=tuple(float(c) for c in FALLBACK_MIX),
        samples=16, ao_samples=64, ao_node_samples=16,
        ao_dist_h=0.03 if cfg["kind"] == "lock" else 0.05,
        ao_div=8, ao_blur_px=2.0, render_scale=2, min_radius_px=0.35, z_depth=0.05,
    )
    secs = time.time() - t0
    maps = res["maps"]
    for suffix in SUFFIX_ORDER:
        write_png(cell_dir / f"{cell_id}_{suffix}.png", maps[suffix])
    # raw arrays for lossless atlas packing (16-bit normal/depth must not round-trip through 8-bit PIL)
    np.savez_compressed(cell_dir / f"{cell_id}_maps.npz", **{k: maps[k] for k in SUFFIX_ORDER})
    alpha = maps["alpha"]
    bands = core.band_coverage(alpha, bands=8, threshold=0.38)
    meta = {
        "id": cell_id, "kind": cfg["kind"], "cell_px": [w, h], "aspect": eff_aspect,
        "rect": [x, y, w, h], "seed": int(cfg.get("seed", 1)),
        "generation": ss.meta, "stats": res["stats"], "bake_seconds": round(secs, 2),
        "coverage_bands_bottom_to_top": [round(b, 4) for b in bands],
        "contributing_maps": SUFFIX_ORDER,
    }
    (cell_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[bake] {cell_id:11s} {w}x{h} strands={ss.meta.get('total_strands', len(ss.points)):4d} "
          f"cov={res['stats']['coverage_mean']:.3f} bands={['%.2f' % b for b in bands]} ({secs:.1f}s)", flush=True)
    return meta, maps, res


def _read_png_u(path: Path) -> np.ndarray:
    """Read an 8/16-bit PNG written by fiber_engine.pngio as uint8/uint16."""
    from PIL import Image
    im = Image.open(path)
    arr = np.asarray(im)
    if arr.dtype != np.uint8 and arr.dtype != np.uint16:
        raise TypeError(f"unexpected dtype {arr.dtype} in {path}")
    return arr


def pack_atlas(spec: dict, out_root: Path, cell_ids):
    AS = tuple(spec["atlas"]["size"])
    AW, AH = AS
    maps_needed = {
        "color": ("atlas_color.png", np.uint8, 4, 0),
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
    # defaults for the remaining maps
    atlas["color"][..., 0] = int(round(FALLBACK_MIX[0] * 255))
    atlas["color"][..., 1] = int(round(FALLBACK_MIX[1] * 255))
    atlas["color"][..., 2] = int(round(FALLBACK_MIX[2] * 255))
    atlas["color"][..., 3] = 0
    atlas["normal"][...] = 32768
    atlas["normal"][..., 2] = 65535
    atlas["depth"][...] = 32768

    cells_meta, metrics = {}, {}
    for cid in cell_ids:
        cfg = spec["atlas"]["cells"][cid]
        x, y, w, h = cfg["rect"]
        cell_dir = out_root / "cells" / cid
        for key, (fname, dtype, ch, bg) in maps_needed.items():
            suffix = {"color": "color", "alpha": "alpha", "normal": "normal", "ao": "ao",
                      "specular": "specular", "tangent": "tangent", "flow": "flow", "depth": "depth"}[key]
            npz_path = cell_dir / f"{cid}_maps.npz"
            if npz_path.exists():
                with np.load(npz_path) as z:
                    src = z[suffix]
            else:
                src = _read_png_u(cell_dir / f"{cid}_{suffix}.png")
            if src.shape[0] != h or src.shape[1] != w:
                raise ValueError(f"{cid}:{suffix} shape {src.shape} != rect {(h, w)}")
            if ch == 1 and src.ndim == 3:
                src = src[..., 0]
            if src.dtype != dtype:
                if src.dtype == np.uint8 and dtype == np.uint16:
                    src = src.astype(np.uint16) * 257
                else:
                    src = src.astype(dtype)
            atlas[key][y:y + h, x:x + w] = src
        meta_path = cell_dir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        cells_meta[cid] = {"rect": [x, y, w, h], "aspect": w / float(h), "cell_px": [w, h]}
        metrics[cid] = {k: meta.get(k) for k in ("kind", "stats", "bake_seconds", "generation",
                                                 "coverage_bands_bottom_to_top")}

    atlas_dir = out_root / "atlas"
    atlas_dir.mkdir(parents=True, exist_ok=True)
    for key, (fname, dtype, ch, bg) in maps_needed.items():
        write_png(atlas_dir / fname, atlas[key])
    used = sum(c["rect"][2] * c["rect"][3] for c in cells_meta.values())
    layout = {
        "schema": "fiber_studio.hair_lab_atlas/1",
        "atlas_size": [AW, AH],
        "cells": cells_meta,
        "usage": {"used_px": used, "total_px": AW * AH, "ratio": used / float(AW * AH)},
        "maps": {k: v[0] for k, v in maps_needed.items()},
    }
    (atlas_dir / "atlas_layout.json").write_text(json.dumps(layout, indent=2), encoding="utf-8")
    (atlas_dir / "atlas_metrics.json").write_text(json.dumps(
        {"atlas_size": [AW, AH], "usage": layout["usage"], "cells": metrics}, indent=2), encoding="utf-8")
    print(f"[bake] atlas {AW}x{AH} -> {atlas_dir}  cells={list(cells_meta)}  used={used / (AW * AH):.1%}", flush=True)
    return layout, metrics


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bake the Hair Lab prototype cells and atlas.")
    ap.add_argument("--spec", default=str(LAB_DIR / "lab_spec.json"))
    ap.add_argument("--out", default=str(core.REVIEW_DIR))
    ap.add_argument("--only", default="", help="comma separated cell ids (atlas packing skipped unless --pack)")
    ap.add_argument("--pack", action="store_true", help="pack the atlas from already-baked cells")
    ap.add_argument("--cell-scale", type=float, default=1.0)
    args = ap.parse_args(argv)
    spec = core.load_spec(args.spec)
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    all_ids = list(spec["atlas"]["cells"].keys())
    ids = [s.strip() for s in args.only.split(",") if s.strip()] or all_ids
    baked = []
    if not args.pack:
        for cid in ids:
            bake_cell(cid, spec["atlas"]["cells"][cid], out_root, cell_scale=args.cell_scale)
            baked.append(cid)
        if len(ids) == len(all_ids):
            pack_atlas(spec, out_root, all_ids)
    else:
        pack_atlas(spec, out_root, ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
