"""How a rope is made fast. Each way to hold it answers one question: for a rope of radius `r` pulled along `d`, what turns or loop
hold it (a mesh), and where in them does the rope itself begin? So no rope, strop or block starts in the air. The turns are part of the
rope's own mesh; what they lie on is named by `on`.

    Hitch   turns round a spar or a stay; ropes that share a place lie in slots side by side
    Bight   a loop round a rope or an iron rod
    Ring    a loop through a ring: an eyebolt's, or a cringle worked into a sail's edge
    Cleat   a figure of eight round a cleat's two horns
"""
import copy

import numpy as np

from . import gear as G
from . import mesh as M
from .gear import SKIN, Place, unit
from .parts import CHISEL


def _square(d, along):
    """The part of a pull that is square to a line."""
    q = np.asarray(d, float) - (np.asarray(d, float) @ along) * along
    if np.linalg.norm(q) < 1e-6:
        q = np.cross(along, [0.31, 0.95, 0.07])
    return unit(q)


class Hitch:
    N = 16

    def __init__(self, on, at, along, thick, slot=0.0, turns=3, note="turns round it", side=None):
        """`thick`: what it is hitched to, from its middle to its corners; `slot`: how far along from `at` its middle lies; `side`: where on
        its turns the rope begins, if not towards its pull."""
        self.side = side
        self.on, self.along, self.thick, self.turns, self.note = on, unit(along), thick, turns, note
        self.at = np.asarray(at, float) + slot * self.along

    def take(self, d, r):
        v = _square(d if self.side is None else self.side, self.along)
        R = (self.thick + r + SKIN) / np.cos(np.pi / self.N)
        rings = [G.grommet(G.arc(Place(self.at + k * 2.04 * r * self.along, v, np.cross(self.along, v)), R, 0, 360 * (1 - 1 / self.N), self.N), r, 6)
                 for k in np.arange(self.turns) - (self.turns - 1) / 2]
        return M.concat(rings), self.at + R * v

    def outside(self, d, r):
        """The same, the rope begun outside the turns: for a strop's two parts."""
        m, p = self.take(d, r)
        return m, p + 1.2 * r * _square(p - self.at, self.along)


class Bight:
    N = 8

    def __init__(self, on, at, along, thick, note="looped round it"):
        self.on, self.at, self.along, self.thick, self.note = on, np.asarray(at, float), unit(along), thick, note

    def take(self, d, r):
        v, half = _square(d, self.along), np.cos(np.pi / self.N)
        R = 1.25 * (self.thick + r) / half
        c = self.at + (R - (self.thick + r + SKIN) / half) * v                          # its far end lies against the rod
        return G.grommet(G.arc(Place(c, v, np.cross(self.along, v)), R, 0, 360 * (1 - 1 / self.N), self.N), r, 6), c + R * v

    outside = take


class Ring:
    def __init__(self, on, at, normal, radius, thick, note="through its ring", out=None):
        """`out`: away from what the ring is made fast to; a rope hauled back over that stands off it first, on the pull's side."""
        self.out, self.side = out, None
        self.on, self.at, self.normal, self.radius, self.thick, self.note = on, np.asarray(at, float), unit(normal), radius, thick, note

    def take(self, d, r):
        v = _square(d if self.side is None else self.side, self.normal)
        if self.side is not None and _square(d, self.normal) @ v < -0.2:
            d = np.copysign(1.0, d @ self.normal) * self.normal
        elif self.side is None and self.out is not None and v @ self.out < 0.3:
            v = _square(v + (1 - v @ self.out) * self.out, self.normal)
            d = np.copysign(1.0, d @ self.normal) * self.normal
        return Bight(self.on, self.at + self.radius * v, np.cross(self.normal, v), self.thick).take(d, r)

    outside = take

    def at_side(self, degrees):
        """The same ring with a place on it kept for one rope, so far round from `out`."""
        ring, v = copy.copy(self), np.cross(self.normal, self.out)
        ring.side = np.cos(np.radians(degrees)) * self.out + np.sin(np.radians(degrees)) * v
        return ring

    def mesh(self, towards):
        v = _square(towards, self.normal)
        return G.grommet(G.arc(Place(self.at, v, np.cross(self.normal, v)), self.radius / np.cos(np.pi / 12), 0, 330, 12), self.thick, 6)


