"""Generate the tiling crown-braid plait card texture (Fiber Studio tool).

Builds a procedural 3-strand braid as native Blender hair curves (3 bundles of
helical fibres rotating around the braid axis, real over/under depth) and bakes
it with the Cycles hair-curve engine into a horizontally seamless 4:1 tile
(2048x512 px by default, aspect 4.0).

The tile is meant to be wrapped around a crown band (UV u repeated along the
braid, v across the braid) - it supplies alpha, colour, normal, AO, specular,
flow/tangent and depth for a convincing woven plait from a single band card.

Usage (from the repository root):
    python3 studio/make_braid_tile.py --cell-height 512 --out library/hair/hair_braid_crown
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

TOOL_ROOT = Path(__file__).resolve().parents[1]
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from fiber_engine import __version__  # noqa: E402
from fiber_engine.bake import MAP_SPECS, SUFFIX_ORDER  # noqa: E402
from fiber_engine.color import hex_to_linear  # noqa: E402
from fiber_engine.lashes import StrandSet  # noqa: E402
from fiber_engine.pngio import write_png  # noqa: E402
from fiber_engine.preview import make_variant_previews  # noqa: E402
from fiber_engine.render_cycles import render_cell_cycles  # noqa: E402

TWO_PI = 2.0 * math.pi


def generate_braid_strandset(seed: int = 4242, twists: float = 2.0, n_fibers: int = 850,
                             RY: float = 0.225, RZ: float = 0.210, RB: float = 0.270,
                             aspect: float = 4.0, n_pts: int = 97) -> StrandSet:
    """Three interwoven fibre bundles as a seamless horizontal strand band."""
    rng = np.random.default_rng(seed)
    u = np.linspace(0.0, 1.0, n_pts)
    X = u * aspect
    t = np.linspace(0.0, 1.0, n_pts)
    pts_all, rad_all, root_all, tip_all, sid_all, cid_all = [], [], [], [], [], []
    base_col = hex_to_linear("#6b2f1a")
    for k in range(3):
        phase = TWO_PI * twists * u + TWO_PI * k / 3.0 + 0.085 * np.sin(TWO_PI * 2.0 * u + 1.3 * k + 0.4)
        Yc = 0.5 + RY * np.cos(phase)
        Zc = 0.5 + RZ * np.sin(phase)
        cph, sph = np.cos(phase), np.sin(phase)
        clump_val = float((k + 0.5) / 3.0)
        for i in range(n_fibers):
            rf = RB * math.sqrt(rng.random())
            rho0 = rng.uniform(0.0, TWO_PI)
            spin = int(rng.choice([-2, -1, 0, 1, 2]))
            rho = rho0 + TWO_PI * spin * u
            dY = rf * np.cos(rho)
            dZ = rf * np.sin(rho)
            m = int(rng.integers(3, 6))
            wob = 0.009 * np.sin(TWO_PI * m * u + rng.uniform(0.0, TWO_PI))
            Y = np.clip(Yc + dY + wob * cph, 0.006, 0.994)
            Z = np.clip(Zc + dZ + wob * sph, 0.02, 0.98)
            pts = np.stack([X, Y, Z], axis=-1).astype(np.float32)
            r0 = rng.uniform(0.0062, 0.0086)
            rad = np.full(n_pts, r0, dtype=np.float32)
            val = 1.0 + 0.34 * (2.0 * rng.random() - 1.0)
            temp = 1.0 + 0.08 * (2.0 * rng.random() - 1.0)
            col = base_col * val * np.array([temp, 1.0, 2.0 - temp], dtype=np.float32)
            pts_all.append(pts); rad_all.append(rad)
            root_all.append(col); tip_all.append(col)
            sid_all.append(rng.random()); cid_all.append(float(np.clip(clump_val + rng.normal(0, 0.05), 0.0, 1.0)))
    pts_all = np.stack(pts_all, axis=0)
    n = len(pts_all)
    return StrandSet(
        points=pts_all,
        t=t.astype(np.float32),
        radius=np.stack(rad_all, axis=0),
        alpha_prof=np.ones((n, n_pts), dtype=np.float32),
        root_col=np.stack(root_all, axis=0).astype(np.float32),
        tip_col=np.stack(tip_all, axis=0).astype(np.float32),
        color_pow=1.0,
        strand_id=np.asarray(sid_all, dtype=np.float32),
        clump_id=np.asarray(cid_all, dtype=np.float32),
        aspect=float(aspect),
        kind="hair_lock",
        meta={"generator": "braid_tile", "bundles": 3, "twists": float(twists), "total_strands": int(n)},
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bake the tiling crown-braid plait card texture.")
    ap.add_argument("--cell-height", type=int, default=512, help="cell height px (width = 4x, default 512 -> 2048x512)")
    ap.add_argument("--out", default=str(TOOL_ROOT / "library" / "hair" / "hair_braid_crown"))
    ap.add_argument("--seed", type=int, default=4242)
    ap.add_argument("--fibers", type=int, default=850, help="fibres per braid bundle")
    ap.add_argument("--rid", default="hair_braid_crown")
    args = ap.parse_args(argv)

    H = int(args.cell_height)
    W = 4 * H
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob(f"{args.rid}_*.png"):
        old.unlink()
    gen = generate_braid_strandset(seed=args.seed, n_fibers=args.fibers)
    t0 = time.time()
    res = render_cell_cycles(
        gen, W, H,
        bleed_h=0.03, data_bleed_h=0.0015, cutout=(0.10, 0.50),
        fallback_rgb=tuple(float(c) for c in hex_to_linear("#2a120c")),
        samples=16, ao_samples=64, ao_node_samples=16, ao_dist_h=0.10, ao_div=8,
        ao_blur_px=2.0, render_scale=2, min_radius_px=0.35, z_depth=1.0,
    )
    maps = res["maps"]
    stats = res["stats"]
    for suffix in SUFFIX_ORDER:
        write_png(out / f"{args.rid}_{suffix}.png", maps[suffix])
    previews = make_variant_previews({"maps": maps, "aspect": 4.0, "stats": stats}, out, args.rid)
    manifest = {
        "schema": "fiber_studio.variant_manifest/1",
        "engine_version": __version__,
        "backend": "cycles",
        "id": args.rid,
        "kind": "braid_tile",
        "family": "hair",
        "label": "Hair · Crown braid plait (tile)",
        "description": "Horizontally seamless 3-strand braid tile for crown-braid bands and braided ribbons.",
        "cell": {"aspect": 4.0, "pixel_size": [W, H], "coordinate_space": "braid band: X along the braid (seamless), Y across the braid, Z out of the head"},
        "maps": {s: {**MAP_SPECS[s], "file": f"{args.rid}_{s}.png"} for s in SUFFIX_ORDER},
        "previews": previews,
        "stats": stats,
        "generation": gen.meta,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[braid-tile] {W}x{H} -> {out}  ({time.time() - t0:.1f}s)  strands={gen.points.shape[0]}  coverage={stats['coverage_mean']:.3f}")


if __name__ == "__main__":
    main()
