"""Stage 10: the scuppers (`scuppers` in construction.json): square wooden pipes at the open deck's edge, out through the side between two
frames. With no bulkhead across it, all that comes aboard runs to them along the deck. Red Bay 24M's are troughs in the waist's wale
under openings in the plank over it (Parks Canada 2007 III-112, 204).
"""
import numpy as np

from . import gear as G
from .parts import Timber, near, settle
from .ports import Ports
from .pump import through_side


class Scuppers:
    def __init__(self, hull, side, C):
        self.O, self.side, self.P, self.o = hull.O, side, C.get("scuppers"), np.asarray(C["grid"]["offset"], float)

    def build(self, ship):
        P = self.P
        for i, xg in enumerate(P["x"] if P else (), 1):
            x, h = xg - self.o[0], P["wide"] / 2
            y = self.O.floor(P["deck"], xg) - self.o[1] + 0.004 - i * Ports.APART
            out = max(self.side.z(x + a, y + c) for a in (-h, h) for c in (0, 2 * h)) + 0.04
            for side, sg in (("starboard", 1), ("port", -1)):
                nm = f"scupper {i} {side}"
                m = G.pierced(G.Place((x, y + h, 0), (1, 0, 0), (0, 1, 0)), G.SQUARE * h, G.SQUARE * (h - 0.016), *sorted((sg * out, sg * (out - P["long"]))))
                ship.add(Timber(nm, "pump", 10, G.right(m), grain=(0, 0, 1), group="pump"))
                through_side(ship, nm, (x - h, x + h, y, y + 2 * h), 0.003, "through the side, caulked")
                for d, _ in near(ship, nm, ("deck plank",), 0.01):
                    ship.join(nm, d, "fay", gap=0.004, note="on the deck's edge")
                settle(ship, [nm])
