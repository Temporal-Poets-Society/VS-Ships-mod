"""A built ship in the game's frame (x to the bow, y from the water's surface, z to starboard; 1 block = 1 m), and what the game gets of her."""
import pickle
from pathlib import Path

import numpy as np

from ..mesh import Mesh
from ..motions import matrix


class Model:
    def __init__(self, path):
        self.S, self.C = pickle.load(open(path, "rb"))
        self.water = float(self.C["grid"]["waterline"])
        self.timbers, self.motions = self.S.timbers, {m.name: m for m in self.S.motions}
        down = np.array([0, self.water, 0])
        for t in self.timbers.values():
            t.mesh = Mesh(t.mesh.V - down, t.mesh.F)
        for m in self.motions.values():
            m.pivot = {n: p - down for n, p in m.pivot.items()}
            m.morph = {n: Q - down for n, Q in m.morph.items()}

    def level(self, y):
        """A height of the ship's data as the game's."""
        return float(y) - self.water

    def named(self, *starts, side=None):
        return [n for n in self.timbers if n.startswith(starts) and (side is None or n.endswith(side))]

    def box(self, names):
        V = np.vstack([self.timbers[n].mesh.V for n in names])
        return V.min(0), V.max(0)

    def carried(self, motion, name, value):
        """The turn and shift of a timber that keeps its shape, at a value: x -> R x + t."""
        m = self.motions[motion]
        q = m.rigid[name][int(np.argmin(np.abs(np.array(m.values) - value)))]
        R, p = matrix(q[3:]), m.pivot[name]
        return R, p + q[:3] - R @ p

    def axis(self, motion, name, value):
        """The line a timber turns about: (a point of it, its direction, the angle in degrees, right-handed)."""
        R, t = self.carried(motion, name, value)
        a = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
        a /= np.linalg.norm(a)
        angle = np.degrees(np.arctan2(a @ [R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]], np.trace(R) - 1))
        p = self.motions[motion].pivot[name]
        A = np.vstack([np.eye(3) - R, a])                    # its fixed line, at the point nearest the pivot's height
        at = np.linalg.lstsq(A, np.r_[t - a * (a @ t), a @ p], rcond=None)[0]
        return at, a, float(angle)


class Game:
    """What is handed over: each timber (or a piece of one) in a mesh group, the moving parts and the fixtures."""

    def __init__(self, model):
        self.model, self.pieces, self.quads, self.taken = model, [], [], set()
        self.parts, self.fixtures, self.keys, self.board, self.ladders = [], [], {}, [], []
        self.solid = self.outline = None
        self.hold = round(float(model.box(model.named("hold stair"))[0][1]), 4)

    def floors(self, x):
        """The decks' heights over each other at x."""
        C = self.model.C["grid"]
        out = [self.hold]
        for name, flats in C["flats"].items():
            (a0, b0) = C["decks"][name]
            for a, b, y in flats:
                a, b = a0 if a is None else a, b0 if b is None else b
                if (a is None or x >= a) and (b is None or x < b):
                    out.append(self.model.level(y))
        return sorted(out)

    def ladder(self, code, kind, bottom, top, off_bottom, off_top, **keys):
        self.ladders.append({"code": code, "kind": kind, "bottom": plain(bottom), "top": plain(top), "exitBottom": plain(off_bottom), "exitTop": plain(off_top), **keys})

    def put(self, group, names, carry=None, mesh=None):
        """`carry` (R, t): drawn there instead of where the model has it."""
        for n in [names] if isinstance(names, str) else names:
            t = self.model.timbers[n]
            m = mesh or t.mesh
            if carry:
                m = Mesh(m.V @ carry[0].T + carry[1], m.F)
            self.pieces.append((group, t, m, carry[0] if carry else None))
            self.taken.add(n)

    def part(self, code, names=(), carry=None, **keys):
        self.put(f"part:{code}", names, carry)
        self.parts.append({"code": code, **{k: plain(v) for k, v in keys.items()}})

    def fixture(self, type, code, pos, yaw=0.0, **keys):
        self.fixtures.append({"type": type, "code": code, "pos": plain(pos), "yaw": float(yaw), **{k: plain(v) for k, v in keys.items()}})


def plain(v):
    if isinstance(v, np.ndarray):
        v = v.tolist()
    if isinstance(v, (list, tuple)):
        return [plain(q) for q in v]
    return round(float(v), 4) if isinstance(v, (float, np.floating)) else int(v) if isinstance(v, np.integer) else v


def about(point, axis, degrees):
    """The turn about a line as (R, t)."""
    from ..motions import turn
    R = turn(axis, degrees)
    return R, np.asarray(point, float) - R @ point
