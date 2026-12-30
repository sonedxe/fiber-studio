"""Fiber Studio — Blender add-on (library, parameters, export and study).

Modes: Lashes · Brows · Hair. The engine lives in fiber_engine/ at the Fiber
Studio repository root and is imported by adding that folder to sys.path
(configurable in the add-on preferences or with FIBER_STUDIO_ROOT).

Panel design (v0.5.0):
  - Mode selector (Lashes / Brows / Hair).
  - Native recipe list (UIList; click = load) with the active description.
  - Save the edited recipe as a new preset / discard changes.
  - Manual + automatic preview.
  - Basic per-mode parameters (clear labels, no odd symbols).
  - Collapsible subpanels: Advanced · Export / Bake · Quick Guide.
"""

from __future__ import annotations

import copy
import importlib
import json
import math
import os
import random
import sys
import time
from pathlib import Path

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup, UIList

bl_info = {
    "name": "Fiber Studio",
    "author": "Edson Gutierrez",
    "version": (0, 5, 0),
    "blender": (5, 1, 0),
    "location": "3D Viewport > Sidebar (N) > Fiber Studio",
    "description": "Hair card textures (lashes, brows, hair) baked from your own recipes",
    "category": "Add Mesh",
}


def _detect_tool_root() -> str:
    """Best-effort Fiber Studio repository root.

    Order: FIBER_STUDIO_ROOT environment variable, then the repository that
    contains this add-on (``<root>/addon/fiber_studio``). An installed extension
    zip does not ship the engine, so set the folder in the add-on preferences.
    """
    env = os.environ.get("FIBER_STUDIO_ROOT", "")
    if env and (Path(env).expanduser() / "fiber_engine").is_dir():
        return str(Path(env).expanduser().resolve())
    for parent in Path(__file__).resolve().parents:
        if (parent / "fiber_engine").is_dir() and (parent / "presets").is_dir():
            return str(parent)
    return ""


DEFAULT_TOOL_ROOT = _detect_tool_root()
ADDON_ID = __package__ or "fiber_studio"

MODE_FOLDER = {"lashes": "lashes", "brows": "brows", "hair": "hair"}
FAMILY_FOLDER = {"lash": "lashes", "brow": "brows", "hair": "hair"}
FAMILY_OF_MODE = {"lashes": "lash", "brows": "brow", "hair": "hair"}
MODE_OF_FAMILY = {"lash": "lashes", "brow": "brows", "hair": "hair"}
FAMILY_OF_KIND = {"lash_upper": "lash", "lash_lower": "lash", "brow": "brow", "hair_lock": "hair"}

# (key, visible label, description) — basic and extra maps
MAP_ITEMS = [
    ("color", "Color + alpha", "sRGB albedo + soft coverage alpha. Main map for rendering"),
    ("color_cutout", "Color cutout", "Color with hardened alpha for engines that use alpha-test / cutout"),
    ("alpha", "Alpha", "Soft coverage mask in grayscale (linear)"),
    ("normal", "Normal", "16-bit tangent-space OpenGL (+Y) normal extracted from the Cycles render of real hair curves (Blender Geometry.Normal, 2× supersampling). Neutral background (0.5, 0.5, 1). On thin strands it shows pink/green on the sides: that is the real tube profile; if it looks pixelated, raise Size"),
    ("depth", "Depth", "16-bit rendered depth (View Z Depth): 0.5 = card plane, brighter = toward the camera"),
    ("flow", "Flow", "Strand direction (R=tx, G=ty encoded). For anisotropic highlights"),
    ("tangent", "Tangent", "3D direction vector in card space"),
    ("root", "Root to tip", "Gradient 0 at the root to 1 at the tip. Tints or fades along the hair"),
    ("strand_id", "Strand ID", "Random value per strand to vary color or brightness"),
    ("clump_id", "Clump ID", "Random value per clump or group"),
    ("ao", "Occlusion (AO)", "Ray-traced occlusion in Cycles at clump scale (ShaderNodeAmbientOcclusion averaged at low resolution and upsampled): soft contact shadow between clumps, no speckles (1 = open)"),
    ("specular", "Specular", "Per-strand highlight mask derived from the rendered maps (normal, root, ID and AO): stronger at the centre and near the root"),
    ("translucency", "Translucency", "Approximate translucency: smoothed density of the rendered alpha (thickness / light transmission)"),
]
MAP_KEYS = [k for k, _, _ in MAP_ITEMS]
MAP_LABEL = {k: lab for k, lab, _ in MAP_ITEMS}
BASIC_MAPS = {"color", "color_cutout", "alpha", "normal", "depth", "root", "ao"}
BASIC_ORDER = ["color", "normal", "alpha", "color_cutout", "depth", "root", "ao"]
EXTRA_ORDER = ["flow", "tangent", "strand_id", "clump_id", "specular", "translucency"]

_SUPPRESS = False
_PENDING_LOAD = {"preset": None, "timer_on": False}
_LAST_INFO = {"text": ""}


# --------------------------------------------------------------------------- #
# color / path / engine helpers
# --------------------------------------------------------------------------- #


def _srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(c: float) -> float:
    c = min(max(c, 0.0), 1.0)
    return c * 12.92 if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def _hex_to_lin_rgb(h: str) -> tuple[float, float, float]:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return tuple(_srgb_to_lin(int(h[i : i + 2], 16) / 255.0) for i in (0, 2, 4))


def _lin_rgb_to_hex(rgb) -> str:
    vals = []
    for c in rgb[:3]:
        v = int(round(_lin_to_srgb(float(c)) * 255.0))
        vals.append(min(max(v, 0), 255))
    return "#%02x%02x%02x" % tuple(vals)


def _tool_root(context=None) -> Path:
    pref = ""
    try:
        ctx = context or bpy.context
        addon = ctx.preferences.addons.get(ADDON_ID) if ctx and ctx.preferences else None
        if addon is not None:
            pref = getattr(addon.preferences, "tool_root", "") or ""
    except Exception:
        pref = ""
    env = os.environ.get("FIBER_STUDIO_ROOT", "")
    candidates = []
    if pref and not (env and pref == DEFAULT_TOOL_ROOT):
        candidates.append(pref)
    if env:
        candidates.append(env)
    if DEFAULT_TOOL_ROOT:
        candidates.append(DEFAULT_TOOL_ROOT)
    for cand in candidates:
        p = Path(cand).expanduser()
        if (p / "fiber_engine").is_dir() and (p / "presets").is_dir():
            return p
    if candidates:
        return Path(candidates[0]).expanduser()
    return Path.cwd()


def _get_engine():
    r = str(_tool_root(bpy.context))
    if r not in sys.path:
        sys.path.insert(0, r)
    fe = importlib.import_module("fiber_engine")
    fb = importlib.import_module("fiber_engine.bake")
    fc = importlib.import_module("fiber_engine.color")
    if os.environ.get("FIBER_STUDIO_RELOAD"):
        for name in ("fiber_engine.color", "fiber_engine.profiles", "fiber_engine.pngio", "fiber_engine.lashes",
                     "fiber_engine.brows", "fiber_engine.locks", "fiber_engine.raster", "fiber_engine.preview", "fiber_engine.bake"):
            mod = sys.modules.get(name)
            if mod is not None:
                importlib.reload(mod)
        fb = importlib.import_module("fiber_engine.bake")
        fc = importlib.import_module("fiber_engine.color")
    return fe, fb, fc


def _rel(path) -> str:
    try:
        return str(Path(path).resolve().relative_to(_tool_root(bpy.context).resolve()))
    except Exception:
        return str(path)


def _wrap(text: str, width: int = 40, max_lines: int = 10) -> list[str]:
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[: max_lines - 1] + ["…"]
    return lines


# --------------------------------------------------------------------------- #
# preferences
# --------------------------------------------------------------------------- #


