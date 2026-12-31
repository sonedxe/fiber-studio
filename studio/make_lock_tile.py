"""Bake the dense lock card textures used by the lean v0.8 card wig (Fiber Studio tool).

The stock 0.7 card strips (``hair_clump_*`` / ``hair_lock_*``) were baked with
156-256 fibres and a strong taper: only ~28-32% of the strip is covered, so a
card has to be very wide or piled 5-6 layers deep to hide the scalp.  The two
dense strips baked here push the same Fiber Studio hair-lock generator to
~500 fibres with fuller roots/bodies and a softer tip taper, so one card reads
as a solid, shiny lock with embedded strand detail (target coverage 0.55-0.70):

  - ``hair_lock_dense_straight`` — firm lock with a gentle bend (top, hairline,
    under-layer, body locks);
  - ``hair_lock_dense_curl``     — firm S-wavy lock (outer curl locks, face
    framing locks).

Usage (from the repository root):
    python3 studio/make_lock_tile.py --height 3072 --out library/hair
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from fiber_engine.bake import bake_variant  # noqa: E402

DENSE_COLOR = {
    "root": "#24110b",
    "tip": "#75371f",
    "t_pow": 1.15,
    "value_variation": 0.26,
    "hue_variation": 0.06,
}

DENSE_BAKE = {
    "backend": "cycles",
    "supersample": 2,
    "samples": 16,
    "ao_samples": 64,
    "ao_node_samples": 16,
    "ao_dist_h": 0.03,
    "ao_div": 8,
    "ao_blur_px": 2.0,
    "bleed_h": 0.03,
    "data_bleed_h": 0.0015,
    "cutout": [0.1, 0.5],
    "render_scale": 2,
    "min_radius_px": 0.35,
    "z_depth": 0.05,
}

RECIPES = {
    "hair_lock_dense_straight": {
        "schema": "fiber_studio.recipe/1",
        "id": "hair_lock_dense_straight",
        "kind": "hair_lock",
        "family": "hair",
        "label": "Hair · Dense firm lock (card, v0.8)",
        "description": "Dense straight/firm lock strip for lean hair cards (coverage ~0.6).",
        "seed": 811,
        "cell": {"aspect": 0.25, "height": 3072},
        "bake": DENSE_BAKE,
        "shape": {
            "count": 520,
            "x_start": 0.05,
            "x_end": 0.95,
            "density": [[0.0, 0.92], [0.2, 1.0], [0.8, 1.0], [1.0, 0.92]],
            "root_y": 0.012,
            "root_line": [[0.0, 0.0], [1.0, 0.0]],
            "root_jitter_y": 0.008,
            "length": 0.965,
            "length_profile": [[0.0, 0.70], [0.15, 0.90], [0.40, 0.98], [0.65, 1.0], [0.85, 0.94], [1.0, 0.76]],
            "length_random": 0.14,
            "lean_profile": [[0.0, -1.6], [0.5, 0.0], [1.0, 1.6]],
            "lean_jitter_deg": 1.6,
            "curl_deg": 0.0,
            "curl_profile": [[0.0, 0.8], [0.5, 1.0], [1.0, 1.1]],
            "curl_pow": 1.5,
            "curl_random": 0.2,
            "wave_amp": 0.006,
            "wave_cycles": 0.45,
            "wave_phase_base": 0.7,
            "wave_phase_jitter": 0.4,
            "wave_amp_random": 0.30,
            "wave_cycles_random": 0.12,
            "clump_count": 7,
            "clump_strength": 0.44,
            "clump_pow": 1.5,
            "lock_taper": 0.34,
            "lock_taper_pow": 1.8,
            "root_thickness": 0.00235,
            "tip_ratio": 0.33,
            "taper_pow": 1.08,
            "thickness_random": 0.26,
            "root_fade": 0.010,
            "tip_fade": 0.045,
            "opacity": 1.0,
            "depth_spread": 0.32,
            "depth_slope": 0.035,
            "strays": 22,
            "stray_length": 0.86,
            "stray_thickness": 0.5,
            "stray_wave_mul": 1.5,
            "stray_jitter_deg": 3.0,
            "points": 44,
        },
        "color": DENSE_COLOR,
    },
    "hair_lock_dense_curl": {
        "schema": "fiber_studio.recipe/1",
        "id": "hair_lock_dense_curl",
        "kind": "hair_lock",
        "family": "hair",
        "label": "Hair · Dense curved lock (card, v0.8)",
        "description": "Dense S-wavy lock strip for lean hair cards (coverage ~0.6).",
        "seed": 823,
        "cell": {"aspect": 0.25, "height": 3072},
        "bake": DENSE_BAKE,
        "shape": {
            "count": 500,
            "x_start": 0.07,
            "x_end": 0.93,
            "density": [[0.0, 0.92], [0.22, 1.0], [0.78, 1.0], [1.0, 0.92]],
            "root_y": 0.012,
            "root_line": [[0.0, 0.0], [1.0, 0.0]],
            "root_jitter_y": 0.008,
            "length": 0.95,
            "length_profile": [[0.0, 0.64], [0.12, 0.86], [0.35, 0.97], [0.60, 1.0], [0.85, 0.94], [1.0, 0.78]],
            "length_random": 0.12,
            "lean_profile": [[0.0, -2.2], [0.5, 0.0], [1.0, 2.2]],
            "lean_jitter_deg": 1.8,
            "curl_deg": 0.0,
            "curl_profile": [[0.0, 0.8], [0.5, 1.0], [1.0, 1.1]],
            "curl_pow": 1.5,
            "curl_random": 0.2,
            "wave_amp": 0.030,
            "wave_cycles": 1.18,
            "wave_phase_base": 0.7,
            "wave_phase_jitter": 0.42,
            "wave_amp_random": 0.24,
            "wave_cycles_random": 0.08,
            "clump_count": 6,
            "clump_strength": 0.50,
            "clump_pow": 1.5,
            "lock_taper": 0.30,
            "lock_taper_pow": 1.6,
            "root_thickness": 0.00220,
            "tip_ratio": 0.34,
            "taper_pow": 1.08,
            "thickness_random": 0.26,
            "root_fade": 0.010,
            "tip_fade": 0.045,
            "opacity": 1.0,
            "depth_spread": 0.32,
            "depth_slope": 0.035,
            "strays": 20,
            "stray_length": 0.88,
            "stray_thickness": 0.5,
            "stray_wave_mul": 1.35,
            "stray_jitter_deg": 2.6,
            "points": 44,
        },
        "color": DENSE_COLOR,
    },
    "hair_lock_dense_hairline": {
        "schema": "fiber_studio.recipe/1",
        "id": "hair_lock_dense_hairline",
        "kind": "hair_lock",
        "family": "hair",
        "label": "Hair · Dense hairline lock (card, v0.8)",
        "description": "Dense lock strip with a soft, sparse, staggered root edge (hairline / forehead sweeps).",
        "seed": 839,
        "cell": {"aspect": 0.25, "height": 3072},
        "bake": DENSE_BAKE,
        "shape": {
            "count": 430,
            "x_start": 0.015,
            "x_end": 0.985,
            "density": [[0.0, 0.55], [0.2, 0.88], [0.5, 1.0], [0.8, 1.0], [1.0, 0.9]],
            "root_y": 0.010,
            "root_line": [[0.0, 0.0], [1.0, 0.0]],
            "root_jitter_y": 0.014,
            "length": 0.96,
            "length_profile": [[0.0, 0.66], [0.15, 0.88], [0.40, 0.98], [0.65, 1.0], [0.85, 0.93], [1.0, 0.72]],
            "length_random": 0.18,
            "lean_profile": [[0.0, -1.8], [0.5, 0.0], [1.0, 1.8]],
            "lean_jitter_deg": 2.6,
            "curl_deg": 0.0,
            "curl_profile": [[0.0, 0.8], [0.5, 1.0], [1.0, 1.1]],
            "curl_pow": 1.5,
            "curl_random": 0.2,
            "wave_amp": 0.011,
            "wave_cycles": 0.50,
            "wave_phase_base": 0.7,
            "wave_phase_jitter": 0.5,
            "wave_amp_random": 0.35,
            "wave_cycles_random": 0.12,
            "clump_count": 8,
            "clump_strength": 0.40,
            "clump_pow": 1.5,
            "lock_taper": 0.30,
            "lock_taper_pow": 1.8,
            "root_thickness": 0.00225,
            "tip_ratio": 0.34,
            "taper_pow": 1.08,
            "thickness_random": 0.28,
            "root_fade": 0.036,
            "tip_fade": 0.045,
            "opacity": 1.0,
            "depth_spread": 0.32,
            "depth_slope": 0.035,
            "strays": 40,
            "stray_length": 0.76,
            "stray_thickness": 0.45,
            "stray_wave_mul": 1.8,
            "stray_jitter_deg": 5.0,
            "points": 44,
        },
        "color": DENSE_COLOR,
    },
}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bake dense lock card strips with the Fiber Studio hair-lock generator.")
    ap.add_argument("--height", type=int, default=3072, help="strip height px (width = height / 4)")
    ap.add_argument("--out", default=str(TOOL_ROOT / "library" / "hair"))
    ap.add_argument("--only", default="", help="comma separated recipe ids (default: all)")
    args = ap.parse_args(argv)
    ids = [s.strip() for s in args.only.split(",") if s.strip()] or list(RECIPES)
    out_root = Path(args.out)
    for rid in ids:
        recipe = dict(RECIPES[rid])
        cell = dict(recipe["cell"]); cell["height"] = int(args.height); recipe["cell"] = cell
        out = out_root / rid
        t0 = time.time()
        manifest = bake_variant(recipe, out, backend="cycles")
        stats = manifest.get("stats", {})
        print(f"[lock-tile] {rid}: {manifest['stats']['cell_size']} -> {out} "
              f"({time.time() - t0:.1f}s) strands={manifest.get('generation', {}).get('total_strands')} "
              f"coverage={stats.get('coverage_mean', 0):.3f}")


if __name__ == "__main__":
    main()
