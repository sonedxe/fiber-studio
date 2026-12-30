"""Real render engine: Blender hair Curves -> Cycles -> PBR maps.

Every strand becomes a **native Blender hair curve** (Curves) rendered with
Cycles (orthographic camera, `cycles_curves.shape = 'THICK'`) with real
supersampling (render at N× then coverage-weighted box reduction):

    normal   -> Geometry.Normal of the curve (camera space = OpenGL +Y tangent)
    color    -> emission of the root->tip color (Col attribute, linear -> sRGB)
    alpha    -> real render coverage (film_transparent)
    depth    -> normalized View Z Depth (0.5 = plane)
    ao       -> ShaderNodeAmbientOcclusion ray-traced in Cycles at low resolution
                (clump scale: smooth occlusion between clumps, no per-fiber speckle)
    flow     -> strand XY tangent (Flow attribute)
    root     -> Hair Info Intercept (0 root -> 1 tip)
    strand_id-> Hair Info Random (per strand)
    clump_id -> Clump attribute (per clump)
    specular / translucency -> masks derived from the rendered maps
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from .finalize import box_blur2d, finalize_maps
from .lashes import StrandSet

WORKER = Path(__file__).with_name("_cycles_worker.py")

# Occlusion: raw ray-traced AO is subtle on thin strands; a gentle curve is
# applied so contact shadow is visible in the map.
AO_GAIN = 1.20
AO_FLOOR = 0.35


def find_blender(explicit: str | os.PathLike | None = None) -> str | None:
    """Locate the Blender executable (explicit > FIBER_BLENDER > PATH > common locations)."""
    if explicit:
        return str(explicit)
    env = os.environ.get("FIBER_BLENDER")
    if env and Path(env).exists():
        return env
    for name in ("blender", "Blender"):
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        "/Applications/Blender.app/Contents/MacOS/Blender",
        "/Applications/Blender/Blender.app/Contents/MacOS/Blender",
        str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender"),
        r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
        "/usr/bin/blender",
        "/snap/bin/blender",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def _save_strands(strandset: StrandSet, path: Path) -> None:
    np.savez_compressed(
        path,
        points=np.asarray(strandset.points, dtype=np.float32),
        t=np.asarray(strandset.t, dtype=np.float32),
        radius=np.asarray(strandset.radius, dtype=np.float32),
        alpha_prof=np.asarray(strandset.alpha_prof, dtype=np.float32),
        root_col=np.asarray(strandset.root_col, dtype=np.float32),
        tip_col=np.asarray(strandset.tip_col, dtype=np.float32),
        color_pow=np.float32(strandset.color_pow),
        strand_id=np.asarray(strandset.strand_id, dtype=np.float32),
        clump_id=np.asarray(strandset.clump_id, dtype=np.float32),
    )


def render_cell_cycles(
    strandset: StrandSet,
    cell_w: int,
    cell_h: int,
    *,
    bleed_h: float = 0.035,
    data_bleed_h: float = 0.0015,
    cutout: tuple[float, float] = (0.10, 0.50),
    fallback_rgb=(0.62, 0.52, 0.45),
    samples: int = 16,
    ao_samples: int = 64,
    ao_node_samples: int = 16,
    ao_dist_h: float = 0.03,
    ao_div: int = 8,
    ao_blur_px: float = 2.0,
    render_scale: int = 2,
    denoise_ao: bool = False,
    min_radius_px: float = 0.35,
    z_depth: float = 0.05,
    seed: int = 0,
    blender_bin: str | os.PathLike | None = None,
    timeout: float = 600.0,
    keep_work: str | os.PathLike | None = None,
) -> dict:
    """Render a StrandSet with Blender/Cycles and return the 13 final maps.

    Same output interface as raster.render_cell(): {"maps", "stats", "aux", "aspect"}.
    """
    W = int(cell_w)
    H = int(cell_h)
    A = W / float(H)
    if abs(A - float(strandset.aspect)) > 1e-3:
        raise ValueError(
            f"Cell aspect ({A:.4f}) does not match the StrandSet aspect ({strandset.aspect:.4f}). "
            "Generate strands with aspect=cell_w/cell_h."
        )
    blender = find_blender(blender_bin)
    if not blender or not Path(blender).exists():
        raise RuntimeError(
            "Blender was not found for the real render engine (Cycles). "
            "Install Blender 5.x, set FIBER_BLENDER=/path/to/Blender, or use backend='raster'."
        )

    tmp_ctx = None
    if keep_work:
        work = Path(keep_work)
        work.mkdir(parents=True, exist_ok=True)
    else:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="fiber_cycles_")
        work = Path(tmp_ctx.name)

    t0 = time.time()
    try:
        strands_path = work / "strands.npz"
        _save_strands(strandset, strands_path)
        job = {
            "strands": str(strands_path),
            "width": W,
            "height": H,
            "z_depth": float(z_depth),
            "samples": int(samples),
            "ao_samples": int(ao_samples),
            "ao_node_samples": int(ao_node_samples),
            "ao_dist_h": float(ao_dist_h),
            "ao_div": int(ao_div),
            "ao_blur_px": float(ao_blur_px),
            "render_scale": int(render_scale),
            "denoise_ao": bool(denoise_ao),
            "min_radius_px": float(min_radius_px),
            "seed": int(seed),
            "passes": ["normal", "color", "flow", "pack", "depth", "ao"],
        }
        job_path = work / "job.json"
        job_path.write_text(json.dumps(job), encoding="utf-8")
        cmd = [str(blender), "-b", "--factory-startup", "-P", str(WORKER), "--", str(job_path)]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")},
        )
        passes_path = work / "passes.npz"
        if proc.returncode != 0 or not passes_path.exists():
            tail = "\n".join((proc.stderr or proc.stdout or "").splitlines()[-12:])
            raise RuntimeError(f"Cycles render failed (exit code {proc.returncode}).\n{tail}")
        res = np.load(passes_path)
        meta = {}
        meta_path = work / "meta.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        arrays = {k: res[k].astype(np.float32) for k in res.files}
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()

    alpha = np.clip(arrays["alpha"], 0.0, 1.0)
    valid = alpha > 0.0

    # normal: render normal in camera space (= OpenGL +Y tangent)
    nvec = arrays["normal"] * 2.0 - 1.0
    nlen = np.linalg.norm(nvec, axis=-1, keepdims=True)
    nvec = np.where(nlen > 1e-6, nvec / np.maximum(nlen, 1e-6), np.array([0.0, 0.0, 1.0], dtype=np.float32))

    flow = (arrays["flow_rgb"][..., :2] - 0.5) * 2.0
    depth = arrays["depth"]
    pack = arrays["pack_rgb"]
    root = pack[..., 0]
    sid = pack[..., 1]
    cid = pack[..., 2]

    ao_raw = np.clip(arrays["ao"], 0.0, 1.0)
    ao = np.clip(1.0 - AO_GAIN * (1.0 - ao_raw), AO_FLOOR, 1.0).astype(np.float32)

    # Masks derived from the rendered maps
    nz = np.clip(nvec[..., 2], 0.0, 1.0)
    var = 0.72 + 0.56 * sid
    spec = np.clip(
        0.62 * (0.28 + 0.72 * nz) * (1.0 - 0.38 * root) * var * (0.55 + 0.45 * ao),
        0.0, 1.0,
    ).astype(np.float32)
    r_ao = max(2, int(round(0.022 * H)))
    dens = box_blur2d(alpha, r_ao, passes=2)
    transl = np.clip(dens * 0.92, 0.0, 1.0).astype(np.float32)

    render_total = time.time() - t0
    res_final = finalize_maps(
        alpha,
        rgb_lin=arrays["color_lin"],
        normal=nvec,
        tangent=flow,
        depth=depth,
        root=root,
        strand_id=sid,
        clump_id=cid,
        ao=ao,
        specular=spec,
        translucency=transl,
        valid=valid,
        bleed_h=bleed_h,
        data_bleed_h=data_bleed_h,
        cutout=cutout,
        fallback_rgb=fallback_rgb,
        extra_stats={
            "backend": "cycles",
            "engine": "hair_curves",
            "samples": int(samples),
            "ao_samples": int(ao_samples),
            "ao_node_samples": int(ao_node_samples),
            "ao_dist_h": float(ao_dist_h),
            "ao_div": int(ao_div),
            "ao_blur_px": float(ao_blur_px),
            "render_scale": int(render_scale),
            "render_size": meta.get("render_size"),
            "curves": meta.get("curves"),
            "z_depth": float(z_depth),
            "render_seconds": round(render_total, 2),
            "worker_timings": meta.get("timings", {}),
        },
    )
    return res_final