class FIBER_AddonPreferences(AddonPreferences):
    bl_idname = ADDON_ID

    tool_root: StringProperty(
        name="Fiber Studio folder",
        subtype="DIR_PATH",
        default=DEFAULT_TOOL_ROOT,
        description="Root folder of the tool (contains fiber_engine/, presets/ and library/)",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "tool_root")
        root = Path(self.tool_root).expanduser()
        ok = (root / "fiber_engine").exists() and (root / "presets").exists()
        layout.label(
            text="Valid path" if ok else "Invalid path: fiber_engine/ or presets/ missing",
            icon="CHECKMARK" if ok else "ERROR",
        )
        if not ok:
            layout.label(text="Point it to the Fiber Studio repository folder (or set FIBER_STUDIO_ROOT).", icon="INFO")
        layout.label(text="How to use: Fiber Studio panel > Quick Guide.", icon="INFO")


# --------------------------------------------------------------------------- #
# preset / atlas lists (read from disk)
# --------------------------------------------------------------------------- #


def _list_presets(mode: str, context=None) -> list[tuple[str, str, str]]:
    try:
        d = _tool_root(context) / "presets" / MODE_FOLDER.get(mode, "lashes")
        items = []
        if d.exists():
            for p in sorted(d.glob("*.json")):
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    items.append((data.get("id", p.stem), data.get("label", p.stem), data.get("description", "")))
                except Exception:
                    items.append((p.stem, p.stem, ""))
        return items
    except Exception:
        return []


def _list_atlases(mode: str, context=None) -> list[tuple[str, str, str]]:
    items = []
    try:
        d = _tool_root(context) / "presets" / "atlases"
        if d.exists():
            for p in sorted(d.glob("*.json")):
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    if data.get("mode", "lashes") != mode:
                        continue
                    items.append((data.get("name", p.stem), data.get("label", p.stem), data.get("description", "")))
                except Exception:
                    continue
    except Exception:
        pass
    return items


PREFERRED_FIRST = {"lashes": "lash_upper_natural", "brows": "brow_natural", "hair": "hair_lock_straight"}


def _default_preset(mode: str, context=None) -> str:
    items = _list_presets(mode, context)
    ids = [it[0] for it in items]
    pref = PREFERRED_FIRST.get(mode)
    if pref and pref in ids:
        return pref
    return ids[0] if ids else ""


def _default_atlas(mode: str) -> str:
    atls = _list_atlases(mode)
    return atls[0][0] if atls else ""


# --------------------------------------------------------------------------- #
# per-scene state
# --------------------------------------------------------------------------- #

_ROOT_LIN = _hex_to_lin_rgb("#150e0b")
_TIP_LIN = _hex_to_lin_rgb("#33221b")


def _touch(self, context):
    """Callback for any recipe parameter: mark as edited and schedule the preview."""
    if _SUPPRESS:
        return
    try:
        self.dirty = True
        if self.auto_preview and self.preset_id:
            _schedule_preview(0.35)
    except Exception as exc:
        print("[FiberStudio] touch:", exc)


def _upd_mode(self, context):
    """Mode change callback (named function: lambdas do not survive RNA registration)."""
    _on_mode_change(self, context)


def _upd_preset_index(self, context):
    """Recipe list selection callback."""
    _on_preset_index_change(self, context)


class FIBER_PG_preset_item(PropertyGroup):
    id: StringProperty()
    label: StringProperty()
    description: StringProperty()


class FIBER_PG_state(PropertyGroup):
    # --- mode / library ---
    mode: EnumProperty(
        name="Mode",
        items=[("lashes", "Lashes", "Lash strips: upper and lower"),
               ("brows", "Brows", "Brow strips with direction and density"),
               ("hair", "Hair", "Hair locks, waves, wisps and baby hairs")],
        default="lashes",
        update=_upd_mode,
    )
    preset_items: CollectionProperty(type=FIBER_PG_preset_item)
    preset_index: IntProperty(default=0, update=_upd_preset_index)
    preset_id: StringProperty(default="")
    preset_label: StringProperty(default="")
    kind: StringProperty(default="lash_upper")
    dirty: BoolProperty(default=False)
    base_json: StringProperty(default="{}")
    auto_preview: BoolProperty(name="Auto preview on change", default=True,
                               description="Automatically recalculate the preview whenever any parameter changes")
    # --- basic / common ---
    seed: IntProperty(name="Seed", default=1101, min=0, soft_max=999999, update=_touch)
    count: IntProperty(name="Density", description="Number of main strands (lashes), hairs (brows) or strands in the lock (hair)", default=150, min=4, max=1400, update=_touch)
    length_pct: FloatProperty(name="Length", description="Maximum length as a percentage of the cell height", default=82.0, min=10.0, max=100.0, subtype="PERCENTAGE", update=_touch)
    curl_deg: FloatProperty(name="Curl", description="Progressive tip curl in degrees. For brows = hair curvature; for hair = extra curl", default=26.0, min=-60.0, max=110.0, update=_touch)
    lean_outer: FloatProperty(name="Outer fan", description="Tilt at the outer end (degrees from vertical)", default=29.0, min=-40.0, max=60.0, update=_touch)
    clump_strength: FloatProperty(name="Clump unity", description="How much strand tips converge within each group", default=0.34, min=0.0, max=1.0, subtype="FACTOR", update=_touch)
    thickness_permil: FloatProperty(name="Root thickness", description="Root diameter in thousandths of the cell height", default=10.5, min=0.8, max=30.0, update=_touch)
    root_color: FloatVectorProperty(name="Root", subtype="COLOR", size=3, min=0.0, max=1.0, default=_ROOT_LIN, update=_touch)
    tip_color: FloatVectorProperty(name="Tip", subtype="COLOR", size=3, min=0.0, max=1.0, default=_TIP_LIN, update=_touch)
    # --- advanced ---
    length_random_pct: FloatProperty(name="Length variation", default=15.0, min=0.0, max=60.0, subtype="PERCENTAGE", update=_touch)
    lean_jitter_deg: FloatProperty(name="Angle scatter", default=6.0, min=0.0, max=30.0, update=_touch)
    curl_pow: FloatProperty(name="Curl curve", description="When the curl starts along the strand (higher = closer to the tip)", default=1.5, min=0.6, max=3.0, update=_touch)
    curl_random_pct: FloatProperty(name="Curl variation", default=22.0, min=0.0, max=80.0, subtype="PERCENTAGE", update=_touch)
    wave_amp_permil: FloatProperty(name="Waviness", description="Wave amplitude in thousandths of the cell height", default=4.0, min=0.0, max=80.0, update=_touch)
    wave_cycles: FloatProperty(name="Wave cycles", default=0.55, min=0.0, max=3.0, update=_touch)
    clump_size: IntProperty(name="Strands per clump", default=4, min=1, max=12, update=_touch)
    clump_pow: FloatProperty(name="Clump falloff", description="How late strands come together toward the tip", default=1.65, min=0.5, max=3.0, update=_touch)
    tip_ratio_pct: FloatProperty(name="Tip thickness", description="Tip thickness relative to the root", default=14.0, min=2.0, max=70.0, subtype="PERCENTAGE", update=_touch)
    taper_pow: FloatProperty(name="Taper curve", default=1.45, min=0.5, max=3.0, update=_touch)
    thickness_random_pct: FloatProperty(name="Thickness variation", default=16.0, min=0.0, max=60.0, subtype="PERCENTAGE", update=_touch)
    root_fade_pct: FloatProperty(name="Root fade", description="Percentage of the length where opacity rises from 0 (soft root)", default=5.5, min=0.0, max=20.0, subtype="PERCENTAGE", update=_touch)
    strays: IntProperty(name="Stray hairs", description="Extra fine short strands (or flyaways) that break the silhouette", default=10, min=0, max=120, update=_touch)
    stray_length_pct: FloatProperty(name="Stray length", description="Length of stray strands relative to the main profile", default=32.0, min=10.0, max=100.0, subtype="PERCENTAGE", update=_touch)
    # brows
    brow_flow_in: FloatProperty(name="Inner angle", description="Hair direction at the inner end of the brow (degrees from horizontal; 90 = vertical)", default=78.0, min=20.0, max=110.0, update=_touch)
    brow_flow_out: FloatProperty(name="Outer angle", description="Hair direction at the brow tail (degrees from horizontal)", default=14.0, min=-20.0, max=85.0, update=_touch)
    brow_comb: FloatProperty(name="Comb to centre", description="How much upper and lower hairs tilt toward the centre of the brow", default=20.0, min=0.0, max=50.0, update=_touch)
    brow_band_pct: FloatProperty(name="Band thickness", description="Scale of the brow root band thickness", default=100.0, min=40.0, max=180.0, subtype="PERCENTAGE", update=_touch)
    brow_arch: FloatProperty(name="Arch", description="Raises or lowers the centre of the brow arch", default=0.0, min=-0.10, max=0.10, update=_touch)
    # hair
    hair_clumps: IntProperty(name="Inner clumps", description="Number of guides or sub-clumps the lock is grouped into", default=3, min=1, max=8, update=_touch)
    hair_taper_pct: FloatProperty(name="Tip narrowing", description="How much the whole lock narrows toward the tip", default=45.0, min=0.0, max=85.0, subtype="PERCENTAGE", update=_touch)
    hair_coherence_pct: FloatProperty(name="Wave coherence", description="100% = all strands wave together; 0% = each strand with its own phase", default=88.0, min=0.0, max=100.0, subtype="PERCENTAGE", update=_touch)
    # --- export / bake ---
    bake_height: EnumProperty(
        name="Size",
        items=[("256", "256 px (draft)", "Fast for testing"),
               ("512", "512 px (standard)", "Standard for lashes and brows: 2048 px wide on 4:1 strips"),
               ("1024", "1024 px (high)", "Double detail; uses 1 sample per pixel"),
               ("2048", "2048 px (hair)", "Standard for hair: 512 px wide on 1:4 locks"),
               ("4096", "4096 px (ultra)", "1024x4096 locks: maximum detail for close-ups (slow bake)")],
        default="512",
    )
    bake_quality: EnumProperty(
        name="Quality",
        items=[("rapida", "Fast", "1 sample per pixel; faster, slightly softer edges"),
               ("estandar", "Standard", "2×2 supersampling; recommended")],
        default="estandar",
    )
    bake_backend: EnumProperty(
        name="Engine",
        items=[
            ("cycles", "Cycles · Hair Curves", "Turns every strand into a native Blender hair curve and renders with Cycles (2× supersampling): normal, clump AO, depth, color and coverage come from the render"),
            ("raster", "Fast (CPU, draft)", "Analytic CPU approximation without rendering. Drafts/tests only; not for production"),
        ],
        default="cycles",
    )
    atlas_id: StringProperty(default="")
    atlas_scale: EnumProperty(
        name="Scale",
        items=[("0.5", "Half", "Half the atlas resolution"),
               ("1.0", "Normal", "Resolution defined in the atlas"),
               ("2.0", "Double", "Double the resolution (uses 1 sample per pixel)")],
        default="1.0",
    )
    m_color: BoolProperty(name=MAP_LABEL["color"], description=MAP_ITEMS[0][2], default=True)
    m_color_cutout: BoolProperty(name=MAP_LABEL["color_cutout"], description=MAP_ITEMS[1][2], default=True)
    m_alpha: BoolProperty(name=MAP_LABEL["alpha"], description=MAP_ITEMS[2][2], default=True)
    m_normal: BoolProperty(name=MAP_LABEL["normal"], description=MAP_ITEMS[3][2], default=True)
    m_depth: BoolProperty(name=MAP_LABEL["depth"], description=MAP_ITEMS[4][2], default=True)
    m_flow: BoolProperty(name=MAP_LABEL["flow"], description=MAP_ITEMS[5][2], default=True)
    m_tangent: BoolProperty(name=MAP_LABEL["tangent"], description=MAP_ITEMS[6][2], default=True)
    m_root: BoolProperty(name=MAP_LABEL["root"], description=MAP_ITEMS[7][2], default=True)
    m_strand_id: BoolProperty(name=MAP_LABEL["strand_id"], description=MAP_ITEMS[8][2], default=True)
    m_clump_id: BoolProperty(name=MAP_LABEL["clump_id"], description=MAP_ITEMS[9][2], default=True)
    m_ao: BoolProperty(name=MAP_LABEL["ao"], description=MAP_ITEMS[10][2], default=True)
    m_specular: BoolProperty(name=MAP_LABEL["specular"], description=MAP_ITEMS[11][2], default=True)
    m_translucency: BoolProperty(name=MAP_LABEL["translucency"], description=MAP_ITEMS[12][2], default=True)
    # --- output / status ---
    new_preset_id: StringProperty(name="New preset name", default="", description="Identifier for saving the edited recipe (lowercase letters, numbers and underscore)")
    status: StringProperty(default="Pick a recipe from the list.")
    last_out: StringProperty(default="")
    last_preview: StringProperty(default="")


