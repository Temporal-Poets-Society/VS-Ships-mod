"""Stage 8: the waterways (`waterways` in construction.json): a timber along each deck's edge, on the ends of its boards and against the
frames, so that water on the deck runs along it to the scuppers and not down between the frames. Hewn to an L as Red Bay 24M's (Parks
Canada 2007 III-169 to 172, 181): a leg on the boards and one up the frames, both `thick`, the gutter in the corner between. Hers lies on
the beams with the boards against it, ours on the boards. In the way on board the gate's `threshold` lies instead: the sill carried
in over the boards to under its posts and its leaf.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .parts import Timber, near, settle


class Waterways:
    IN_PLACE = ("bulkhead", "pump", "step")                 # what stands at a deck's edge before them: they end against it
    LEAST = 0.9                                              # how far out a deck's edge must lie for one, at its ends

    def __init__(self, decks, C):
        self.D, self.C, self.P, self.XS = decks, C, C.get("waterways"), -C["grid"]["offset"][0]

    def build(self, ship):
        for name, (high, wide) in (self.P["decks"] if self.P else {}).items():
            tag = (lambda i: f" {i}") if self.D.I.steps(name) else (lambda i: "")
            for i, fl in enumerate(self.D.I.decks[name], 1):
                # this flat's own boards (named as decks.py names them): two flats of a deck can lie at one height, fore and aft of a rise
                boards = [t.mesh.bounds[:, 0] for n, t in ship.timbers.items() if t.kind == "deck plank" and n.startswith(f"{name} deck{tag(i)} board")
                          and abs(t.mesh.bounds[1, 1] - fl["top"]) < 1e-6]
                if not boards:
                    continue
                for k, (a, b) in enumerate(self._runs(ship, name, fl["top"], high, wide, min(x[0] for x in boards), max(x[1] for x in boards)), 1):
                    self._timber(ship, f"{name} deck", f"{name} waterway {i}{'' if k == 1 else f' part {k}'}", fl["top"], a, b, high, wide)
        self._threshold(ship)

    def _threshold(self, ship):
        for side, sg in (("starboard", 1), ("port", -1)):
            if f"gate sill {side}" not in ship.timbers:
                continue
            sill, post = (ship.timbers[f"gate {p} {side}"].mesh.bounds for p in ("sill", "post aft"))
            x0, x1, y1, z0 = sill[0, 0], sill[1, 0], sill[1, 1], np.abs(post[:, 2]).min()
            y0 = next(fl["top"] for fl in self.D.I.decks[self.P["gateDeck"]] if sill[0, 1] < fl["top"] < y1)
            xs = [x0, *(x for x in self.D.L.xs if x0 + 1e-6 < x < x1 - 1e-6), x1]
            n = f"gate threshold {side}"
            R = np.array([[[x, y0, z0], [x, y0, self._clear(x, y0)], [x, y1, self._clear(x, y1)], [x, y1, z0]] for x in xs])
            ship.add(Timber(n, "port frame", 8, G.right(M.loft(R * [1, 1, sg])), grain=(1, 0, 0), group="ports"))
            for on, t in near(ship, n, ("deck plank", "port frame", "futtock", "top", "waterway"), 0.01):
                ship.join(n, on, "fay", gap=0.01, note={"deck plank": "on the boards", "port frame": "the sill's inner part, under the posts", "waterway": "the waterway ends at it"}.get(t.kind, "against the frames"))
            settle(ship, [n])

    def _runs(self, ship, name, y, high, wide, a, b):
        """From end to end, but for the way on board, where one steps in over the bare deck, and what stands there already."""
        g, gaps = self.C.get("gate"), []
        if g and name == self.P["gateDeck"]:
            x, half = g["cell"] + 0.5 + self.XS, g["wide"] / 2 + g["lining"] + G.SKIN
            gaps += [(x - half, x + half)] if a < x < b else []
        for t in ship.timbers.values():
            (x0, y0, _), (x1, y1, z1) = t.mesh.bounds
            if t.kind in self.IN_PLACE and y0 < y + high - 1e-6 and y1 > y + 1e-6 and a < x0 and x1 < b and z1 > min(self._clear(x, y) for x in (x0, x1)) - wide - 0.05:
                gaps.append((x0 - G.SKIN, x1 + G.SKIN))
        runs = []
        for p, q in sorted(gaps):
            runs, a = runs + ([(a, p)] if p > a else []), max(a, q)
        return runs + [(a, b)]

    def _column(self, x):
        return min(self.D.L.xs, key=lambda e: abs(e - x))

    def _face(self, x, y):
        """The frames' inside at a place, as the lattice has it."""
        z, c = self.D.side.inside(x, y), self.D.L.col(x)
        if self.D.L.throat_at_side and not c.free:
            p = self.D.I._cs(c, y)
            z = min(z, p[2]) if p is not None else z
        return z - 0.004

    def _clear(self, x, y):
        """The frames' inside at a place, between two columns the nearer in of theirs."""
        xs = self.D.L.xs
        k = int(np.clip(np.searchsorted(xs, x - 1e-6), 1, len(xs) - 1))
        return min(self._face(e, y) for e in ((xs[k],) if abs(xs[k] - x) < 1e-5 else xs[k - 1:k + 1]))

    def _timber(self, ship, group, nm, y, a, b, high, wide):
        t = self.P["thick"]
        xs = [x for x in self.D.L.xs if a + 1e-6 < x < b - 1e-6]
        xs = [a, *xs, b] if abs(b - a) > 0.5 else []
        rings = []
        for x in xs:
            z0, z1 = (self._clear(x, h) for h in (y, y + high))
            if min(z0, z1) > self.LEAST:
                zt = z0 + (z1 - z0) * t / high
                rings.append([[x, y, z0 - wide], [x, y, z0], [x, y + high, z1], [x, y + high, z1 - t], [x, y + t, zt - t], [x, y + t, z0 - wide]])
        if len(rings) < 2:
            return
        for side, sg in (("starboard", 1), ("port", -1)):
            n = f"{nm} {side}"
            ship.add(Timber(n, "waterway", 8, G.right(M.loft(np.array(rings) * [1, 1, sg])), grain=(1, 0, 0), group=group))
            for on, _ in near(ship, n, ("deck plank",), 1e-4):
                ship.join(n, on, "fay", note="on the boards' ends, nailed through them to the beams")
            for on, _ in near(ship, n, ("futtock", "top", "port frame", "half floor"), 0.01):
                ship.join(n, on, "fay", gap=0.004, note="against the frames, caulked")
            for on, _ in near(ship, n, ("beam", *self.IN_PLACE), 2 * G.SKIN):
                ship.join(n, on, "butt", gap=G.SKIN, note="its end against what stands there")
            settle(ship, [n])
