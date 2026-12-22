"""What she is built on and from, and what launches her: keel blocks, shores, ribbands, staging, ways and cradle, set by her own
hull (`yard` of the building rules). It is no part of her: `works` gives it by lot, and the steps say when a lot goes up and comes down."""
import functools

import numpy as np

from . import mesh as M
from .parts import Timber

SKIN = ("plank", "garboard", "wale", "transom plank")


class Shape:
    """The outside of some timbers, cut across at any station."""

    def __init__(self, timbers):
        self.T = np.vstack([t.mesh.V[t.mesh.F] for t in timbers])
        self.lo, self.hi = self.T.reshape(-1, 3).min(0), self.T.reshape(-1, 3).max(0)
        self.cut = functools.cache(self._cut)

    def _cut(self, x):
        """The segments (y, |z|) its faces leave in the plane at x."""
        T = self.T[(self.T[:, :, 0].min(1) < x) & (self.T[:, :, 0].max(1) > x)]
        out = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            P, Q = T[:, a], T[:, b]
            d = Q[:, 0] - P[:, 0]
            s = np.divide(x - P[:, 0], d, out=np.full(len(T), -1.0), where=np.abs(d) > 1e-12)
            R = P + s[:, None] * (Q - P)
            R[(s < 0) | (s > 1)] = np.nan
            out.append(np.stack([R[:, 1], np.abs(R[:, 2])], 1))
        E = np.stack(out, 1)
        E = E[np.isnan(E[:, :, 0]).sum(1) == 1]
        return np.array([e[~np.isnan(e[:, 0])] for e in E]).reshape(-1, 2, 2)

    def _at(self, x, v, k):
        """The other of (y, |z|) wherever coordinate k is v."""
        E = self.cut(x)
        E = E[(E[:, :, k].min(1) <= v) & (E[:, :, k].max(1) >= v)]
        d = E[:, 1, k] - E[:, 0, k]
        s = np.divide(v - E[:, 0, k], d, out=np.zeros(len(E)), where=np.abs(d) > 1e-12)
        return E[:, 0, 1 - k] + s * (E[:, 1, 1 - k] - E[:, 0, 1 - k])

    def breadth(self, x, y):
        q = self._at(x, y, 0)
        return q.max() if len(q) else 0.0

    def bottom(self, x, z):
        q = self._at(x, z, 1)
        return q.min() if len(q) else None

    def widest(self, x0, x1, y0, y1):
        return max(self.breadth(x, y) for x in np.linspace(x0, x1, 4) for y in np.arange(y0, y1 + 0.01, 0.25))


def baulk(points, wide, high, level=False):
    """A squared timber along a line; `level`: its wide side stays level and its ends plumb, else square to its run."""
    P = np.asarray(points, float)
    T = np.gradient(P, axis=0) if len(P) > 2 else np.tile(P[-1] - P[0], (len(P), 1))
    T /= np.linalg.norm(T, axis=1)[:, None]
    up = np.array([0, 1.0, 0]) if np.abs(T[:, 1]).max() < 0.95 else np.array([1.0, 0, 0])
    S = np.cross(T, up)
    S /= np.linalg.norm(S, axis=1)[:, None]
    N = np.tile(up, (len(P), 1)) if level else np.cross(S, T)
    m = M.loft([np.array([p + a * s * wide / 2 + b * n * high / 2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]) for p, s, n in zip(P, S, N)])
    return m if m.volume() > 0 else m.flipped()


