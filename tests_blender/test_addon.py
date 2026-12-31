"""Fiber Studio v0.5 add-on integration test inside Blender (headless).

Usage:
    blender -b --factory-startup --python tests_blender/test_addon.py

Exercises: registration, opening the study scene, recipe list (UIList), auto
preview, lashes/brows/hair modes, sliders, saving a temporary preset, map
checklist, variant baking and atlas baking. Cleans up temporary files and never
saves a .blend.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import bpy

TOOL = Path(__file__).resolve().parents[1]
ADDON_DIR = TOOL / "addon"
STUDIO = TOOL / "studio" / "fiber_studio.blend"
TMP_ID = "zz_test_tmp_preset"
TMP_LASH = "zz_test_tmp_lash"
TMP_ATLAS_DIR = TOOL / "library" / "atlases" / "lashes_atlas_2k_1024x1024"

sys.path.insert(0, str(ADDON_DIR))
import fiber_studio as fs_addon  # noqa: E402


def _cleanup():
    for pid, folder in ((TMP_ID, "hair"), (TMP_LASH, "lashes")):
        p = TOOL / "presets" / folder / f"{pid}.json"
        if p.exists():
            p.unlink()
        d = TOOL / "library" / folder / pid
        if d.exists():
            shutil.rmtree(d)
        c = TOOL / "library" / ".cache" / "preview" / pid
        if c.exists():
            shutil.rmtree(c)
    if TMP_ATLAS_DIR.exists():
        shutil.rmtree(TMP_ATLAS_DIR)


def _maps(fs):
    return [k for k in fs_addon.MAP_KEYS if getattr(fs, "m_" + k)]


def _item_ids(fs):
    return [it.id for it in fs.preset_items]


def _select_preset(fs, pid):
    """Simulate a user click on the recipe list and run the deferred load."""
    ids = _item_ids(fs)
    assert pid in ids, (pid, ids)
    fs.preset_index = ids.index(pid)
    fs_addon._load_timer()


def main():
    _cleanup()
    fs_addon.register()
    print("[test] addon registered")

    bpy.ops.wm.open_mainfile(filepath=str(STUDIO))
    scene = bpy.context.scene
    assert scene.name == "FiberStudio", scene.name
    assert hasattr(scene, "fs")
    assert scene.objects.get("FS_PreviewCard") is not None
    assert scene.camera is not None and scene.camera.name == "FS_Camera"
    print("[test] study opened:", [o.name for o in scene.objects])

    # 1) initialisation with cached preview (no bake)
    fs_addon._init_studio_scene(scene)
    fs = scene.fs
    assert fs.preset_id == "lash_upper_natural", fs.preset_id
    assert fs.mode == "lashes"
    assert _item_ids(fs) == ["lash_lower_natural", "lash_lower_sparse", "lash_upper_dense", "lash_upper_natural", "lash_upper_wispy"], _item_ids(fs)
    assert _item_ids(fs)[fs.preset_index] == "lash_upper_natural"
    assert fs.atlas_id == "lashes_atlas_2k", fs.atlas_id
    card = scene.objects["FS_PreviewCard"]
    assert abs(float(card["fs_aspect"]) - 4.0) < 1e-6
    tex = next(n for n in card.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    assert "lash_upper_natural_color.png" in tex.image.filepath and Path(tex.image.filepath).exists(), tex.image.filepath
    assert ".cache" in tex.image.filepath
    print("[test] init OK ·", fs.preset_id, "·", fs.preset_label, "· items:", len(fs.preset_items))

    # 2) update preview
    t0 = time.time()
    res = bpy.ops.fiber.update_preview()
    assert res == {"FINISHED"}, fs.status
    assert fs.status.startswith("Preview ready"), fs.status
    prev_manifest = TOOL / "library" / ".cache" / "preview" / "lash_upper_natural" / "manifest.json"
    assert prev_manifest.exists()
    assert set(json.loads(prev_manifest.read_text(encoding="utf-8"))["maps"].keys()) == {"color", "alpha", "normal"}
    print(f"[test] update_preview OK ({time.time()-t0:.1f}s) · {fs.status}")

    # 3) random seed + auto preview (run the timer by hand)
    seed0 = fs.seed
    res = bpy.ops.fiber.random_seed()
    assert res == {"FINISHED"}, fs.status
    assert fs.seed != seed0, "random_seed did not change the seed"
    assert fs.dirty, "random_seed did not mark dirty"
    fs_addon._preview_timer()
    assert fs.status.startswith("Preview updated"), fs.status
    print("[test] random_seed + auto-preview OK ·", fs.status)

    # 4) mode change -> brows (list + deferred load)
    fs.mode = "brows"
    assert _item_ids(fs) == ["brow_dense", "brow_natural", "brow_soft", "brow_straight"], _item_ids(fs)
    assert _item_ids(fs)[fs.preset_index] == "brow_natural", fs.preset_index
    assert fs.atlas_id == "brows_atlas_2k", fs.atlas_id
    fs_addon._load_timer()
    fs = scene.fs
    assert fs.preset_id == "brow_natural" and fs.kind == "brow", (fs.preset_id, fs.kind)
    assert fs.count == 760 and abs(fs.brow_flow_in - 78.0) < 1e-6 and abs(fs.brow_comb - 20.0) < 1e-6
    assert abs(float(card["fs_aspect"]) - 4.0) < 1e-6
    tex = next(n for n in card.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    assert "brow_natural_color.png" in tex.image.filepath, tex.image.filepath
    print("[test] Brows mode OK ·", fs.status)

    _select_preset(fs, "brow_dense")
    fs = scene.fs
    assert fs.preset_id == "brow_dense" and fs.count == 920 and abs(fs.brow_arch - 0.008) < 1e-6
    print("[test] brow_dense OK ·", fs.status)

    # 5) mode change -> hair
    fs.mode = "hair"
    assert _item_ids(fs) == ["hair_baby", "hair_braid_band", "hair_clump_straight", "hair_clump_wavy", "hair_lock_straight", "hair_lock_wavy", "hair_wisps"], _item_ids(fs)
    assert _item_ids(fs)[fs.preset_index] == "hair_lock_straight"
    assert fs.atlas_id == "hair_atlas_2k"
    fs_addon._load_timer()
    fs = scene.fs
    assert fs.preset_id == "hair_lock_straight" and fs.kind == "hair_lock", (fs.preset_id, fs.kind)
    assert abs(float(card["fs_aspect"]) - 0.25) < 1e-6, card.get("fs_aspect")
    assert abs(scene.camera.data.ortho_scale - 1.05) < 1e-4, scene.camera.data.ortho_scale
    assert (scene.render.resolution_x, scene.render.resolution_y) == (200, 800), (scene.render.resolution_x, scene.render.resolution_y)
    tex = next(n for n in card.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    assert "hair_lock_straight_color.png" in tex.image.filepath, tex.image.filepath
    print("[test] Hair mode OK ·", fs.status)

    _select_preset(fs, "hair_lock_wavy")
    fs = scene.fs
    assert fs.preset_id == "hair_lock_wavy"
    assert abs(fs.wave_amp_permil - 26.0) < 1e-6 and abs(fs.wave_cycles - 1.28) < 1e-6, (fs.wave_amp_permil, fs.wave_cycles)
    assert fs.hair_clumps == 5 and abs(fs.hair_taper_pct - 40.0) < 1e-6
    assert abs(fs.hair_coherence_pct - 100.0 * (1.0 - 0.38 / 3.141592653589793)) < 0.05, fs.hair_coherence_pct
    assert abs(fs.thickness_permil - 1.05) < 1e-6
    print("[test] hair_lock_wavy OK · coherence=%.1f%% · waves=%.2f" % (fs.hair_coherence_pct, fs.wave_cycles))

    # 6) edit parameter -> touch + auto preview + save as temporary preset
    fs_addon._SUPPRESS = True
    fs.wave_amp_permil = 36.0
    fs_addon._SUPPRESS = False
    fs.dirty = False
    fs_addon._touch(fs, bpy.context)
    assert fs.dirty
    fs_addon._preview_timer()
    fs.new_preset_id = TMP_ID
    res = bpy.ops.fiber.save_preset()
    assert res == {"FINISHED"}, fs.status
    assert fs.preset_id == TMP_ID and not fs.dirty
    assert TMP_ID in _item_ids(fs) and _item_ids(fs)[fs.preset_index] == TMP_ID, (_item_ids(fs), fs.preset_index)
    tmp_json = TOOL / "presets" / "hair" / f"{TMP_ID}.json"
    assert tmp_json.exists()
    saved = json.loads(tmp_json.read_text(encoding="utf-8"))
    assert saved["kind"] == "hair_lock" and abs(saved["shape"]["wave_amp"] - 0.036) < 1e-9
    assert saved["shape"]["clump_count"] == 5 and "lock_taper" in saved["shape"]
    print("[test] save temporary preset OK ·", tmp_json.name)

    # 7) map checklist + bake variant (basic maps only, 512 px high)
    res = bpy.ops.fiber.maps_select(which="basic")
    assert res == {"FINISHED"}
    assert set(_maps(fs)) == set(fs_addon.BASIC_MAPS), _maps(fs)
    fs.bake_height = "512"
    fs.bake_quality = "rapida"
    t0 = time.time()
    res = bpy.ops.fiber.bake_variant()
    assert res == {"FINISHED"}, fs.status
    out = TOOL / "library" / "hair" / TMP_ID
    assert out.exists()
    files = {p.name for p in out.glob("*.png")}
    for k in fs_addon.BASIC_MAPS:
        assert f"{TMP_ID}_{k}.png" in files, k
    for k in ("flow", "tangent", "specular", "translucency"):
        assert f"{TMP_ID}_{k}.png" not in files, k
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert set(man["maps"].keys()) == set(fs_addon.BASIC_MAPS)
    assert man["backend"] == "cycles" and man["stats"]["backend"] == "cycles", man.get("backend")
    assert fs.bake_backend == "cycles"
    assert man["stats"]["cell_size"] == [128, 512], man["stats"]["cell_size"]
    assert str(out) == fs.last_out
    assert f"library/hair/{TMP_ID}/" in fs.status, fs.status
    print(f"[test] checklist + bake_variant OK ({time.time()-t0:.1f}s) · {fs.status}")

    # 8) reduced selection: alpha + normal only
    for k in fs_addon.MAP_KEYS:
        setattr(fs, "m_" + k, k in ("alpha", "normal"))
    res = bpy.ops.fiber.bake_variant()
    assert res == {"FINISHED"}, fs.status
    files = {p.name for p in out.glob("*.png")}
    assert f"{TMP_ID}_alpha.png" in files and f"{TMP_ID}_normal.png" in files
    assert f"{TMP_ID}_color.png" not in files and f"{TMP_ID}_ao.png" not in files, files
    assert (out / "preview_maps.png").exists() and not (out / "preview.png").exists()
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert set(man["maps"].keys()) == {"alpha", "normal"}
    print("[test] reduced selection (alpha+normal) OK")

    # 9) atlas with full selection at 0.5 scale -> folder with suffix
    res = bpy.ops.fiber.maps_select(which="all")
    fs.mode = "lashes"
    fs_addon._load_timer()
    fs = scene.fs
    assert fs.preset_id == "lash_upper_natural" and fs.atlas_id == "lashes_atlas_2k", (fs.preset_id, fs.atlas_id)
    fs.atlas_scale = "0.5"
    t0 = time.time()
    res = bpy.ops.fiber.bake_atlas()
    assert res == {"FINISHED"}, fs.status
    assert TMP_ATLAS_DIR.exists(), fs.status
    lay = json.loads((TMP_ATLAS_DIR / "lashes_atlas_2k_1024x1024_layout.json").read_text(encoding="utf-8"))
    assert lay["resolution"] == [1024, 1024] and len(lay["cells"]) == 5
    assert (TMP_ATLAS_DIR / "lashes_atlas_2k_1024x1024_color.png").exists()
    assert str(TMP_ATLAS_DIR) == fs.last_out
    print(f"[test] scaled atlas OK ({time.time()-t0:.1f}s) · {fs.status}")

    # 10) discard changes
    _select_preset(fs, "lash_upper_dense")
    fs = scene.fs
    assert fs.preset_id == "lash_upper_dense" and fs.count == 230
    fs_addon._SUPPRESS = True
    fs.count = 100
    fs_addon._SUPPRESS = False
    fs.dirty = True
    res = bpy.ops.fiber.reset_preset()
    assert res == {"FINISHED"} and scene.fs.count == 230, scene.fs.count
    print("[test] reset_preset OK")

    # 11) simulate drawing all panels (layout mock) in every mode
    class _Op:
        pass

    class _Layout:
        def __init__(self, log, depth=0):
            self.log = log
            self.depth = depth
            self.scale_y = 1.0
            self.scale_x = 1.0
            self.enabled = True
            self.alert = False
            self.active = True

        def _child(self, *a, **k):
            return _Layout(self.log, self.depth + 1)

        row = column = box = split = _child

        def grid_flow(self, *a, **k):
            return _Layout(self.log, self.depth + 1)

        def label(self, text="", icon="NONE", **k):
            self.log.append(("label", text, icon))

        def prop(self, data, prop, text=None, **k):
            assert hasattr(data, prop), f"unknown prop: {prop}"
            self.log.append(("prop", prop, text if text is not None else ""))

        def operator(self, idname, text=None, icon="NONE", **k):
            self.log.append(("op", idname, text or ""))
            return _Op()

        def template_list(self, listtype, list_id, dataptr, propname, active_dataptr, active_propname, **k):
            assert hasattr(dataptr, propname), propname
            assert hasattr(active_dataptr, active_propname), active_propname
            self.log.append(("list", listtype, propname, active_propname))

        def separator(self, **k):
            pass

    class _Dummy:
        pass

    for mode in ("lashes", "brows", "hair"):
        fs.mode = mode
        fs_addon._load_timer()
        fs = scene.fs
        assert fs.preset_id, mode
        for dirty in (False, True):
            fs.dirty = dirty
            for cls in (fs_addon.FIBER_PT_main, fs_addon.FIBER_PT_adv, fs_addon.FIBER_PT_export, fs_addon.FIBER_PT_help):
                log = []
                dummy = _Dummy()
                dummy.layout = _Layout(log)
                cls.draw(dummy, bpy.context)
                texts = [e[1] for e in log if e[0] in ("label", "op")] + [e[2] for e in log if e[0] == "prop"]
                assert log, cls.__name__
                for bad in ("→", "‰", "°W", "D W", "None"):
                    assert not any(bad in str(t) for t in texts if t), (cls.__name__, bad, texts)
        print(f"[test] draw panels mode {mode} OK · preset={fs.preset_id}")
    fs.dirty = False

    _cleanup()
    fs_addon.unregister()
    print("[test] ALL OK")


if __name__ == "__main__":
    try:
        main()
    finally:
        _cleanup()
