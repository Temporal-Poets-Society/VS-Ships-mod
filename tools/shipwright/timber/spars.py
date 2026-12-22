"""Stage 11: the masts, the bowsprit and the yards, and what holds them in the ship.

Each mast is one timber hewn to 16 sides through the partners of the decks it passes (`Inner` cuts the beam there and
lays them), with a `tenon` (along her, across, deep; else square, as wide as the heel's radius) in its step. The main mast's step is
hewn in the keelson (keelson.py), or in the hold a block let down over the keelson, or the stem forward, on to the frames on both
sides of it; on a deck it is a timber across the boards, `wide` or on to the frames `toSides`, with water holes under its ends (Red Bay
24M, Parks Canada 2007 III-179, 199), or a block. A topmast stands before its masthead on the top's trestletrees, held by two caps;
the yards hang before their masts.

The bowsprit rests on the stem's head and goes down `through` partners in a deck; its heel is a tenon in a
cross timber bolted abaft the bitts, two posts that stand on the deck below under one of its beams. The gammoning,
turns of rope through a slot in the knee of the head, holds it down. All places and sizes are `rig.Rig`'s. The tops are
`tops.Tops`'. No sail or other rope is built.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .parts import Timber, near, settle, underside
from .rig import SIDES as N
from .tops import Top, Tops


class Spars:
    def __init__(self, rig, inner, backbone, C):
        self.R, self.I, self.B, self.L, self.F = rig, inner, backbone, inner.L, inner.F
        self.o = np.array(C["grid"]["offset"], float)        # the builder's frame onto the grid
        self.bed = inner.bed
        self.tenon = rig.P["tenon"]

    def build(self, ship):
        for name in self.R.masts:
            nm = f"{name} mast"
            s = self.R.P["masts"][name]["step"]
            S = self.R.spars[nm]
            tenon = s.get("tenon", (S.r[0], S.r[0], self.tenon))
            hewn = s["on"] == "keelson" and self.I.keel.P
            sn = "keelson" if hewn else f"{name} mast step"
            if s["on"] in self.R.O.decks:
                self._deck_step(ship, sn, s["on"], S.a, tenon, s, S.r[0])
            elif not hewn:
                self._hull_step(ship, sn, S.a, tenon, s, S.r[0], self.R.cells[name] + 0.5)
            self._spar(ship, nm, S, tenon)
            if hewn:
                self.I.keel.wedges(ship, nm)
            ship.join(nm, sn, "tenon", note="its heel's tenon in the step's mortise")
            for deck, ops in self.I.openings.items():
                self._wedged(ship, nm, deck, ops)
            if "topmast" in self.R.P["masts"][name]:
                self._topmast(ship, name)
        if "bowsprit" in self.R.spars:
            self._bowsprit(ship)
        if "boomkin" in self.R.spars:
            self._boomkin(ship)
        Tops(self.R, self.o, self.bed).build(ship)
        for n, on in self.R.yards.items():
            self._spar(ship, n, self.R.spars[n])
            ship.join(n, on, "lashed", gap=self.R.P["lashing"], note="slung before its mast" if on.endswith("mast") else "its two spars lashed together")

    def _wedged(self, ship, nm, deck, ops):
        if any(o["spar"] == nm for o in ops):
            for side in ("starboard", "port"):
                ship.join(nm, f"{deck} {nm} partner {side}", "wedged", gap=self.I.wedge, note="wedged in the deck's partners")

    # ------------------------------------------------------------------------------------------ the bowsprit
    def _bowsprit(self, ship):
        S, P = self.R.spars["bowsprit"], self.R.P["bowsprit"]
        self._spar(ship, "bowsprit", S, (S.r[0], S.r[0], self.tenon), upright=True)
        if "through" in P:
            self._wedged(ship, "bowsprit", P["through"], self.I.openings.get(P["through"], []))
        ship.join("bowsprit", "stem", "fay", gap=P["clear"], note="it rests on the stem's head")
        self._bitts(ship, S, P["bitts"], P["bitts"].get("under", P.get("through")))
        self._gammoning(ship, S, P["gammoning"])

    def _boomkin(self, ship):
        """A spar out over the stern for the mizzen's sheet (the ship drawn on Red Bay's plank has one): its heel on a chock on the
        deck, held down by an iron strap on the stern's cap."""
        S, P, o = self.R.spars["boomkin"], self.R.P["boomkin"], self.o
        self._spar(ship, "boomkin", S, None)
        x, floor, h = S.a[0] - 0.15, self.R.O.floor(P["deck"], S.a[0]), P["thick"] / 2 + 0.06
        top = lambda q: S.at_x(q)[0][1] - S.r[0] / abs(S.dir[0]) - 0.003
        R = [np.array([[q, floor + 0.002, -h], [q, floor + 0.002, h], [q, top(q), h], [q, top(q), -h]]) - o for q in (x - 0.15, x + 0.12)]
        ship.add(Timber("boomkin chock", "step", 11, G.right(M.loft(R)), grain=(0, 0, 1), group="rig"))
        ship.join("boomkin", "boomkin chock", "fay", gap=0.003, note="its heel on the chock, lashed down (not drawn)")
        for z in (-h / 2, h / 2):
            for n, _, _ in self._under(ship, "deck plank", P["deck"], x, z):
                ship.join("boomkin chock", n, "fay", gap=0.002, note="nailed on the deck")
        c, r = S.at_x(P["rest"]["x"] - 0.2)
        cap, R0, R1 = P["rest"]["under"] - 0.001, r / np.cos(np.pi / 16) + 0.006, r + 0.022
        arc = lambda q, ts: [(c[1] - cap + q * np.sin(t), q * np.cos(t)) for t in ts]
        ts = np.linspace(0, np.pi, 9)
        foot = [(0.0, R1 + 0.09), (0.012, R1 + 0.09), (0.012, R1)]
        outline = foot + arc(R1, ts) + [(u, -v) for u, v in foot[::-1]] + [(0.0, -R0)] + arc(R0, ts[::-1]) + [(0.0, R0)]
        m = G.plate(G.Place([c[0], cap, 0] - o, (0, 1, 0), (0, 0, 1)), outline, -0.03, 0.03)
        ship.add(Timber("boomkin strap", "iron", 11, m, grain=(0, 0, 1), group="rig", material="iron"))
        ship.join("boomkin", "boomkin strap", "fay", gap=0.006, note="clamped")
        ship.join("boomkin strap", "stern cap", "fay", gap=0.002, note="bolted on")
        ship.join("boomkin", "stern cap", "fay", gap=0.003, note="it lies on the stern's cap")

    def _under(self, ship, kind, deck, x, z):
        """The timbers of a deck of one kind over or under the point (x, z) on the grid."""
        out = []
        for n, t in ship.timbers.items():
            if t.kind == kind and n.startswith(deck + " "):
                lo, hi = t.mesh.bounds + self.o
                if lo[0] < x < hi[0] and lo[2] < z < hi[2]:
                    out.append((n, lo, hi))
        return out

    def _bitts(self, ship, S, P, through):
        """Two posts beside the bowsprit's heel, from the deck to the beam over them, and the cross timber abaft them
        that takes its tenon."""
        x, h = P["cell"] + 0.5, P["post"] / 2
        z0 = S.r[0] + self.bed
        z1 = z0 + P["post"]
        floor = self.R.O.decks[P["on"]]
        head = self._under(ship, "beam", through, x, 0.0)
        assert head, f"no beam of the {through} over the bitts"
        bn, lo, _ = head[0]
        assert S.at(0)[0] is not None and S.a[1] + S.r[0] / S.dir[0] < lo[1], "the bowsprit's heel meets the beam over it"
        for side, sg in (("starboard", 1), ("port", -1)):
            nm = f"bitt post {side}"
            a, b = sorted((sg * z0, sg * z1))
            m = M.box(np.array([x - h, floor, a]) - self.o, np.array([x + h, lo[1], b]) - self.o)
            ship.add(Timber(nm, "bitt", 11, m, grain=(0, 1, 0), group="rig"))
            ship.join(nm, bn, "butt", note="its head let in under the beam (not cut)")
            for z in np.linspace(a + 0.01, b - 0.01, 7):
                for n, _, _ in self._under(ship, "deck plank", P["on"], x, z):
                    ship.join(nm, n, "butt", note="its foot through the deck to the beam (tenon not cut)")
            ship.join("bowsprit", nm, "fay", gap=self.bed, note="its heel between the bitts")
        # the cross timber: its fore face against the posts and the bowsprit's heel, with the mortise in it
        y0, s, deep = S.a[1], 0.5 * S.r[0], self.tenon + 0.005
        yt = min(y0 + P["deep"] * 0.55 + s, lo[1] - 0.02)
        yb, xf, xa = yt - 2 * (P["deep"] * 0.55 + s), x - h, x - h - P["cross"]

        def ring(z, cut):
            d = deep if cut else 0.0
            return np.array([[xa, yb, z], [xf, yb, z], [xf, y0 - s, z], [xf - d, y0 - s, z], [xf - d, y0 + s, z],
                             [xf, y0 + s, z], [xf, yt, z], [xa, yt, z]]) - self.o
        R = [ring(*k) for k in ((-z1, False), (-s, False), (-s, True), (s, True), (s, False), (z1, False))]
        ship.add(Timber("bitts cross timber", "bitt", 11, M.loft(R), grain=(0, 0, 1), group="rig"))
        ship.join("bowsprit", "bitts cross timber", "tenon", note="its heel's tenon in the cross timber")
        for side in ("starboard", "port"):
            ship.join("bitts cross timber", f"bitt post {side}", "fay", note="bolted to the post")

    def _gammoning(self, ship, S, P):
        """The bowsprit roped down to the knee of the head. The knee is made of a lower and an upper piece with two
        chocks between them, and the slot for the rope between the chocks."""
        knee = ship.timbers.get("head knee")
        if knee is None:
            return
        B, rope = self.B, P["rope"]
        width = P["turns"] * rope
        xs = B.x_end + P["ahead"] - width / 2
        yc = B.head - P["below"]                             # the slot's top: the upper piece's underside
        slot = rope + 0.04
        low, up = M.split(knee.mesh, (0, 1, 0), yc)
        low, mid = M.split(low, (0, 1, 0), yc - slot)
        aft, fore = M.split(mid, (1, 0, 0), xs - 0.015)
        _, fore = M.split(fore, (1, 0, 0), xs + width + 0.015)
        knee.mesh = low
        for nm, m, note in (("head knee aft chock", aft, "bolted between the knee's two pieces"),
                            ("head knee fore chock", fore, "bolted between the knee's two pieces"),
                            ("head knee upper piece", up, "bolted down through the chocks")):
            ship.add(Timber(nm, "stem", 2, m, grain=(1, 0, 0), group="backbone"))
            for other in ("head knee", "head knee aft chock", "head knee fore chock"):
                if other != nm and {nm, other} != {"head knee aft chock", "head knee fore chock"} \
                        and {nm, other} != {"head knee", "head knee upper piece"}:
                    ship.join(nm, other, "fay", note=note)
        on = ship.joints.pop(tuple(sorted(("beakhead timber", "head knee"))), None)
        if on:                                               # what lay on the knee lies on its upper piece
            ship.join("beakhead timber", "head knee upper piece", on["kind"], on["gap"], on["note"])
        for nm in ("head knee aft chock", "head knee upper piece"):
            ship.join(nm, "stem", "fay", note="bolted through the stem")
        # the loop: on planes across the ship, the tightest round the bowsprit and the upper piece's underside
        V = up.V
        under = V[np.abs(V[:, 1] - yc) < 1e-6]
        half = max(float(np.interp(x, *self._edge_of(under))) for x in (xs, xs + width))
        a = np.arange(-N // 4, N // 4 + 1) * 2 * np.pi / N   # over the bowsprit's own upper sides, then straight down
        out = np.vstack([np.stack([np.cos(a), np.sin(a)], 1), [[-1, 1], [-1, -1]]])          # (y, z)
        inner, outer = [], []
        for i in range(P["turns"]):
            for q, d in ((0.0, 0.5), (0.25, 1.0), (0.75, 1.0), (1.0, 0.5))[1 if i else 0:]:   # each turn with flat sides
                x = xs + rope * (i + q)
                t = (x + self.o[0] - S.a[0]) / S.dir[0]
                yb, r = S.a[1] + t * S.dir[1] - self.o[1], S.radius(t / S.length)
                p = np.vstack([np.stack([yb + r / S.dir[0] * np.cos(a), r * np.sin(a)], 1), [[yc, half], [yc, -half]]])
                for R, e in ((inner, 0.004), (outer, 0.004 + rope * d)):
                    R.append(np.column_stack([np.full(len(p), x), p + e * out * [1 / S.dir[0], 1]]))
        ship.add(Timber("gammoning", "rope", 11, M.band(inner, outer), grain=(0, 1, 0), group="rig", material="hemp"))
        ship.join("gammoning", "bowsprit", "lashed", gap=0.004, note="turns of rope over the bowsprit")
        ship.join("gammoning", "head knee upper piece", "lashed", gap=0.004, note="through the slot in the knee of the head")

    @staticmethod
    def _edge_of(P):
        """A face's half width along x, by its starboard points."""
        P = P[P[:, 2] > 0]
        P = P[np.argsort(P[:, 0])]
        return P[:, 0], P[:, 2]

    # ------------------------------------------------------------------------------------------ spars
    def _add(self, ship, name, kind, rings, grain, group="rig"):
        m = M.loft([np.asarray(r, float) - self.o for r in rings])
        if m.volume() < 0:
            m = M.loft([(np.asarray(r, float) - self.o)[::-1] for r in rings])
        return ship.add(Timber(name, kind, 11, m, grain=grain, group=group))

    def _spar(self, ship, name, S, tenon=None, upright=False):
        """A spar as rings square to its axis; with a tenon (along her or up, across her, deep) its heel is cut level and the tenon
        goes down from it, or cut upright and the tenon goes aft."""
        d = S.dir
        u = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
        e = np.cross(u, d)
        e /= np.linalg.norm(e)
        a = np.arange(N) * 2 * np.pi / N
        unit = np.cos(a)[:, None] * e + np.sin(a)[:, None] * u
        rings, ts = [], sorted({*S.t, *np.linspace(0, 1, 9)})
        if tenon is not None:
            k, j = (0, 1) if upright else (1, 0)             # the cut's normal, and the other way across it
            cut = unit - (unit[:, k] / d[k])[:, None] * d    # slid along the axis into the cut's plane
            q = 0.5 / np.maximum(np.abs(np.cos(a)), np.abs(np.sin(a)))
            flat = np.zeros((N, 3))
            flat[:, j], flat[:, 2] = tenon[0] * q * np.cos(a) * np.sign(cut[0, j]), tenon[1] * q * np.sin(a)
            sq = S.a + flat
            rings += [sq - tenon[2] * np.eye(3)[k], sq, S.a + S.r[0] * cut]
            ts = [t for t in ts if t * S.length > 2.5 * S.r[0]]
        rings += [S.a + t * (S.b - S.a) + S.radius(t) * unit for t in ts]
        self._add(ship, name, S.kind, rings, d)

    def _topmast(self, ship, name):
        """The topmast before its masthead (Palacio 1587): its heel in a block on the top's trestletrees, and its foot held
        against the masthead by two caps (tamboretes), thick planks with a hole for each, in two halves hooped with iron."""
        mast, heel, topmast = f"{name} mast", f"{name} topmast heel block", f"{name} topmast"
        low, up, T, P = self.R.spars[mast], self.R.spars[topmast], Top(self.R, name), self.R.P["masts"][name]["topmast"]
        c, r = low.at(T.seat)
        x0, x1, w = c[0] + r + 0.02, T.x1, T.half + T.P["trestle"][0] - 0.01
        self._add(ship, heel, "partner", [[[x, T.seat, z], [x, T.under, z], [x1, T.under, z], [x1, T.seat, z]] for x in (x0,) for z in (-w, w)], (0, 0, 1), f"{name} top")
        self._spar(ship, topmast, up)
        ship.join(topmast, heel, "tenon", note="its heel on the block")
        a = np.linspace(np.pi, 0, N // 2 + 1)
        for k, down in enumerate(P["caps"], 1):
            y1 = low.b[1] - down
            ys, half = (y1 - P["cap"], y1), 0.0
            for side, sg in (("starboard", 1), ("port", -1)):
                rings = []
                for y in ys:
                    H = [(q[0], s / d.dir[1] + g, s + g) for d, g in ((low, 0.004), (up, 0.004)) for q, s in (d.at(y),)]
                    half = max(h for _, _, h in H) + P["cap"] * 0.35
                    e0, e1 = self._ends(low, up, ys, P["cap"] * 0.35)
                    line = [(x, h * np.sin(t)) for c_, l, h in H for t in a for x in (c_ + l * np.cos(t),)]
                    rings.append([[x, y, sg * max(z, 0.0)] for x, z in [(e0, 0.0), *line, (e1, 0.0), (e1, half), (e0, half)]])
                nm = f"{name} masthead cap {k} {side}"
                self._add(ship, nm, "partner", rings, (1, 0, 0))
                for s_ in (mast, topmast):
                    ship.join(nm, s_, "fay", gap=0.004, note="holds the topmast to the masthead")
            ship.join(f"{name} masthead cap {k} port", f"{name} masthead cap {k} starboard", "fay", note="its two halves, bolted")
            for i, y in enumerate((ys[0] + 0.05, ys[1] - 0.05), 1):
                at = G.Place((0.5 * (e0 + e1), y, 0.0), (1, 0, 0), (0, 0, 1))
                box = lambda g: [(p * ((e1 - e0) / 2 + g), q * (half + g)) for p, q in ((1, -1), (1, 1), (-1, 1), (-1, -1))]
                m = G.pierced(at, box(0.018), box(0.002), -0.025, 0.025)
                hoop = f"{name} masthead cap {k} hoop {i}"
                ship.add(Timber(hoop, "iron", 11, M.Mesh(m.V - self.o, m.F), grain=(1, 0, 0), group="rig", material="iron"))
                for side in ("starboard", "port"):
                    ship.join(hoop, f"{name} masthead cap {k} {side}", "fay", gap=0.002, note="driven on hot")

    @staticmethod
    def _ends(low, up, ys, wood):
        """The after and fore end of a cap round two spars between two heights."""
        return min(c[0] - r for c, r in map(low.at, ys)) - wood, max(c[0] + r for c, r in map(up.at, ys)) + wood

    # ------------------------------------------------------------------------------------------ steps
    def _block(self, ship, name, x0, x1, at, tenon, section, top):
        """A step from x0 to x1 (grid): `section(x)` its underside and side (z, y) to starboard from the middle out, up to its level top,
        which has the tenon's mortise at x `at`."""
        s, t, deep = 0.5 * tenon[0], 0.5 * tenon[1], top - tenon[2] - 0.005
        xs = sorted({x0, x1, *[float(x + self.o[0]) for x in self.L.xs if x0 < x + self.o[0] < x1]})
        xs = [x for x in xs if min(abs(x - at - s), abs(x - at + s)) > 1e-3]

        def ring(x, cut):
            B = section(x)
            B = [(-z, y) for z, y in B[::-1]] + list(B)
            y = deep if cut else top
            B[len(B):] = [(t, top), (t, y), (-t, y), (-t, top)]
            return np.array([[x, yy, z] for z, yy in B])
        ks = [(x, False) for x in xs if x < at - s] + [(at - s, False), (at - s, True)] + \
             [(x, True) for x in xs if at - s < x < at + s] + [(at + s, True), (at + s, False)] + \
             [(x, False) for x in xs if x > at + s]
        return self._add(ship, name, "step", [ring(*k) for k in ks], (1, 0, 0))

    def _deck_step(self, ship, name, deck, at, tenon, s, r):
        top, w = at[1], s["length"] / 2
        y, x0, x1 = top - s["thick"], at[0] - w, at[0] + w

        def section(x):
            if s.get("toSides"):                             # its ends cut to the frames' insides
                side = [self.I._cs(self.L.col(x - self.o[0]), h - self.o[1])[2] - self.bed for h in (y, top)]
                return [*underside(side[0], y), (side[1], top)]
            return [*underside(s["wide"] / 2, y), (s["wide"] / 2, top)] if "wide" in s else [(r + s["beyond"], h) for h in (y, top)]
        self._block(ship, name, x0, x1, at[0], tenon, section, top)
        half = section(at[0])[-1][0]
        if s.get("toSides"):
            for n, _ in near(ship, name, ("futtock", "top")):
                ship.join(name, n, "butt", gap=self.bed, note="its end against the frame")
            settle(ship, [name])
        for n, t in ship.timbers.items():
            if t.kind == "deck plank" and n.startswith(deck + " "):
                lo, hi = t.mesh.bounds + self.o
                if min(hi[0], x1) > max(lo[0], x0) + 1e-3 and min(hi[2], half) > max(lo[2], -half) + 1e-3:
                    ship.join(name, n, "fay", note="bolted through the deck to its beams")

    def _hull_step(self, ship, name, at, tenon, s, r, xc):
        """In the hold: over the keelson, or the stem, its sides down on to the frames' insides."""
        L, half = self.L, r + s["beyond"]
        # from a frame's after face to another's fore face
        w = 0.25 * s["frames"] - (0.25 - 0.5 * (self.F.sA + self.F.sB) if self.F.lap else 0.125)
        x0, x1 = xc - w, xc + w
        on = ship.timbers.get(s["on"])                       # or on the floors, where they cross the stem
        kw = float(on.mesh.V[:, 2].max()) + self.bed if on else 0.0

        def bottom(x):
            c = L.col(round(x - self.o[0], 6))
            if not on:
                P = self.F.inside(c)
                P = P[:int(np.argmax(np.r_[np.diff(P[:, 2]) < -1e-9, True])) + 1]
                z = np.linspace(0.0, half, 21)
                return [*zip(z, np.interp(z, P[:, 2], P[:, 1]) + self.bed + self.o[1]), (half, at[1])]
            P = c.layer("CS", np.unique(L.rows(c, c.rows["bottom"], c.rows["top"])))
            k = int(np.argmax(np.r_[np.diff(P[:, 2]) < -1e-9, True])) + 1           # out to the greatest breadth
            z = np.linspace(kw, half, 7)
            yc = (float(c.layer("CS", c.rows["side"])[0, 1]) + self.I.keel.moulded if s["on"] == "keelson" else self.B.y_inner(c.x))
            ys = np.interp(z, P[:k, 2], P[:k, 1]) + self.bed + self.o[1]
            return [(kw, yc + self.o[1]), *zip(z, ys), (half, at[1])]
        self._block(ship, name, x0, x1, at[0], tenon, bottom, at[1])
        ship.join(name, s["on"], "notch", note=f"let down over the {s['on']}")
        a, b = x0 - self.o[0], x1 - self.o[0]
        for xf, made in self.F.names.items():
            for (slab, _, _), (fn, lo, hi) in made.items():
                fa, fb = self.F.faces(xf, slab)
                if min(fb, b) - max(fa, a) < 0.01 or fn not in ship.timbers:
                    continue
                for c, v0, v1 in zip(L.span(fa, fb), lo, hi):
                    z0, z1 = c.layer("CS", [v0, v1])[:, 2]
                    if min(z1, half) - max(z0, kw) > 0.02:
                        ship.join(name, fn, "fay", gap=self.bed, note="its side down on the frame's inside, bolted")
                        break
