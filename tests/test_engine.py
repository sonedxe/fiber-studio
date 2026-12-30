"""Fiber Studio engine sanity tests (no external dependencies).

Run from the repository root:
    python3 tests/test_engine.py
"""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fiber_engine.bake import bake_atlas, bake_variant, generate_strands, load_recipe, tool_root  # noqa: E402
from fiber_engine.lashes import generate_lash_strands  # noqa: E402
from fiber_engine.pngio import PNG_SIG, read_png_header, write_png  # noqa: E402
from fiber_engine.raster import render_cell  # noqa: E402


def read_png_ours(path):
    """Decode PNGs written by our writer (filter 0, not interlaced)."""
    data = Path(path).read_bytes()
    assert data[:8] == PNG_SIG
    pos = 8
    idat = b""
    w = h = bd = ct = 0
    while pos < len(data):
        (ln,) = struct.unpack(">I", data[pos : pos + 4])
        tag = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bd, ct, _, _, _ = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            idat += body
    raw = zlib.decompress(idat)
    ch = {0: 1, 2: 3, 4: 2, 6: 4}[ct]
    item = bd // 8
    stride = w * ch * item
    out = np.zeros((h, w * ch), dtype=np.uint8 if bd == 8 else np.uint16)
    for y in range(h):
        row = raw[y * (stride + 1) : (y + 1) * (stride + 1)]
        assert row[0] == 0, "unexpected PNG filter"
        payload = row[1:]
        if bd == 8:
            out[y] = np.frombuffer(payload, dtype=np.uint8)
        else:
            out[y] = np.frombuffer(payload, dtype=">u2").astype(np.uint16)
    out = out.reshape(h, w, ch)
    if ch == 1:
        out = out[..., 0]
    return out


def test_png_io(tmp: Path):
    a = (np.random.default_rng(0).random((7, 5, 4)) * 255).astype(np.uint8)
    write_png(tmp / "a.png", a)
    hdr = read_png_header(tmp / "a.png")
    assert (hdr["width"], hdr["height"], hdr["bit_depth"], hdr["channels"]) == (5, 7, 8, 4)
    assert np.array_equal(a, read_png_ours(tmp / "a.png")), "uint8 RGBA roundtrip"

    c = (np.random.default_rng(1).random((4, 6, 3)) * 65535).astype(np.uint16)
    write_png(tmp / "c.png", c)
    hdr = read_png_header(tmp / "c.png")
    assert (hdr["bit_depth"], hdr["channels"]) == (16, 3)
    assert np.array_equal(c, read_png_ours(tmp / "c.png")), "uint16 RGB roundtrip"

    g = (np.random.default_rng(2).random((5, 5)) * 65535).astype(np.uint16)
    write_png(tmp / "g.png", g)
    hdr = read_png_header(tmp / "g.png")
    assert (hdr["bit_depth"], hdr["channels"]) == (16, 1)
    assert np.array_equal(g, read_png_ours(tmp / "g.png")), "uint16 gray roundtrip"
    print("  png_io OK")


