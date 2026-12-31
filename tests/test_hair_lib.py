"""Hair Library 0.7.1 (experimental) tests (numpy only, no Blender).

Run from the repository root:
    python3 tests/test_hair_lib.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "studio" / "hair_lab")):
    if p not in sys.path:
        sys.path.insert(0, p)

from studio.hair_lib import lib_core as L  # noqa: E402


def test_lock_shapes_are_distinct_and_deterministic():
    cards = {k: L.lock_card(k) for k in ("c", "s", "spiral")}
    for k, c in cards.items():
        assert c["guide"].shape[1] == 3 and len(c["guide"]) == c["params"]["rows"]
        assert np.isfinite(c["guide"]).all()
        assert np.linalg.norm(c["guide"][0]) < 0.01                 # root at (or within a few mm of) the origin
        assert c["guide"][-1, 2] < -0.3                             # hangs toward -Z
        rib = c["ribbon"]
        assert rib["verts"].shape == (c["params"]["rows"] * 5, 3)
        assert len(rib["faces"]) == (c["params"]["rows"] - 1) * 4
    # deterministic
    again = L.lock_card("spiral")
    assert np.array_equal(again["guide"], cards["spiral"]["guide"])
    # silhouettes: C = single bulge, S = alternating bulge, spiral = 3D (varies in Y)
    for k in ("c", "s", "spiral"):
        P = cards[k]["guide"]
        print(f"[lock] {k:6s} x-span {P[:, 0].min():+.3f}..{P[:, 0].max():+.3f}  y-span {P[:, 1].min():+.3f}..{P[:, 1].max():+.3f}")
    xc = cards["c"]["guide"][:, 0]
    xs = cards["s"]["guide"][:, 0]
    xp = cards["spiral"]["guide"][:, 0]
    yp = cards["spiral"]["guide"][:, 1]
    # C: one sign change of the lateral velocity-less symmetric bulge (x>=0, back to 0 at both ends)
    assert xc.min() > -1e-6 and xc.max() > 0.08 and abs(xc[-1]) < 0.03
    # S: both sides used
    assert xs.min() < -0.04 and xs.max() > 0.04
    # spiral: lateral oscillation count >= 2 and real depth variation
    sign_changes = int(np.sum(np.diff(np.sign(xp)) != 0))
    assert sign_changes >= 3
    assert (yp.max() - yp.min()) > 0.03
    # all shapes share the same width profile / taper parameterisation
    for k in ("c", "s", "spiral"):
        c = cards[k]
        hw = c["halfw"]
        assert hw[-1] < hw[len(hw) // 2] * 0.5      # pointed tip
        assert hw[0] < hw[len(hw) // 3]             # narrow root
    # parameter edit changes geometry (length/width/curl)
    base = L.lock_card("c")
    mod = L.lock_card("c", length=0.5, width=0.10, curl=0.08)
    assert mod["guide"][-1, 2] > base["guide"][-1, 2]   # shorter -> tip not as low
    assert mod["halfw"].max() > base["halfw"].max()
    assert np.abs(mod["guide"][:, 0]).max() < np.abs(base["guide"][:, 0]).max()


def test_braid_is_a_real_three_strand_plait():
    axis = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, -0.15], [0.0, 0.0, -0.30], [0.0, 0.0, -0.45], [0.02, 0.0, -0.56]])
    res = L.braid_strands(axis, n_hint=(0.0, -1.0, 0.0), row_spacing=0.0075)
    A, T, N, B = res["axis"]["A"], res["axis"]["T"], res["axis"]["N"], res["axis"]["B"]
    assert len(res["strands"]) == 3
    ys, zs = [], []
    for st in res["strands"]:
        C = st["C"]
        ys.append(np.sum((C - A) * B, axis=1))
        zs.append(np.sum((C - A) * N, axis=1))
        assert len(C) == res["axis"]["rows"]
        assert np.isfinite(C).all()
    ys = np.array(ys); zs = np.array(zs)
    # lanes: each strand zig-zags across the braid (lane spacing 0.0122) -> reaches both sides in the middle
    for k in range(3):
        mid = slice(len(ys[k]) // 6, -len(ys[k]) // 6)
        assert ys[k][mid].max() > 0.008 and ys[k][mid].min() < -0.008, f"strand {k} does not zig-zag"
    # over/under alternation: at lane crossings the top strand rotates through all 3 strands, never the same twice in a row
    tops = []
    for r in range(len(ys[0])):
        close = False
        for i in range(3):
            for j in range(i + 1, 3):
                if abs(ys[i][r] - ys[j][r]) < 0.0025:
                    close = True
        if close:
            t = int(np.argmax(zs[:, r]))
            if not tops or tops[-1] != t:
                tops.append(t)
    assert len(tops) >= 5, f"too few crossings detected: {tops}"
    assert all(tops[i] != tops[i + 1] for i in range(len(tops) - 1)), tops
    assert set(tops) == {0, 1, 2}, "the over strand must rotate through all three strands"
    # at crossings, the over strand is clearly above the under strand (depth separation)
    sep = []
    for r in range(len(ys[0])):
        for i in range(3):
            for j in range(i + 1, 3):
                if abs(ys[i][r] - ys[j][r]) < 0.0025:
                    sep.append(abs(zs[i][r] - zs[j][r]))
    assert min(sep) > 0.3 * res["params"]["depth"], min(sep)
    # ends narrow (hideable) while the middle keeps full width
    st0 = res["strands"][0]
    assert st0["halfw"][0] < st0["halfw"][len(st0["halfw"]) // 2] * 0.6
    assert st0["halfw"][-1] < st0["halfw"][len(st0["halfw"]) // 2] * 0.6


def test_braid_scales_with_length_and_orientation():
    # longer axis -> more rows, same crossing density per unit length; tilted/rotated axis works
    short = np.array([[0, 0, 0], [0, 0, -0.30]])
    long_ = np.array([[0, 0, 0], [0, 0, -0.30], [0, 0, -0.60]])
    r1 = L.braid_strands(short, n_hint=(0, -1, 0))
    r2 = L.braid_strands(long_, n_hint=(0, -1, 0))
    assert r2["axis"]["rows"] > r1["axis"]["rows"] * 1.6
    # density: rows per unit length ~ equal
    d1 = r1["axis"]["rows"] / r1["axis"]["L"]
    d2 = r2["axis"]["rows"] / r2["axis"]["L"]
    assert abs(d1 - d2) / d1 < 0.12
    # rotated axis (pointing along +X, hint +Z): frames remain orthonormal and strands stay valid
    rot = np.array([[0, 0, 0], [0.2, 0.0, 0.05], [0.4, 0.0, 0.0]])
    r3 = L.braid_strands(rot, n_hint=(0, 0, 1))
    for st in r3["strands"]:
        assert np.isfinite(st["C"]).all()
        Tk = st["T"]
        assert np.allclose(np.linalg.norm(Tk, axis=1), 1.0, atol=1e-4)
    # width scales with the parameter (no UV/stretch assumption here, geometry only)
    wide = L.braid_strands(short, n_hint=(0, -1, 0), width=0.04)
    assert wide["strands"][0]["halfw"][len(wide["strands"][0]["halfw"]) // 2] > r1["strands"][0]["halfw"][len(r1["strands"][0]["halfw"]) // 2] * 1.4


def test_hairline_v2_strandset():
    ss = L.hairline_strandset_v2(1.9, seed=2001, n_main=300, n_baby=90, n_edge=45, n_clumps=10)
    ss2 = L.hairline_strandset_v2(1.9, seed=2001, n_main=300, n_baby=90, n_edge=45, n_clumps=10)
    assert np.array_equal(ss.points, ss2.points)
    assert ss.points.shape[0] == 300 + 90 + 45
    assert ss.points[..., 0].min() >= 0 and ss.points[..., 0].max() <= 1.9 + 1e-5
    assert ss.points[..., 1].max() <= 1.0 + 1e-5
    # clump centres are irregular (not an even linspace): their ids exist in metadata
    assert len(ss.meta["clump_ids"]) == 10 and len(set(ss.meta["clump_ids"])) == 10
    # crossings: sparse at the root edge, dense mid, sparse at the staggered tip band
    def crossings(y):
        lo = ss.points[:, :, 1].min(axis=1); hi = ss.points[:, :, 1].max(axis=1)
        return int(np.sum((lo < y) & (hi > y)))
    c_low, c_mid, c_high = crossings(0.06), crossings(0.5), crossings(0.93)
    assert c_mid > c_low and c_mid > c_high, (c_low, c_mid, c_high)


def test_spec_atlas_layout():
    spec = L.load_spec()
    cells = spec["atlas"]["cells"]
    AW, AH = spec["atlas"]["size"]
    rects = {cid: tuple(c["rect"]) for cid, c in cells.items()}
    for cid, (x, y, w, h) in rects.items():
        c = cells[cid]
        assert abs(w / float(h) - c["aspect"]) / c["aspect"] < 0.01, cid
        assert 0 <= x and 0 <= y and x + w <= AW and y + h <= AH, cid
    ids = list(rects)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a = rects[ids[i]]; b = rects[ids[j]]
            overlap = a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
            assert not overlap, (ids[i], ids[j])
    # materials separate albedo from lighting
    for pid in ("card_v09", "v11", "mahogany_v1"):
        m = spec["materials"][pid]
        assert "albedo" in m and "lighting" in m
        assert len(m["albedo"]["channel_tint"]) == 3
        for k in ("rough_min", "rough_max", "coat", "spec_level", "anisotropy", "normal_strength"):
            assert k in m["lighting"], (pid, k)
    # library lock cells in the layout file agree with the spec
    layout_path = L.ATLAS_DIR / "atlas_layout.json"
    if layout_path.exists():
        import json
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        for cid, (x, y, w, h) in rects.items():
            assert layout["cells"][cid]["rect"] == [x, y, w, h], cid


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"[test] ok {fn.__name__}")
    print(f"[test] {len(fns)} tests passed")
