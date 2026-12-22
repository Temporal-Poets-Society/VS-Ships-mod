"""The hawse holes (`cables.hawse` in construction.json), one a side, straight fore and aft.

Each is lined by a hawse piece in two halves, after Red Bay 24M's (Parks Canada 2007 III-207): one bolted over the planking, one to the
bow's timbers inside, each with a sleeve `wall` thick round the hole, and the two sleeves meet between the frames. The outer half goes
down over the wale under it: its back is notched for that, so that it lies `over` so much of it, `lip` thicker than the wale stands out.
Both are drawn as they look from ahead, each point where a line along the ship meets the side.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .holding import TOUCH, distance
from .parts import Timber, near, settle


def crossings(timbers, y, z, x0):
    """Where a line along the ship at (y, z) meets any of the timbers forward of x0."""
    out = []
    for t in timbers:
        q = t.mesh.bounds
        if q[1, 0] < x0 or not (q[0, 1] < y < q[1, 1] and q[0, 2] < z < q[1, 2]):
            continue
        a, b, c = (t.mesh.V[t.mesh.F[:, k]] for k in range(3))
        s = np.array([(e[:, 1] - p[:, 1]) * (z - p[:, 2]) - (e[:, 2] - p[:, 2]) * (y - p[:, 1]) for p, e in ((a, b), (b, c), (c, a))])
        ok = ((s >= 0).all(0) | (s <= 0).all(0)) & (np.abs(s.sum(0)) > 1e-12)
        w = s[:, ok] / s[:, ok].sum(0)                       # each edge's share is the opposite corner's
        x = w[1] * a[ok, 0] + w[2] * b[ok, 0] + w[0] * c[ok, 0]
        out += x[x > x0].tolist()
    return out


def plane(P, side):
    """x = a y + b z + c through points (y, z, x), as near to them as may be with all of them on one side of it (1: aft of it, -1: before)."""
    A = np.column_stack([P[:, :2], np.ones(len(P))])
    f = np.linalg.lstsq(A, P[:, 2], rcond=None)[0]
    f[2] += side * (side * (P[:, 2] - A @ f)).max()
    return f


def rays(outline, angles):
    """The points of a closed outline round the origin in the directions `angles`."""
    out, E = [], np.vstack([outline, outline[:1]])
    for t in angles:
        d = np.array([np.cos(t), np.sin(t)])
        for p, q in zip(E[:-1], E[1:]):
            m = np.column_stack([d, p - q])
            if abs(np.linalg.det(m)) > 1e-9:
                s, e = np.linalg.solve(m, p)
                if s > 0 and -1e-9 <= e <= 1 + 1e-9:
                    out.append(s * d)
                    break
    return np.array(out)


def turn(P):
    return np.arctan2(P[:, 1], P[:, 0]) % (2 * np.pi)


class Hawse:
    FRAMES = "top", "futtock", "floor", "half floor"
    BED, INSIDE = 0.008, 0.004                               # between the halves and what they lie on
    TRUE = 0.01                                              # what the planking may differ from one bent board
    SIDES, CORNER, EDGE = 8, 0.7, 0.94                       # the hole's sides; how much of each side a corner leaves; the outer edges' bevel

    def __init__(self, C):
        self.P, self.o = C["cables"]["hawse"], C["grid"]["offset"]

    def _skin(self, y, z):
        """How far forward the side's outside lies at (y, z), a wale's where there is one."""
        return max(crossings(self.planks, y, self.sg * z, self.fore), default=self.fore)

    def _planking(self, low):
        """How far forward the planking's outside lies at (y, z) over the wale, as if the bowsprit had no hole in it there."""
        h, w = self.P["high"] / 2, self.P["wide"] / 2
        P = np.array([(self.y + p, self.z + q, self._skin(self.y + p, self.z + q)) for q in np.linspace(-w, w, 9) for p in np.linspace(low(q), h, 9)])
        terms = lambda y, z: np.stack([1 + 0 * y, y, z, y * y, y * z, z * z], -1)
        for _ in range(12):                                  # the bent board through all that is not in the hole
            f = np.linalg.lstsq(terms(*(P[:, :2] - [self.y, self.z]).T), P[:, 2], rcond=None)[0]
            off = terms(*(P[:, :2] - [self.y, self.z]).T) @ f - P[:, 2]
            if off.max() < self.TRUE:
                break
            P = P[off < max(self.TRUE, 0.5 * off.max())]

        def skin(y, z):
            x, whole = self._skin(y, z), float(terms(np.float64(y - self.y), np.float64(z - self.z)) @ f)
            return x if x > whole - self.TRUE else whole
        return skin

    def build(self, ship, side, sg):
        """Bores the hole and lines it. Gives its after and its fore end along her, in its middle."""
        self.ship, self.sg, H = ship, sg, self.P
        self.y, self.z, self.r = H["y"] - self.o[1], H["z"], H["bore"] / 2
        at = [t for t in ship.timbers.values() if sg * t.mesh.bounds[int(sg > 0), 2] > 0 and t.mesh.bounds[0, 1] < self.y + H["high"] and t.mesh.bounds[1, 1] > self.y - 2 * H["high"]]
        self.planks, self.ribs = ([t for t in at if t.kind in kinds] for kinds in (("plank", "wale"), self.FRAMES))
        self.fore = 0.5 * max(t.mesh.bounds[1, 0] for t in self.planks)
        self.x = self._skin(self.y, self.z)
        inside = self._inside()
        ins, out = f"inner hawse piece {side}", f"outer hawse piece {side}"
        middle = inside + [0, 0, 0.5 * (self.x - inside @ [self.y, self.z, 1.0])]
        self._inner(ins, inside, middle)
        front = self._outer(out, middle)
        halved = self._bore(self.r + H["wall"] + 0.003)
        for n, t in near(ship, out, ("plank", "wale"), 0.03):
            kind, note = ("notch", "its back notched over the wale, bolted") if t.kind == "wale" else ("fay", "bolted over the planking")
            ship.join(out, n, kind, gap=self.BED, note=note)
        for n, t in near(ship, ins, self.FRAMES, 0.06):
            if distance(ship.timbers[ins].mesh, t.mesh)[0] <= TOUCH:                  # the others stand further out than the flat board
                ship.join(ins, n, "fay", gap=self.INSIDE, note="bolted to the bow's timbers")
        ship.join(ins, out, "butt", note="the two halves meet in the hole")
        settle(ship, [out, ins, *halved])
        return np.array([float((inside - [0, 0, self._deep()]) @ [self.y, self.z, 1.0]), float(front @ [self.y, self.z, 1.0])])

    def _bore(self, half):
        """A square hole through all that is in the sleeves' way. Gives the names of what it cuts in two."""
        ship, y, z, halved = self.ship, self.y, self.z, []
        hole = G.Place((self.x - 0.3, y, self.sg * z), (0, 1, 0), (0, 0, self.sg))          # w along the ship
        for n, t in list(ship.timbers.items()):
            q = t.mesh.bounds
            if t.kind not in ("plank", "wale", *self.FRAMES) or q[1, 0] < self.x - 0.9 or not (q[0, 1] < y + half and q[1, 1] > y - half) \
                    or self.sg * (q[0] + q[1])[2] < 0 or min(abs(q[:, 2])) > z + half or max(abs(q[:, 2])) < z - half:
                continue
            parts = [m for m in G.cut(t.mesh, hole, half, half) if m.volume() > 2e-5]
            t.mesh = parts[0]
            for k, m in enumerate(parts[1:], 1):
                nm = ship.add(Timber(f"{n} over hawse{'' if k == 1 else f' {k}'}", t.kind, t.stage, m, t.grain, t.group, t.material)).name
                for j in [j for j in ship.joints.values() if n in (j["a"], j["b"])]:
                    ship.join(nm, j["b"] if j["a"] == n else j["a"], j["kind"], j["gap"], j["note"])
                halved += [n, nm]
        return halved

    # ------------------------------------------------------------------------------------------ the halves
    def _rim(self, low=None):
        """The outline (up, out) round the hole, its corners cut; its lower side on the line low(z), if given."""
        h, w, k = self.P["high"] / 2, self.P["wide"] / 2, self.CORNER
        under = [(-k * h, w), (-h, k * w), (-h, -k * w), (-k * h, -w)] if low is None else [(low(w), w), (low(-w), -w)]
        return np.array([(h, -k * w), (h, k * w), (k * h, w), *under, (k * h, -w)])

    def _loop(self, P, f):
        """Points (up, out) round the hole, each as far forward as the plane or the function f has it: (x, y, z)."""
        x = f if callable(f) else lambda y, z: float(f @ [y, z, 1.0])
        return np.array([(x(self.y + p, self.z + q), self.y + p, self.sg * (self.z + q)) for p, q in P])

    def _add(self, name, m):
        self.ship.add(Timber(name, "hawse piece", 14, G.right(m), grain=(0, 0, 1), group="cables"))

    def _deep(self):
        return 0.6 * self.P["thick"]

    def _inside(self):
        """The flat face before which every frame's inside lies."""
        h, w = self.P["high"] / 2, self.P["wide"] / 2
        P = np.array([(p, q, x) for p in np.linspace(self.y - h, self.y + h, 9) for q in np.linspace(self.z - w, self.z + w, 13)
                      for x in [min(crossings(self.ribs, p, self.sg * q, self.x - 1.5), default=None)] if x is not None])
        return plane(P, -1) - [0, 0, self.INSIDE]

    def _inner(self, name, face, middle):
        bore = G.circle(self.SIDES, self.r)
        rim = self._rim()
        a = np.unique(np.round(np.r_[turn(bore), turn(rim)], 9))
        bore, rim, k = rays(bore, a), rays(rim, a), 1 + self.P["wall"] / self.r
        back = face - [0, 0, self._deep()]
        self._add(name, M.wreath([self._loop(bore, middle), self._loop(bore, back), self._loop(rim * self.EDGE, back), self._loop(rim, face),
                                  self._loop(k * bore, face), self._loop(k * bore, middle)]))

    def _outer(self, name, middle):
        """The outer half over the planking, its lower side at the wale's upper edge, and on from there the tongue over the wale: each
        point of that side has one under it. Gives the plane of its front."""
        H, w = self.P, self.P["wide"] / 2
        edge = self._wale_edge()
        low = lambda q: edge[0] + edge[1] * q
        bore, rim = G.circle(self.SIDES, self.r), self._rim(low)
        a = np.unique(np.round(np.r_[turn(bore), turn(rim), turn(np.array([(low(q), q) for q in np.linspace(-w, w, 7)]))], 9))
        bore, rim, k = rays(bore, a), rays(rim, a), 1 + H["wall"] / self.r
        on = np.nonzero(np.abs(rim[:, 0] - low(rim[:, 1])) < 1e-9)[0]          # the points on the wale's edge, from side to side
        c = np.clip((w - np.abs(rim[on, 1])) / (0.3 * w), 0, 1)
        tip = np.column_stack([low(rim[on, 1]) - H["over"] * (0.7 + 0.3 * c), rim[on, 1]])
        under = np.array([(self.y + p, self.z + q) for q in np.linspace(-w, w, 7) for p in np.linspace(low(q) - H["over"], low(q) - 0.02, 4)])
        wale = plane(np.array([(p, q, self._skin(p, q)) for p, q in under]), 1) + [0, 0, self.BED]
        side = self._planking(low)
        skin = lambda y, z: side(y, z) + self.BED
        P = np.array([(self.y + p, self.z + q, skin(self.y + p, self.z + q)) for s in np.linspace(k * self.r / abs(rim).max(), 1, 4) for p, q in s * rim])
        front = plane(P, 1) + [0, 0, H["thick"]]
        front[2] += max(0.0, max(float((wale - front) @ [p, q, 1.0]) for p, q in under) + H["lip"])
        back = [self._loop((1 - s) * rim + s * k * bore, skin) for s in (0, 1 / 3, 2 / 3, 1)]
        loops = [self._loop(bore, middle), self._loop(bore, front), self._loop(rim * self.EDGE, front), self._loop(rim, wale), *back, self._loop(k * bore, middle)]
        V, Q, K, n = np.vstack([*loops, self._loop(tip * self.EDGE, front), self._loop(tip, wale)]), M.wreath_quads(len(loops), len(a)), len(a), len(on)
        fore, aft, t0 = 2 * K + on, 3 * K + on, len(loops) * K            # along the edge: at the front, on the wale; under them
        i = np.arange(n - 1)
        gone = {(int(p), int(q)) for p, q in zip(fore[:-1], fore[1:])}
        Q = [q for q in Q if q[:2] not in gone]
        f0, f1 = t0 + np.arange(n), t0 + n + np.arange(n)
        Q += [*np.stack([fore[i], fore[i + 1], f0[i + 1], f0[i]], 1), *np.stack([f0[i], f0[i + 1], f1[i + 1], f1[i]], 1), *np.stack([f1[i], f1[i + 1], aft[i + 1], aft[i]], 1),
              (fore[0], f0[0], f1[0], aft[0]), (aft[-1], f1[-1], f0[-1], fore[-1])]
        self._add(name, M.weld(M.Mesh(V, M.quads(np.array(Q), V))))
        return front

    def _wale_edge(self):
        """The line just over the wale under the hole: (its height in the middle, how much it rises outward by the metre), from the hole."""
        w, sg = self.P["wide"] / 2, self.sg
        at, tops = np.linspace(-w, w, 9), []
        for q in at:
            best = -np.inf
            for t in self.planks:
                b = t.mesh.bounds
                if t.kind == "wale" and b[0, 2] < sg * (self.z + q) < b[1, 2] and b[1, 0] > self.x - 0.6:
                    V = M.split(t.mesh, (0, 0, 1), sg * (self.z + q))[0].V
                    y = V[np.abs(V[:, 2] - sg * (self.z + q)) < 1e-9, 1].max()
                    best = max(best, y if y < self.y else -np.inf)
            tops.append(best)
        tops = np.array(tops) - self.y
        s = np.polyfit(at, tops, 1)[0]
        return float((tops - s * at).max()) + self.BED, float(s)