def eyebolt(name, place, r):
    """An iron ring on a plate, its shank through what it stands on (along `u`, up `v`): (its Ring, its mesh), for a rope of radius r."""
    k, plate = 0.2 * CHISEL, 0.5 * CHISEL
    R = max(CHISEL, 2.5 * r + k)
    c = place.move(v=plate + R)
    ring = Ring(name, c.o, place.w, R, k)
    return ring, M.concat([G.box(place, (-CHISEL, CHISEL), (0, plate), (-CHISEL, CHISEL)), ring.mesh(place.v)])


class Cleat:
    """A wooden cleat in chisel steps, on a `place`: along it, out from what it is nailed to, and across."""
    FOOT, HORN, HALF, HIGH = 1 * CHISEL, 3 * CHISEL, CHISEL / 2, 2 * CHISEL

    @classmethod
    def mesh(cls, at):
        f, h, t = cls.FOOT, cls.HORN, cls.HIGH
        return G.plate(at, [(-f, SKIN), (f, SKIN), (f, t / 2), (h, t / 2), (h, t), (-h, t), (-h, t / 2), (-f, t / 2)], -cls.HALF, cls.HALF)

    @classmethod
    def belay(cls, at, r, way=(0.0, 0.14, 0.12)):
        """(the rope's last points, coming from `way`; its figure of eight under the horns and over the middle)."""
        a, w, low, t = cls.FOOT + r + SKIN, cls.HALF + 1.16 * r + SKIN, min(cls.HIGH / 2 - 1.16 * r - SKIN, 1.2 * r + SKIN), cls.HIGH
        c = 0.55 * r                                         # round a corner, clear of it
        half = lambda s, over: [(s * (cls.FOOT + c), low, w), (s * a, low, cls.HALF + c), (s * a, low, -cls.HALF - c), (s * (cls.FOOT + c), low, -w),
                                (s * 0.6 * cls.FOOT, t + c, -w), (s * 0.4 * cls.FOOT, t + over, -cls.HALF - c), (-s * 0.4 * cls.FOOT, t + over, cls.HALF + c), (-s * 0.6 * cls.FOOT, t + c, w)]
        eight = half(1, 1.16 * r + SKIN) + half(-1, 3.2 * r)
        return at([way, (0, t + r, w + 0.3 * r), (cls.FOOT + c, low, w)]), G.grommet(at(eight), r, 6)


def inside(ship, offset, x, y, sg, kinds=("top", "futtock", "port frame", "plank", "wale")):
    """(how far out a side's inside stands at a place on the grid, the timber there): a frame, or a plank between two of them."""
    least = np.inf, None
    for n, t in ship.timbers.items():
        if t.kind not in kinds:
            continue
        p = t.mesh.bounds + offset
        if p[0, 0] > x or p[1, 0] < x or p[0, 1] > y or p[1, 1] < y or sg * p.sum(0)[2] < 0:
            continue
        T = t.mesh.V[t.mesh.F] + offset
        a, b, c = T[:, 0], T[:, 1], T[:, 2]
        d = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        k = np.abs(d) > 1e-12
        a, b, c, d = a[k], b[k], c[k], d[k]
        p = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / d
        q = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / d
        k = (p >= 0) & (q >= 0) & (p + q <= 1)
        if k.any():
            least = min(least, (float((sg * (p * a[:, 2] + q * b[:, 2] + (1 - p - q) * c[:, 2])[k]).min()), n))
    return least
