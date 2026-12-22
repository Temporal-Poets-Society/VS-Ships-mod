"""The sails' cloth: a grid of points hung between its spar and its clews, blown out by the wind as a membrane, and held by what it touches.

A sail moves only along its own `N`, level and square to its chord. Pressure pushes it there, its edges pull it flat, and every
rope or spar that crosses it sets a bound: what stands `behind` (its mast, the shrouds, the top) it can't pass aft, its stay it
can't pass forward. So a sail taken aback lies on its mast, and one braced up sharp lies on the lee shrouds, as they do at sea.
"""
import numpy as np

from . import gear as G
from . import mesh as M

SHAPES = {}
THICK, CLEAR = 0.016, 0.035                                  # the cloth as drawn; what it keeps from a rope


class Cloth:
    """`P` rows from the spar to the foot, columns across; `fixed` marks the points that are held."""

    def __init__(self, P, N, fixed, held=0.0):
        self.P, self.N, self.fixed = np.asarray(P, float), G.unit(N), fixed
        self.held = np.zeros(fixed.shape) if np.isscalar(held) else held
        self.A = np.cross([0.0, 1.0, 0.0], self.N)           # across, level

    def blow(self, belly, behind=(), ahead=()):
        """Blown out by `belly` metres at its fullest, between segments (a, b, r) behind it and ahead of it."""
        P, N = self.P, self.N
        lo, hi = np.full(P.shape[:2], -np.inf), np.full(P.shape[:2], np.inf)
        across = np.linalg.norm(np.diff(P, axis=1), axis=2)
        down = np.linalg.norm(np.diff(P, axis=0), axis=2)
        cell = 1.05 * max(np.median(across), np.median(down))
        q = np.stack([P @ self.A, P[..., 1]], -1)
        for lines, sg in ((behind, 1), (ahead, -1)):
            for a, b, r in lines:
                p0, p1 = (np.array([e @ self.A, e[1]]) for e in (a, b))
                d = p1 - p0
                t = np.clip(((q - p0) @ d) / max(d @ d, 1e-9), 0, 1)
                near = np.linalg.norm(q - (p0 + t[..., None] * d), axis=2) < cell + r
                v = (a + t[..., None] * (b - a)) @ N - P @ N + sg * (r + CLEAR)
                if sg > 0:
                    lo = np.where(near, np.maximum(lo, v), lo)
                else:
                    hi = np.where(near, np.minimum(hi, v), hi)
        key = self.fixed.tobytes()                           # the free shapes are one for every sail of as many points
        if key not in SHAPES:
            SHAPES[key] = self._solve(1.0, held=np.zeros(P.shape[:2])), self._solve(0.0, held=np.where(self.held != 0, 1.0, 0.0))
        free, full = SHAPES[key][0], np.abs(SHAPES[key][0]).max()
        base = SHAPES[key][1] * np.abs(self.held).max() if np.abs(self.held).max() > 0 else np.zeros(P.shape[:2])
        v = self._solve(belly / full, lo, np.maximum(hi, lo), base + free * belly / full) if full > 1e-9 else base
        self.V = P + v[..., None] * N
        self.touch = float(np.mean(((v <= lo + 1e-6) | (v >= hi - 1e-6))[~self.fixed]))
        return self

    def _solve(self, p, lo=-np.inf, hi=np.inf, v=None, held=None):
        held = np.where(self.fixed, self.held if held is None else held, 0.0)
        v = held.copy() if v is None else np.where(self.fixed, held, np.clip(v, lo, hi))
        n, m = v.shape
        scale = 1.0 / (n * m)
        for k in range(900 if np.isscalar(lo) else 160):
            w = np.pad(v, 1, mode="edge")
            u = 0.25 * (w[:-2, 1:-1] + w[2:, 1:-1] + w[1:-1, :-2] + w[1:-1, 2:]) + p * scale
            # a free edge: its bolt-rope pulls along it
            for s in ((slice(1, -1), 0), (slice(1, -1), -1)):
                u[s] = 0.4 * (v[:-2, s[1]] + v[2:, s[1]]) + 0.2 * v[1:-1, 1 if s[1] == 0 else -2] + 0.5 * p * scale
            u[-1, 1:-1] = 0.4 * (v[-1, :-2] + v[-1, 2:]) + 0.2 * v[-2, 1:-1] + 0.5 * p * scale
            v = np.where(self.fixed, held, np.clip(u, lo, hi))
        return v

    def mesh(self, rows=slice(None)):
        """The cloth as a closed sheet, faceted."""
        V = self.V[rows]
        n, m = V.shape[:2]
        i, j = (g.ravel() for g in np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij"))
        at = lambda a, b: a * m + b
        q = np.stack([at(i, j), at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)], 1)
        F = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        rim = np.r_[at(0, np.arange(m - 1)), at(np.arange(n - 1), m - 1), at(n - 1, np.arange(m - 1, 0, -1)), at(np.arange(n - 1, 0, -1), 0)]
        nxt, k = np.roll(rim, -1), n * m
        side = np.vstack([np.stack([nxt, rim, rim + k], 1), np.stack([nxt, rim + k, nxt + k], 1)])
        W = V.reshape(-1, 3)
        return G.right(M.Mesh(np.vstack([W + 0.5 * THICK * self.N, W - 0.5 * THICK * self.N]), np.vstack([F, F[:, ::-1] + k, side])))

    def edge(self, r):
        """The bolt-rope's way down one leech, along the foot and up the other, sewn on its after side."""
        V = self.V
        n = np.cross(np.gradient(V, axis=0), np.gradient(V, axis=1))
        n /= np.linalg.norm(n, axis=2)[..., None]
        V = V - (0.5 * THICK + 1.16 * r + 0.003) * n * np.sign(np.sum(n * self.N))
        return np.vstack([V[:, 0], V[-1, 1:-1], V[::-1, -1]])