def test_render_small():
    recipe = load_recipe("lash_upper_natural")
    gen = generate_lash_strands(recipe, aspect=4.0)
    assert gen.points.shape[0] == gen.radius.shape[0] == gen.alpha_prof.shape[0]
    assert np.isfinite(gen.points).all() and (gen.radius > 0).all()
    res = render_cell(gen, 512, 128, supersample=2, bleed_h=0.035)
    maps = res["maps"]
    st = res["stats"]
    assert 0.02 < st["coverage_mean"] < 0.5, st
    assert st["coverage_max"] > 0.9, st
    assert maps["color"].shape == (128, 512, 4) and maps["color"].dtype == np.uint8
    assert maps["normal"].shape == (128, 512, 3) and maps["normal"].dtype == np.uint16
    assert maps["depth"].shape == (128, 512) and maps["depth"].dtype == np.uint16
    a = maps["alpha"]
    assert a[0, :].max() == 0, "top row has alpha"
    assert a[:, 0].max() == 0 and a[:, -1].max() == 0, "side columns have alpha"
    cov = a > 8
    assert cov.sum() > 500
    # normal: unit vectors, z>0, neutral background
    n = maps["normal"].astype(np.float64) / 65535.0 * 2.0 - 1.0
    ln = np.linalg.norm(n, axis=-1)
    assert np.allclose(ln[cov], 1.0, atol=2e-2), (ln[cov].min(), ln[cov].max())
    assert (n[cov, 2] > 0.0).all()
    assert abs(maps["normal"][0, 0, 0] - 32768) <= 1 and maps["normal"][0, 0, 2] > 65000
    # normal: across a wide strand nx,ny ~ 0 at the centre and |nx| grows at the edges (tube profile)
    nx = np.abs(n[cov, 0])
    assert np.percentile(nx, 50) < np.percentile(nx, 95)
    # depth background = 0.5
    assert abs(int(maps["depth"][0, 0]) - 32768) <= 1
    # flow: neutral background; inside, B = 1
    fl = maps["flow"].astype(np.float64) / 255.0
    assert abs(fl[0, 0, 0] - 0.5) < 0.01 and fl[0, 0, 2] > 0.99
    # color: RGB under alpha 0 is still coloured (dilated/filled, not black)
    empty = maps["color"][..., 3] == 0
    assert maps["color"][empty][:, :3].mean() > 10, "background RGB not filled"
    assert maps["strand_id"][cov].std() > 5
    assert maps["ao"][cov].min() < 245
    # normal: outside the silhouette (+ short data margin) must be neutral, not dilated 18 px
    m = a > 4
    rad = int(st.get("data_bleed_px", 3)) + 2
    grown = m.copy()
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
    assert np.allclose(n[~grown], np.array([0.0, 0.0, 1.0]), atol=2e-2), "normal outside margin is not neutral"
    assert np.allclose(fl[~grown][:, 0], 0.5, atol=2e-2) and np.allclose(fl[~grown][:, 1], 0.5, atol=2e-2)
    cut = maps["color_cutout"][..., 3]
    semi = (a >= 128) & (a < 255)
    assert semi.sum() > 20 and (cut[semi] >= a[semi]).mean() > 0.99
    core = a == 255
    assert core.sum() > 200 and (cut[core] == 255).all()
    print(f"  render_small OK (cov={st['coverage_mean']:.3f}, max={st['coverage_max']:.2f}, strands={gen.meta['total_strands']})")
    return gen, res


def test_seed_sweep():
    import copy

    for pid, aspect in (("lash_upper_natural", 4.0), ("lash_lower_natural", 2.0), ("brow_natural", 4.0), ("hair_lock_straight", 0.25)):
        base = load_recipe(pid)
        for seed in range(0, 12):
            r = copy.deepcopy(base)
            r["seed"] = seed
            gen = generate_strands(r, aspect=aspect)
            p = gen.points
            assert np.isfinite(p).all()
            assert p[..., 0].min() >= -1e-5 and p[..., 0].max() <= aspect + 1e-5, (pid, seed, p[..., 0].min(), p[..., 0].max())
            assert p[..., 1].min() >= -1e-5 and p[..., 1].max() <= 1.0 + 1e-5, (pid, seed, p[..., 1].min(), p[..., 1].max())
            assert p[..., 2].min() >= 0.0 and p[..., 2].max() <= 1.0
    print("  seed_sweep OK")


def test_brows_and_hair():
    # brows
    recipe = load_recipe("brow_natural")
    gen = generate_strands(recipe, aspect=4.0)
    assert gen.kind == "brow" and gen.points.shape[0] > 600
    res = render_cell(gen, 512, 128, supersample=1, bleed_h=0.035)
    st = res["stats"]
    assert 0.02 < st["coverage_mean"] < 0.6, st
    assert st["coverage_max"] > 0.8
    a = res["maps"]["alpha"]
    assert a[0, :].max() == 0 and a[:, 0].max() == 0 and a[:, -1].max() == 0
    cov = a > 8
    n = res["maps"]["normal"].astype(np.float64) / 65535.0 * 2.0 - 1.0
    assert np.allclose(np.linalg.norm(n, axis=-1)[cov], 1.0, atol=2e-2)

    # hair
    for pid in ("hair_lock_straight", "hair_lock_wavy", "hair_wisps", "hair_baby"):
        r = load_recipe(pid)
        g = generate_strands(r, aspect=0.25)
        assert g.kind == "hair_lock"
        assert g.meta["clipped_by_bounds"] == 0, (pid, g.meta)
        out = render_cell(g, 64, 256, supersample=1, bleed_h=0.03)
        st = out["stats"]
        assert 0.02 < st["coverage_mean"] < 0.92, (pid, st)
        a = out["maps"]["alpha"]
        assert a[0, :].max() == 0 and a[:, 0].max() == 0 and a[:, -1].max() == 0, pid
    print("  brows_and_hair OK")


