"""Hair Lab core tests (numpy only, no Blender).

Run from the repository root:
    python3 tests/test_hair_lab.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.hair_lab import core  # noqa: E402


def test_guide_frames_and_ribbon():
    ctrl = [[0.0, 0.0, 0.0], [0.0, 0.0, -0.30], [0.12, 0.0, -0.55], [0.02, 0.0, -0.80]]
    curve = core.catmull_rom(ctrl, n_per_seg=12)
    assert curve.shape[1] == 3 and len(curve) > 20
    P = core.resample(curve, 24)
    assert len(P) == 24
    # resample should be roughly even in arc length
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    assert seg.max() / max(seg.min(), 1e-9) < 1.35
    T, N, B = core.frames(P, (0.6, -0.8, 0.0))
    for i in (0, 11, 23):
        assert abs(np.linalg.norm(T[i]) - 1.0) < 1e-6
        assert abs(np.linalg.norm(N[i]) - 1.0) < 1e-6
        assert abs(np.linalg.norm(B[i]) - 1.0) < 1e-6
        assert abs(float(np.dot(T[i], N[i]))) < 1e-6
        assert abs(float(np.dot(T[i], B[i]))) < 1e-6
    # ribbon: R x C grid, quads, arc profile: centre ahead of edges
    rows, cols = 24, 5
    hw = np.full(rows, 0.04)
    rib = core.ribbon(P, T, N, B, hw, hw * 0.6, cols=cols, profile_name="arc")
    assert rib["verts"].shape == (rows * cols, 3)
    assert len(rib["faces"]) == (rows - 1) * (cols - 1)
    g = rib["grid"]
    centre_off = np.sum((g[:, 2, :] - P) * N, axis=1)
    edge_off = np.sum((g[:, 0, :] - P) * N, axis=1)
    assert float(centre_off.min()) > 0.02          # rounded centre pushes forward
    assert float(edge_off.max()) < 0.002           # edges tuck behind the guide line
    # lateral span equals 2*halfwidth
    span = np.linalg.norm(g[5, 4, :] - g[5, 0, :])
    assert abs(span - 0.08) < 1e-6


def test_atlas_uv_mapping():
    rect = (570, 8, 1216, 640)
    AS = (2048, 2048)
    u, v = core.atlas_uv(rect, 0.0, 0.0, AS)   # root-left -> bottom-left of rect in image space
    assert abs(u - 570 / 2048) < 1e-9
    assert abs(v - (1.0 - (8 + 640) / 2048)) < 1e-9
    u1, v1 = core.atlas_uv(rect, 1.0, 1.0, AS)
    assert abs(u1 - (570 + 1216) / 2048) < 1e-9
    assert abs(v1 - (1.0 - 8 / 2048)) < 1e-9
    us = np.linspace(-1, 1, 5)
    vs = np.linspace(0, 1, 7)
    uv = core.grid_uvs(us, vs, rect, AS, flip_u=True, uu_crop=(0.1, 0.9), vv_crop=(0.05, 0.95))
    assert uv.shape == (35, 2)
    assert uv[:, 0].min() >= 570 / 2048 and uv[:, 0].max() <= (570 + 1216) / 2048
    assert uv[:, 1].min() >= 1 - (8 + 640) / 2048 - 1e-9 and uv[:, 1].max() <= 1 - 8 / 2048 + 1e-9


def test_band_coverage_gradient():
    a = np.zeros((80, 16), dtype=np.float32)
    for i in range(80):  # top-down image: bottom rows = root (sparse), top rows = dense
        frac = (79 - i) / 79.0
        a[i, : int(round(frac * 16))] = 1.0
    bands = core.band_coverage(a * 255.0, bands=4, threshold=0.38)
    assert bands[0] < bands[-1]
    assert bands == sorted(bands)


def test_hairline_strandset_structure_and_determinism():
    asc = np.deg2rad(76.5)
    ss = core.hairline_strandset(1.9, seed=1001, n_main=180, n_baby=70, n_edge=30, n_clumps=6)
    ss2 = core.hairline_strandset(1.9, seed=1001, n_main=180, n_baby=70, n_edge=30, n_clumps=6)
    assert np.array_equal(ss.points, ss2.points)
    n = ss.points.shape[0]
    assert n == 180 + 70 + 30
    assert ss.points.shape[1:] == (30, 3)
    assert abs(ss.aspect - 1.9) < 1e-9
    assert ss.points[..., 0].min() >= 0.0 and ss.points[..., 0].max() <= 1.9 + 1e-5
    assert ss.points[..., 1].min() >= 0.0 and ss.points[..., 1].max() <= 1.0 + 1e-5
    assert np.all(ss.radius > 0) and np.all((ss.alpha_prof >= 0) & (ss.alpha_prof <= 1))
    # crossings at three heights: fewer strands at the root edge and at the tip than mid-body
    def crossings(y):
        lo = ss.points[:, :, 1].min(axis=1)
        hi = ss.points[:, :, 1].max(axis=1)
        return int(np.sum((lo < y) & (hi > y)))
    c_low, c_mid, c_high = crossings(0.06), crossings(0.5), crossings(0.95)
    assert c_mid > c_low and c_mid > c_high
    assert asc > 0


def test_lock_strandset_cell_bounds():
    a = 184 / 1536.0
    ss = core.lock_strandset(9001, a, count=120, strays=8, wave_amp=0.008)
    assert ss.points.shape[0] == 128
    assert abs(ss.aspect - a) < 1e-9
    assert ss.points[..., 0].min() >= 0.0 and ss.points[..., 0].max() <= a + 1e-4
    # the locks generator lets thin wave dips a hair below the root line and tips to ~0.993
    assert ss.points[..., 1].min() >= -0.03 and ss.points[..., 1].max() <= 1.0 + 1e-4


def test_spec_atlas_layout_valid():
    spec = core.load_spec()
    cells = spec["atlas"]["cells"]
    AW, AH = spec["atlas"]["size"]
    rects = {}
    for cid, c in cells.items():
        x, y, w, h = c["rect"]
        assert abs(w / float(h) - c["aspect"]) / c["aspect"] < 0.01, cid
        assert 0 <= x and 0 <= y and x + w <= AW and y + h <= AH, cid
        rects[cid] = (x, y, w, h)
    ids = list(rects)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            ax, ay, aw, ah = rects[ids[i]]
            bx, by, bw, bh = rects[ids[j]]
            overlap = ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah
            assert not overlap, (ids[i], ids[j])
    # optional: baked layout must agree with the spec
    layout_path = core.REVIEW_DIR / "atlas" / "atlas_layout.json"
    if layout_path.exists():
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        for cid, (x, y, w, h) in rects.items():
            assert layout["cells"][cid]["rect"] == [x, y, w, h], cid


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"[test] ok {fn.__name__}")
    print(f"[test] {len(fns)} tests passed")