# --------------------------------------------------------------------------- #
# recipe <-> state
# --------------------------------------------------------------------------- #

# (property, recipe key, kind, scale)  kind: int | float | perc | permil | lean | coherence
EXPOSED = {
    "lash": [
        ("count", "count", "int", 1.0),
        ("length_pct", "length", "perc", 100.0),
        ("curl_deg", "curl_deg", "float", 1.0),
        ("lean_outer", "lean_profile", "lean", 1.0),
        ("clump_strength", "clump_strength", "float", 1.0),
        ("thickness_permil", "root_thickness", "permil", 1000.0),
        ("length_random_pct", "length_random", "perc", 100.0),
        ("lean_jitter_deg", "lean_jitter_deg", "float", 1.0),
        ("curl_pow", "curl_pow", "float", 1.0),
        ("curl_random_pct", "curl_random", "perc", 100.0),
        ("wave_amp_permil", "wave_amp", "permil", 1000.0),
        ("wave_cycles", "wave_cycles", "float", 1.0),
        ("clump_size", "clump_size", "int", 1.0),
        ("clump_pow", "clump_pow", "float", 1.0),
        ("tip_ratio_pct", "tip_ratio", "perc", 100.0),
        ("taper_pow", "taper_pow", "float", 1.0),
        ("thickness_random_pct", "thickness_random", "perc", 100.0),
        ("root_fade_pct", "root_fade", "perc", 100.0),
        ("strays", "strays", "int", 1.0),
        ("stray_length_pct", "stray_length", "perc", 100.0),
    ],
    "brow": [
        ("count", "count", "int", 1.0),
        ("length_pct", "length", "perc", 100.0),
        ("curl_deg", "curl_deg", "float", 1.0),
        ("thickness_permil", "root_thickness", "permil", 1000.0),
        ("brow_flow_in", "flow_in_deg", "float", 1.0),
        ("brow_flow_out", "flow_out_deg", "float", 1.0),
        ("brow_comb", "comb_deg", "float", 1.0),
        ("brow_band_pct", "band_scale", "perc", 100.0),
        ("brow_arch", "arch", "float", 1.0),
        ("length_random_pct", "length_random", "perc", 100.0),
        ("lean_jitter_deg", "lean_jitter_deg", "float", 1.0),
        ("curl_pow", "curl_pow", "float", 1.0),
        ("curl_random_pct", "curl_random", "perc", 100.0),
        ("taper_pow", "taper_pow", "float", 1.0),
        ("thickness_random_pct", "thickness_random", "perc", 100.0),
        ("root_fade_pct", "root_fade", "perc", 100.0),
        ("strays", "strays", "int", 1.0),
        ("stray_length_pct", "stray_length", "perc", 100.0),
    ],
    "hair": [
        ("count", "count", "int", 1.0),
        ("length_pct", "length", "perc", 100.0),
        ("thickness_permil", "root_thickness", "permil", 1000.0),
        ("curl_deg", "curl_deg", "float", 1.0),
        ("lean_outer", "lean_profile", "lean", 1.0),
        ("wave_amp_permil", "wave_amp", "permil", 1000.0),
        ("wave_cycles", "wave_cycles", "float", 1.0),
        ("hair_clumps", "clump_count", "int", 1.0),
        ("clump_strength", "clump_strength", "float", 1.0),
        ("hair_taper_pct", "lock_taper", "perc", 100.0),
        ("length_random_pct", "length_random", "perc", 100.0),
        ("lean_jitter_deg", "lean_jitter_deg", "float", 1.0),
        ("curl_pow", "curl_pow", "float", 1.0),
        ("curl_random_pct", "curl_random", "perc", 100.0),
        ("clump_pow", "clump_pow", "float", 1.0),
        ("tip_ratio_pct", "tip_ratio", "perc", 100.0),
        ("taper_pow", "taper_pow", "float", 1.0),
        ("thickness_random_pct", "thickness_random", "perc", 100.0),
        ("root_fade_pct", "root_fade", "perc", 100.0),
        ("hair_coherence_pct", "wave_phase_jitter", "coherence", 1.0),
        ("strays", "strays", "int", 1.0),
        ("stray_length_pct", "stray_length", "perc", 100.0),
    ],
}


