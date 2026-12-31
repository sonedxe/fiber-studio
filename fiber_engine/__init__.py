"""
Fiber Studio — hair card texture generation and baking engine.

Modules:
    color           sRGB <-> linear conversions
    profiles        smooth profiles (monotone PCHIP) and density sampling
    pngio           dependency-free 8/16-bit PNG writer and header reader
    lashes          procedural lash generator (upper / lower)
    brows           procedural brow generator (direction band with arch)
    locks           procedural hair lock generator (straight, wavy, wisps, baby hairs)
    raster          fast analytic CPU rasterizer (preview / draft only)
    finalize        shared bleed + PNG encoding for both engines
    render_cycles   real Blender/Cycles render: hair Curves -> 13 PBR maps
    _cycles_worker  in-Blender worker (hair curves, passes, 2x supersampling)
    preview         preview sheets
    bake            orchestration: recipe -> PNGs + manifest / atlas (map selection)
    cli             command line interface
"""

__version__ = "0.7.0"
ENGINE_NAME = "fiber_studio"
