"""PNG writer (8/16-bit, gray / gray+alpha / RGB / RGBA) with no external dependencies.

Arrays are passed in standard image orientation (row 0 = top).
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np

PNG_SIG = b"\x89PNG\r\n\x1a\n"

COLOR_TYPE_NAMES = {
    0: "gray",
    2: "rgb",
    4: "gray_alpha",
    6: "rgba",
}


def _chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag)
    crc = zlib.crc32(data, crc)
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc & 0xFFFFFFFF)


def write_png(path, arr: np.ndarray, compress_level: int = 6) -> None:
    """Write a NumPy array as a PNG.

    Accepts shapes (H, W), (H, W, 2), (H, W, 3) or (H, W, 4) with uint8 or uint16 dtypes.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(arr)
    if arr.dtype == np.uint8:
        bit_depth = 8
    elif arr.dtype == np.uint16:
        bit_depth = 16
    else:
        raise TypeError(f"Unsupported PNG dtype: {arr.dtype}")

    if arr.ndim == 2:
        channels = 1
        color_type = 0
        h, w = arr.shape
    elif arr.ndim == 3 and arr.shape[2] in (2, 3, 4):
        channels = arr.shape[2]
        color_type = {2: 4, 3: 2, 4: 6}[channels]
        h, w, _ = arr.shape
    else:
        raise ValueError(f"Unsupported PNG array shape: {arr.shape}")

    if bit_depth == 8:
        rows = arr.reshape(h, w * channels).astype(np.uint8, copy=False)
    else:
        rows = arr.reshape(h, w * channels).astype(">u2", copy=False)
    raw = np.empty((h, rows.shape[1] * (bit_depth // 8) + 1), dtype=np.uint8)
    raw[:, 0] = 0  # filter None
    raw[:, 1:] = rows.view(np.uint8).reshape(h, -1)
    data = zlib.compress(raw.tobytes(), compress_level)

    ihdr = struct.pack(">IIBBBBB", w, h, bit_depth, color_type, 0, 0, 0)
    out = bytearray(PNG_SIG)
    out += _chunk(b"IHDR", ihdr)
    out += _chunk(b"IDAT", data)
    out += _chunk(b"IEND", b"")
    path.write_bytes(bytes(out))


def read_png_header(path) -> dict:
    """Read an IHDR PNG header (for validation and tests)."""
    data = Path(path).read_bytes()
    if data[:8] != PNG_SIG:
        raise ValueError("Not a PNG file")
    length, tag = struct.unpack(">I4s", data[8:16])
    if tag != b"IHDR" or length != 13:
        raise ValueError("Invalid IHDR")
    w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", data[16:29])
    return {
        "width": w,
        "height": h,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "channels": {0: 1, 2: 3, 4: 2, 6: 4}.get(color_type, 0),
        "color": COLOR_TYPE_NAMES.get(color_type, "?"),
        "bytes": len(data),
    }