def _family_of_kind(kind: str) -> str:
    return FAMILY_OF_KIND.get(kind, "lash")


def _clean_recipe(recipe: dict) -> dict:
    return {k: v for k, v in recipe.items() if not k.startswith("_")}


def _recipe_to_state(fs: FIBER_PG_state, recipe: dict) -> None:
    base = copy.deepcopy(_clean_recipe(recipe))
    shape = base.get("shape", {})
    fs.preset_id = str(recipe.get("id", "custom"))
    fs.preset_label = str(recipe.get("label", fs.preset_id))
    fs.kind = str(recipe.get("kind", "lash_upper"))
    fam = _family_of_kind(fs.kind)
    fs.mode = MODE_OF_FAMILY[fam]
    fs.seed = int(base.get("seed", 1101))
    for prop, key, kind, scale in EXPOSED[fam]:
        if kind == "lean":
            lp = shape.get(key)
            if isinstance(lp, list) and lp:
                setattr(fs, prop, float(lp[-1][1]))
        elif kind == "coherence":
            if key in shape:
                pj = float(shape.pop(key))
                coh = 100.0 * (1.0 - min(max(pj / math.pi, 0.0), 1.0))
                setattr(fs, prop, coh)
        elif key in shape:
            val = float(shape.pop(key)) * scale
            if kind == "int":
                setattr(fs, prop, int(round(val)))
            else:
                setattr(fs, prop, float(val))
    color = base.get("color", {})
    if "root" in color:
        fs.root_color = _hex_to_lin_rgb(color.pop("root"))
    if "tip" in color:
        fs.tip_color = _hex_to_lin_rgb(color.pop("tip"))
    fs.base_json = json.dumps(base, ensure_ascii=False)
    fs.dirty = False
    ch = base.get("cell", {}).get("height")
    if str(ch) in ("256", "512", "1024", "2048", "4096"):
        try:
            fs.bake_height = str(ch)
        except Exception:
            pass
    atls = [a[0] for a in _list_atlases(fs.mode)]
    if atls and fs.atlas_id not in atls:
        fs.atlas_id = atls[0]


def _state_to_recipe(fs: FIBER_PG_state) -> dict:
    try:
        recipe = json.loads(fs.base_json) if fs.base_json else {}
    except Exception:
        recipe = {}
    if not recipe:
        raise RuntimeError("No recipe loaded yet")
    fam = _family_of_kind(fs.kind or recipe.get("kind", "lash_upper"))
    recipe["schema"] = recipe.get("schema", "fiber_studio.recipe/1")
    recipe["id"] = fs.preset_id or "custom"
    recipe["label"] = fs.preset_label or recipe["id"]
    recipe["kind"] = fs.kind or recipe.get("kind", "lash_upper")
    recipe["seed"] = int(fs.seed)
    shape = recipe.setdefault("shape", {})
    for prop, key, kind, scale in EXPOSED[fam]:
        val = getattr(fs, prop)
        if kind == "lean":
            lp = shape.get(key)
            if not isinstance(lp, list) or not lp:
                lp = [[0.0, 0.0], [1.0, float(val)]]
                shape[key] = lp
            else:
                lp[-1][1] = float(val)
        elif kind == "coherence":
            shape[key] = (1.0 - min(max(float(val), 0.0), 100.0) / 100.0) * math.pi
        elif kind == "int":
            shape[key] = int(val)
        else:
            shape[key] = float(val) / scale
    color = recipe.setdefault("color", {})
    color["root"] = _lin_rgb_to_hex(fs.root_color)
    color["tip"] = _lin_rgb_to_hex(fs.tip_color)
    return recipe


def _preset_path(preset_id: str, mode: str | None = None) -> Path | None:
    root = _tool_root(bpy.context) / "presets"
    if mode:
        p = root / MODE_FOLDER.get(mode, "lashes") / f"{preset_id}.json"
        return p if p.exists() else None
    for folder in MODE_FOLDER.values():
        p = root / folder / f"{preset_id}.json"
        if p.exists():
            return p
    return None


def _selected_maps(fs: FIBER_PG_state) -> list[str]:
    return [k for k in MAP_KEYS if getattr(fs, "m_" + k, False)]


def _px_from_permil(fs: FIBER_PG_state, permil: float) -> float:
    """Convert a measure in thousandths of cell height to pixels at the current size."""
    try:
        h = float(fs.bake_height)
    except Exception:
        h = 512.0
    return permil / 1000.0 * h


# --------------------------------------------------------------------------- #
# recipe list (UIList) and callbacks
# --------------------------------------------------------------------------- #


def _refresh_preset_list(scene, select_id: str | None = None) -> None:
    global _SUPPRESS
    fs = scene.fs
    keep = _SUPPRESS
    _SUPPRESS = True
    try:
        items = _list_presets(fs.mode)
        while len(fs.preset_items) > 0:
            fs.preset_items.remove(len(fs.preset_items) - 1)
        for pid, label, desc in items:
            it = fs.preset_items.add()
            it.id = pid
            it.label = label
            it.description = desc
        target = select_id or fs.preset_id
        idx = 0
        for i, it in enumerate(fs.preset_items):
            if it.id == target:
                idx = i
                break
        fs.preset_index = idx
    finally:
        _SUPPRESS = keep


def _on_preset_index_change(self, context):
    if _SUPPRESS:
        return
    try:
        i = int(self.preset_index)
        if 0 <= i < len(self.preset_items):
            pid = self.preset_items[i].id
            if pid and pid != self.preset_id:
                _schedule_load(pid)
    except Exception as exc:
        print("[FiberStudio] preset index:", exc)


def _on_mode_change(self, context):
    global _SUPPRESS
    if _SUPPRESS:
        return
    mode = getattr(self, "mode", "lashes")
    atl = _default_atlas(mode)
    try:
        self.atlas_id = atl
    except Exception:
        pass
    pid = _default_preset(mode, context)
    scene = bpy.context.scene if hasattr(bpy.context.scene, "fs") else self.id_data
    if pid:
        _refresh_preset_list(scene, select_id=pid)
        _schedule_load(pid)
    else:
        _refresh_preset_list(scene)


class FIBER_UL_presets(UIList):
    bl_idname = "FIBER_UL_presets"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.label(text=item.label)


# --------------------------------------------------------------------------- #
# preview (cache + study card)
# --------------------------------------------------------------------------- #


