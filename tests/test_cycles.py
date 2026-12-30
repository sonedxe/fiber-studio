"""Real render engine tests (Blender/Cycles): normals, AO and coherence.

Usage (from the repository root):  python3 tests/test_cycles.py
Skipped with a notice if Blender is not found.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
if str(TOOL) not in sys.path:
    sys.path.insert(0, str(TOOL))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

from fiber_engine.bake import bake_variant, generate_strands, load_recipe  # noqa: E402
from fiber_engine.raster import render_cell  # noqa: E402
from fiber_engine.render_cycles import find_blender, render_cell_cycles  # noqa: E402


def _grow(mask: np.ndarray, rad: int) -> np.ndarray:
    grown = mask.copy()
    for _ in range(rad):
        g = grown.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                ys, yd = (slice(1, None), slice(None, -1)) if dy > 0 else ((slice(None, -1), slice(1, None)) if dy < 0 else (slice(None), slice(None)))
                xs, xd = (slice(1, None), slice(None, -1)) if dx > 0 else ((slice(None, -1), slice(1, None)) if dx < 0 else (slice(None), slice(None)))
                g[yd, xd] |= grown[ys, xs]
        grown = g
    return grown


def main():
    if find_blender() is None:
        print("test_cycles: Blender not found; test skipped.")
        return
    print("Fiber Studio · Cycles render tests")
    recipe = load_recipe("lash_upper_wispy")
    gen = generate_strands(recipe, aspect=4.0)
    W, H = 1024, 256
    t0 = time.time()
    res = render_cell_cycles(gen, W, H, samples=16, ao_samples=48)
    dt = time.time() - t0
    maps = res["maps"]
    st = res["stats"]
    assert st["backend"] == "cycles"
    assert set(maps.keys()) == {
        "alpha", "color", "color_cutout", "normal", "depth", "flow", "tangent",
        "root", "strand_id", "clump_id", "ao", "specular", "translucency",
    }
    assert maps["normal"].shape == (H, W, 3) and maps["normal"].dtype == np.uint16
    assert st["engine"] == "hair_curves"
    assert st["curves"] == gen.points.shape[0]
    assert st["render_scale"] == 2 and st["render_size"] == [W * 2, H * 2]
    assert st["worker_timings"].get("ao_low_res") == [max(4, round(W / 8)), max(4, round(H / 8))]

    # --- normal: unit length, z>0, neutral background, silhouette matches alpha ---
    a = maps["alpha"]
    cov = a > 128
    assert cov.sum() > 300, int(cov.sum())
    n = maps["normal"].astype(np.float64) / 65535.0 * 2.0 - 1.0
    ln = np.linalg.norm(n, axis=-1)
    assert np.allclose(ln[cov], 1.0, atol=2e-2), (ln[cov].min(), ln[cov].max())
    assert (n[cov, 2] > 0.0).all()
    assert abs(int(maps["normal"][0, 0, 0]) - 32768) <= 1 and maps["normal"][0, 0, 2] > 65000
    grown = _grow(a > 0, int(st["data_bleed_px"]) + 1)
    assert np.allclose(n[~grown], np.array([0.0, 0.0, 1.0]), atol=2e-2), "normal outside the silhouette is not neutral"
    # both lateral orientations present (tube profile)
    assert (n[cov, 0] < -0.1).mean() > 0.02 and (n[cov, 0] > 0.1).mean() > 0.02

    # --- depth: 0.5 in the background, real variation inside ---
    d = maps["depth"].astype(np.float64) / 65535.0
    assert abs(d[0, 0] - 0.5) < 1e-3
    assert d[cov].std() > 0.01 and 0.05 < d[cov].mean() < 0.95

    # --- AO: ray-traced clump-scale occlusion, smooth and without dark speckles ---
    ao = maps["ao"].astype(np.float64) / 255.0
    assert maps["ao"][0, 0] == 255
    assert ao[cov].mean() < 0.995 and ao[cov].mean() > 0.5, ao[cov].mean()
    assert ao[cov].min() < 0.90, ao[cov].min()
    # contrast floor (0.35): no isolated black pixels below it
    assert ao[cov].min() >= 0.34, ao[cov].min()

    # --- flow / root / ids / color ---
    fl = maps["flow"].astype(np.float64) / 255.0
    assert fl[0, 0, 2] > 0.99 and abs(fl[0, 0, 0] - 0.5) < 0.02
    flc = fl[cov]
    v = np.hypot(flc[:, 0] * 2 - 1, flc[:, 1] * 2 - 1)
    assert np.percentile(v, 10) > 0.8, float(np.percentile(v, 10))
    assert maps["root"][0, 0] == 0 and maps["strand_id"][0, 0] == 128 and maps["clump_id"][0, 0] == 128
    assert maps["strand_id"][cov].std() > 5
    col = maps["color"]
    empty = col[..., 3] == 0
    assert col[empty][:, :3].mean() > 10, "background RGB not filled"

    # --- coherence with the fast rasterizer (same geometry) ---
    rr = render_cell(gen, W, H, supersample=2)
    ar = rr["maps"]["alpha"].astype(np.float64) / 255.0
    corr = float(np.corrcoef(a.astype(np.float64).ravel(), ar.ravel())[0, 1])
    assert corr > 0.9, corr
    cc = col.astype(np.float64) / 255.0
    cr = rr["maps"]["color"].astype(np.float64) / 255.0
    msk = (a > 50) & (rr["maps"]["alpha"] > 50)
    diff_col = float(np.abs(cc[..., :3] - cr[..., :3])[msk].mean())
    assert diff_col < 0.08, diff_col

    # --- determinismo ---
    res2 = render_cell_cycles(gen, W, H, samples=16, ao_samples=48)
    for k in ("normal", "alpha", "color", "depth", "flow", "strand_id", "specular"):
        assert np.array_equal(maps[k], res2["maps"][k]), f"not deterministic: {k}"
    ao_diff = float(np.abs(maps["ao"].astype(np.float64) - res2["maps"]["ao"].astype(np.float64)).max())
    assert ao_diff <= 1.0, f"AO not deterministic: {ao_diff}"

    # --- end-to-end bake with the default backend (cycles) ---
    with tempfile.TemporaryDirectory() as td:
        m = bake_variant(recipe, Path(td) / "out", cell_h=160, write_previews=False)
        assert m["backend"] == "cycles" and m["stats"]["backend"] == "cycles"
        assert (Path(td) / "out" / f"{recipe['id']}_normal.png").exists()
        assert "cycles" in m["maps"]["normal"]["description"].lower()

    print(f"  cycles OK ({dt:.1f}s for {W}x{H} with render {W*2}x{H*2}; alpha corr vs raster={corr:.3f}; color diff={diff_col:.3f})")
    print("CYCLES TEST OK")


if __name__ == "__main__":
    main()
