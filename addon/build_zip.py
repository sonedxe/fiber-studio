"""Package the Fiber Studio add-on as an installable Blender extension.

Usage (from any folder):
    python3 addon/build_zip.py

Creates dist/fiber_studio-<version>.zip. In Blender:
    Edit > Preferences > Extensions > (top-right menu) Install from Disk...
    and select the zip.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "fiber_studio"
DIST = HERE.parent / "dist"


def main() -> Path:
    manifest = (SRC / "blender_manifest.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', manifest, flags=re.M)
    version = m.group(1) if m else "0.0.0"
    DIST.mkdir(parents=True, exist_ok=True)
    out = DIST / f"fiber_studio-{version}.zip"
    files = [p for p in sorted(SRC.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, Path("fiber_studio") / p.relative_to(SRC))
    print(f"[zip] {out}  ({out.stat().st_size} bytes, {len(files)} files)")
    return out


if __name__ == "__main__":
    main()
