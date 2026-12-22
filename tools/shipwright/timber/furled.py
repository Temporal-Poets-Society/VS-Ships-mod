"""A sail rolled up on its yard: the canvas as one long bundle under the yard, and the gaskets that tie it there.

The bundle holds what canvas hangs at each place along the yard, with more of a square sail's in its middle (the bunt), and is drawn in where
a gasket goes round it. The game lets it grow as the sail is taken in and draws the gaskets once it is all up (PartMotion.RollMatrix).
"""
import numpy as np

from . import mesh as M

FULL = 0.068                                                 # radius of the bundle: this times the root of the canvas's depth (m)
LEAST = 0.07
TIES = 1.15                                                  # m between gaskets
PINCH = 0.80                                                 # how far in one draws it
SIDES = 10
ROPE = 0.022
LUMPS = ((0.07, 2.9, 2, 0.6), (0.05, 5.3, 3, 2.1), (0.04, 9.7, 1, 4.0))      # folds: depth, waves a metre along, round it, where they begin


def depth(V, at, along, u):
    """How deep the canvas hangs at places u along the yard."""
    s = (V - at) @ along
    off = np.linalg.norm((V - at) - np.outer(s, along), axis=1)
    return np.array([off[np.abs(s - q) < 0.8].max(initial=0.0) for q in u])


def rolled(canvas, head, yard, along, square):
    """(the bundle, [a gasket's path, ...]) of the canvas whose edge at the yard is `head` (points), under a yard (its points)."""
    at = head.mean(0)
    s = (head - at) @ along
    lo, hi = s.min() + 0.05, s.max() - 0.05
    count = max(3, int(round((hi - lo) / TIES)))
    u = np.linspace(lo, hi, 4 * count + 1)
    tie = np.arange(len(u)) % 4 == 0
    t = np.abs(np.linspace(-1, 1, len(u)))
    if square:
        area = depth(canvas, at, along, np.linspace(*np.percentile((canvas - at) @ along, (2, 98)), 24)).mean() * np.ptp((canvas - at) @ along)
        deep = area / (hi - lo) * (1.35 - 0.9 * t ** 1.6)
    else:
        deep = np.convolve(np.pad(depth(canvas, at, along, u), 4, mode="edge"), np.ones(9) / 9, "valid")
    r = np.maximum(FULL * np.sqrt(np.maximum(deep, 0)), LEAST)
    r[[0, -1]] *= 0.6
    mid, thick = _yard(yard, at, along, u)
    out = at - mid.mean(0)
    out -= along * (out @ along)
    out /= np.linalg.norm(out)
    side = np.cross(along, out)
    C = at + np.outer(u, along)
    a = np.arange(SIDES) * 2 * np.pi / SIDES
    R = r[:, None] * np.where(tie, PINCH, 1.0)[:, None] * (1 + sum(k * np.sin(w * u[:, None] + n * a + f) for k, w, n, f in LUMPS) * ~tie[:, None])
    middle = C + out * (r * PINCH)[:, None]                  # hard up against the yard where it is tied
    V = middle[:, None] + R[..., None] * (np.cos(a)[:, None] * out * 0.94 + np.sin(a)[:, None] * side)
    ties = [_round(mid[k], thick[k] + ROPE, middle[k], r[k] * PINCH + ROPE, out, side) for k in np.nonzero(tie)[0][1:-1]]
    return _tube(V), ties


def _yard(Y, at, along, u):
    """The yard's middle and radius at places along it."""
    s = (Y - at) @ along
    rings = np.array([Y[np.abs(s - v) < 1e-3].mean(0) for v in np.unique(np.round(s, 3)) if (np.abs(s - v) < 1e-3).sum() > 4])
    far = np.array([np.linalg.norm(Y[np.abs(s - (q - at) @ along) < 2e-3] - q, axis=1).max() for q in rings])
    p = (rings - at) @ along
    order = np.argsort(p)
    return np.stack([np.interp(u, p[order], rings[order, k]) for k in range(3)], 1), np.interp(u, p[order], far[order])


def _round(a, ra, b, rb, out, side):
    """A loop tight round two circles in one plane: the yard's and the bundle's."""
    w = np.linspace(0, 2 * np.pi, 13)[:-1]
    P = np.vstack([c + r * (np.cos(w)[:, None] * out + np.sin(w)[:, None] * side) for c, r in ((a, ra), (b, rb))])
    from scipy.spatial import ConvexHull
    Q = np.stack([(P - a) @ out, (P - a) @ side], 1)
    return P[ConvexHull(Q).vertices]


def _tube(V):
    k, n = V.shape[:2]
    i, j = np.meshgrid(np.arange(k - 1), np.arange(n), indexing="ij")
    a, b, c, d = i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j
    F = [np.stack([a, b, c], 2).reshape(-1, 3), np.stack([a, c, d], 2).reshape(-1, 3)]
    ends = [np.array([[0, q + 1, q] for q in range(1, n - 1)]), np.array([[0, q, q + 1] for q in range(1, n - 1)]) + (k - 1) * n]
    m = M.Mesh(V.reshape(-1, 3), np.vstack([*F, *ends]))
    P = m.V[m.F]
    volume = (np.cross(P[:, 0], P[:, 1]) * P[:, 2]).sum()
    return m if volume > 0 else M.Mesh(m.V, m.F[:, ::-1])
