"""Stage 12: the tops (crow's nests), one on each mast `tops` in rig.json names.

A top is an eight-sided basket of square-edged staves with gaps between them, wider at the rim, round a floor on one whole level
of the grid. Under the floor two trestletrees lie fore and aft on cheeks bolted to the mast's sides, two crosstrees lie on them, and a ring of
eight pieces carries the boards' ends. The mast, and its topmast before it, pass an opening in the floor that
leaves room abaft the mast to climb through. Every piece is flat-faced. Sizes are whole, on the grid.
"""
import numpy as np

from . import mesh as M
from .parts import Timber

SIDES = 8
HALF = np.tan(np.pi / SIDES)                                 # half a side's width, of its distance from the middle


def clip(P, n, d):
    """A convex polygon's part where n.p <= d."""
    out = []
    for a, b in zip(P, np.roll(P, -1, 0)):
        sa, sb = a @ n - d, b @ n - d
        if sa <= 1e-12:
            out.append(a)
        if sa * sb < 0 and min(abs(sa), abs(sb)) > 1e-12:
            out.append(a + (b - a) * sa / (sa - sb))
    return np.array(out).reshape(-1, 2)


def area(P):
    x, y = np.roll(P, -1, 0).T if len(P) else (np.zeros(0), np.zeros(0))
    return 0.5 * float(np.sum(P[:, 0] * y - P[:, 1] * x)) if len(P) > 2 else 0.0


def common(A, B, grow=0.0):
    """The area two convex polygons (counterclockwise) share, B grown by `grow` on every side."""
    for a, b in zip(B, np.roll(B, -1, 0)):
        n = np.array([b[1] - a[1], a[0] - b[0]]) / np.linalg.norm(b - a)
        A = clip(A, n, a @ n + grow)
        if len(A) < 3:
            return 0.0
    return area(A)


class Top:
    """One mast's top: its measures, on the grid."""

    def __init__(self, rig, name):
        P = self.P = rig.P["tops"]
        q = P[name]
        self.name, self.mast, self.floor = name, rig.spars[f"{name} mast"], q["floor"]
        per = rig.B / SIDES / 2 / HALF                       # a side's distance from the middle for a beam all round
        self.sole, self.rim = per * q["sole"], per * q["around"]
        self.under = self.floor - P["board"]                 # the boards' underside
        self.seat = self.under - P["frame"][1]               # the crosstrees' and ring's, on the trestletrees
        self.low = self.seat - P["trestle"][1]
        self.side = self.floor + P["high"] - P["rim"][1]     # the staves' upper ends
        self.x, r = self.mast.at(self.floor)[0][0], self.mast.at(self.low)[1]
        self.half = r + P["cheek"]                           # the opening's half width, between the trestletrees
        ends = [self.mast.at(y) for y in (self.low, self.floor)]
        self.x0 = min(c[0] - r for c, r in ends) - P["climb"]
        self.x1 = max(c[0] + r for c, r in ends) + P["clear"]
        t = rig.spars.get(f"{name} topmast")
        if t:
            self.x1 = t.a[0] + t.r[0] + P["clear"]

    def inner(self, y):
        """The staves' inner faces' distance from the middle at a height."""
        return self.sole + (self.rim - self.sole) * (y - self.floor) / (self.side - self.floor)

    def at(self, k, d, s):
        """The point (x, z) on side k, d from the middle, s of its half width along it (-1 to 1)."""
        a = 2 * np.pi * k / SIDES
        n, t = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        return np.array([self.x, 0.0]) + d * (n + s * HALF * t)

    def octagon(self, d):
        return np.array([self.at(k, d, -1) for k in range(SIDES)])