def test_selected_maps(tmp: Path):
    r = load_recipe("lash_upper_wispy")
    out = tmp / "sel"
    m = bake_variant(r, out, cell_h=128, ss=1, selected_maps=["alpha", "normal"], backend="raster")
    assert set(m["maps"].keys()) == {"alpha", "normal"}
    assert (out / "lash_upper_wispy_alpha.png").exists()
    assert (out / "lash_upper_wispy_normal.png").exists()
    assert not (out / "lash_upper_wispy_color.png").exists()
    assert not (out / "lash_upper_wispy_ao.png").exists()
    assert (out / "preview_maps.png").exists()
    assert not (out / "preview.png").exists()
    # rebaking with another set cleans stale PNGs
    m2 = bake_variant(r, out, cell_h=128, ss=1, selected_maps=["alpha", "depth"], backend="raster")
    assert set(m2["maps"].keys()) == {"alpha", "depth"}
    assert not (out / "lash_upper_wispy_normal.png").exists()
    print("  selected_maps OK")


def test_determinism(tmp: Path):
    r1 = load_recipe("lash_upper_wispy")
    r2 = load_recipe("lash_upper_wispy")
    m1 = bake_variant(r1, tmp / "v1", cell_h=160, ss=2, backend="raster")
    m2 = bake_variant(r2, tmp / "v2", cell_h=160, ss=2, backend="raster")
    for suffix in ("alpha", "color", "normal"):
        b1 = (tmp / "v1" / f"{r1['id']}_{suffix}.png").read_bytes()
        b2 = (tmp / "v2" / f"{r2['id']}_{suffix}.png").read_bytes()
        assert b1 == b2, f"not deterministic: {suffix}"
    assert [m1["stats"]["coverage_mean"], m1["stats"]["coverage_max"]] == [m2["stats"]["coverage_mean"], m2["stats"]["coverage_max"]]
    assert (tmp / "v1" / "manifest.json").exists()
    print("  determinism OK")


def test_atlas(tmp: Path):
    spec = tool_root() / "presets" / "atlases" / "lashes_atlas_2k.json"
    out = bake_atlas(spec, tmp / "lib", scale=0.25, ss=1, backend="raster")
    m = out["manifest"]
    lay = out["layout"]
    W, H = m["resolution"]
    assert (W, H) == (512, 512)
    assert len(lay["cells"]) == 5
    rects = [c["rect_px"] for c in lay["cells"]]
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            ax, ay, aw, ah = rects[i]
            bx, by, bw, bh = rects[j]
            overlap = not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)
            assert not overlap, f"overlapping cells: {rects[i]} and {rects[j]}"
    assert sum(r[2] * r[3] for r in rects) == W * H
    for c in lay["cells"]:
        u0, v0, u1, v1 = c["uv"]
        assert 0 <= u0 < u1 <= 1 and 0 <= v0 < v1 <= 1
    for suffix in ("color", "color_cutout", "alpha", "normal", "depth", "flow", "root", "strand_id", "clump_id", "ao", "specular", "translucency", "tangent"):
        p = Path(out["out_dir"]) / f"{m['name']}_{suffix}.png"
        hdr = read_png_header(p)
        assert (hdr["width"], hdr["height"]) == (512, 512), (suffix, hdr)
    assert read_png_header(Path(out["out_dir"]) / f"{m['name']}_normal.png")["bit_depth"] == 16
    assert read_png_header(Path(out["out_dir"]) / f"{m['name']}_color.png")["channels"] == 4
    col = read_png_ours(Path(out["out_dir"]) / f"{m['name']}_alpha.png")
    assert col[0:128].max() > 100 and col[128:256].max() > 100
    assert (Path(out["out_dir"]) / f"{m['name']}_preview.png").exists()
    # atlas with reduced map selection
    out2 = bake_atlas(spec, tmp / "lib2", scale=0.25, ss=1, name_override="mini", selected_maps=["alpha", "normal"], backend="raster")
    assert set(out2["manifest"]["maps"].keys()) == {"alpha", "normal"}
    files = {p.name for p in Path(out2["out_dir"]).glob("mini_*.png")}
    assert "mini_alpha.png" in files and "mini_normal.png" in files and "mini_color.png" not in files
    print(f"  atlas OK ({m['name']} {W}x{H}, {len(rects)} cells)")


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        print("Fiber Studio · tests")
        test_png_io(tmp)
        test_render_small()
        test_seed_sweep()
        test_brows_and_hair()
        test_selected_maps(tmp)
        test_determinism(tmp)
        test_atlas(tmp)
        print("ALL OK")


if __name__ == "__main__":
    main()
