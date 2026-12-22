"""Stage 8: the hold's floor (`hold` in construction.json), on the levels `Outline.hold_flats` gives.

Bearers lie across the keelson in each whole cell's middle, their ends on the frames' insides; boards run fore and aft on them,
as a deck's do. Between two levels a board on edge closes the step. Over the main mast's step (`mastStep`, keelson.py) the floor is open,
`open` wide, as far aft as the pump's well, inside which there is none either; the bearer in the way is cut, its ends carried by two
timbers that lie between the bearers before and abaft it.
"""
import numpy as np

from . import mesh as M
from .parts import Timber, near, settle
from .well import WALL, well_box


class Hold:
    def __init__(self, inner, decks, C):
        self.I, self.D, self.P, self.C = inner, decks, C.get("hold"), C

    def build(self, ship):
        P, I = self.P, self.I
        if not P or "bearer" not in P:
            return
        XS, u, t = -self.C["grid"]["offset"][0], self.C["grid"]["offset"][1], P["thick"]
        flats = [{"top": y - u, "h": (None, None, y - u - t), "x": (a + XS, b + XS)} for a, b, y in I.H.O.hold_flats()]
        aft, fore, half = self._pit()
        n = 0
        for fl in flats:
            y = fl["h"][2]
            for xc in I.F.stations:
                x0, x1 = I._beam_at(xc + I.F.spacing / 2)
                if not I._in_cell(xc) or x0 < fl["x"][0] or x1 > fl["x"][1]:
                    continue
                n += 1
                y0, keel = y - P["bearer"], I.keel.top(x0, x1)
                on = keel is not None and abs(y0 - keel) < 0.08
                cut = half + P["carling"] if aft < 0.5 * (x0 + x1) < fore else None
                nm = f"hold beam {n}"
                if not I._beam(ship, nm, x0, x1, keel if on else y0, y, "hold", cut):
                    continue
                if cut:
                    self._carlings(ship, 0.5 * (x0 + x1), half, y0, y)
                for side in ("starboard", "port"):
                    part = f"{nm} {side}" if cut else nm
                    for f, _ in near(ship, part, ("floor", "half floor", "futtock")):
                        if f.split()[-1] not in ("starboard", "port") or f.endswith(side):
                            ship.join(part, f, "fay", gap=2 * I.bed, note="its end on the frame's inside")
                if on and not cut:
                    ship.join(nm, "keelson", "fay", gap=0.003, note="over the keelson")
        for nm in [m for m in ship.timbers if m.startswith("hold carling ")]:
            for b, _ in near(ship, nm, ("beam",), 1e-4):
                ship.join(nm, b, "butt", note="it carries the cut bearer" if b.split()[-1] in ("starboard", "port") else "its end let in to the bearer")
        settle(ship, [m for m in ship.timbers if m.startswith(("hold beam ", "hold carling "))])
        I.cuts += [("hold", *q) for q in self._open(aft, fore, half)]
        for i, fl in enumerate(flats, 1):
            self.D._flat(ship, "hold", fl, f" {i}", {"board": P["board"], "clear": self.C["decks"]["clear"]}, {})
        for i, (p, q) in enumerate(zip(flats[:-1], flats[1:]), 1):
            lo, hi, d = (p, q, -1) if p["top"] < q["top"] else (q, p, 1)
            x = p["x"][1]                                    # it stands on the lower boards, the higher ones end at it
            w = min(self.D.side.inside(x, y) for y in (lo["top"], hi["top"])) - 0.05
            nm = f"hold step board {i}"
            ship.add(Timber(nm, "deck plank", 8, M.box((min(x, x + d * 0.05), lo["top"], -w), (max(x, x + d * 0.05), hi["top"], w)), grain=(0, 0, 1), group="hold deck"))
            for n_, t_ in near(ship, nm, ("deck plank",), 1e-4):
                if n_.startswith("hold deck") and abs(t_.mesh.bounds[1, 1] - lo["top"]) < 1e-6:
                    ship.join(nm, n_, "fay", note="on edge on the lower floor")
            for n_, t_ in near(ship, nm, ("deck plank",)):
                if n_.startswith("hold deck") and t_.mesh.bounds[1, 1] > hi["top"] - 1e-6:
                    ship.join(n_, nm, "butt", note="the higher floor's boards end at it")

    def _pit(self):
        """The opening over the main mast's step: (aft end, fore end, half its width)."""
        M_, X = self.C["mastStep"], self.I.keel.X
        well = well_box(self.C)
        return X(well[1] if well else M_["x"][0] - M_["shoulder"]), X(M_["x"][1] + M_["shoulder"]), self.P["open"] / 2

    def _open(self, aft, fore, half):
        """It as openings for whole boards, with the one inside the pump's well: (aft end, fore end, port edge, starboard edge)."""
        well = well_box(self.C)
        if not well:
            return [(aft, fore, -half, half)]
        b = self.P["board"]
        z = (np.floor((well[3] - WALL) / b - 0.5) + 0.5) * b         # the boards under its walls stay
        return [(self.I.keel.X(well[0] + WALL), fore, -z, z), (aft, fore, z, half), (aft, fore, -half, -z)]

    def _carlings(self, ship, x, half, y0, y):
        """The two timbers between the bearers on both sides of a cut one that carry its ends, its middle at x."""
        r = 1.0 - 0.5 * self.I.wide                          # a bearer in every cell's middle
        for side, sg in (("starboard", 1), ("port", -1)):
            z = sorted((sg * half, sg * (half + self.P["carling"])))
            ship.add(Timber(f"hold carling {side}", "partner", 8, M.box((x - r, y0, z[0]), (x + r, y, z[1])), grain=(1, 0, 0), group="hold deck"))
