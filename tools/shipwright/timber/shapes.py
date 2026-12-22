"""Plane curves and small helpers the timber build draws with."""
import numpy as np


def line(a, b, n):
    t = np.linspace(0, 1, n)[:, None]
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def bezier(p0, p1, p2, p3, n):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


def dedupe(P, eps=1e-9):
    if len(P) < 2:
        return P
    keep = np.concatenate([[True], np.linalg.norm(np.diff(P, axis=0), axis=1) > eps])
    return P[keep]


def ease(kind, a, b, u):
    """From a to b as u goes 0 to 1 (the design schema's sheer eases)."""
    u = np.clip(u, 0, 1)
    if kind == "level":
        return np.full_like(u, b)
    if kind == "line":
        return a + (b - a) * u
    if kind == "quadratic-out":
        return b + (a - b) * (1 - u) ** 2
    if kind == "quadratic-in":
        return a + (b - a) * u ** 2
    if kind == "ellipse-out":
        return b + (a - b) * (1 - np.sqrt(np.clip(1 - (1 - u) ** 2, 0, 1)))
    if kind == "ellipse-in":
        return a + (b - a) * (1 - np.sqrt(np.clip(1 - u ** 2, 0, 1)))
    raise ValueError(f"unknown ease {kind!r}")
