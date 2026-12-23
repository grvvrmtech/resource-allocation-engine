"""Travel-time helpers: distance, the fitted estimate, and shortest-path repair."""
from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

import numpy as np


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Straight-line distance."""
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(min(1.0, h)))


def fit(distance: np.ndarray, minutes: np.ndarray) -> tuple[float, float]:
    """Least-squares minutes = base + per_km * distance, kept physically sensible."""
    design = np.column_stack([np.ones_like(distance), distance])
    base, slope = np.linalg.lstsq(design, minutes, rcond=None)[0]
    if base < 0:  # a negative constant would give negative times for near neighbours
        base, slope = 0.0, float(distance @ minutes / (distance @ distance))
    return float(base), float(slope)


def shortest_paths(t: np.ndarray, through: np.ndarray) -> np.ndarray:
    """Floyd-Warshall. Afterwards no detour is quicker than going direct.

    Averages of real trips can violate that, and the exact solver relies on it.
    `through[j]` is the driving time from the first to the last stop inside place j:
    a truck cannot cross a delivery block for free.
    """
    t = np.array(t, float)
    for via in range(len(t)):
        np.minimum(t, t[:, via, None] + through[via] + t[None, via, :], out=t)
    np.fill_diagonal(t, 0.0)
    return t
