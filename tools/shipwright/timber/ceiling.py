"""The bilge clamps (`bilgeClamp` in construction.json): one thick plank line a side on the ribs' inside, over the floors' heads and the first
futtocks' feet, where the two stand side by side (Red Bay 24M, Parks Canada 2007 III-161).

Its outer edge lies on the line of the floors' heads. It runs on both ways from the master as far as it goes clear under the hold's
bearers, in lengths that butt on ribs.
"""
import numpy as np

from . import mesh as M
from .parts import Timber, near, settle


class BilgeClamps:
    def __init__(self, inner, C):
        self.I, self.P = inner, C.get("bilgeClamp")

    def build(self, ship):
        if not self.P:
            return
        for (a, b), n in zip(self._lengths(ship), range(1, 99)):
            rings = [self._section(x) for x in [a, *(x for x in self.I.L.xs if a < x < b), b]]
            m = M.loft(M.slim(rings, 1))
            for side, mesh in (("starboard", m), ("port", M.mirrored(m))):
                nm = f"bilge clamp {n} {side}"
                ship.add(Timber(nm, "ceiling", 5, mesh, grain=(1, 0, 0), group="ceiling"))
                for r, _ in near(ship, nm, ("floor", "futtock")):
                    ship.join(nm, r, "fay", gap=self.I.bed, note="nailed on the ribs' inside")
                ship.join(nm, f"bilge clamp {n - 1} {side}", "butt", note="end to end on a rib")
                settle(ship, [nm])

    def _section(self, x):
        """Its section at x (starboard): flat across the ribs' inside, the outer edge at the floors' heads."""
        F, c, P, bed = self.I.F, self.I.L.col(x), self.P, self.I.bed
        v = np.linspace(c.rows["side"], c.v[-1], 600)
        Q = c.layer("CS", v)
        head = float(np.interp(c.rows["side"], c.v, c.s)) + F.ribs.floor((x - F.master) / F.spacing)
        k = int(np.argmax(v >= np.interp(head, c.s, c.v)))
        j = int(np.argmin(np.abs(np.linalg.norm(Q[:k] - Q[k], axis=1) - P["wide"])))
        along = (Q[k] - Q[j])[[2, 1]] / np.linalg.norm(Q[k] - Q[j])
        up = np.array([0.0, along[0], -along[1]])            # square to it, inboard
        return np.array([Q[j] + bed * up, Q[k] + bed * up, Q[k] + (bed + P["thick"]) * up, Q[j] + (bed + P["thick"]) * up])

    def _lengths(self, ship):
        """[(after end, fore end)]: from rib to rib, about `long` each."""
        F, beams = self.I.F, sorted((t.mesh.bounds[:, 0].mean(), t.mesh.bounds[0, 1]) for n, t in ship.timbers.items() if n.startswith("hold beam "))
        under = lambda x: float(np.interp(x, *zip(*beams)))
        run = []
        for d in (-1, 1):
            for xc in sorted((x for x in F.stations if (x - F.master) * d >= 0 and beams[0][0] <= x <= beams[-1][0]), key=lambda x: x * d):
                if any(self._section(x)[:, 1].max() > under(x) - self.P["clear"] for x in F.ends(xc)):
                    break
                run.append(xc)
        a, b = min(run), max(run)
        on = np.array(sorted(set(run)))
        cuts = [on[np.argmin(np.abs(on - x))] for x in np.linspace(a, b, int(round((b - a) / self.P["long"])) + 1)]
        cuts[0], cuts[-1] = F.ends(a)[0], F.ends(b)[1]
        return list(zip(cuts[:-1], cuts[1:]))
