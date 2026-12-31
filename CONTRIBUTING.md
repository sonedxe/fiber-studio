# Contributing to Fiber Studio

Thanks for your interest! Fiber Studio is a small, dependency-light project:
Python + NumPy for the engine, Blender 5.1+ for the Cycles bake and the add-on.
Bug reports, recipe presets, engine improvements and documentation fixes are
all welcome.

## Development setup

```bash
git clone https://github.com/sonedxe/fiber-studio.git
cd fiber-studio
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # NumPy (+ Pillow for docs images)
```

You also need **Blender 5.1 or newer** for the Cycles engine, the add-on tests
and the study scene. The CLI finds Blender via `FIBER_BLENDER`, `PATH` or the
usual platform locations.

Baked textures in `library/` are generated artifacts and are not tracked. After
cloning, recreate them once:

```bash
python3 -m fiber_engine.cli build-all --mode all   # all variants, atlases, previews
```

## Running the tests

```bash
python3 tests/test_engine.py        # engine / PNG / raster / atlases — no Blender needed
python3 tests/test_cycles.py        # Cycles hair-curve backend — needs Blender (skips otherwise)
blender -b --factory-startup --python tests_blender/test_addon.py   # add-on integration
```

Use your Blender path, for example on macOS
`/Applications/Blender.app/Contents/MacOS/Blender`, on Linux `blender`, on
Windows `"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"`.

All tests clean up temporary presets, bakes and atlas folders, and never save a
`.blend` file.

## Project conventions

- **Determinism**: same recipe + seed must produce byte-identical PNGs. Do not
  introduce unseeded randomness or time-dependent values into the baker.
- **Coherent maps**: all 13 maps come from one render. `specular` and
  `translucency` are derived masks and must keep documenting that.
- **API**: `bake_variant` / `bake_atlas` default to `backend="cycles"`. Keep the
  raster backend pure NumPy so previews and engine tests stay instant and
  Blender-free.
- **Map names and schema**: map suffixes, `fiber_studio.recipe/1`,
  `fiber_studio.atlas/1`, `fiber_studio.variant_manifest/1` and existing recipe
  keys are public API. Add new recipe keys with defaults; do not rename old ones.
- **Versioning**: update `fiber_engine/__init__.py`, the add-on `bl_info`,
  `addon/fiber_studio/blender_manifest.toml`, rebuild the zip and add a
  `CHANGELOG.md` entry. Release tags are `vX.Y.Z`.
- **Language**: user-facing text (add-on UI, tooltips, status messages, preset
  labels/descriptions, docs) is English. Identifiers are snake_case.
- **Never commit** `library/`, `studio/salon_showcase.blend`,
  `docs/referencias/`, `*.blend1`, `__pycache__` or `.DS_Store`.
- **Licensing**: code is MIT. By contributing you agree your changes are
  released under the same license. Do not add paid tools, copied third-party
  assets or copyrighted references.

## Adding a recipe or an atlas

1. Create `presets/<lashes|brows|hair>/<id>.json` following the schema in
   [`docs/spec.md`](docs/spec.md#3-recipes-fiber_studiorrecipe1).
2. Bake it with the CLI and inspect the maps and previews:
   `python3 -m fiber_engine.cli bake <id> --height 512` (or `--height 4096` for
   hair locks).
3. If it should be part of an atlas, add a cell to `presets/atlases/<atlas>.json`
   and rebake with `python3 -m fiber_engine.cli bake-atlas <atlas>`.
4. Attach a preview to the pull request or include the updated documentation
   sheet where relevant.

## Adding or changing engine code

- Keep modules in `fiber_engine/` free of Blender imports (except
  `_cycles_worker.py`, which only runs inside Blender) and of Pillow.
- For new maps, update `MAP_SPECS` in `bake.py`, `finalize.py`, the add-on
  `MAP_ITEMS`, `docs/spec.md`, `docs/quickstart.md` and the tests.
- For changes to the bake pipeline, regenerate the docs images and the study
  scene:

```bash
python3 docs/make_reference.py
python3 docs/make_showcase.py
blender -b --factory-startup --python studio/build_studio_blend.py
blender -b studio/salon_showcase.blend --python studio/build_card_wig.py -- --lights --lods --save studio/salon_showcase.blend
python3 addon/build_zip.py
blender --command extension validate dist/fiber_studio-<version>.zip
```

## Pull requests

- Keep changes focused and describe what you changed and why.
- Run the relevant tests and mention the Blender version you tested with.
- Include before/after renders or map images when changing the look of a preset
  or of the baker.
- By submitting a pull request you confirm the contribution is your own work.
