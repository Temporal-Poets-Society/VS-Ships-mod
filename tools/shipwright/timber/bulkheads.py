"""Stage 9: walls across her (`bulkheads` in construction.json): upright boards from a deck to the one over it.

Each stands on its `deck` with its fore face at `x` on the grid, under the deck `under`, against a rail behind it at the height
of its `doors` ([from, to, high] across her) and a post beside each of them. One that a `spar` passes is open round it.
Its boards are cut to the frames' inside and the clamp; a filling piece a side closes the bay between two frames out to the planking.
"""
import numpy as np

from . import mesh as M
from .parts import CHISEL, Timber, near, settle, stand


class Bulkheads:
    BOARD, THICK, FRAME = 4 * CHISEL, CHISEL, 2 * CHISEL
    PLAY, THIN = 0.006, 0.006                                # between it and her side; the least breadth of a board's tip

    def __init__(self, hull, decks, C, rig=None):
        self.H, self.O, self.D, self.I, self.C, self.R = hull, hull.O, decks, decks.I, C, rig

    def build(self, ship):
        for P in self.C.get("bulkheads") or []:
            self._wall(ship, P)

    def _wall(self, ship, P):
        u, x1 = self.O.under, P["x"] + self.H.XS
        x0 = x1 - self.THICK
        y0 = self.O.floor(P["deck"], P["x"]) - u
        lid = self.O.floor(P["under"], P["x"]) - u - self.C["scantlings"]["deckPlank"]
        clamp = lid - self.I.bm - self.I.ch - 0.002
        for n, t in ship.timbers.items():                    # under a beam, if one lies over it
            q = t.mesh.bounds
            if t.kind == "beam" and n.startswith(P["under"] + " ") and q[0, 0] < x1 - 1e-6 and q[1, 0] > x0 + 1e-6:
                lid = min(lid, float(q[0, 1]))
        side = lambda y, xs=(x0, x1): min(self.D.side.inside(x, y) for x in xs) - self.PLAY - (self.I.ct + self.PLAY if y > clamp else 0.0)
        holes = [(a, b, y0, y0 + h) for a, b, h in P.get("doors", [])]
        if "spar" in P:
            S = self.R.spars[P["spar"]]
            t = (P["x"] - 0.5 * self.THICK - S.a[0]) / S.dir[0]
            yc, r = S.a[1] + t * S.dir[1] - u, S.radius(t / S.length) / S.dir[0] + 0.05
            w = np.ceil((S.r[0] + 0.02) / self.BOARD) * self.BOARD
            holes.append((-w, w, yc - r, yc + r))
        ys = [y0, *np.linspace(y0, lid, 8)[1:-1], *((clamp, clamp + 1e-3) if y0 < clamp < lid - 0.01 else ()), lid]
        add = lambda nm, m, grain: ship.add(Timber(nm, "bulkhead", 9, m, grain=grain, group="bulkheads"))
        last, tips = {}, []                                  # tips: heads too thin to be sure of the deck over them
        for k in range(int(max(side(y) for y in ys) / self.BOARD) + 1):
            z0, z1 = k * self.BOARD, (k + 1) * self.BOARD
            for tag, sg in (("starboard", 1), ("port", -1)):
                cut = sorted((c, d) for a, b, c, d in holes if a < sg * (z0 + 0.01) < b)
                runs, y = [], y0
                for c, d in cut:
                    runs, y = runs + [(y, c)], d
                prev, last[tag] = last.get(tag, []), []
                for i, (p, q) in enumerate([*runs, (y, lid)], 1):
                    if q - p < 0.02:
                        continue
                    R = []
                    for v in sorted({p, q, *(e for e in ys if p < e < q)}):
                        end = side(v) - z0 < self.THIN
                        if end and not R:
                            break
                        if end:                              # her side comes in over it: as high as it has any breadth
                            v = self._cross(lambda h: side(h) - z0 - self.THIN, R[-1][0, 1], v)
                        a, b = sorted((sg * z0, sg * max(min(z1, side(v)), z0 + 0.5 * self.THIN)))
                        R.append(np.array([[x0, v, a], [x0, v, b], [x1, v, b], [x1, v, a]]))
                        if end:
                            break
                    if len(R) < 2:
                        continue
                    m = M.loft(R)
                    nm = f"{P['name']} board {k + 1}{f' part {i}' if cut else ''} {tag}"
                    add(nm, m if m.volume() > 0 else m.flipped(), (0, 1, 0))
                    last[tag].append(nm)
                    if np.ptp(R[-1][:, 2]) < 0.03:
                        tips.append(nm)
                    if abs(p - y0) < 1e-9:
                        stand(ship, nm, y0, "butt", "its foot on the deck")
                    for n, t in near(ship, nm, ("deck plank", "beam"), 1e-4):
                        if n.startswith(P["under"] + " ") and abs(t.mesh.bounds[0, 1] - R[-1][0, 1]) < 1e-4:
                            ship.join(nm, n, "butt", note="its head under the deck")
                        elif t.kind == "beam" and min(abs(t.mesh.bounds[0, 0] - x1), abs(t.mesh.bounds[1, 0] - x0)) < 1e-4:
                            ship.join(nm, n, "fay", note="nailed to the beam it passes")
                    for n in prev if k else [f"{P['name']} board 1{f' part {i}' if cut else ''} starboard"] * (tag == "port"):
                        a, b = (ship.timbers[e].mesh.bounds[:, 1] for e in (n, nm))
                        if min(a[1], b[1]) - max(a[0], b[0]) > 0.01:
                            ship.join(nm, n, "seam", note="edge to edge")
        settle(ship, tips)
        self._fillings(ship, P, x0, x1, y0, lid, clamp + self.I.ch + self.PLAY)
        # behind it
        h = max((h for _, _, h in P.get("doors", [])), default=0.6 * (lid - y0))
        f, w = self.FRAME, min(side(y0 + h + e, (x0 - self.FRAME, x0)) for e in (0, self.FRAME))
        if w > 0.5 and "spar" not in P:
            rail = f"{P['name']} rail"
            add(rail, M.box((x0 - f, y0 + h, -w), (x0, y0 + h + f, w)), (0, 0, 1))
            for i, z in enumerate(sorted(z for a, b, _ in P.get("doors", []) for z in (a - f, b)), 1):
                nm = f"{P['name']} door post {i}"
                add(nm, M.box((x0 - f, y0, z), (x0, y0 + h, z + f)), (0, 1, 0))
                ship.join(nm, rail, "butt", note="its head under the rail")
                stand(ship, nm, y0, "butt", "its foot on the deck")
            for nm in [n for n in ship.timbers if n.startswith(P["name"] + " door post") or n == rail]:
                for n, t in near(ship, nm, ("bulkhead",), 1e-4):
                    if " board " in n:
                        ship.join(nm, n, "fay", note="the boards nailed to it")
            settle(ship, [n for n in ship.timbers if n.startswith(P["name"] + " ") and " board " not in n])

    @staticmethod
    def _cross(f, a, b):
        """Where f, over nought at a and not at b, comes down to it."""
        for _ in range(24):
            m = 0.5 * (a + b)
            a, b = (m, b) if f(m) > 0 else (a, m)
        return a

    def _fillings(self, ship, P, x0, x1, y0, y1, over):
        """The piece a side between the frames, as thick as the wall where no frame stands in it; from `over` up it reaches in over the clamp."""
        for t in ship.timbers.values():
            q = t.mesh.bounds
            if t.kind in ("futtock", "top") and q[0, 0] < x1 and q[1, 0] > x0 and q[0, 1] < y1 and q[1, 1] > y0:
                x0, x1 = (q[1, 0] + 0.001, x1) if q[0, 0] + q[1, 0] < x0 + x1 else (x0, q[0, 0] - 0.001)
        if x1 - x0 < 0.01:                                   # a frame fills it
            return
        S = self.D.side
        outer = lambda x, y: S.z(x, y) - S.plank * np.hypot(1.0, S.lean(x, y)) - 0.003
        inner = lambda x, y, up: S.inside(x, y) - (self.I.ct + self.PLAY if up else 0.0)
        ys = [(y, False) for y in np.linspace(y0, min(over, y1), 8)] + ([(over + 1e-3, True), (y1, True)] if over < y1 - 0.02 else [])
        for side, sg in (("starboard", 1), ("port", -1)):
            R = [np.array([[x, y, sg * z] for x, z in ((x0, inner(x0, y, up)), (x1, inner(x1, y, up)), (x1, outer(x1, y)), (x0, outer(x0, y)))]) for y, up in ys]
            nm, m = f"{P['name']} filling {side}", M.loft(R)
            ship.add(Timber(nm, "bulkhead", 9, m if m.volume() > 0 else m.flipped(), grain=(0, 1, 0), group="bulkheads"))
            for n, t in near(ship, nm, ("futtock", "top", "plank", "wale", "clamp", "bulkhead", "deck plank"), 0.01):
                kind, note = {"bulkhead": ("butt", "the boards end against it"), "deck plank": ("butt", "between the decks")}.get(t.kind, ("fay", "let in between the frames and nailed"))
                ship.join(nm, n, kind, gap=0.012, note=note)
            settle(ship, [nm])
