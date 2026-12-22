"""Stage 9: stairs (`stairs` in construction.json), two side boards with treads let in between them.

Each goes up from one deck (or the hold's floor, `hold`, or a level on the grid) to another: `from` and `to`, the x on the grid of its head and
which way it goes `up` (1 to the bow, -1 to the stern), its width and its `run` along the deck. Its head stands against the
beam under the higher floor's edge (or an opening's framing), its foot on the lower floor. Its middle is `z` off
the centreline. Treads rise a quarter block or near it; over a `spar` the ones it passes are left out, and its back is the step there.
"""
import numpy as np

from . import mesh as M
from .parts import CHISEL, Timber, stand


def solid(rings):
    m = M.loft(rings)
    return m if m.volume() > 0 else M.loft([r[::-1] for r in rings])


class Stairs:
    SIDE, TREAD, DEEP, OVER = CHISEL, CHISEL, 6 * CHISEL, CHISEL       # board and tread thickness, the boards' height, over the treads' noses

    def __init__(self, hull, C, rig=None):
        self.O, self.XS, self.C, self.R = hull.O, hull.XS, C, rig

    def build(self, ship):
        for P in self.C.get("stairs", []):
            self._stair(ship, P)

    def _spar_top(self, name, a, b):
        """How high a spar's back comes between two places along her (the builder's x)."""
        S = self.R.spars[name]
        t = (np.array([a, b]) - self.XS - S.a[0]) / (S.b[0] - S.a[0])
        return max(float(S.a[1] + q * (S.b[1] - S.a[1]) + S.radius(q) / S.dir[0]) for q in t) - self.O.under

    def _stair(self, ship, P):
        O, up, u = self.O, P["up"], self.O.under
        y0 = (P["from"] if not isinstance(P["from"], str) else O.floor(P["from"], P["x"] - up * P["run"])) - u
        y1 = O.floor(P["to"], P["x"] + up * 0.05) - u
        head = P["x"] + self.XS
        for n, t in ship.timbers.items():                    # the beam under the floor's edge may stand out from it
            q = t.mesh.bounds
            if t.kind == "beam" and n.startswith(P["to"] + " beam ") and q[0, 0] < head < q[1, 0] and y0 < q[0, 1] < y1:
                head = q[0 if up > 0 else 1, 0]
        n = max(2, int(round((y1 - y0) / 0.25)))
        rise, going, w, zm = (y1 - y0) / n, P["run"] / n, P["wide"] / 2, P.get("z", 0.0)
        X = lambda s: head - up * (P["run"] - s)             # s from the foot to the head
        edge = lambda s: y0 + rise + self.OVER + rise / going * s
        low = self.DEEP * float(np.hypot(1.0, rise / going))
        level = lambda y: (y - y0 - rise - self.OVER) * going / rise
        run = P["run"]
        prof = [(0.0, y0), (0.0, edge(0.0)), (level(y1), y1), (run, y1), (run, edge(run) - low), (level(y0 + low), y0)]
        for side, sg in (("starboard", 1), ("port", -1)):
            nm = f"{P['name']} side {side}"
            z = sorted((zm + sg * w, zm + sg * (w - self.SIDE)))
            ship.add(Timber(nm, "stair", 9, solid([np.array([[X(s), y, zz] for s, y in prof]) for zz in z]), grain=(up * going, rise, 0), group="stairs"))
            stand(ship, nm, y0, "fay", "its foot on the deck")
            p = ship.timbers[nm].mesh.bounds
            p[0, 1] = edge(run) - low                        # its head
            for m, t in list(ship.timbers.items()):
                q = t.mesh.bounds
                if t.kind in ("beam", "partner", "coaming", "deck plank") and abs(q[0 if up > 0 else 1, 0] - head) < 1e-4 and \
                        (np.minimum(p[1], q[1]) - np.maximum(p[0], q[0]))[1:].min() > 5e-3:
                    ship.join(nm, m, "butt", note="its head against it")
        for k in range(1, n):
            a, b = sorted((X((k - 1) * going), X(k * going + 0.02)))
            if "spar" in P and self._spar_top(P["spar"], a, b) > y0 + k * rise - self.TREAD - 0.01:
                continue
            nm = f"{P['name']} tread {k}"
            ship.add(Timber(nm, "stair", 9, M.box((a, y0 + k * rise - self.TREAD, zm - w + self.SIDE), (b, y0 + k * rise, zm + w - self.SIDE)),
                            grain=(0, 0, 1), group="stairs"))
            for side in ("starboard", "port"):
                ship.join(nm, f"{P['name']} side {side}", "tenon", note="let into the side board")
