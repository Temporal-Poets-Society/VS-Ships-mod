"""The ways through her for someone of the game's size (0.6 square, 1.85 high): stairs, doors, gates and the tops.

Timbers thinner than a voxel make steps and openings too rough to walk, so these are shaped in the collision, in whole voxels round
what is drawn.
"""
import numpy as np

from .solid import Solid

MAN = 2.0                                                    # m kept clear over a step
STOOP = 0.5                                                  # m past a stair's foot where the head goes by the deck over it
WIDE = 1.0                                                   # m: the narrowest way made


class Ways:
    def __init__(self, model, game):
        self.model, self.game, self.solid = model, game, game.solid
        self.stairs = list(self._stairs())

    def shape(self):
        for s in self.stairs:
            self._stair(s)
        for b in self.model.C["bulkheads"]:
            y = self.model.level(self.model.C["grid"]["levels"][b["deck"]])
            for a, c, high in b["doors"]:
                self._clear([b["x"] - 0.25, y, min(a, (a + c - WIDE) / 2)], [b["x"] + 0.25, y + max(high, MAN), max(c, (a + c + WIDE) / 2)])
        for h in self.model.C["hatches"]:                    # a low coaming is stepped over without a thought
            y = self.model.level(self.model.C["grid"]["levels"][h["deck"]])
            self._clear([h["x"][0] - 0.25, y, -h["wide"] / 2 - 0.25], [h["x"][1] + 0.25, y + 0.25, h["wide"] / 2 + 0.25])
        for f in self.game.fixtures:
            if f["type"] == "gate":
                (x, y, z), b = f["pos"], f["box"]
                x = round(x / Solid.V) * Solid.V
                sg = np.sign(z)
                out = sorted([z - sg * 0.5, z + sg * 1.0])
                self._clear([x - WIDE / 2, y, out[0]], [x + WIDE / 2, b[4], out[1]])
        for t in self.game.tops:
            self._top(t)

    def _clear(self, lo, hi):
        self.solid.on &= ~self.solid.box(lo, hi)

    def _stairs(self):
        for s in self.model.C["stairs"]:
            names = self.model.named(f"{s['name']} ")
            if names:
                lo, hi = self.model.box(names)
                foot, head = (lo[0], hi[0]) if s["up"] > 0 else (hi[0], lo[0])
                yield {"code": s["name"].replace(" ", "-"), "foot": [foot, lo[1], float(s.get("z", 0.0))], "head": [head, hi[1], float(s.get("z", 0.0))], "width": s["wide"]}

    def _stair(self, s):
        """Whole steps across its width, the well over them and past its ends clear."""
        V = Solid.V
        (a, y0, z), (b, y1, _) = s["foot"], s["head"]
        y1 = min((y for y in self.game.floors(b + np.sign(b - a) * 0.3)), key=lambda y: abs(y - y1))
        y0 = min((y for y in (*self.game.floors(a - np.sign(b - a) * 0.3), y0)), key=lambda y: abs(y - y0))
        s["foot"][1], s["head"][1] = float(y0), float(y1)
        up = np.sign(b - a)
        z0 = round((z - WIDE / 2) / V) * V
        x0, x1 = sorted([a, b])
        cols = self.solid.o[0] + np.arange(self.solid.shape[0]) * V
        for x in cols[(cols + V / 2 > x0) & (cols + V / 2 < x1)]:
            t = (x + V / 2 - a) / (b - a)
            y = min(y1, y0 + np.ceil((y1 - y0) * t / V - 1e-6) * V)
            self._clear([x, y, z0], [x + V, y + MAN, z0 + WIDE])
            self.solid.on |= self.solid.box([x, y - 2 * V, z0], [x + V, y, z0 + WIDE])
        for x, y, high, far in ((a, y0, y0 + MAN + V, -2 * STOOP), (a, y0, y1, -STOOP), (b, y1, y1 + MAN, 0.5)):
            x = round(x / V) * V
            lo, hi = sorted([x, x + up * far])
            self._clear([lo, y, z0], [hi, high, z0 + WIDE])

    def _top(self, t):
        """A round floor with a low wall round it and the mast through it."""
        V, g = Solid.V, self.solid
        x, r = (t["lo"][0] + t["hi"][0]) / 2, min(t["hi"][0] - t["lo"][0], t["hi"][2] - t["lo"][2]) / 2
        X, Z = (g.o[k] + (np.arange(g.shape[k]) + 0.5) * V for k in (0, 2))
        R = np.hypot(X[:, None] - x, Z[None] - 0.0)
        floor, rim = (int(round((y - g.o[1]) / V)) for y in (t["y"], t["hi"][1]))
        mast = g.on[:, rim + 2] & (R < 0.6)
        g.on[:, floor:rim + 2] &= (R > r + V)[:, None]
        g.on[:, floor - 1] |= R < r
        g.on[:, floor:rim] |= ((R >= r - V / 2) & (R < r + V / 2))[:, None]
        g.on[:, floor:rim + 2] |= mast[:, None]