class Tops:
    def __init__(self, rig, offset, bed):
        self.R, self.o, self.bed = rig, np.asarray(offset, float), bed

    def build(self, ship):
        for name in self.R.masts:
            if name in self.R.P.get("tops", {}):
                self._top(ship, Top(self.R, name))

    def _add(self, ship, T, name, kind, rings, grain):
        m = M.loft([np.asarray(r, float) - self.o for r in rings])
        if m.volume() < 0:
            m = m.flipped()
        ship.add(Timber(name, kind, 12, m, grain=grain, group=f"{T.name} top"))

    def _prism(self, ship, T, name, kind, plan, y0, y1, grain):
        """A flat piece: its plan (x, z) between two levels."""
        self._add(ship, T, name, kind, [[[x, y, z] for x, z in plan] for y in (y0, y1)], grain)
        self.flat.append((name, plan if area(plan) > 0 else plan[::-1], y0, y1))

    def _top(self, ship, T):
        P, nm, self.flat = T.P, f"{T.name} top", []
        across, along = (0, 0, 1), (1, 0, 0)
        box = lambda x0, x1, z0, z1: np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1]])
        wf, wt = P["frame"][0], P["trestle"][0]
        sole = T.inner(T.seat) - 0.5 * self.bed              # the ring and the boards stop just inside the staves
        assert T.x - T.x0 + wf < sole - wf and T.x1 + wf - T.x < sole - wf, f"{nm}: no room for its opening"
        # ---- what carries it
        for side, sg in (("starboard", 1), ("port", -1)):
            self._cheek(ship, T, f"{nm} cheek {side}", sg)
            z = sorted((sg * T.half, sg * (T.half + wt)))
            self._prism(ship, T, f"{nm} trestletree {side}", "nest frame", box(T.x - sole + 0.02, T.x + sole - 0.02, *z),
                        T.low, T.seat, along)
            ship.join(f"{nm} trestletree {side}", f"{nm} cheek {side}", "fay", note="on the cheek's shoulder, bolted to it")
        ring = T.octagon(sole - wf)
        for end, x in (("aft", T.x0 - wf), ("fore", T.x1)):
            plan = clip(clip(ring, np.array([-1.0, 0]), -x), np.array([1.0, 0]), x + wf)
            self._prism(ship, T, f"{nm} crosstree {end}", "nest frame", plan, T.seat, T.under, across)
        for k in range(SIDES):
            plan = np.array([T.at(k, sole - wf, -1), T.at(k, sole, -1), T.at(k, sole, 1), T.at(k, sole - wf, 1)])
            self._prism(ship, T, f"{nm} ring {k + 1}", "nest frame", plan, T.seat, T.under, self._along(k))
        # ---- the floor, its boards fore and aft
        n = max(1, int(round((sole - T.half) / P["boardWidth"])))
        z = np.linspace(T.half, sole, n + 1)
        cuts = [(a, b, None) for a, b in zip(z, z[1:])] + [(-b, -a, None) for a, b in zip(z, z[1:])]
        cuts += [(a, b, e) for a, b in ((-T.half, 0.0), (0.0, T.half)) for e in ("aft", "fore")]
        for i, (a, b, e) in enumerate(sorted(cuts, key=lambda c: (c[0], c[2] or "")), 1):
            plan = clip(clip(T.octagon(sole), np.array([0, -1.0]), -a), np.array([0, 1.0]), b)
            if e:
                plan = clip(plan, np.array([1.0, 0]), T.x0) if e == "aft" else clip(plan, np.array([-1.0, 0]), -T.x1)
            self._prism(ship, T, f"{nm} floor board {i}", "nest floor", plan, T.under, T.floor, along)
        heel = f"{T.name} topmast heel block"                # (spars.py)
        if heel in ship.timbers:
            for other in (f"{nm} trestletree starboard", f"{nm} trestletree port", f"{nm} crosstree fore"):
                ship.join(heel, other, "fay" if "trestle" in other else "butt", note="carries the topmast")
            b = ship.timbers[heel].mesh.bounds + self.o
            for n_, A, a0, _ in self.flat:
                if abs(a0 - T.under) < 1e-9 and common(A, np.array([[b[0, 0], b[0, 2]], [b[1, 0], b[0, 2]], [b[1, 0], b[1, 2]], [b[0, 0], b[1, 2]]])) > 1e-4:
                    ship.join(heel, n_, "fay", note="nailed down")
        for i, (a, A, a0, a1) in enumerate(self.flat):       # pieces that lie on each other or side by side
            for b, B, b0, b1 in self.flat[i + 1:]:
                if min(abs(a1 - b0), abs(b1 - a0)) < 1e-9 and common(A, B) > 1e-4:
                    ship.join(a, b, "fay", note="nailed down")
                elif min(a1, b1) - max(a0, b0) > 1e-3 and common(A, B, 1e-3) > 1e-5:
                    ship.join(a, b, "butt" if "ring" in a + b else "seam")
        # ---- the basket
        (wide, t), S = P["stave"], int(2 * HALF * T.rim / P["apart"] + 0.2)
        foot = T.seat - 0.02
        s = (2 * np.arange(S) + 1) / S - 1                   # each stave in the middle of its share of the side, as wide above as below
        names = []
        for k in range(SIDES):
            hoop, rim = f"{nm} hoop {k + 1}", f"{nm} rim {k + 1}"
            y0, y1 = T.seat, T.under
            self._band(ship, T, hoop, k, [(y, T.inner(y) + t, T.inner(y) + t + P["hoop"]) for y in (y0, y1)])
            d = T.inner(T.side)
            over = 0.5 * (P["rim"][0] - t)
            self._band(ship, T, rim, k, [(y, d - over, d + t + over) for y in (T.side, T.floor + P["high"])])
            for j in range(S):
                names.append(f"{nm} stave {k * S + j + 1}")
                plan = lambda y: np.array([T.at(k, d_, (s[j] * T.inner(y) * HALF + e * wide / 2) / (d_ * HALF)) for d_, e in
                                           ((T.inner(y), -1), (T.inner(y) + t, -1), (T.inner(y) + t, 1), (T.inner(y), 1))])
                self._add(ship, T, names[-1], "nest stave", [[[x, y, z] for x, z in plan(y)] for y in (foot, T.side)], (0, 1, 0))
                ship.join(names[-1], hoop, "fay", note="nailed to the hoop")
                ship.join(names[-1], rim, "fay", note="its end under the rim")
                for n_, A, a0, a1 in self.flat:
                    if a1 > T.seat + 1e-9 and "crosstree" not in n_ and common(A, plan(a0), 2 * self.bed) > 3e-4:
                        ship.join(names[-1], n_, "fay", gap=self.bed, note="nailed to the floor's edge")
        for k in range(SIDES):
            for what in ("hoop", "rim"):
                ship.join(f"{nm} {what} {k + 1}", f"{nm} {what} {(k + 1) % SIDES + 1}", "butt", note="mitred")

    @staticmethod
    def _along(k):
        a = 2 * np.pi * k / SIDES
        return (-np.sin(a), 0, np.cos(a))

    def _band(self, ship, T, name, k, levels):
        """A side's piece of the rim or the hoop: (height, inner, outer) at its two levels, mitred at the corners."""
        self._add(ship, T, name, "nest rim", [[[x, y, z] for x, z in (T.at(k, a, -1), T.at(k, b, -1), T.at(k, b, 1), T.at(k, a, 1))]
                                              for y, a, b in levels], self._along(k))

    def _cheek(self, ship, T, name, sg):
        """A cheek on the mast's side: a shoulder under the trestletree, thinner above between it and the mast."""
        wt, lean = T.P["trestle"][0], T.P["shoulder"]
        a = np.radians([90 - 33, 67.5, 90, 112.5, 90 + 33])  # on the mast's own sides
        R = []
        for y, out in ((T.low - lean, None), (T.low, T.half + wt), (T.low, T.half), (T.seat, T.half)):
            c, r = T.mast.at(y)
            v = (r + self.bed) * np.stack([np.cos(np.radians([45, 67.5, 90, 112.5, 135])), np.sin(np.radians([45, 67.5, 90, 112.5, 135]))])
            x = (r + self.bed) * np.cos(a)
            z = np.interp(x, v[0][::-1], v[1][::-1])
            out = r + 0.05 if out is None else out
            R.append([[c[0] + x_, y, sg * z_] for x_, z_ in zip(x, z)] + [[c[0] + x[-1], y, sg * out], [c[0] + x[0], y, sg * out]])
        self._add(ship, T, name, "nest frame", R, (0, 1, 0))
        ship.join(name, f"{T.name} mast", "fay", gap=self.bed, note="bolted to the mast's side")
