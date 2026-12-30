"""Fiber Studio CLI.

Usage (from the repository root):
    python3 -m fiber_engine.cli list-presets
    python3 -m fiber_engine.cli bake lash_upper_natural --height 512
    python3 -m fiber_engine.cli bake-all --mode all --maps color,alpha,normal
    python3 -m fiber_engine.cli bake-atlas lashes_atlas_2k
    python3 -m fiber_engine.cli build-all
    python3 -m fiber_engine.cli previews
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fiber_engine.bake import (  # noqa: E402
    DEFAULT_BASIC_MAPS,
    MAP_SPECS,
    SUFFIX_ORDER,
    bake_atlas,
    bake_variant,
    find_preset,
    kind_folder,
    load_recipe,
    tool_root,
)

FOLDERS = ("lashes", "brows", "hair")
FAMILY_FOLDER_TO_MODE = {"lashes": "lashes", "brows": "brows", "hair": "hair"}


def _maps_from_arg(s):
    if not s:
        return None
    if s == "basic":
        return list(DEFAULT_BASIC_MAPS)
    if s == "all":
        return list(SUFFIX_ORDER)
    names = [x.strip() for x in s.split(",") if x.strip()]
    bad = [n for n in names if n not in MAP_SPECS]
    if bad:
        raise SystemExit(f"Unknown maps: {bad}. Valid: {', '.join(SUFFIX_ORDER)}")
    return names


def cmd_list(args):
    root = tool_root() / "presets"
    for folder in ("lashes", "brows", "hair", "atlases"):
        d = root / folder
        if d.exists():
            for p in sorted(d.glob("*.json")):
                data = json.loads(p.read_text(encoding="utf-8"))
                if data.get("schema", "").endswith("atlas/1"):
                    print(f"[atlas] {data.get('name'):22s} {data.get('label', '')}  res={data.get('resolution')} cells={len(data.get('cells', []))}")
                else:
                    print(f"[{folder:7s}] {data.get('id'):22s} {data.get('label', '')}")


def cmd_bake(args):
    recipe = load_recipe(args.preset, presets_dir=args.presets_dir)
    folder = kind_folder(recipe.get("kind", ""))
    out = Path(args.out) if args.out else tool_root() / "library" / folder / recipe["id"]
    t0 = time.time()
    manifest = bake_variant(
        recipe, out, cell_h=args.height, ss=args.ss, bleed_h=args.bleed,
        write_previews=not args.no_previews, selected_maps=_maps_from_arg(args.maps),
        backend=args.backend,
    )
    st = manifest["stats"]
    print(f"[ok] {manifest['id']} -> {out}  ({time.time() - t0:.1f}s)  engine={st.get('backend', manifest.get('backend'))}")
    print(f"     cell={st['cell_size']} {st.get('samples', st.get('supersample', '?'))} bleed={st['bleed_px']}px cov={st['coverage_mean']:.3f} max={st['coverage_max']:.2f} maps={len(manifest['maps'])}")
    print(f"     strands: {manifest['generation']}")


def cmd_bake_all(args):
    presets_dir = Path(args.presets_dir) if args.presets_dir else tool_root() / "presets"
    lib = Path(args.library) if args.library else tool_root() / "library"
    folders = FOLDERS if args.mode == "all" else (args.mode,)
    only = set(args.only.split(",")) if args.only else None
    total = 0
    for folder in folders:
        d = presets_dir / folder
        if not d.exists():
            continue
        for p in sorted(d.glob("*.json")):
            recipe = json.loads(p.read_text(encoding="utf-8"))
            rid = recipe.get("id", p.stem)
            if only and rid not in only:
                continue
            out = lib / folder / rid
            t0 = time.time()
            m = bake_variant(recipe, out, cell_h=args.height, ss=args.ss, write_previews=True,
                             selected_maps=_maps_from_arg(args.maps), backend=args.backend)
            st = m["stats"]
            g = m["generation"]
            extra = g.get("total_strands", g.get("count_hairs", "?"))
            print(f"[ok] {rid:22s} {st['cell_size'][0]}x{st['cell_size'][1]} {time.time() - t0:5.1f}s cov={st['coverage_mean']:.3f} max={st['coverage_max']:.2f} strands={extra} clip={g.get('clipped_by_bounds', 0)}")
            total += 1
    print(f"Variants baked: {total}")


def _bake_atlas_ns(atlas, args, name=None):
    ns = argparse.Namespace(atlas=atlas, scale=args.atlas_scale, ss=args.ss, name=name,
                            library=args.library, presets_dir=args.presets_dir, maps=args.maps,
                            backend=getattr(args, "backend", None))
    cmd_bake_atlas(ns)


def cmd_bake_atlas(args):
    p = Path(args.atlas)
    if not p.exists():
        p = find_preset(args.atlas, presets_dir=Path(args.presets_dir) if args.presets_dir else None)
    lib = Path(args.library) if args.library else tool_root() / "library"
    t0 = time.time()
    res = bake_atlas(p, lib, scale=args.scale, ss=args.ss, name_override=args.name,
                     presets_dir=Path(args.presets_dir) if args.presets_dir else None,
                     selected_maps=_maps_from_arg(args.maps), backend=args.backend)
    m = res["manifest"]
    print(f"[ok] atlas {m['name']} {m['resolution'][0]}x{m['resolution'][1]} -> {res['out_dir']}  ({time.time() - t0:.1f}s) maps={len(m['maps'])}")
    for c in m["cells"]:
        print(f"     cell {c['recipe']:22s} rect={c['rect_px']} uv={c['uv']}")


def cmd_previews(args):
    """Regenerate the 256 px preview cache (library/.cache/preview/<id>)."""
    presets_dir = Path(args.presets_dir) if args.presets_dir else tool_root() / "presets"
    lib = Path(args.library) if args.library else tool_root() / "library"
    folders = FOLDERS if args.mode == "all" else (args.mode,)
    t0 = time.time()
    n = 0
    for folder in folders:
        d = presets_dir / folder
        if not d.exists():
            continue
        for p in sorted(d.glob("*.json")):
            rid = json.loads(p.read_text(encoding="utf-8"))["id"]
            r = load_recipe(rid, presets_dir=presets_dir)
            r.setdefault("bake", {})["supersample"] = 1
            bake_variant(r, lib / ".cache" / "preview" / rid, cell_h=256, ss=1, write_previews=True,
                         backend="raster")
            n += 1
    print(f"[ok] preview cache updated: {n} recipes in {time.time() - t0:.1f}s")


def _build_all(args):
    ns = argparse.Namespace(mode=args.mode, library=args.library, presets_dir=args.presets_dir,
                            ss=args.ss, height=args.height, only=None, maps=args.maps,
                            backend=args.backend)
    cmd_bake_all(ns)
    # atlas per mode
    modes = ("lashes", "brows", "hair") if args.mode == "all" else (args.mode,)
    for mode in modes:
        atl_dir = (Path(args.presets_dir) if args.presets_dir else tool_root() / "presets") / "atlases"
        for ap in sorted(atl_dir.glob("*.json")):
            spec = json.loads(ap.read_text(encoding="utf-8"))
            if spec.get("mode", "lashes") == mode:
                _bake_atlas_ns(str(ap), args)
    ps = argparse.Namespace(mode=args.mode, presets_dir=args.presets_dir, library=args.library)
    cmd_previews(ps)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="fiber_engine.cli", description="Fiber Studio · hair card texture engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list-presets", help="List presets and atlases").set_defaults(func=cmd_list)

    pj = sub.add_parser("bake", help="Bake a recipe to PNGs + manifest")
    pj.add_argument("preset")
    pj.add_argument("--out", default=None)
    pj.add_argument("--height", type=int, default=None)
    pj.add_argument("--ss", type=int, default=None)
    pj.add_argument("--bleed", type=float, default=None)
    pj.add_argument("--maps", default=None, help="comma-separated list, or 'basic' / 'all'")
    pj.add_argument("--no-previews", action="store_true")
    pj.add_argument("--presets-dir", default=None)
    pj.add_argument("--backend", choices=["cycles", "raster"], default=None, help="Engine: cycles (real render, default) or raster (fast draft)")
    pj.set_defaults(func=cmd_bake)

    pa = sub.add_parser("bake-all", help="Bake all recipes of one or all modes")
    pa.add_argument("--mode", choices=["lashes", "brows", "hair", "all"], default="all")
    pa.add_argument("--ss", type=int, default=None)
    pa.add_argument("--height", type=int, default=None)
    pa.add_argument("--only", default=None)
    pa.add_argument("--maps", default=None)
    pa.add_argument("--library", default=None)
    pa.add_argument("--presets-dir", default=None)
    pa.add_argument("--backend", choices=["cycles", "raster"], default=None)
    pa.set_defaults(func=cmd_bake_all)

    pat = sub.add_parser("bake-atlas", help="Bake an atlas defined in presets/atlases")
    pat.add_argument("atlas", help="atlas id or path to JSON")
    pat.add_argument("--scale", type=float, default=1.0)
    pat.add_argument("--ss", type=int, default=None)
    pat.add_argument("--name", default=None)
    pat.add_argument("--maps", default=None)
    pat.add_argument("--library", default=None)
    pat.add_argument("--presets-dir", default=None)
    pat.add_argument("--backend", choices=["cycles", "raster"], default=None)
    pat.set_defaults(func=cmd_bake_atlas)

    pv = sub.add_parser("previews", help="Regenerate the 256 px preview cache")
    pv.add_argument("--mode", choices=["lashes", "brows", "hair", "all"], default="all")
    pv.add_argument("--library", default=None)
    pv.add_argument("--presets-dir", default=None)
    pv.set_defaults(func=cmd_previews)

    pb = sub.add_parser("build-all", help="Bake variants + atlases + preview cache (per mode)")
    pb.add_argument("--mode", choices=["lashes", "brows", "hair", "all"], default="all")
    pb.add_argument("--ss", type=int, default=None)
    pb.add_argument("--height", type=int, default=None)
    pb.add_argument("--atlas-scale", type=float, default=1.0)
    pb.add_argument("--maps", default=None)
    pb.add_argument("--library", default=None)
    pb.add_argument("--presets-dir", default=None)
    pb.add_argument("--backend", choices=["cycles", "raster"], default=None)
    pb.set_defaults(func=_build_all)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