class Yard:
    def __init__(self, ship, P):
        self.P, self.lots = P, {}
        by = lambda kinds: [t for t in ship.timbers.values() if t.kind in kinds]
        self.hull = Shape(by(SKIN))
        self.sides = Shape(by(SKIN + ("channel", "postario", "rail")))
        self.backbone = Shape(by(("keel", "stem", "post")))
        self.keel = Shape(by(("keel",)))
        self.frames = [t for t in ship.timbers.values() if t.name.startswith("frame ")]
        self.ground = self.keel.lo[1] - P["under"]
        stations = np.arange(np.ceil(self.hull.lo[0]) + P["bay"], self.hull.hi[0] - P["bay"] / 2, P["bay"])
        self.stations = stations
        self.blocks()
        lines = self.ribbands()
        self.shores(lines)
        self.ends()
        self.staging()
        self.ways()

    def add(self, lot, name, kind, mesh, grain=(1, 0, 0)):
        q = self.lots.setdefault(lot, [])
        q.append(Timber(f"{name} {len(q) + 1}, {lot}", kind, 0, mesh, grain, "the yard", "pine"))

    def both(self, lot, name, kind, points, wide, high, level=False):
        for s in (1, -1):
            self.add(lot, name, kind, baulk(np.asarray(points, float) * (1, 1, s), wide, high, level), np.subtract(points[-1], points[0]))

    def blocks(self):
        for x in np.arange(self.keel.lo[0] + 0.5, self.keel.hi[0], self.P["block"]):
            top = self.keel.bottom(x, 0.05)
            if top is None:
                continue
            n = max(1, round((top - self.ground) / 0.4))
            for i in range(n):
                h = (top - self.ground) / n
                self.add("keel blocks", "keel block", "keel block", M.box((x - 0.2, self.ground + i * h, -0.6), (x + 0.2, self.ground + (i + 1) * h, 0.6)), (0, 0, 1))

    def ribbands(self):
        """The four lines: (height by station, half breadth by station), each a run of points along the frames."""
        F = {}
        for t in self.frames:
            part = "floor" if " floor" in t.name else " ".join(t.name.split()[2:4])
            F.setdefault(t.name.split()[1], {}).setdefault(part, []).append(t)
        mid = [x for t in self.frames if t.stage == self.P["stage"] for x in t.mesh.bounds[:, 0]]
        low = lambda q: min(t.mesh.bounds[0, 1] for t in q)
        lines = {"turn": ("low ribbands", "floor", lambda a, b: b - 0.12),
                 "half": ("low ribbands", "futtock 1", lambda a, b: (a + b) / 2),
                 "first heads": ("low ribbands", "futtock 1", lambda a, b: b - 0.2),
                 "second heads": ("upper ribbands", "futtock 2", lambda a, b: b - 0.2)}
        out = {}
        for name, (lot, need, height) in lines.items():
            at = sorted((Shape(f[need]) for f in F.values() if need in f and low(f[need]) < 5.5), key=lambda s: s.lo[0])
            X = [(s.lo[0] + s.hi[0]) / 2 for s in at]
            fit = np.polynomial.Polynomial.fit(X, [height(s.lo[1], s.hi[1]) for s in at], 4)
            row = [(x, fit(x), b + 0.04) for x, s in zip(X, at) if (b := s.breadth(x, fit(x))) > 0.3]
            out[name] = np.array(row)
            runs = [[p for p in row if p[0] < min(mid)], [p for p in row if p[0] > max(mid)]] if name == "turn" else [row]
            for run in runs:
                if len(run) > 1:
                    self.both(lot, f"ribband at the {name}", "ribband", run, 0.073, 0.11, True)
        return out

    def shores(self, lines):
        for name, lean in (("turn", 0.45), ("first heads", 0.5)):
            q = lines[name]
            for x in self.stations:
                if not q[0, 0] <= x <= q[-1, 0]:
                    continue
                y, z = np.interp(x, q[:, 0], q[:, 1]), np.interp(x, q[:, 0], q[:, 2])
                self.both("shores", "shore", "shore", [(x, y - 0.06, z + 0.08), (x, self.ground, z + 0.08 + lean * (y - self.ground))], 0.15, 0.15)

    def ends(self):
        y = 5.0
        for up in (y, y - 2.5):
            e = max(p for p in np.linspace(self.keel.hi[0] - 4, self.backbone.hi[0], 90) if (b := self.backbone.bottom(p, 0.05)) is not None and b < up)
            self.both("stem shores", "stem shore", "shore", [(e + 0.12, up, 0.12), (e + 0.5, self.ground, 0.12 + 0.6 * (up - self.ground))], 0.16, 0.16)
        for up in (y, y - 1.5):                          # in the gap of the staging nearest her transom
            x, z = self.stations[0], self.hull.breadth(self.stations[0], up) + 0.08
            self.both("stern shores", "stern shore", "shore", [(x, up, z), (x, self.ground, z + 0.4 * (up - self.ground))], 0.16, 0.16)

    def staging(self):
        P, top = self.P, lambda a, b: max(self.hull.cut(x)[:, :, 0].max() for x in np.linspace(a, b, 4))
        near = lambda a, b, y: self.hull.widest(a, b, max(y, 0.8), min(y + 1.8, top(a, b))) + 0.3
        bays = [(a + P["gap"] / 2, b - P["gap"] / 2) for a, b in zip(self.stations - P["bay"], self.stations)]
        for a, b in bays:
            high = top(a, b)
            out = self.sides.widest(a, b, 1, high) + 1.25
            for s in (1, -1):
                self.bay(lambda u, v: (a + u * (b - a), s * v), out, lambda y: near(a, b, y), high)
        stern = lambda y: min((x for x in np.linspace(self.hull.lo[0] - 0.1, self.hull.lo[0] + 6, 120) if len(E := self.hull.cut(x)) and (E[:, :, 0].min() < y + 1.8) and (E[:, :, 0].max() > y)), default=self.hull.lo[0])
        high = top(self.hull.lo[0] + 0.1, self.hull.lo[0] + 0.6)
        last = min(bays)                                     # (where the side bays come in under her stern, hers ends at theirs)
        self.bay(lambda u, v: (-v, -2.4 + u * 4.8), 1.25 - self.hull.lo[0], lambda y: max(0.3 - stern(y), 0.2 - last[0] if near(*last, y) < 2.4 else 0), high)

    def bay(self, place, out, reach, high):
        """One bay of staging: two poles, and at each lift two bearers from them to the hull, the boards on these and a rail. `place`: where a
        point is, by its share of the bay's length and how far off her middle it stands; `reach`: how near the hull a lift may come."""
        P = self.P
        p = lambda u, y, v: np.array([place(u, v)[0], y, place(u, v)[1]])
        lifts = [(k, self.ground + (k + 1) * P["lift"] - 0.3) for k in range(5)]
        lifts = [(k, y) for k, y in lifts if y + 0.9 < high]
        for k, y in lifts:
            lot, foot = f"staging {k + 1}", self.ground if k == 0 else y - P["lift"] + 1
            inner = min(reach(y), out - 0.6)
            for u in (0.02, 0.98):
                self.add(lot, "pole", "pole", baulk([p(u, foot, out), p(u, y + 1, out)], 0.12, 0.12), (0, 1, 0))
                self.add(lot, "bearer", "pole", baulk([p(u, y - 0.06, inner - 0.25), p(u, y - 0.06, out + 0.1)], 0.1, 0.12), (0, 0, 1))
            n = max(1, int((out - 0.1 - inner) / P["plank"]))
            for i in range(n):
                v = out - 0.1 - (i + 0.5) * P["plank"]
                self.add(lot, "staging board", "staging board", baulk([p(-0.03, y + 0.02, v), p(1.03, y + 0.02, v)], P["plank"] - 0.02, 0.04))
            self.add(lot, "staging rail", "pole", baulk([p(0.0, y + 0.95, out + 0.1), p(1.0, y + 0.95, out + 0.1)], 0.08, 0.08))

    def ways(self):
        P, z, g = self.P, self.P["way"], self.ground
        a, b = self.hull.lo[0] - P["run"], self.keel.hi[0]
        for lo in np.arange(a, b, 8.0):
            self.both("ground ways", "ground way", "ground way", [(lo, g + 0.15, z), (min(lo + 8, b), g + 0.15, z)], 0.5, 0.3)
        Q = [x for x in np.arange(self.keel.lo[0] - 1, self.keel.hi[0] + 1, 0.5) if self.hull.bottom(x, z) is not None and self.hull.bottom(x, z) < 4.5]
        top = g + 0.6
        self.both("cradle", "sliding way", "cradle", [(Q[0] - 0.4, g + 0.45, z), (Q[-1] + 0.4, g + 0.45, z)], 0.4, 0.3)
        ends = Q[1:2 * P["poppets"]:2] + Q[-2 * P["poppets"]::2]
        for x in Q[::2] + [x for x in ends if x not in Q[::2]]:
            y = min(self.hull.bottom(x, z + d) or 9 for d in (-0.1, 0.1))
            if y - top > 0.05:
                self.both("cradle", "poppet" if y - top > 0.8 else "packing", "cradle", [(x, top, z), (x, y, z)], 0.2, 0.2)
        self.both("cradle", "poppet ribband", "cradle", [(Q[0], top + 0.5, z + 0.16), (Q[0] + 4, top + 0.5, z + 0.16)], 0.1, 0.2)


def works(ship, P):
    """{a lot: its timbers}."""
    return Yard(ship, P).lots
