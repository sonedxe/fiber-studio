"""Bake orchestration: recipe -> PNGs + manifest; atlas -> PNGs + layout."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import __version__
from .brows import generate_brow_strands
from .color import hex_to_srgb
from .lashes import generate_lash_strands
from .locks import generate_lock_strands
from .pngio import write_png
from .preview import make_atlas_preview, make_variant_previews
from .raster import render_cell
from .render_cycles import render_cell_cycles


def tool_root() -> Path:
    return Path(__file__).resolve().parents[1]


MAP_SPECS = {
    "color": {
        "bit_depth": 8, "channels": "RGBA", "color_space": "sRGB",
        "description": "Albedo/base color with soft coverage alpha. RGB dilated and filled with fallback color (no dark halos in mipmaps).",
    },
    "color_cutout": {
        "bit_depth": 8, "channels": "RGBA", "color_space": "sRGB",
        "description": "Same as color but with hardened alpha for alpha-test (cutout): solid core, firm edges.",
    },
    "alpha": {
        "bit_depth": 8, "channels": "gray", "color_space": "Linear",
        "description": "Soft coverage (opacity mask). Not dilated.",
    },
    "normal": {
        "bit_depth": 16, "channels": "RGB", "color_space": "Linear (Non-Color)",
        "description": "Tangent-space OpenGL (+Y up) normal extracted from the Cycles render of real hair curves (Blender Geometry.Normal, 2x supersampled). X right, Y up, Z toward camera. Neutral background (0.5, 0.5, 1.0).",
    },
    "depth": {
        "bit_depth": 16, "channels": "gray", "color_space": "Linear (Non-Color)",
        "description": "Rendered depth (Cycles View Z Depth): 0.5 = card plane, >0.5 toward the camera. Background 0.5.",
    },
    "flow": {
        "bit_depth": 8, "channels": "RGB", "color_space": "Linear (Non-Color)",
        "description": "Strand direction in card space: R=0.5+0.5*tx, G=0.5+0.5*ty (x right, y root->tip), B=1. Background (0.5, 0.5, 1.0).",
    },
    "tangent": {
        "bit_depth": 8, "channels": "RGB", "color_space": "Linear (Non-Color)",
        "description": "3D direction vector in card space: 0.5+0.5*(tx, ty, 0). Background (0.5, 0.5, 0.5).",
    },
    "root": {
        "bit_depth": 8, "channels": "gray", "color_space": "Linear (Non-Color)",
        "description": "Root->tip gradient: 0 at the root, 1 at the tip. Background 0.",
    },
    "strand_id": {
        "bit_depth": 8, "channels": "gray", "color_space": "Linear (Non-Color)",
        "description": "Random per-strand value (0..1) for color/brightness variation. Background 0.5.",
    },
    "clump_id": {
        "bit_depth": 8, "channels": "gray", "color_space": "Linear (Non-Color)",
        "description": "Random per-clump value (0..1). Background 0.5.",
    },
    "ao": {
        "bit_depth": 8, "channels": "gray", "color_space": "Linear (Non-Color)",
        "description": "Ray-traced ambient occlusion in Cycles (ShaderNodeAmbientOcclusion) at clump scale: rendered at 1/8 resolution, coverage-weighted smoothed and bilinearly upsampled (continuous shadow, no speckle). 1 = open. Background 1.0.",
    },
    "specular": {
        "bit_depth": 8, "channels": "gray", "color_space": "Linear (Non-Color)",
        "description": "Specular mask derived from the rendered maps (normal.z, root, strand ID and AO): tube highlight fading toward the tip. Background 0.",
    },
    "translucency": {
        "bit_depth": 8, "channels": "gray", "color_space": "Linear (Non-Color)",
        "description": "Approximate translucency: smoothed coverage density (rendered alpha). Background 0.",
    },
}

SUFFIX_ORDER = list(MAP_SPECS.keys())

DEFAULT_BASIC_MAPS = ["color", "color_cutout", "alpha", "normal", "depth", "root", "ao"]

KIND_FAMILY = {
    "lash_upper": "lash",
    "lash_lower": "lash",
    "brow": "brow",
    "hair_lock": "hair",
}

FAMILY_FOLDER = {"lash": "lashes", "brow": "brows", "hair": "hair"}

FAMILY_MODE = {"lash": "lashes", "brow": "brows", "hair": "hair"}

GENERATORS = {
    "lash": generate_lash_strands,
    "brow": generate_brow_strands,
    "hair": generate_lock_strands,
}


def kind_family(kind: str) -> str:
    if kind not in KIND_FAMILY:
        raise ValueError(f"Unsupported recipe kind: {kind!r}")
    return KIND_FAMILY[kind]


def kind_folder(kind: str) -> str:
    return FAMILY_FOLDER[kind_family(kind)]


def generate_strands(recipe: dict, aspect: float):
    fam = kind_family(str(recipe.get("kind", "lash_upper")))
    return GENERATORS[fam](recipe, aspect=aspect)


def normalize_selected_maps(selected_maps) -> list[str]:
    if selected_maps is None:
        return list(SUFFIX_ORDER)
    sel = [m for m in SUFFIX_ORDER if m in set(selected_maps)]
    if not sel:
        raise ValueError("No maps selected for baking")
    return sel


# --------------------------------------------------------------------------- #
# recipes
# --------------------------------------------------------------------------- #
def find_preset(preset: str, presets_dir: Path | None = None) -> Path:
    """Accept a direct path or a preset id (searches presets/{lashes,brows,hair,atlases})."""
    p = Path(preset)
    if p.suffix == ".json" and p.exists():
        return p
    if presets_dir is None:
        presets_dir = tool_root() / "presets"
    presets_dir = Path(presets_dir)
    candidates = [presets_dir / f"{preset}.json"]
    for sub in ("lashes", "brows", "hair", "atlases"):
        candidates.append(presets_dir / sub / f"{preset}.json")
    for c in candidates:
        if c.exists():
            return c
    for c in presets_dir.rglob(f"{preset}.json"):
        return c
    raise FileNotFoundError(f"Preset {preset!r} not found in {presets_dir}")


def load_recipe(preset: str, presets_dir: Path | None = None) -> dict:
    path = find_preset(preset, presets_dir)
    recipe = json.loads(path.read_text(encoding="utf-8"))
    kind_family(str(recipe.get("kind", "")))  # validate
    recipe["_path"] = str(path)
    return recipe


def _fallback_rgb(recipe: dict) -> tuple[float, float, float]:
    col = recipe.get("color", {})
    r = hex_to_srgb(col.get("root", "#2a211c"))
    t = hex_to_srgb(col.get("tip", "#3a2a22"))
    mix = 0.35 * r + 0.65 * t
    return float(mix[0]), float(mix[1]), float(mix[2])


DEFAULT_BACKEND = "cycles"
BACKENDS = ("cycles", "raster")


def _resolve_backend(recipe: dict, backend: str | None) -> str:
    b = str(backend if backend else recipe.get("bake", {}).get("backend", DEFAULT_BACKEND))
    if b not in BACKENDS:
        raise ValueError(f"Unknown engine: {b!r}. Use 'cycles' (real render) or 'raster' (fast preview).")
    return b


def _render_recipe_cell(recipe, gen, W, H, ss_use, bleed_use, cut, backend, blender_bin=None):
    bake = recipe.get("bake", {})
    data_bleed = float(bake.get("data_bleed_h", 0.0015))
    if backend == "cycles":
        return render_cell_cycles(
            gen, W, H,
            bleed_h=bleed_use,
            data_bleed_h=data_bleed,
            cutout=cut,
            fallback_rgb=_fallback_rgb(recipe),
            samples=int(bake.get("samples", 16)),
            ao_samples=int(bake.get("ao_samples", 64)),
            ao_node_samples=int(bake.get("ao_node_samples", 16)),
            ao_dist_h=float(bake.get("ao_dist_h", 0.03)),
            ao_div=int(bake.get("ao_div", 8)),
            ao_blur_px=float(bake.get("ao_blur_px", 2.0)),
            render_scale=int(bake.get("render_scale", 2)),
            denoise_ao=bool(bake.get("denoise_ao", False)),
            min_radius_px=float(bake.get("min_radius_px", 0.35)),
            z_depth=float(bake.get("z_depth", 0.05)),
            blender_bin=blender_bin,
        )
    return render_cell(
        gen, W, H, supersample=ss_use, bleed_h=bleed_use, cutout=cut,
        fallback_rgb=_fallback_rgb(recipe), data_bleed_h=data_bleed,
    )


# --------------------------------------------------------------------------- #
# variant baking
# --------------------------------------------------------------------------- #
def bake_variant(
    recipe: dict,
    out_dir,
    cell_h: int | None = None,
    ss: int | None = None,
    bleed_h: float | None = None,
    write_previews: bool = True,
    selected_maps=None,
    clean_stale: bool = True,
    backend: str | None = None,
    blender_bin=None,
) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = recipe["id"]
    if clean_stale:
        for old in out_dir.glob(f"{base}_*.png"):
            old.unlink()
        for nm in ("preview.png", "preview_cutout.png", "preview_maps.png"):
            pp = out_dir / nm
            if pp.exists():
                pp.unlink()
    cell = recipe.get("cell", {})
    bake = recipe.get("bake", {})
    aspect = float(cell.get("aspect", 4.0))
    H = int(cell_h if cell_h is not None else cell.get("height", 512))
    W = int(round(H * aspect))
    ss_use = int(ss if ss is not None else bake.get("supersample", 2))
    bleed_use = float(bleed_h if bleed_h is not None else bake.get("bleed_h", 0.035))
    cut = tuple(bake.get("cutout", [0.10, 0.50]))
    suffixes = normalize_selected_maps(selected_maps)
    backend_use = _resolve_backend(recipe, backend)

    gen = generate_strands(recipe, aspect=aspect)
    res = _render_recipe_cell(recipe, gen, W, H, ss_use, bleed_use, cut, backend_use, blender_bin=blender_bin)

    maps_meta = {}
    for suffix in suffixes:
        fname = f"{base}_{suffix}.png"
        write_png(out_dir / fname, res["maps"][suffix])
        spec = dict(MAP_SPECS[suffix])
        spec["file"] = fname
        maps_meta[suffix] = spec

    res_subset = dict(res)
    res_subset["maps"] = {k: res["maps"][k] for k in suffixes}
    previews = []
    if write_previews:
        previews = make_variant_previews(res_subset, out_dir, base)

    manifest = {
        "schema": "fiber_studio.variant_manifest/1",
        "engine_version": __version__,
        "backend": backend_use,
        "id": base,
        "kind": recipe.get("kind"),
        "family": kind_family(str(recipe.get("kind", ""))),
        "label": recipe.get("label", base),
        "description": recipe.get("description", ""),
        "cell": {
            "aspect": aspect,
            "pixel_size": [W, H],
            "coordinate_space": "card: X right, Y up (root at bottom -> tip at top), Z toward camera",
        },
        "maps": maps_meta,
        "previews": previews,
        "stats": res["stats"],
        "generation": gen.meta,
        "recipe": {k: v for k, v in recipe.items() if not k.startswith("_")},
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


# --------------------------------------------------------------------------- #
# atlas baking
# --------------------------------------------------------------------------- #
def _atlas_defaults(H: int, W: int, suffixes: list[str]) -> dict:
    out = {}
    for suffix in suffixes:
        spec = MAP_SPECS[suffix]
        ch = spec["channels"]
        bits = spec["bit_depth"]
        if ch == "RGB":
            neutral = {
                "normal": (0.5, 0.5, 1.0),
                "flow": (0.5, 0.5, 1.0),
                "tangent": (0.5, 0.5, 0.5),
            }[suffix]
            arr = np.empty((H, W, 3), dtype=np.uint16 if bits == 16 else np.uint8)
            for c in range(3):
                arr[..., c] = int(round(neutral[c] * (65535 if bits == 16 else 255)))
            out[suffix] = arr
        elif ch == "RGBA":
            out[suffix] = np.zeros((H, W, 4), dtype=np.uint8)
        else:
            if bits == 16:
                val = 32768  # depth 0.5
            else:
                val = {"alpha": 0, "root": 0, "strand_id": 128, "clump_id": 128,
                       "ao": 255, "specular": 0, "translucency": 0}[suffix]
            out[suffix] = np.full((H, W), val, dtype=np.uint16 if bits == 16 else np.uint8)
    return out


def bake_atlas(
    atlas_spec_path,
    library_dir,
    scale: float = 1.0,
    ss: int | None = None,
    name_override: str | None = None,
    presets_dir: Path | None = None,
    selected_maps=None,
    clean_stale: bool = True,
    backend: str | None = None,
    blender_bin=None,
) -> dict:
    spec = json.loads(Path(atlas_spec_path).read_text(encoding="utf-8"))
    base_name = spec["name"]
    res_w = int(round(spec["resolution"][0] * scale))
    res_h = int(round(spec["resolution"][1] * scale))
    if name_override:
        name = name_override
    elif abs(scale - 1.0) < 1e-6:
        name = base_name
    else:
        name = f"{base_name}_{res_w}x{res_h}"
    suffixes = normalize_selected_maps(selected_maps)
    atlas = _atlas_defaults(res_h, res_w, suffixes)

    out_dir = Path(library_dir) / "atlases" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    if clean_stale:
        for old in out_dir.glob(f"{name}_*.png"):
            old.unlink()

    cells_meta = []
    for cell in spec["cells"]:
        x, y, w, h = [int(round(v * scale)) for v in cell["rect_px"]]
        if x < 0 or y < 0 or x + w > res_w or y + h > res_h:
            raise ValueError(f"Cell out of bounds: {cell}")
        recipe = load_recipe(cell["recipe"], presets_dir)
        aspect = w / float(h)
        bake = recipe.get("bake", {})
        ss_use = int(ss if ss is not None else bake.get("supersample", 2))
        bleed_use = float(bake.get("bleed_h", 0.035))
        cut = tuple(bake.get("cutout", [0.10, 0.50]))
        backend_cell = _resolve_backend(recipe, backend)
        gen = generate_strands(recipe, aspect=aspect)
        res = _render_recipe_cell(recipe, gen, w, h, ss_use, bleed_use, cut, backend_cell, blender_bin=blender_bin)
        for suffix in suffixes:
            atlas[suffix][y : y + h, x : x + w] = res["maps"][suffix]
        u0, u1 = x / res_w, (x + w) / res_w
        v0, v1 = 1.0 - (y + h) / res_h, 1.0 - y / res_h
        cells_meta.append({
            "recipe": recipe["id"],
            "kind": recipe.get("kind"),
            "label": recipe.get("label", recipe["id"]),
            "rect_px": [x, y, w, h],
            "uv": [round(u0, 6), round(v0, 6), round(u1, 6), round(v1, 6)],
            "aspect": round(aspect, 4),
            "stats": res["stats"],
            "generation": gen.meta,
        })

    maps_meta = {}
    for suffix in suffixes:
        fname = f"{name}_{suffix}.png"
        write_png(out_dir / fname, atlas[suffix])
        m = dict(MAP_SPECS[suffix])
        m["file"] = fname
        maps_meta[suffix] = m
    preview_name = None
    if make_atlas_preview(atlas, out_dir / f"{name}_preview.png"):
        preview_name = f"{name}_preview.png"

    layout = {
        "schema": "fiber_studio.atlas_layout/1",
        "name": name,
        "label": spec.get("label", name),
        "resolution": [res_w, res_h],
        "uv_convention": "u right, v up (Blender). rect_px in pixels with top-left origin (PNG).",
        "cells": cells_meta,
    }
    (out_dir / f"{name}_layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "schema": "fiber_studio.atlas_manifest/1",
        "engine_version": __version__,
        "backend": backend or DEFAULT_BACKEND,
        "name": name,
        "label": spec.get("label", name),
        "resolution": [res_w, res_h],
        "scale": scale,
        "maps": maps_meta,
        "preview": preview_name,
        "layout_file": f"{name}_layout.json",
        "cells": [{k: c[k] for k in ("recipe", "kind", "label", "rect_px", "uv", "aspect")} for c in cells_meta],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"manifest": manifest, "layout": layout, "out_dir": str(out_dir)}