def _ensure_preview_material() -> bpy.types.Material:
    mat = bpy.data.materials.get("FS_PreviewMat")
    if mat is None:
        mat = bpy.data.materials.new("FS_PreviewMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is None:
        out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = next((n for n in nodes if n.type == "TEX_IMAGE"), None)
    if tex is None:
        tex = nodes.new("ShaderNodeTexImage")
        tex.name = "FS_PreviewTexture"
        tex.location = (-420, 180)
        bsdf.location = (0, 120)
        out.location = (360, 120)
    for name, val in (("Roughness", 0.48), ("Metallic", 0.0), ("Specular IOR Level", 0.35)):
        if name in bsdf.inputs:
            try:
                bsdf.inputs[name].default_value = val
            except Exception:
                pass
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    links.new(bsdf.outputs[0], out.inputs["Surface"])
    try:
        mat.surface_render_method = "DITHERED"
    except Exception:
        pass
    for attr, val in (("use_backface_culling", False), ("use_transparent_shadow", True)):
        try:
            setattr(mat, attr, val)
        except Exception:
            pass
    return mat


def _ensure_preview_image(color_path: Path) -> bpy.types.Image:
    img = bpy.data.images.get("FS_PreviewImage")
    if img is None:
        img = bpy.data.images.load(str(color_path), check_existing=False)
        img.name = "FS_PreviewImage"
    else:
        img.filepath = str(color_path)
    try:
        img.colorspace_settings.name = "sRGB"
    except Exception:
        pass
    try:
        img.reload()
    except Exception:
        pass
    return img


def _rebuild_card_mesh(obj, aspect: float) -> None:
    w, h = float(aspect), 1.0
    mesh = obj.data
    mesh.clear_geometry()
    verts = [(-w / 2.0, 0.0, 0.0), (w / 2.0, 0.0, 0.0), (w / 2.0, 0.0, h), (-w / 2.0, 0.0, h)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    mesh.update()
    uvl = mesh.uv_layers[0] if len(mesh.uv_layers) else mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for li, loop in enumerate(mesh.loops):
        uvl.data[li].uv = uvs[loop.vertex_index % 4]
    obj["fs_aspect"] = float(aspect)


def _apply_preview_card(scene, recipe: dict, color_path: Path) -> None:
    color_path = Path(color_path)
    img = _ensure_preview_image(color_path)
    mat = _ensure_preview_material()
    tex = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"), None)
    if tex is not None:
        tex.image = img
    obj = scene.objects.get("FS_PreviewCard")
    if obj is None:
        mesh = bpy.data.meshes.new("FS_PreviewCard")
        obj = bpy.data.objects.new("FS_PreviewCard", mesh)
        coll = bpy.data.collections.get("FiberStudio_Preview")
        if coll is None:
            coll = bpy.data.collections.new("FiberStudio_Preview")
            scene.collection.children.link(coll)
        coll.objects.link(obj)
    aspect = float(recipe.get("cell", {}).get("aspect", 4.0))
    if obj.get("fs_aspect") is None or abs(float(obj.get("fs_aspect", 0.0)) - aspect) > 1e-4:
        _rebuild_card_mesh(obj, aspect)
    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat
    for poly in obj.data.polygons:
        poly.use_smooth = False

    cam = scene.objects.get("FS_Camera")
    if cam is not None and cam.type == "CAMERA":
        scene.camera = cam
        cam.location = (0.0, -6.0, 0.5)
        cam.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
        cam.data.type = "ORTHO"
        if aspect >= 1.0:
            cam.data.ortho_scale = aspect * 1.05
            scene.render.resolution_x = 1600
            scene.render.resolution_y = max(120, int(round(1600.0 / aspect)))
        else:
            cam.data.ortho_scale = 1.05
            scene.render.resolution_y = 800
            scene.render.resolution_x = max(120, int(round(800.0 * aspect)))
        scene.render.resolution_percentage = 100


def _preview_cache_dir(rid: str) -> Path:
    return _tool_root(bpy.context) / "library" / ".cache" / "preview" / rid


def _do_update_preview(scene, do_bake: bool = True) -> dict:
    fe, fb, fc = _get_engine()
    fs = scene.fs
    recipe = _state_to_recipe(fs)
    rid = recipe["id"]
    prev_dir = _preview_cache_dir(rid)
    color_path = prev_dir / f"{rid}_color.png"
    gen_info = ""
    if do_bake:
        r2 = copy.deepcopy(recipe)
        r2.setdefault("bake", {})["supersample"] = 1
        manifest = fb.bake_variant(r2, prev_dir, cell_h=256, ss=1, write_previews=True,
                                   selected_maps=["color", "alpha", "normal"], clean_stale=True,
                                   backend="raster")
        g = manifest.get("generation", {})
        n = g.get("total_strands", "?")
        gen_info = f" ({n} strands)"
    if color_path.exists():
        _apply_preview_card(scene, recipe, color_path)
        fs.last_preview = str(color_path)
    _LAST_INFO["text"] = gen_info
    return {"recipe": recipe, "info": gen_info}


# --------------------------------------------------------------------------- #
# timers (auto preview / deferred loading)
# --------------------------------------------------------------------------- #


def _preview_timer():
    try:
        scene = bpy.context.scene
        if hasattr(scene, "fs") and scene.fs.auto_preview and scene.fs.preset_id:
            _do_update_preview(scene, do_bake=True)
            scene.fs.status = f"Preview updated{_LAST_INFO.get('text', '')}"
    except Exception as exc:
        print("[FiberStudio] preview timer:", exc)
    return None


def _schedule_preview(delay: float = 0.35):
    try:
        bpy.app.timers.unregister(_preview_timer)
    except Exception:
        pass
    try:
        bpy.app.timers.register(_preview_timer, first_interval=delay)
    except Exception as exc:
        print("[FiberStudio] schedule preview:", exc)


def _load_timer():
    _PENDING_LOAD["timer_on"] = False
    pid = _PENDING_LOAD.get("preset")
    _PENDING_LOAD["preset"] = None
    if not pid:
        return None
    try:
        scene = bpy.context.scene
        _apply_preset(scene, pid, with_preview=True)
    except Exception as exc:
        print("[FiberStudio] load timer:", exc)
    return None


def _schedule_load(preset_id: str, delay: float = 0.05):
    _PENDING_LOAD["preset"] = preset_id
    if not _PENDING_LOAD["timer_on"]:
        _PENDING_LOAD["timer_on"] = True
        try:
            bpy.app.timers.register(_load_timer, first_interval=delay)
        except Exception as exc:
            _PENDING_LOAD["timer_on"] = False
            print("[FiberStudio] schedule load:", exc)


def _apply_preset(scene, preset_id: str, with_preview: bool = True) -> dict:
    global _SUPPRESS
    fe, fb, fc = _get_engine()
    fs = scene.fs
    recipe = _clean_recipe(fb.load_recipe(preset_id))
    _SUPPRESS = True
    try:
        _recipe_to_state(fs, recipe)
        _refresh_preset_list(scene, select_id=recipe["id"])
    finally:
        _SUPPRESS = False
    if with_preview:
        t0 = time.time()
        res = _do_update_preview(scene, do_bake=True)
        fs.status = f"{recipe.get('label', preset_id)} loaded{res.get('info', '')} in {time.time() - t0:.1f} s"
    else:
        color_path = _preview_cache_dir(recipe["id"]) / f"{recipe['id']}_color.png"
        if color_path.exists():
            _apply_preview_card(scene, recipe, color_path)
            fs.last_preview = str(color_path)
        fs.status = f"{recipe.get('label', preset_id)} loaded"
    return recipe


def _ensure_state(scene) -> None:
    fs = scene.fs
    if not fs.preset_id:
        pid = _default_preset(fs.mode) or "lash_upper_natural"
        _apply_preset(scene, pid, with_preview=False)
    if len(fs.preset_items) == 0:
        _refresh_preset_list(scene, select_id=fs.preset_id)


# --------------------------------------------------------------------------- #
# operators
# --------------------------------------------------------------------------- #


class FIBER_OT_update_preview(Operator):
    bl_idname = "fiber.update_preview"
    bl_label = "Update Preview"
    bl_description = "Bake a quick preview (256 px) of the current recipe and update the study card"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return hasattr(context.scene, "fs")

    def execute(self, context):
        scene = context.scene
        fs = scene.fs
        try:
            _ensure_state(scene)
            t0 = time.time()
            res = _do_update_preview(scene, do_bake=True)
            fs.status = f"Preview ready{res.get('info', '')} ({time.time() - t0:.1f} s)"
            self.report({"INFO"}, fs.status)
            return {"FINISHED"}
        except Exception as exc:
            fs.status = f"Preview error: {exc}"
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class FIBER_OT_random_seed(Operator):
    bl_idname = "fiber.random_seed"
    bl_label = "Random"
    bl_description = "Roll a new seed (another random variation) and update the preview"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        fs = context.scene.fs
        fs.seed = random.randint(0, 999999)
        return {"FINISHED"}


class FIBER_OT_bake_variant(Operator):
    bl_idname = "fiber.bake_variant"
    bl_label = "Bake Variant"
    bl_description = "Bake the current recipe to the ticked maps (PNG) in library/<mode>/<id>/"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return hasattr(context.scene, "fs")

    def execute(self, context):
        scene = context.scene
        fs = scene.fs
        fe, fb, fc = _get_engine()
        try:
            _ensure_state(scene)
            sel = _selected_maps(fs)
            if not sel:
                fs.status = "Tick at least one map in the export list"
                self.report({"ERROR"}, fs.status)
                return {"CANCELLED"}
            t0 = time.time()
            recipe = _state_to_recipe(fs)
            fam = _family_of_kind(recipe.get("kind", "lash_upper"))
            folder = FAMILY_FOLDER[fam]
            height = int(fs.bake_height)
            ss = 1 if (fs.bake_quality == "rapida" or height >= 1024) else 2
            out_dir = _tool_root(context) / "library" / folder / recipe["id"]
            manifest = fb.bake_variant(recipe, out_dir, cell_h=height, ss=ss, write_previews=True,
                                       selected_maps=sel, clean_stale=True,
                                       backend=fs.bake_backend, blender_bin=bpy.app.binary_path)
            st = manifest["stats"]
            fs.last_out = str(out_dir)
            engine = "Cycles" if manifest.get("backend") == "cycles" else "Fast"
            fs.status = (
                f"Variant baked ({engine}) to library/{folder}/{recipe['id']}/ "
                f"({len(manifest['maps'])} maps, {st['cell_size'][0]}x{st['cell_size'][1]} px, {time.time() - t0:.1f} s)"
            )
            self.report({"INFO"}, fs.status)
            return {"FINISHED"}
        except Exception as exc:
            fs.status = f"Bake error: {exc}"
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class FIBER_OT_set_atlas(Operator):
    bl_idname = "fiber.set_atlas"
    bl_label = "Choose Atlas"
    bl_description = "Select the atlas to bake"
    bl_options = {"REGISTER"}

    atlas: StringProperty()

    def execute(self, context):
        context.scene.fs.atlas_id = self.atlas
        return {"FINISHED"}


class FIBER_OT_bake_atlas(Operator):
    bl_idname = "fiber.bake_atlas"
    bl_label = "Bake Atlas"
    bl_description = "Bake the current mode's atlas from the recipes saved on disk (unsaved changes are not included)"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return hasattr(context.scene, "fs")

    def execute(self, context):
        scene = context.scene
        fs = scene.fs
        fe, fb, fc = _get_engine()
        try:
            _ensure_state(scene)
            sel = _selected_maps(fs)
            if not sel:
                fs.status = "Tick at least one map in the export list"
                self.report({"ERROR"}, fs.status)
                return {"CANCELLED"}
            atls = _list_atlases(fs.mode)
            if not atls:
                fs.status = f"No atlases defined for mode {fs.mode}"
                self.report({"ERROR"}, fs.status)
                return {"CANCELLED"}
            ids = [a[0] for a in atls]
            aid = fs.atlas_id if fs.atlas_id in ids else ids[0]
            atlas_path = _tool_root(context) / "presets" / "atlases" / f"{aid}.json"
            t0 = time.time()
            scale = float(fs.atlas_scale)
            ss = 2 if scale <= 1.0 else 1
            res = fb.bake_atlas(atlas_path, _tool_root(context) / "library", scale=scale, ss=ss,
                                selected_maps=sel, clean_stale=True,
                                backend=fs.bake_backend, blender_bin=bpy.app.binary_path)
            m = res["manifest"]
            fs.last_out = res["out_dir"]
            engine = "Cycles" if m.get("backend") == "cycles" else "Fast"
            fs.status = (
                f"Atlas baked ({engine}) to library/atlases/{m['name']}/ "
                f"({m['resolution'][0]}x{m['resolution'][1]}, {len(m['maps'])} maps, {time.time() - t0:.1f} s)"
            )
            self.report({"INFO"}, fs.status)
            return {"FINISHED"}
        except Exception as exc:
            fs.status = f"Atlas bake error: {exc}"
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class FIBER_OT_save_preset(Operator):
    bl_idname = "fiber.save_preset"
    bl_label = "Save Preset"
    bl_description = "Save the current recipe (parameters + seed) as a new preset in presets/<mode>/<id>.json"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return hasattr(context.scene, "fs")

    def execute(self, context):
        global _SUPPRESS
        scene = context.scene
        fs = scene.fs
        new_id = (fs.new_preset_id or "").strip().lower().replace(" ", "_").replace("-", "_")
        if not new_id:
            new_id = f"{fs.preset_id or 'recipe'}_v2"
        if not all(ch.isalnum() or ch == "_" for ch in new_id):
            fs.status = "Invalid name: use lowercase letters, numbers and underscore"
            self.report({"ERROR"}, fs.status)
            return {"CANCELLED"}
        try:
            recipe = _state_to_recipe(fs)
            folder = MODE_FOLDER.get(fs.mode, "lashes")
            path = _tool_root(context) / "presets" / folder / f"{new_id}.json"
            out_recipe = copy.deepcopy(recipe)
            out_recipe["id"] = new_id
            if not out_recipe.get("label") or out_recipe.get("label") == recipe.get("label"):
                out_recipe["label"] = new_id
            out_recipe.pop("_path", None)
            path.write_text(json.dumps(out_recipe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            _SUPPRESS = True
            try:
                _recipe_to_state(fs, out_recipe)
                _refresh_preset_list(scene, select_id=new_id)
            finally:
                _SUPPRESS = False
            fs.new_preset_id = ""
            fs.status = f"Preset saved to presets/{folder}/{new_id}.json"
            self.report({"INFO"}, fs.status)
            return {"FINISHED"}
        except Exception as exc:
            fs.status = f"Save preset error: {exc}"
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class FIBER_OT_reset_preset(Operator):
    bl_idname = "fiber.reset_preset"
    bl_label = "Discard Changes"
    bl_description = "Reload the stored recipe from disk, discarding unsaved edits"
    bl_options = {"REGISTER"}

    def execute(self, context):
        fs = context.scene.fs
        pid = fs.preset_id
        if not pid or _preset_path(pid) is None:
            self.report({"ERROR"}, "No stored preset on disk to reload")
            return {"CANCELLED"}
        try:
            _apply_preset(context.scene, pid, with_preview=True)
            self.report({"INFO"}, fs.status)
            return {"FINISHED"}
        except Exception as exc:
            fs.status = f"Reload error: {exc}"
            return {"CANCELLED"}


class FIBER_OT_maps_select(Operator):
    bl_idname = "fiber.maps_select"
    bl_label = "Map selection"
    bl_description = "Tick all maps, only the basic ones, or none"
    bl_options = {"REGISTER"}

    which: EnumProperty(items=[("all", "All", ""), ("basic", "Basic", ""), ("none", "None", "")])

    def execute(self, context):
        fs = context.scene.fs
        for k in MAP_KEYS:
            if self.which == "all":
                val = True
            elif self.which == "basic":
                val = k in BASIC_MAPS
            else:
                val = False
            setattr(fs, "m_" + k, val)
        return {"FINISHED"}


class FIBER_OT_open_folder(Operator):
    bl_idname = "fiber.open_folder"
    bl_label = "Open Output Folder"
    bl_description = "Open the output folder in Finder / Explorer"
    bl_options = {"REGISTER"}

    def execute(self, context):
        fs = context.scene.fs
        path = Path(fs.last_out) if fs.last_out else _tool_root(context) / "library"
        if not path.exists():
            path = _tool_root(context) / "library"
        path.mkdir(parents=True, exist_ok=True)
        try:
            bpy.ops.wm.path_open(filepath=str(path))
            return {"FINISHED"}
        except Exception:
            try:
                if sys.platform == "darwin":
                    os.system(f'open "{path}"')
                elif os.name == "nt":
                    os.startfile(str(path))  # type: ignore[attr-defined]
                else:
                    os.system(f'xdg-open "{path}"')
                return {"FINISHED"}
            except Exception as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}


class FIBER_OT_open_reference(Operator):
    bl_idname = "fiber.open_reference"
    bl_label = "View Map Reference"
    bl_description = "Open docs/map-reference.png (annotated grid of the 13 maps)"
    bl_options = {"REGISTER"}

    def execute(self, context):
        path = _tool_root(context) / "docs" / "map-reference.png"
        if not path.exists():
            self.report({"ERROR"}, f"File not found: {path}")
            return {"CANCELLED"}
        try:
            if sys.platform == "darwin":
                os.system(f'open "{path}"')
            elif os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                os.system(f'xdg-open "{path}"')
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class FIBER_OT_open_guide(Operator):
    bl_idname = "fiber.open_guide"
    bl_label = "Open Full Guide"
    bl_description = "Open docs/quickstart.md in the system viewer"
    bl_options = {"REGISTER"}

    def execute(self, context):
        path = _tool_root(context) / "docs" / "quickstart.md"
        if not path.exists():
            self.report({"ERROR"}, f"File not found: {path}")
            return {"CANCELLED"}
        try:
            if sys.platform == "darwin":
                os.system(f'open "{path}"')
            elif os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                os.system(f'xdg-open "{path}"')
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


# --------------------------------------------------------------------------- #
# UI
# --------------------------------------------------------------------------- #


def _px_label(fs: FIBER_PG_state, permil: float, name: str) -> str:
    return f"{name} ({_px_from_permil(fs, permil):.1f} px)"


def _active_description(fs: FIBER_PG_state) -> str:
    try:
        i = int(fs.preset_index)
        if 0 <= i < len(fs.preset_items):
            return fs.preset_items[i].description
    except Exception:
        pass
    return ""


class FIBER_PT_main(Panel):
    bl_label = "Fiber Studio"
    bl_idname = "FIBER_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Fiber Studio"

    def draw(self, context):
        layout = self.layout
        fs = getattr(context.scene, "fs", None)
        if fs is None:
            layout.label(text="State not initialised", icon="ERROR")
            return

        # 1) Mode -------------------------------------------------------------
        row = layout.row(align=True)
        row.scale_y = 1.2
        row.prop(fs, "mode", expand=True)

        # 2) Recipes ----------------------------------------------------------
        box = layout.box()
        box.label(text="Recipes")
        if len(fs.preset_items) == 0:
            box.label(text="No recipes in presets/.", icon="INFO")
        else:
            box.template_list("FIBER_UL_presets", "", fs, "preset_items", fs, "preset_index", rows=5)
            desc = _active_description(fs)
            if desc:
                col = box.column(align=True)
                for ln in _wrap(desc, 44, 3):
                    col.label(text=ln)
        if fs.dirty:
            box.label(text="Unsaved changes", icon="INFO")

        sub = box.column(align=True)
        sub.label(text="Save the edited recipe as a new preset:")
        row = sub.row(align=True)
        row.prop(fs, "new_preset_id", text="")
        op = row.operator("fiber.save_preset", text="Save")
        if fs.dirty:
            sub.operator("fiber.reset_preset", text="Discard changes")

        # 3) Preview ----------------------------------------------------------
        row = layout.row(align=True)
        row.scale_y = 1.3
        row.operator("fiber.update_preview", text="Update Preview")
        layout.prop(fs, "auto_preview", text="Auto preview on change")

        # 4) Parameters -------------------------------------------------------
        box = layout.box()
        box.label(text="Parameters")
        row = box.row(align=True)
        row.prop(fs, "seed", text="Seed")
        row.operator("fiber.random_seed", text="Random", icon="FILE_REFRESH")
        col = box.column(align=True)
        if fs.mode == "lashes":
            col.prop(fs, "count", text="Density")
            col.prop(fs, "length_pct", text="Length")
            col.prop(fs, "curl_deg", text="Curl (°)")
            col.prop(fs, "lean_outer", text="Outer fan (°)")
            col.prop(fs, "clump_strength", text="Clump unity")
            col.prop(fs, "thickness_permil", text=_px_label(fs, fs.thickness_permil, "Root thickness"))
        elif fs.mode == "brows":
            col.prop(fs, "count", text="Density (hairs)")
            col.prop(fs, "length_pct", text="Length")
            col.prop(fs, "curl_deg", text="Curvature (°)")
            col.prop(fs, "thickness_permil", text=_px_label(fs, fs.thickness_permil, "Root thickness"))
            col.prop(fs, "brow_flow_in", text="Inner angle (°)")
            col.prop(fs, "brow_flow_out", text="Outer angle (°)")
            col.prop(fs, "brow_comb", text="Comb to centre (°)")
            col.prop(fs, "brow_band_pct", text="Band thickness")
            col.prop(fs, "brow_arch", text="Arch")
        else:
            col.prop(fs, "count", text="Density (strands)")
            col.prop(fs, "length_pct", text="Length")
            col.prop(fs, "wave_amp_permil", text=_px_label(fs, fs.wave_amp_permil, "Waviness"))
            col.prop(fs, "wave_cycles", text="Wave count")
            col.prop(fs, "curl_deg", text="Extra curl (°)")
            col.prop(fs, "hair_clumps", text="Inner clumps")
            col.prop(fs, "clump_strength", text="Clump unity")
            col.prop(fs, "hair_taper_pct", text="Tip narrowing")
            col.prop(fs, "thickness_permil", text=_px_label(fs, fs.thickness_permil, "Root thickness"))

        col = box.column(align=True)
        col.label(text="Color, root to tip:")
        row = col.row(align=True)
        row.prop(fs, "root_color", text="Root")
        row.prop(fs, "tip_color", text="Tip")

        # 5) Status -----------------------------------------------------------
        box = layout.box()
        box.label(text="Status")
        col = box.column(align=True)
        for ln in _wrap(fs.status, 42, 8):
            col.label(text=ln)
        if fs.last_out:
            col.separator()
            col.label(text="Output folder:")
            for ln in _wrap(_rel(fs.last_out), 44, 3):
                col.label(text=ln)
            box.operator("fiber.open_folder", text="Open Output Folder", icon="FILE_FOLDER")


class FIBER_PT_adv(Panel):
    bl_label = "Advanced"
    bl_idname = "FIBER_PT_adv"
    bl_parent_id = "FIBER_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Fiber Studio"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        fs = getattr(context.scene, "fs", None)
        if fs is None:
            return
        col = layout.column(align=True)
        if fs.mode == "lashes":
            col.prop(fs, "length_random_pct", text="Length variation")
            col.prop(fs, "lean_jitter_deg", text="Angle scatter (°)")
            col.prop(fs, "curl_pow", text="Curl curve")
            col.prop(fs, "curl_random_pct", text="Curl variation")
            col.prop(fs, "clump_size", text="Strands per clump")
            col.prop(fs, "clump_pow", text="Clump falloff")
            col.prop(fs, "wave_amp_permil", text=_px_label(fs, fs.wave_amp_permil, "Waviness"))
            col.prop(fs, "wave_cycles", text="Wave cycles")
            col.prop(fs, "tip_ratio_pct", text="Tip thickness")
            col.prop(fs, "taper_pow", text="Taper curve")
            col.prop(fs, "thickness_random_pct", text="Thickness variation")
            col.prop(fs, "root_fade_pct", text="Root fade")
            col.prop(fs, "strays", text="Stray hairs")
            col.prop(fs, "stray_length_pct", text="Stray length")
        elif fs.mode == "brows":
            col.prop(fs, "length_random_pct", text="Length variation")
            col.prop(fs, "lean_jitter_deg", text="Angle scatter (°)")
            col.prop(fs, "curl_pow", text="Curvature curve")
            col.prop(fs, "curl_random_pct", text="Curvature variation")
            col.prop(fs, "taper_pow", text="Taper curve")
            col.prop(fs, "thickness_random_pct", text="Thickness variation")
            col.prop(fs, "root_fade_pct", text="Root fade")
            col.prop(fs, "strays", text="Stray hairs")
            col.prop(fs, "stray_length_pct", text="Stray length")
        else:
            col.prop(fs, "hair_coherence_pct", text="Wave coherence")
            col.prop(fs, "length_random_pct", text="Length variation")
            col.prop(fs, "lean_jitter_deg", text="Angle scatter (°)")
            col.prop(fs, "curl_pow", text="Curl curve")
            col.prop(fs, "curl_random_pct", text="Curl variation")
            col.prop(fs, "clump_pow", text="Clump falloff")
            col.prop(fs, "tip_ratio_pct", text="Tip thickness")
            col.prop(fs, "taper_pow", text="Taper curve")
            col.prop(fs, "thickness_random_pct", text="Thickness variation")
            col.prop(fs, "root_fade_pct", text="Root fade")
            col.prop(fs, "strays", text="Stray hairs")
            col.prop(fs, "stray_length_pct", text="Stray length")


class FIBER_PT_export(Panel):
    bl_label = "Export / Bake"
    bl_idname = "FIBER_PT_export"
    bl_parent_id = "FIBER_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Fiber Studio"

    def draw(self, context):
        layout = self.layout
        fs = getattr(context.scene, "fs", None)
        if fs is None:
            return

        col = layout.column(align=True)
        col.prop(fs, "bake_backend", text="Engine")
        if fs.bake_backend == "cycles":
            col.label(text="Cycles render with real hair curves and 2× supersampling.")
            col.label(text="Ray-traced AO at clump scale. Takes tens of seconds.")
            col.label(text="The card preview is fast (CPU).")
        else:
            col.label(text="Fast CPU approximation for drafts.")
        col.separator()
        col.prop(fs, "bake_height", text="Size")
        if fs.bake_backend == "raster":
            col.prop(fs, "bake_quality", text="Quality")

        # ---- maps ----
        box = layout.box()
        box.label(text="Maps to export")
        row = box.row(align=True)
        row.operator("fiber.maps_select", text="All").which = "all"
        row.operator("fiber.maps_select", text="Basic").which = "basic"
        row.operator("fiber.maps_select", text="None").which = "none"
        grid = box.grid_flow(columns=2, even_columns=True, align=True)
        for key in BASIC_ORDER:
            grid.prop(fs, "m_" + key, text=MAP_LABEL[key])
        box.label(text="Extras (optional):")
        grid2 = box.grid_flow(columns=2, even_columns=True, align=True)
        for key in EXTRA_ORDER:
            grid2.prop(fs, "m_" + key, text=MAP_LABEL[key])
        box.label(text="Only ticked maps are written.")

        # ---- variant ----
        col = layout.column(align=True)
        col.separator()
        row = col.row(align=True)
        row.scale_y = 1.3
        row.operator("fiber.bake_variant", text="Bake Variant (PNG + previews)")
        folder = MODE_FOLDER.get(fs.mode, "lashes")
        col.label(text="Saved to:")
        for ln in _wrap(f"library/{folder}/{fs.preset_id or 'recipe'}/", 44, 2):
            col.label(text=ln)

        # ---- atlas ----
        col.separator()
        atls = _list_atlases(fs.mode)
        if not atls:
            col.label(text="No atlas for this mode.", icon="INFO")
            return
        cur = fs.atlas_id if fs.atlas_id in [a[0] for a in atls] else atls[0][0]
        if len(atls) == 1:
            col.label(text=f"Atlas: {atls[0][1]}")
        else:
            row = col.row(align=True)
            for aid, alabel, _ in atls:
                op = row.operator("fiber.set_atlas", text=alabel, depress=(aid == cur))
                op.atlas = aid
        col.prop(fs, "atlas_scale", text="Scale")
        row = col.row(align=True)
        row.scale_y = 1.2
        row.operator("fiber.bake_atlas", text="Bake Atlas")
        col.label(text="Uses recipes saved to disk.")
        col.label(text="Saved to:")
        for ln in _wrap(f"library/atlases/{cur}/", 44, 2):
            col.label(text=ln)


class FIBER_PT_help(Panel):
    bl_label = "Quick Guide"
    bl_idname = "FIBER_PT_help"
    bl_parent_id = "FIBER_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Fiber Studio"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        lines = [
            "1) Choose the mode at the top: Lashes, Brows or Hair.",
            "2) Click a recipe in the list. It loads and shows on the study card.",
            "3) Move the parameters. With Auto preview on change, the card refreshes by itself when you stop.",
            "4) In Export / Bake keep Engine = Cycles · Hair Curves, choose the size and tick only the maps you need.",
            "5) “Bake Variant” writes the PNGs to library/<mode>/<id>/ (takes tens of seconds: production quality).",
            "6) “Bake Atlas” packs the saved recipes of the mode into library/atlases/.",
            "7) To keep your edits, type a name and click “Save Preset”.",
            "",
            "With the Cycles engine every strand is a real Blender hair curve: Normal, clump AO, Depth, Color and Alpha come from the Cycles render with 2× supersampling.",
            "To start, Color + alpha and Normal are enough. The library/.cache folder is internal (previews).",
            "If Normal looks pixelated when zoomed, raise Size to 1024 px.",
        ]
        col = layout.column(align=True)
        for ln in lines:
            if not ln:
                col.separator()
                continue
            for w in _wrap(ln, 46, 4):
                col.label(text=w)
        col.separator()
        col.operator("fiber.open_guide", text="Open Full Guide (docs/quickstart.md)", icon="HELP")
        col.operator("fiber.open_reference", text="View Map Reference (annotated image)", icon="IMAGE_DATA")


# --------------------------------------------------------------------------- #
# auto-initialisation when the study scene opens
# --------------------------------------------------------------------------- #


def _init_studio_scene(scene):
    global _SUPPRESS
    try:
        if scene is None or not hasattr(scene, "fs"):
            return
        if scene.name != "FiberStudio":
            return
        fs = scene.fs
        if not fs.preset_id:
            pid = _default_preset("lashes") or "lash_upper_natural"
            _SUPPRESS = True
            try:
                _apply_preset(scene, pid, with_preview=False)
            finally:
                _SUPPRESS = False
        if len(fs.preset_items) == 0:
            _refresh_preset_list(scene, select_id=fs.preset_id)
        if not fs.atlas_id:
            fs.atlas_id = _default_atlas(fs.mode)
        fs.status = "Ready. Pick a recipe or adjust the parameters."
    except Exception as exc:
        print("[Fiber Studio] init:", exc)


def _on_load_post(*args):
    def _deferred():
        try:
            for sc in bpy.data.scenes:
                _init_studio_scene(sc)
        except Exception as exc:
            print("[Fiber Studio] deferred init:", exc)
        return None

    try:
        bpy.app.timers.register(_deferred, first_interval=0.25)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# registration
# --------------------------------------------------------------------------- #

CLASSES = (
    FIBER_AddonPreferences,
    FIBER_PG_preset_item,
    FIBER_PG_state,
    FIBER_UL_presets,
    FIBER_OT_update_preview,
    FIBER_OT_random_seed,
    FIBER_OT_bake_variant,
    FIBER_OT_set_atlas,
    FIBER_OT_bake_atlas,
    FIBER_OT_save_preset,
    FIBER_OT_reset_preset,
    FIBER_OT_maps_select,
    FIBER_OT_open_folder,
    FIBER_OT_open_guide,
    FIBER_OT_open_reference,
    FIBER_PT_main,
    FIBER_PT_adv,
    FIBER_PT_export,
    FIBER_PT_help,
)


def register():
    for cls in CLASSES:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            bpy.utils.unregister_class(cls)
            bpy.utils.register_class(cls)
    bpy.types.Scene.fs = PointerProperty(type=FIBER_PG_state)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)


def unregister():
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    for fn in (_preview_timer, _load_timer):
        try:
            bpy.app.timers.unregister(fn)
        except Exception:
            pass
    if hasattr(bpy.types.Scene, "fs"):
        try:
            del bpy.types.Scene.fs
        except Exception:
            pass
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


if __name__ == "__main__":
    register()
