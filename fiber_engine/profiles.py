"""Smooth 1D profiles (monotone PCHIP) and density sampling."""

from __future__ import annotations

import numpy as np


def _as_points(points) -> tuple[np.ndarray, np.ndarray]:
    arr = np.asarray(points, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError(f"Invalid profile (expected [[x, y], ...]): {points!r}")
    order = np.argsort(arr[:, 0])
    arr = arr[order]
    # drop duplicate x values
    keep = np.concatenate([[True], np.diff(arr[:, 0]) > 1e-12])
    arr = arr[keep]
    return arr[:, 0], arr[:, 1]


def pchip_profile(points, x):
    """Monotone cubic Hermite interpolation (Fritsch-Carlson).

    Shape preserving: no overshoot. One point returns a constant, two points
    are piecewise linear.
    """
    xs, ys = _as_points(points)
    x = np.asarray(x, dtype=np.float64)
    if xs.size == 1:
        return np.full_like(x, ys[0], dtype=np.float64)
    if xs.size == 2:
        return np.interp(x, xs, ys)

    h = np.diff(xs)
    d = np.diff(ys) / h
    n = xs.size
    m = np.zeros(n, dtype=np.float64)
    # endpoints: one-sided slope (standard PCHIP)
    m[0] = d[0]
    m[-1] = d[-1]
    for k in range(1, n - 1):
        if d[k - 1] * d[k] <= 0.0:
            m[k] = 0.0
        else:
            w1 = 2.0 * h[k] + h[k - 1]
            w2 = h[k] + 2.0 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    # standard endpoint slope limiter
    def _end_slope(h0, h1, d0, d1):
        s = ((2.0 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        if np.sign(s) != np.sign(d0):
            return 0.0
        if np.sign(d0) != np.sign(d1) and abs(s) > 3.0 * abs(d0):
            return 3.0 * d0
        return s

    if n > 2:
        m[0] = _end_slope(h[0], h[1], d[0], d[1])
        m[-1] = _end_slope(h[-1], h[-2], d[-1], d[-2])

    xc = np.clip(x, xs[0], xs[-1])
    idx = np.clip(np.searchsorted(xs, xc, side="right") - 1, 0, n - 2)
    x0 = xs[idx]
    hk = h[idx]
    t = (xc - x0) / hk
    t2 = t * t
    t3 = t2 * t
    h00 = 2 * t3 - 3 * t2 + 1
    h10 = t3 - 2 * t2 + t
    h01 = -2 * t3 + 3 * t2
    h11 = t3 - t2
    y = h00 * ys[idx] + h10 * hk * m[idx] + h01 * ys[idx + 1] + h11 * hk * m[idx + 1]
    # out of range: constant (for x < xs[0] the clamp uses the first span)
    return y


def sample_density(rng: np.random.Generator, density_points, n: int) -> np.ndarray:
    """Sample n values of x in [0, 1] from a density profile [[x, weight], ...]."""
    if density_points is None:
        density_points = [[0.0, 1.0], [1.0, 1.0]]
    grid = np.linspace(0.0, 1.0, 2049)
    dens = np.clip(pchip_profile(density_points, grid), 0.0, None)
    dens[np.abs(grid - 0.0) < 1e-9] = dens[1] if density_points[0][0] <= 0.0 else 0.0
    # integrate (trapezoid rule)
    cdf = np.concatenate([[0.0], np.cumsum(0.5 * (dens[1:] + dens[:-1]) * np.diff(grid))])
    if cdf[-1] <= 0.0:
        raise ValueError("Density profile is all zero")
    cdf /= cdf[-1]
    # enforce strict monotonicity for inversion
    for i in range(1, cdf.size):
        if cdf[i] <= cdf[i - 1]:
            cdf[i] = cdf[i - 1] + 1e-12
    u = rng.random(n)
    x = np.interp(u, cdf, grid)
    return np.sort(x)
