"""The breast hook in the bow (`breastHook` in construction.json).

A grown knee lying level across the stem's inside, under the deck that carries the bitts (`under`; of a stepped deck the flat `flat`, an index from the stern, negative from the bow; by default the
last): its nose against the stem, its arms along the
inner faces of the last ribs (Red Bay 24M, Parks Canada 2007 III-190, of which only the bolts are left). Its inside is plumb, its
outside bevelled to the ribs, which are not cut for it.
"""
import numpy as np

from . import mesh as M
from .parts import Timber, near, settle


class BreastHook:
    NAME = "breast hook"
    NOSE = 0.05                                              # half the breadth of its nose on the stem
    RIBS = "floor", "futtock"
    LEVELS = 5                                               # sections from its underside up

    def __init__(self, inner, C):
        self.I, self.P, self.o = inner, C.get("breastHook"), C["grid"]["offset"]

    def build(self, ship):
        P, I = self.P, self.I
        if not P:
            return
        y1 = I.decks[P["under"]][P.get("flat", -1)]["h"][0] - I.bed     # close under the clamps of that deck's `flat` (its last: the bow's)
        self.ys = np.linspace(y1 - P["high"], y1, self.LEVELS)
        self._ribs(y1)
        half = [self._half(j) for j in range(self.LEVELS)]
        m = M.loft([np.array([(x, y, z) for x, z in [*h, *((x, -z) for x, z in h[::-1])]]) for y, h in zip(self.ys, half)])
        ship.add(Timber(self.NAME, "knee", 5, m if m.volume() > 0 else m.flipped(), grain=(0, 0, 1), group="bow"))
        ship.join(self.NAME, "stem", "knee", gap=I.bed, note="its nose against the stem's inside")
        for n, t in near(ship, self.NAME, self.RIBS, 2 * I.bed):
            kind, note = ("butt", "its nose against the foot of the next rib") if t.mesh.bounds[0, 0] > self.nose[0] else ("knee", "its arm bolted to the rib's inner face")
            ship.join(self.NAME, n, kind, gap=I.bed, note=note)
        settle(ship, [self.NAME])
        for sg, n in zip((1, -1), P["bolts"]["sides"]):
            self._bolted(ship, sg, n)

    # ------------------------------------------------------------------------------------------ its shape
    def _ribs(self, y1):
        """The ribs' inside and the stem's at its heights; where its throat and its arms' ends lie."""
        P, I, B = self.P, self.I, self.I.B
        stem = np.array([(x, yt) for x, _, _, yt in B.envelope if x > I.C["backbone"]["keel"]["fore"]])
        self.nose = np.interp(self.ys, stem[:, 1], stem[:, 0]) - I.bed
        floors = [I.F.faces(xc, "A") for xc in I.F.stations]
        last = max(b for _, b in floors if b < self.nose[0])
        self.nose = np.minimum(self.nose, min(a for a, _ in floors if a > last) - I.bed)     # or against the next one's foot on it
        self.xs = np.array([x for x in I.L.xs if self.nose[0] - 3 * P["arm"] < x <= last + 1e-9])
        self.z = np.array([self._inside(I.L.col(x)) for x in self.xs]) - I.bed
        keep = M.spare(np.stack([np.column_stack([self.xs, self.ys[j] + 0 * self.xs, self.z[:, j]]) for j in range(self.LEVELS)]), M.FAIR)
        self.xs, self.z = self.xs[keep], self.z[keep]
        mid, throat = self.LEVELS // 2, P["deep"][0]
        self.throat = np.array([self.nose[mid] - throat, P["deep"][1] / 2])
        a, b = self.nose[0] - 2 * P["arm"], self.throat[0]
        for _ in range(40):                                  # the arm's inside as long as it should be
            x = 0.5 * (a + b)
            self.end, self.out = self._arm(x, mid)
            a, b = (a, x) if np.linalg.norm(self.end - self.throat) < P["arm"] else (x, b)

    def _inside(self, c):
        v = c.v[c.v >= c.rows["side"]]
        Q = c.layer("CSraw", v)
        return np.interp(self.ys, np.maximum.accumulate(Q[:, 1]), Q[:, 2])

    def _arm(self, x, j):
        """(the inner corner of an arm whose end is at x outside, the way out square to it)."""
        z = lambda q: float(np.interp(q, self.xs, self.z[:, j]))
        t = np.array([0.1, z(x + 0.05) - z(x - 0.05)])
        n = np.array([-t[1], t[0]]) / np.linalg.norm(t)
        return np.array([x, z(x)]) - self.P["deep"][1] * n, n

    def _half(self, j):
        """Its outline to starboard at the j-th height, from the nose along the ribs to the arm's end and back to the throat: (x, z)."""
        t = np.linspace(0, 2 * self.P["deep"][1], 400)
        way = self.end + t[:, None] * self.out               # its end square to the arm, out to the ribs
        k = int(np.argmax(way[:, 1] >= np.interp(way[:, 0], self.xs, self.z[:, j])))
        xe = float(way[k, 0])
        on = [(x, np.interp(x, self.xs, self.z[:, j])) for x in self.xs[::-1]]
        n = int((self.xs > self._last_end() + 0.01).sum())
        return [(self.nose[j], self.NOSE), *on[:n], (xe, float(np.interp(xe, self.xs, self.z[:, j]))), tuple(self.end), tuple(self.throat)]

    def _last_end(self):
        """The foremost of the arm's outer corners over its heights."""
        return float((self.end + 1.6 * self.P["deep"][1] * self.out)[0])

    # ------------------------------------------------------------------------------------------ its bolts
    def _bolted(self, ship, sg, n):
        """`n` bolts on a side from the stem aft, one to each timber of the ribs it lies on, in the rib's own plane."""
        I, o, y = self.I, self.end[0], float(self.ys.mean())
        on = []
        for k, j in ship.joints.items():
            t = ship.timbers[k[k[0] == self.NAME]] if self.NAME in k and j["kind"] == "knee" else None
            if t and t.kind in self.RIBS and (t.kind == "floor" or sg * t.mesh.bounds[0, 2] > 0):
                a, b = t.mesh.bounds[:, 0]
                on.append((0.5 * (max(a, o) + b), k))
        (xa, za), (xb, zb) = self.end, self.throat
        for x, k in sorted(on, reverse=True)[:n]:
            c = I.L.col(min(I.L.xs, key=lambda q: abs(q - x)))
            p, q = ((c.x, y, sg * z) for z in (float(np.interp(c.x, [xa, xb], [za, zb])), float(I._si(c, y)[2])))
            j = ship.joints[k]
            j["pins"] = [*j.get("pins", ()), ("iron bolt", np.array(p), np.array(q), self.P["bolts"]["thick"])]
