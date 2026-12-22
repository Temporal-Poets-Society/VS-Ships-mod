"""Stage 7: the beakhead (`beakhead` in construction.json) and the bulkhead behind it.

As on Red Bay 24M: a main timber lies on the stem's head and the knee of the head and rises to a post at the tip; on each side a
planked side runs straight from the bow's wales to that post, its foot and its top each a straight rising line, with a rail on
it. Beams between the main timber and the sides carry a floor on each side of the bowsprit, `open` from the middle, its level
parts half a block apart. x and heights are on the
grid: a line is [x, y, rise by the metre]. The `cathead`s, one a side, lie on the sides' tops and reach `out` over them, the rail let
in to them; inboard each stands on a post on a beam across the beakhead over the bowsprit (hers: IV-73 to 75).
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .parts import Timber
from .stairs import solid


def side_name(sg):
    return "starboard" if sg > 0 else "port"


class Beakhead:
    BED = 0.004

    def __init__(self, planking, C):
        self.Pk, self.C, self.P = planking, C, C.get("beakhead")

    @staticmethod
    def _outsides(ship, xs, foot, top):
        """The bow's starboard planks at each x between the lines foot and top: (name, its heights, its outside)."""
        out = {x: [] for x in xs}
        for n, t in ship.timbers.items():
            if t.kind not in ("plank", "wale") or not n.endswith("starboard") or t.mesh.V[:, 0].max() < xs[0]:
                continue
            V = t.mesh.V[t.mesh.V[:, 0] > xs[0] - 0.3]
            for x in xs:
                W = V[(V[:, 1] > foot(x) - 0.01) & (V[:, 1] < top(x) + 0.01)]
                near = V[np.abs(V[:, 0] - x) < 0.06]
                if len(W) < 4 or not len(near):
                    continue
                keys, at = np.unique(np.round(W[:, 0], 3), return_inverse=True)
                z = np.full(len(keys), -np.inf)
                np.maximum.at(z, at.reshape(-1), W[:, 2])
                hull = [i for i in range(len(keys)) if z[i] > z[max(i - 2, 0):i + 3].max() - 0.06]       # the outside, not the inside's columns
                if keys[hull][0] <= x <= keys[hull][-1] + 0.05:
                    out[x].append((n, (near[:, 1].min(), near[:, 1].max()), float(np.interp(x, keys[hull], z[hull]))))
        return out

    def _cathead(self, ship, add, side, sg, K, xc, zi, top, t, planks, foot):
        h, beam = K["thick"] / 2, "cathead step"
        y0, y1, zp = K["step"][0] - self.C["grid"]["offset"][1], K["step"][1] - self.C["grid"]["offset"][1], K["in"] + 0.07
        if beam not in ship.timbers:
            add(beam, solid([np.array([[x, y0, -zi(x)], [x, y0, zi(x)], [x, y1, zi(x)], [x, y1, -zi(x)]]) for x in (xc - h, xc + h)]), (0, 0, 1))
        for k, pn in enumerate(planks):
            if min(foot(xc) + (top(xc) - foot(xc)) * (k + 1) / len(planks), y1) - max(foot(xc) + (top(xc) - foot(xc)) * k / len(planks), y0) > 0.02:
                ship.join(beam, pn, "butt", note="its end against the side")
        nm = f"cathead {side}"
        a, b = top(xc - h), top(xc + h)
        add(nm, solid([np.array([[xc - h, a, sg * z], [xc + h, b, sg * z], [xc + h, b + 2 * h, sg * z], [xc - h, a + 2 * h, sg * z]])
                       for z in (K["in"], zi(xc) + t + K["out"])]), (0, 0, 1))
        ship.join(nm, planks[-1], "fay", note="on the side's top")
        q, R = self.C.get("anchors"), self.C["anchors"]["cat"]["wheel"] if self.C.get("anchors") else 0.0
        if q:                                                # a slot up through its end, and the cat's sheave in it
            b = ship.timbers[nm].mesh.bounds
            at = G.Place([xc, 0.5 * (b[0, 1] + b[1, 1]), sg * (np.abs(b[:, 2]).max() - q["cat"]["sheave"])], (1, 0, 0), (0, 0, 1))
            ship.timbers[nm].mesh = G.cut(ship.timbers[nm].mesh, at, 0.5 * G.MORTISE * q["cat"]["rope"] / 2, R + 0.05)[0]
            wheel = G.Place([xc, b[0, 1] + 0.55 * (b[1, 1] - b[0, 1]), at.o[2]], (1, 0, 0), (0, 1, 0))
            sn = f"cathead sheave {side}"
            add(sn, G.sheave(wheel, R, q["cat"]["rope"] / 2), (0, 0, 1))
            ship.join(sn, nm, "hinge", gap=0.006, note="turns on its pin (not drawn)")
        post = f"cathead post {side}"
        add(post, solid([np.array([[x, y1, sg * (zp - 0.05)], [x, y1, sg * (zp + 0.05)], [x, top(x), sg * (zp + 0.05)], [x, top(x), sg * (zp - 0.05)]]) for x in (xc - 0.06, xc + 0.06)]), (0, 1, 0))
        ship.join(post, beam, "tenon", note="stands on the beam")
        ship.join(post, nm, "tenon", note="under the cathead's inner end")
        return nm

    def build(self, ship):
        P = self.P
        if not P:
            return
        XS, u = -self.C["grid"]["offset"][0], self.C["grid"]["offset"][1]
        line = lambda q: (lambda x: q[1] - u + q[2] * (x - XS - q[0]))
        foot, top = line(P["foot"]), line(P["top"])
        x0, (xt, xe), t = P["from"] + XS, (x + XS for x in P["tip"]["x"]), P["plank"]
        wt = P["tip"]["wide"] / 2
        # the sides' inner faces: on the bow's wales as far as `from`, then straight to the tip
        lap = [x for x in self.Pk.xs if x0 - P["lap"] <= x <= x0 + 1e-6]
        planks = self._outsides(ship, lap, foot, top)
        face = {x: max(z for _, _, z in planks[x]) + self.BED for x in lap}
        zi = lambda x: face[x] if x in face else wt + (face[lap[-1]] - wt) * (xt - x) / (xt - lap[-1]) if x < xt else wt
        xs = [*lap, *np.linspace(lap[-1], xt, 14)[1:], xe - 0.04]
        add = lambda nm, m, grain, kind="head": ship.add(Timber(nm, kind, 7, m, grain=grain, group="beakhead"))
        # the main timber
        main, w = P["main"], self.C["backbone"]["sided"] / 2
        lo = line(main["foot"])
        wm = lambda x: np.interp(x, [XS + main["from"], xt], [w, wt])
        add("beakhead timber", M.loft([np.array([[x, lo(x), -wm(x)], [x, lo(x), wm(x)], [x, lo(x) + main["deep"], wm(x)], [x, lo(x) + main["deep"], -wm(x)]])
                                       for x in (XS + main["from"], xt)]), (1, main["foot"][2], 0))
        ship.join("beakhead timber", "head knee", "fay", gap=0.004, note="on the knee of the head, bolted down")
        # the post at the tip, its head cut to a blunt point
        y0, y1 = (y - u for y in P["tip"]["y"])
        ym, xm, b = y1 - 0.3, 0.5 * (xt + xe), 0.35
        sq = lambda y, k: np.array([[xm + i * k * (xe - xt) / 2, y, j * k * wt] for i, j in ((-1, -1), (-1, 1), (1, 1), (1, -1))])
        add("beakhead post", solid([sq(y0, 1.0), sq(ym, 1.0), sq(y1, b)]), (0, 1, 0))
        ship.join("beakhead timber", "beakhead post", "tenon", note="its end in the post")
        # the floor's level parts
        floors = [(a + XS, e + XS, y - u) for a, e, y in P["floor"]]
        board, thick = P["board"], P["thick"]
        for side, sg in (("starboard", 1), ("port", -1)):
            ring = lambda x, ya, yb, a, c: np.array([[x, ya, sg * a], [x, ya, sg * c], [x, yb, sg * c], [x, yb, sg * a]])
            n, last = P["planks"], None
            for k in range(n):
                y = lambda x, j: foot(x) + (top(x) - foot(x)) * j / n
                nm = f"beakhead plank {k + 1} {side}"
                add(nm, solid([ring(x, y(x, k), y(x, k + 1), zi(x), zi(x) + t) for x in xs]), (1, 0, 0))
                ship.join(nm, "beakhead post", "fay", note="its end on the post's side")
                if lo(xt) + main["deep"] > y(xt, k) and lo(xt) < y(xt, k + 1):
                    ship.join(nm, "beakhead timber", "fay", note="against the main timber's end")
                if last:
                    ship.join(nm, last, "seam", note="edge to edge")
                for x in lap:
                    for pn, (a, b), z in planks[x]:
                        if z > face[x] - 0.01 and min(b, y(x, k + 1)) - max(a, y(x, k)) > 0.03:
                            ship.join(nm, pn.replace("starboard", side_name(sg)), "fay", gap=self.BED, note="bolted to the bow's planking")
                last = nm
            rw, rh = P["rail"]
            on = [x for x in xs if x0 + 0.25 < x < xt - 0.02]
            K = P.get("cathead")
            if K:
                xc, hk = K["x"] + XS, K["thick"] / 2
                cat = self._cathead(ship, add, side, sg, K, xc, zi, top, t, [f"beakhead plank {k + 1} {side}" for k in range(n)], foot)
                runs = [[x for x in on if x < xc - hk - 0.02] + [xc - hk], [xc + hk] + [x for x in on if x > xc + hk + 0.02]]
            for i, own in enumerate(runs if K else [on], 1):
                nm = f"beakhead rail {i} {side}" if K else f"beakhead rail {side}"
                add(nm, solid([ring(x, top(x), top(x) + rh, zi(x) + t / 2 - rw / 2, zi(x) + t / 2 + rw / 2) for x in own]), (1, 0, 0))
                ship.join(nm, last, "fay", note="along the side's top")
                if K:
                    ship.join(nm, cat, "butt", note="its end let in to the cathead")
            # under the floor's ends: half beams let into the main timber's sides, or where that lies lower, on it
            for i, (xb, y) in enumerate([(q, f[2]) for f in floors for q in (f[0] + 0.1, f[1] - 0.1)], 1):
                nm, up = f"beakhead beam {i} {side}", lambda x: lo(x) + main["deep"]
                on = up(xb + 0.06) < y - thick - 0.08
                yb = (lambda x: up(x)) if on else (lambda x: y - thick - P["beam"])
                add(nm, solid([ring(x, yb(x), y - thick, 0.0 if on else wm(x), zi(x)) for x in (xb - 0.06, xb + 0.06)]), (0, 0, 1))
                ship.join(nm, "beakhead timber", "fay" if on else "butt", gap=0.0 if on else 0.004, note="on the main timber" if on else "let into its side")
                if on and side == "port":
                    ship.join(nm, f"beakhead beam {i} starboard", "butt", note="end to end over the main timber")
                for k in range(n):
                    if foot(xb) + (top(xb) - foot(xb)) * k / n < y - thick and foot(xb) + (top(xb) - foot(xb)) * (k + 1) / n > yb(xb) + 0.01:
                        ship.join(nm, f"beakhead plank {k + 1} {side}", "butt", note="its end against the side")
        for f, (a, e, y) in enumerate(floors, 1):
            kmax = int(max(zi(x) for x in (a, e)) / board + 0.5)
            for k in range(-kmax, kmax + 1):
                z0, z1 = (k - 0.5) * board, (k + 0.5) * board
                cut = lambda x: zi(x) - 0.01
                near = min(abs(z0), abs(z1)) if k else 0.0
                end = e if cut(e) > near + 0.04 else a + (e - a) * max(0.0, (cut(a) - near - 0.04) / (cut(a) - cut(e)))
                if end - a < 0.3 or min(abs(z0), abs(z1)) < P["open"] or k == 0:
                    continue
                R = []
                for x in np.linspace(a, end, 9):
                    za, zb = max(z0, -cut(x)), min(z1, cut(x))
                    R.append(np.array([[x, y - thick, za], [x, y - thick, zb], [x, y, zb], [x, y, za]]))
                nm = f"beakhead board {f}.{k + kmax + 1}"
                add(nm, solid(R), (1, 0, 0), "deck plank")
                if f"beakhead board {f}.{k + kmax}" in ship.timbers:
                    ship.join(nm, f"beakhead board {f}.{k + kmax}", "seam", note="edge to edge")
                for i, xb in ((2 * f - 1, a + 0.1), (2 * f, e - 0.1)):
                    if end > xb:
                        for side, ok in (("starboard", k > 0), ("port", k < 0)):
                            if ok:
                                ship.join(nm, f"beakhead beam {i} {side}", "fay", note="nailed to the beam")
