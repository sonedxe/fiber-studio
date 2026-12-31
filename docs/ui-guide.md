# Fiber Studio · Panel UX Guide

The sidebar panel (`N` → **Fiber Studio** tab) is organised as a working tool (*operate mode*): standard Blender vocabulary, short labels, one primary action per zone and secondary information collapsed. This guide explains **what each section is for** and the design decisions behind it.

## Panel map (top to bottom)

| Section | Purpose | Clarity decisions |
|---|---|---|
| **Lashes · Brows · Hair** | Choose the texture type. Changing mode loads that mode’s recipes, atlas and default recipe. | Standard segmented buttons (not a dropdown). One concept: the mode drives the rest of the panel. |
| **Recipes** | List of recipes for the mode. A single click loads the recipe and bakes the preview. The active recipe description appears below. | Native `UIList` instead of a dropdown: all options are visible at once and it avoids Blender 5.1’s broken dynamic-enum rendering. No *Load* button: one click = load. |
| **Unsaved changes** | Warning shown when parameters differ from the stored preset. | Only appears when applicable; takes no space in the normal state. |
| **Save edited recipe as new preset** | Name field + **Save Preset**; creates `presets/<mode>/<id>.json` without touching the original. **Discard Changes** appears only when there are edits. | Persistent label above the field (empty Blender fields have no placeholder). Text buttons instead of unexplained icons. |
| **Update Preview** + *Auto preview on change* | Manual button to force the 256 px preview bake and a checkbox to recalculate ~0.35 s after each change. | Button is the primary action of the zone; the checkbox explains its effect without jargon. |
| **Parameters** | Seed + **Random** button; basic sliders per mode; root and tip colors. | Short labels and meaningful units: thickness and wave amplitude are shown in **pixels at the current size** (e.g. “Root thickness (5.4 px)”) instead of permil. Parameters with no visible effect were removed from the UI. |
| **Status** | Last operation message (load, preview, bake), last output folder and **Open Output Folder** button. | Short messages with result + path + time. Long paths wrap across lines (never cut with “…”). One button opens the real output folder. |
| **Advanced** (collapsed) | Fine parameters that do affect the result (variations, clumps, waves, strays…), adapted per mode. | Collapsed by default: the normal flow only needs the basics. No controls that do nothing. |
| **Export / Bake** (open) | **Engine** (Cycles hair curves / Fast CPU), **Size**, map checklist (basics + extras), **Bake Variant**, **Bake Atlas**. | · **Cycles · Hair Curves** is the default; a short line explains that each strand is a real hair curve with 2× supersampling and clump-scale AO, and that the card preview is fast (CPU).<br>· **Quality** only appears for the *Fast (CPU)* engine: no controls that don’t apply.<br>· The checklist is explicit: only ticked maps are written (*All / Basic / None*).<br>· Under each button the exact output folder is shown (`Saved to: library/...`).<br>· The atlas is chosen automatically from the mode (no dynamic dropdown); if several exist, toggle buttons appear.<br>· Scale ≠ 1× adds a resolution suffix to the atlas folder name. |
| **Quick Guide** (collapsed) | 7-step mini tutorial + buttons to open `docs/quickstart.md` and `docs/map-reference.png`. | Progressive disclosure: help is available but out of the way. |

## Rendering engines (v0.6.0)

- **Bake = Cycles hair curves**: each strand is a native Blender hair curve rendered with 2× supersampling. Normal is `Geometry.Normal` of the curve, AO is ray-traced at clump scale (smooth, no speckles), depth is `View Z Depth`, color is emission of the root→tip attribute, and root/strand ID come from `Hair Info` (Intercept / Random).
- **Quality over speed**: final bakes take tens of seconds because they are one-off per texture. A minimum visible radius prevents broken tips and the cutout alpha is derived from the already antialiased alpha.
- **Preview = fast rasterizer**: the study card and `library/.cache/preview/` use the CPU rasterizer (~0.4 s at 256 px) so sliders stay fluid; the panel states this explicitly.
- **Fast (CPU, draft) engine** remains as a draft/test option (or when Blender is unavailable); it is labelled as an approximation and only there does **Quality** appear.
- Earlier versions (analytic normals in v0.4, 12-sided mesh tubes in v0.5.0-alpha) were replaced by native hair curves: the bake engine no longer synthesises normals or AO; it extracts them from the Blender render.

## Problems fixed since v0.2.0

1. **Corrupted dropdowns** (`°W~`, `D W`): dynamic `EnumProperty` lists (recipe and atlas) were replaced by a native `UIList` and automatic/per-mode atlas selection.
2. **Clipped or unlabelled text**: shorter labels, a persistent label for the name field, wrapped long paths, and removal of special symbols (`→`, `‰`) and unlabeled decorative icons.
3. **Unexplained icons**: important buttons carry text (“Random”, “Save Preset”, “Discard Changes”, “Open Output Folder”). Only unambiguous standard icons remain (folder, help, warning).
4. **Controls that did nothing**: parameter sensitivity was measured and negligible controls were removed from the UI (`depth_spread`, `depth_slope`, `tip_fade`, stray thickness/jitter, per-strand point count). They remain in the JSON for technical use.
5. **Jargon and units**: permil became pixels; “cutout” became “Color cutout”; “AO” became “Occlusion (AO)”; the slider section “Recipe” was renamed **Parameters** to avoid confusion with recipe presets.
6. **Confusing cache**: study preview previews live in `library/.cache/preview/` (hidden), so `library/` only shows `lashes/`, `brows/`, `hair/` and `atlases/`.

## Design principles applied

- **Earned familiarity**: native Blender controls (list, checkboxes, sliders, collapsible subpanels) — no inventions.
- **One idea per section**: mode → recipe → preview → parameters → status → export → help.
- **Say each thing once**: output path is shown next to the button that produces it and in Status; Status does not repeat the recipe description.
- **Task language**: concrete verbs (“Bake Variant”, “Save Preset”, “Discard Changes”, “Open Output Folder”) and results that state what was created and where.
- **Progressive disclosure**: basics visible; advanced, detailed export and help in subpanels.
