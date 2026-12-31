"""Build studio/fiber_studio.blend (the Fiber Studio study scene).

Usage:
    blender -b --factory-startup --python studio/build_studio_blend.py

Creates a NEW .blend inside studio/. Never touches character files.
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
BLEND_PATH = HERE / "fiber_studio.blend"
PREVIEW_COLOR = TOOL / "library" / ".cache" / "preview" / "lash_upper_natural" / "lash_upper_natural_color.png"


def _clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "FiberStudio"
    return scene


def _mat_preview():
    mat = bpy.data.materials.new("FS_PreviewMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    tex = nodes.new("ShaderNodeTexImage")
    tex.name = "FS_PreviewTexture"
    tex.label = "Preview texture (updated by the add-on)"
    tex.location = (-460, 160)
    img = None
    if PREVIEW_COLOR.exists():
        img = bpy.data.images.load(str(PREVIEW_COLOR), check_existing=False)
        img.name = "FS_PreviewImage"
        tex.image = img
    bsdf.location = (0, 120)
    out.location = (360, 120)
    try:
        bsdf.inputs["Roughness"].default_value = 0.48
        bsdf.inputs["Specular IOR Level"].default_value = 0.35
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


def _mat_backdrop():
    mat = bpy.data.materials.new("FS_BackdropMat")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.33, 0.30, 0.28, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.1
    except Exception:
        pass
    return mat


def _aim(obj, direction):
    """Aim a light/object so its -Z points along `direction`."""
    obj.rotation_euler = Vector(direction).normalized().to_track_quat("-Z", "Y").to_euler()


def build():
    scene = _clear()
    coll = bpy.data.collections.new("FiberStudio")
    scene.collection.children.link(coll)

    # ---------------- world ----------------
    world = bpy.data.worlds.new("FS_World")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.11, 0.105, 0.10, 1.0)
    bg.inputs["Strength"].default_value = 0.55
    scene.world = world

    # ---------------- preview card (4:1) ----------------
    mesh = bpy.data.meshes.new("FS_PreviewCard")
    w, h = 4.0, 1.0
    mesh.from_pydata([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 0, h), (-w / 2, 0, h)], [], [(0, 1, 2, 3)])
    mesh.update()
    uvl = mesh.uv_layers.new(name="UVMap")
    for li, loop in enumerate(mesh.loops):
        uvl.data[li].uv = [(0, 0), (1, 0), (1, 1), (0, 1)][loop.vertex_index % 4]
    card = bpy.data.objects.new("FS_PreviewCard", mesh)
    card["fs_aspect"] = 4.0
    coll.objects.link(card)
    mat_prev = _mat_preview()
    mesh.materials.append(mat_prev)

    # ---------------- backdrop ----------------
    bm = bpy.data.meshes.new("FS_Backdrop")
    bm.from_pydata([(-8, 0.6, -3), (8, 0.6, -3), (8, 0.6, 4), (-8, 0.6, 4)], [], [(0, 1, 2, 3)])
    bm.update()
    backdrop = bpy.data.objects.new("FS_Backdrop", bm)
    coll.objects.link(backdrop)
    bm.materials.append(_mat_backdrop())

    # ---------------- orthographic camera ----------------
    cam_data = bpy.data.cameras.new("FS_Camera")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 4.2
    cam = bpy.data.objects.new("FS_Camera", cam_data)
    cam.location = (0.0, -6.0, 0.5)
    cam.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
    coll.objects.link(cam)
    scene.camera = cam

    # ---------------- lights ----------------
    sun_data = bpy.data.lights.new("FS_Key", "SUN")
    sun_data.energy = 2.3
    sun_data.angle = math.radians(25)
    sun = bpy.data.objects.new("FS_Key", sun_data)
    _aim(sun, (0.28, 1.0, -0.55))
    coll.objects.link(sun)

    fill_data = bpy.data.lights.new("FS_Fill", "SUN")
    fill_data.energy = 0.7
    fill_data.angle = math.radians(60)
    fill = bpy.data.objects.new("FS_Fill", fill_data)
    _aim(fill, (-0.45, 1.0, 0.15))
    coll.objects.link(fill)

    # ---------------- render / view settings ----------------
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 400
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        scene.view_settings.gamma = 1.0
    except Exception as exc:
        print("view settings:", exc)

    # ---------------- help text ----------------
    txt = bpy.data.texts.new("README - Fiber Studio")
    txt.write(
        "FIBER STUDIO · hair card texture study scene (v0.7)\n"
        "===================================================\n\n"
        "1) Install the add-on: Edit > Preferences > Extensions > top-right menu\n"
        "   > Install from Disk... > dist/fiber_studio-0.7.0.zip\n"
        "2) Open this file. In the 3D Viewport press N and open the 'Fiber Studio' tab.\n"
        "3) Choose the MODE at the top: Lashes · Brows · Hair. Click a recipe in the list\n"
        "   to load it; the study card shows the preview.\n"
        "4) Move the parameters: with 'Auto preview on change' the card refreshes by itself.\n"
        "   The collapsible Advanced subpanel holds the rest of the parameters.\n"
        "5) Export / Bake: keep Engine = Cycles · Hair Curves (every strand is a real\n"
        "   Blender hair curve; normal, clump AO, depth, color and alpha come from the\n"
        "   render with 2x supersampling). Choose the size, tick ONLY the maps you need\n"
        "   in the checklist and click 'Bake Variant' -> library/<mode>/<id>/\n"
        "   'Bake Atlas' packs all saved presets of the mode into library/atlases/.\n"
        "6) To keep your edits: type a name and click 'Save Preset'\n"
        "   (stored in presets/<mode>/<id>.json). 'Discard Changes' reloads the original.\n\n"
        "View: Numpad 0 (camera) + Z > Material Preview or Rendered.\n"
        "The engine, presets and outputs live in the Fiber Studio repository root.\n"
        "library/.cache is the internal preview cache. This .blend is only the study\n"
        "scene; it never saves character files.\n"
    )

    HERE.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH), compress=True)
    print("[studio] saved:", BLEND_PATH)

    # check render (to a temp path, without touching the .blend)
    tmp_render = os.environ.get("FS_STUDIO_TEST_RENDER")
    if tmp_render:
        scene.render.filepath = tmp_render
        try:
            bpy.ops.render.render(write_still=True)
            print("[studio] test render:", tmp_render)
        except Exception as exc:
            print("[studio] could not render in background:", exc)


if __name__ == "__main__":
    build()
