"""Stage 14: the anchors (`anchors` in construction.json), one a side, stowed for sea.

After Red Bay 24M (Parks Canada 2007 IV-73 to 80): an iron anchor whose ring goes through an eye in its shank; it hangs by the cat, a
block with a hook, whose rope goes over a sheave in the cathead's end (beakhead.py) and in along it to a cleat. Its shank
lies aft along the bow to its crown outside the forecastle's side. The arms lie level, the inner one over the side's covering board
between two rail posts, lashed to one; the wooden stock, of two halves hooped with iron round the shank, stands square to them beside
the beakhead. The cable's end is clinched to the ring and goes down to its hawse hole (cables.py). How it is let go: anchoring.py.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .cables import lip
from .fastenings import Cleat, eyebolt
from .gear import SKIN, unit
from .parts import Timber
from .rigging import Rope

UP = np.array([0.0, 1.0, 0.0])


class Anchors:
    def __init__(self, hull, C):
        self.C = C
        self.O, self.P, self.o = hull.O, C.get("anchors"), np.asarray(C["grid"]["offset"], float)

    def build(self, ship):
        if not self.P:
            return
        self.ship, self.sides = ship, {}                     # by side: what anchoring.py moves
        for side, sg in (("starboard", 1), ("port", -1)):
            self._anchor(side, sg)

    def _add(self, name, kind, m, grain, material):
        self.ship.add(Timber(name, kind, 14, m if m.volume() > 0 else m.flipped(), grain=grain, group="anchors", material=material))

    def _anchor(self, side, sg):
        P, O, ship = self.P, self.O, self.ship
        cat = ship.timbers[f"cathead {side}"].mesh.bounds
        ro, ri = P["ring"]
        # the ring under the cathead's sheave, the crown outside the forecastle's side
        zs = np.abs(cat[:, 2]).max() - P["cat"]["sheave"]
        c = np.array([0.5 * (cat[0, 0] + cat[1, 0]), cat[0, 1] - P["drop"] - ro, sg * zs])
        xg, y = P["crown"]["x"], float(O.line(np.array([P["crown"]["x"]]))[0])
        B = np.array([xg, y + P["crown"]["over"], sg * (float(O.half_breadth(xg, y)) + P["crown"]["out"])]) - self.o
        d = unit(B - c)
        e = unit(np.cross(d, UP))                            # across, level: out from her
        e = e if e[2] * sg > 0 else -e
        s = unit(np.cross(d, e))                             # the stock's way
        s = s if s[1] > 0 else -s
        nm = lambda what: f"anchor {what} {side}"
        self.sides[side] = {"frame": (d, e, s), "ring": c}
        k, rm = (ro - ri) / 2, (ro + ri) / 2
        self._add(nm("ring"), "iron", G.grommet(G.arc(G.Place(c, d, s), rm, 0, 360 * 15 / 16, 16), k, 6), d, "iron")
        self._cat(side, sg, c, rm, k, cat)
        self._cable(side, sg, c, rm, k)
        # the shank, and both arms in one arc
        R, h0, h1, turn = P["arms"]["radius"], P["arms"]["thick"][0] / 2, P["arms"]["thick"][1] / 2, np.radians(P["arms"]["turn"])
        w0, w1, hole = P["shank"][0] / 2, P["shank"][1] / 2, 1.3 * k + 0.002
        eye = G.Place(c + (rm - k + hole - 0.65 * w0 ** 2 / rm - SKIN) * d, d, e)      # the ring goes through it along the stock's way
        bore, rim = G.circle(8, hole), G.circle(8, hole + 1.1 * w0)
        self._add(nm("shank eye"), "iron", G.pierced(eye, rim, bore, -w0, w0), d, "iron")
        ship.join(nm("shank eye"), nm("ring"), "hinge", gap=0.005, note="the ring through its eye")
        A = eye.o + (hole + 1.1 * w0 + SKIN) * d
        sq = lambda p, w: np.array([p + w * (a * e + b * s) for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))])
        self._add(nm("shank"), "iron", M.loft([sq(A, w0), sq(B - (h0 + 0.5 * w1 ** 2 / R + SKIN) * d, w1)]), d, "iron")
        ship.join(nm("shank"), nm("shank eye"), "butt", gap=0.002, note="one piece with it (drawn in two)")
        o, half = B - R * d, lambda f: h0 + (h1 - h0) * abs(f) / turn
        ray = lambda f: np.cos(f) * d + np.sin(f) * e
        arc = [o + np.array([(R + a * half(f)) * ray(f) + b * half(f) * s for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))]) for f in np.linspace(-turn, turn, 13)]
        self._add(nm("arms"), "iron", M.loft(arc), e, "iron")
        ship.join(nm("arms"), nm("shank"), "butt", gap=0.006, note="welded at the crown")
        for tag, q in (("outer", 1), ("inner", -1)):
            palm = []
            for g, w in P["arms"]["palm"]:                   # (share of the arm, its width there), on the arm's inner face
                f = q * g * turn
                r = R - half(f) - 0.002
                palm.append(o + np.array([a * ray(f) + b * w / 2 * s for a, b in ((r - 0.025, -1), (r - 0.025, 1), (r, 1), (r, -1))]))
            self._add(nm(f"{tag} palm"), "iron", M.loft(palm), ray(q * turn), "iron")
            ship.join(nm(f"{tag} palm"), nm("arms"), "fay", gap=0.004, note="welded on the arm")
        # the stock: two halves, each notched round the shank
        K = P["stock"]
        m = A + K["from"] * d
        L, ws = K["long"] / 2, w0 + (w1 - w0) * (K["from"] + K["thick"][0] / 2) / np.linalg.norm(B - A) + SKIN
        for tag, q in (("outer", 1), ("inner", -1)):
            rings = []
            for v, inn in ((-L, 0.001), (-ws - 0.03, 0.001), (-ws, ws), (ws, ws), (ws + 0.03, 0.001), (L, 0.001)):
                wd = np.interp(abs(v), [0, L], K["thick"]) / 2
                p = m + v * s
                rings.append(np.array([p + a * wd * d + q * b * e for a, b in ((-1, inn), (-1, wd + 0.02), (1, wd + 0.02), (1, inn))]))
            self._add(nm(f"stock {tag} half"), "stock", M.loft(rings), s, "oak")
            ship.join(nm(f"stock {tag} half"), nm("shank"), "fay", gap=0.006, note="notched round the shank")
        ship.join(nm("stock outer half"), nm("stock inner half"), "fay", gap=0.002, note="bolted and hooped together")
        for i, v in enumerate((-0.8 * L, -0.4 * L, 0.4 * L, 0.8 * L), 1):
            wd = np.interp(abs(v), [0, L], K["thick"]) / 2
            at = G.Place(m + v * s, d, e)
            box = lambda g: [(p * (wd + g), q * (wd + 0.02 + g)) for p, q in ((1, -1), (1, 1), (-1, 1), (-1, -1))]
            self._add(nm(f"stock hoop {i}"), "iron", G.pierced(at, box(0.014), box(SKIN), -0.025, 0.025), d, "iron")
            for tag in ("outer", "inner"):
                ship.join(nm(f"stock hoop {i}"), nm(f"stock {tag} half"), "fay", gap=0.003, note="driven on")
        # the inner arm made fast to the nearest rail post, level
        post = min((n for n in ship.timbers if n.startswith(f"{O.fore[-1]} rail post ") and n.endswith(side)),
                   key=lambda n: abs(ship.timbers[n].mesh.bounds[:, 0].mean() - B[0]))
        p = ship.timbers[post].mesh.bounds
        f = min(np.linspace(-turn, 0.0, 200), key=lambda f: abs((o + R * ray(f))[2] - p[:, 2].mean()))
        b, to = o + R * ray(f), np.sign(B[0] - p[:, 0].mean())
        x = p[1, 0] if to > 0 else p[0, 0]
        line = Rope([x + SKIN * to, b[1] - 0.04, b[2]], [b[0] - (half(f) * 1.22 + SKIN) * to, b[1] - 0.04, b[2]], UP)
        self._add(nm("lashing"), "rope", line.piece(0.0, line.length, 0.014, 6), line.d, "hemp")
        self.sides[side]["lashing"] = line.a, line.d
        ship.join(nm("lashing"), post, "lashed", gap=0.004, note="round the rail's post")
        ship.join(nm("lashing"), nm("arms"), "lashed", gap=0.008, note="round the inner arm")

    def _cat(self, side, sg, c, rm, k, cat):
        """The cat: its block close under the cathead, the hook in the ring, the rope over the sheave and in to a cleat."""
        ship, P, nm = self.ship, self.P["cat"], lambda what: f"cat {what} {side}"
        r, (long, wide, thick), low, top = P["rope"] / 2, P["block"], 0.0, 0.0
        # the cathead lies on the side's slope: its faces over the ring's middle, and how they lean
        V = ship.timbers[f"cathead {side}"].mesh.V
        fore = V[V[:, 0] > cat[1, 0] - 1e-6, 1]
        rise = cat[1, 1] - fore.max() or fore.min() - cat[0, 1]
        rise = rise if fore.min() > cat[0, 1] + 1e-6 else -rise
        low, top = cat[0, 1] + abs(rise) / 2, cat[1, 1] - abs(rise) / 2
        lean = unit([-rise, cat[1, 0] - cat[0, 0], 0])
        at = G.Place([c[0], low - 0.03 - long / 2, c[2]], UP, (0, 0, 1))          # its hook at its head, its pin along the ship
        wood, sheaves = G.shell(at, long, wide, thick, r)
        self._add(nm("block"), "block", wood, UP, "oak")
        self._add(nm("block sheave"), "block", sheaves, UP, "oak")
        ship.join(nm("block"), nm("block sheave"), "hinge", gap=0.006, note="turns on its pin (not drawn)")
        # the hook: from the block's foot down and round under the ring's top
        y0, y1, h = at.o[1] - long / 2, c[1] + rm, 0.014
        z = lambda a: c[2] + sg * a
        g = k * 1.16 + 1.16 * h + 0.004
        low_ = y1 - 1.06 * (k + h) - SKIN
        H = [[c[0], y0 - SKIN, z(0)], [c[0], y1 + 1.7 * g, z(0)], [c[0], y1 + 1.2 * g, z(g)], [c[0], y1 - 0.5 * g, z(g)], [c[0], low_, z(0.3 * g)], [c[0], low_, z(-0.5 * g)], [c[0], y1 - 0.3 * g, z(-1.05 * g)]]
        self._add(nm("hook"), "iron", G.rope(H, h, 6), UP, "iron")
        ship.join(nm("hook"), nm("block"), "butt", gap=0.004, note="its strap round the block (not drawn)")
        ship.join(nm("hook"), f"anchor ring {side}", "hinge", gap=0.006, note="hooked in the ring")
        # the rope: from a ring under the cathead round the block's sheave, up through the cathead's slot, over its sheave and in along its
        # top to the cleat
        R, zi, g = G.groove(P["wheel"], r), np.abs(cat[:, 2]).min(), G.groove(0.4 * wide, r)
        ring, m = eyebolt(nm("eyebolt"), G.Place([c[0], low, z(-g - 0.1)], (0, 0, 1), -lean), r)
        self._add(nm("eyebolt"), "iron", m, UP, "iron")
        ship.join(nm("eyebolt"), f"cathead {side}", "fay", note="its shank through the cathead, clenched")
        yc, yb, y_ = low + 0.55 * (top - low), at.o[1] + 0.03 * long, top + r + SKIN
        q = G.Place([c[0], top, sg * (zi + Cleat.HORN + 0.02)], (0, 0, sg), lean)
        (_, _, last), eight = Cleat.belay(q, r)

        def fall(lowered):
            held = ring.take([0, -1, 0.2 * sg], r)
            p = np.array([sg * (held[1][2] - c[2]), held[1][1] - yb + lowered])
            a0 = np.arctan2(p[1], p[0]) % (2 * np.pi) + np.arccos(min(g / np.hypot(*p), 1.0))
            a = np.linspace(a0, 2 * np.pi, 6)
            e = np.r_[1.0, np.full(4, 1 / np.cos((a[1] - a[0]) / 2)), 1.0] * g
            path = [held[1], *([c[0], yb - lowered + f * np.sin(b), z(f * np.cos(b))] for f, b in zip(e, a)),
                    *([c[0], yc + f * np.sin(b), z(f * np.cos(b))] for f, b in zip(R * np.array([1.0, 1.035, 1.035, 1.0]), np.radians([0, 30, 60, 90]))),
                    [c[0], y_, z(-R - 0.08)], [last[0], y_, last[2] + 0.2 * sg], last]
            return M.concat([G.rope(path, r, 6), held[0], eight])
        self.sides[side]["fall"] = fall                      # for how far the block is lowered
        self._add(nm("fall"), "rope", fall(0.0), (0, 0, 1), "hemp")
        for on, note in ((f"cathead {side}", "in along it"), (f"cathead sheave {side}", "over the cathead's sheave"), (nm("block sheave"), "rove through the block"), (nm("eyebolt"), "its end in a ring under the cathead")):
            ship.join(nm("fall"), on, "lashed", gap=0.004, note=note)
        self._add(nm("cleat"), "cathead", Cleat.mesh(q), (0, 0, 1), "oak")
        ship.join(nm("cleat"), f"cathead {side}", "fay", gap=0.001, note="nailed on the cathead")
        ship.join(nm("fall"), nm("cleat"), "lashed", gap=0.004, note="made fast on it")

    def cable_end(self, out, a, b, end):
        """The cable from its hawse hole (`out`, two points) in one curve to its clinch (`end`): `a` and `b` pull the curve from both."""
        t = np.linspace(0, 1, 14)[1:-1, None]
        curve = (1 - t) ** 3 * out[1] + 3 * t * (1 - t) ** 2 * (out[1] + a) + 3 * t ** 2 * (1 - t) * (end[0] + b) + t ** 3 * end[0]
        return G.rope(np.vstack([out, curve, end]), self.C["cables"]["rope"] / 2, 8)

    def _cable(self, side, sg, c, rm, k):
        """From the hawse hole out under the beakhead and up to the ring."""
        C = self.C.get("cables")
        if not C:
            return
        ship, r, H = self.ship, C["rope"] / 2, C["hawse"]
        piece = ship.timbers[f"outer hawse piece {side}"].mesh.bounds
        y, flip = lip(self.C), np.array([1.0, 1.0, sg])
        low = np.array([c[0], c[1] - rm, abs(c[2])])         # the ring's lowest point; it hangs along the ship, the cable's loop across it
        g = 1.16 * (r + k) + 0.008
        inboard = ship.timbers[f"cable {side}"].mesh.bounds[1, 0]
        P = [[inboard, y, H["z"]], [piece[1, 0] + 0.03, y, H["z"]], low + [0.05, -0.16, 0.12],
             low + [0, -0.02, g], low + [0, 0.75 * g, 0.75 * g], low + [0, g, 0.0], low + [0, 0.75 * g, -0.75 * g], low + [0, -0.02, -g], low + [-0.03, -0.12, -0.9 * g]]
        nm, P = f"cable end {side}", np.array(P) * flip
        self.sides[side]["cable"] = P
        a, b = (np.array(self.C["anchoring"]["cable"][e][0]) * flip for e in ("from", "to"))
        self._add(nm, "rope", self.cable_end(P[:2], a, b, P[2:]), (1, 0, 0), "hemp")
        ship.join(nm, f"anchor ring {side}", "lashed", gap=0.006, note="clinched to the ring")
        ship.join(nm, f"outer hawse piece {side}", "lashed", gap=0.004, note="over the lower lip of its hawse hole")
