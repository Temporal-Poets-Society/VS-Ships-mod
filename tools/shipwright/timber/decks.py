"""Stages 8 and 9: the decks' boards, and what stands on the castles' sides: covering boards and open rails.

Boards run fore and aft on the beams, straight, `decks.board` wide, the outermost cut along the side; those in a mast's way
end square at its opening. Where a deck
steps (`Outline.flats`), the lower flat's boards end against the step's beam and the higher one's lie on it.

The castles' planked side ends level with their floor (`rails.open`). A covering board lies on the frames' heads and the
planks' edges there, its underside bevelled over the planks', its top flush with the floor. Posts stand on it, one to a block and
one at each end; they carry a level handrail, with a middle rail let in between each two.
"""
import numpy as np

from . import mesh as M
from .keelson import stepped
from .parts import CHISEL, Timber, near, settle, stand
from .rig import SIDES


class _Side:
    """The outside of the hull in the builder's frame, above the planked side too."""

    def __init__(self, hull, C, lat):
        self.H, self.O, self.XS, self.L = hull, hull.O, hull.XS, lat
        self.plank, self.frame = C["scantlings"]["plank"], C["scantlings"]["frame"]["moulded"]

    def z(self, x, y):
        return self.H.outside(x, y)

    def lean(self, x, y):
        """How much the side comes in by the metre up."""
        return (self.z(x, y - 0.02) - self.z(x, y + 0.02)) / 0.04

    def depth(self, x, y):
        """How deep the frames are at a height (over their heads as there)."""
        if not self.L.ribs:
            return self.frame
        xs = self.L.xs
        k = int(np.clip(np.searchsorted(xs, x), 1, len(xs) - 1))
        near = [c for c in (self.L.col(q) for q in xs[k - 1:k + 1]) if not c.free]
        if not near:
            return self.frame
        at = [c.v_at_height(y) for c in near]
        return float(np.interp(x, [c.x for c in near], [c.depth(c.v[-1] if v is None else v) for c, v in zip(near, at)]))

    def head(self, x, y):
        """Where a rail stands over the frames' heads: no further in than about the middle of a thin one."""
        return self.z(x, y) - min(0.15, self.plank + 0.6 * self.depth(x, y))

    def inside(self, x, y):
        """The frames' inside: a frame's depth in, square to the planking's inside, as the lattice lays it."""
        return self.z(x, y) - self.plank - self.depth(x, y) * float(np.hypot(1.0, self.lean(x, y)))


def stern_cap(hull, transom, plank):
    """The after and fore edge of the covering board across the stern (rails.py)."""
    O = hull.O
    xa = float(hull.x_after(O.P["grid"]["top"][0][1] - O.cap - O.under)) - plank - 0.03
    return xa, xa + transom.depth + 0.13


class Decks:
    def __init__(self, hull, lat, bb, transom, inner, C):
        self.H = hull
        self.L, self.B, self.T, self.I, self.C = lat, bb, transom, inner, C
        self.side = _Side(hull, C, lat)

    def build(self, ship):
        P = self.C.get("decks")
        if not P:
            return
        for name in self.I.decks:
            steps = self.I.steps(name)
            for i, fl in enumerate(self.I.decks[name], 1):
                self._flat(ship, name, fl, f" {i}" if steps else "", P,
                           {xe: f"{name} step beam {k}" for k, (xe, _, lo, _) in enumerate(steps, 1) if lo is fl})

    def _flat(self, ship, name, fl, tag, P, against):
        y1, y0 = fl["top"], fl["h"][2]
        a = fl["x"][0] if fl["x"][0] is not None else self.I._aft_limit(y0)
        O = self.H.O
        if fl["x"][0] is None and O.cap and y1 + O.under > O.P["grid"]["top"][0][1] - O.cap:       # level with the stern's top
            a = max(a, stern_cap(self.H, self.T, self.side.plank)[1])
        b = fl["x"][1] if fl["x"][1] is not None else 1e9
        span, xs = (a, b), [x for x in self.L.xs if a - 1e-9 <= x <= b + 1e-9]
        xs = ([a] if not xs or xs[0] > a + 1e-6 else []) + xs
        w = {}

        def width(x):
            if x not in w:
                z = [self.side.inside(x, y) for y in (y0, y1)]
                c = self.L.col(x)
                if self.L.throat_at_side and not c.free:     # the bow's frames, deeper near the stem
                    z += [p[2] for p in (self.I._cs(c, y) for y in (y0, y1)) if p is not None]
                w[x] = min(z) - P["clear"]
            return w[x]
        for x in xs:
            width(x)
        fore = lambda x: x > self.C["backbone"]["keel"]["fore"] and self.B.y_inner(x) > y0 - 0.02       # the stem is there
        xs = [x for x in xs if w[x] > self.B.w2 + 0.1 and not fore(x)]
        # the middle boards end before the inner post and the deadwood on it, where those stand through the deck
        post = {x for x, _, _, yt in self.B.envelope if x < self.C["mould"]["master"] and yt > y0 - 0.02}
        x_post = max(post, default=-1e9)
        if len(xs) < 2:
            return
        beams = [(n, t.mesh.bounds) for n, t in ship.timbers.items()
                 if t.kind in ("beam", "partner") and n.startswith(name + " ") and abs(t.mesh.bounds[1, 1] - y0) < 1e-6]
        bw, below = P["board"], {}
        holes = []                                       # (aft end, fore end, port edge, starboard edge), through the boards
        for o in self.I.openings.get(name, []):
            q = [self.I.hole(o, y) for y in (y0, y1)]
            half = max(w_ for _, _, w_ in q) + P["clear"]
            holes.append((min(c - l for c, l, _ in q) - P["clear"], max(c + l for c, l, _ in q) + P["clear"], -half, half))
        holes += [tuple(h) for d, *h in self.I.cuts if d in (None, name)]
        hatches = [h for h in self.I.hatches.get(name, []) if a < h["x"][0] and h["x"][1] < b]
        for h in hatches:                                # its coaming stands on the framing, in the boards' place
            edge = (np.ceil(h["half"] / bw - 0.5 + 1e-6) + 0.5) * bw
            holes.append((h["x"][0] - self.COAMING, h["x"][1] + self.COAMING, -edge, edge))
            self._coaming(ship, name, h, edge, y0, y1)
        for k in range(int(max(w.values()) / bw + 1.5)):
            z0, z1 = (k - 0.5) * bw, (k + 0.5) * bw
            live = [x for x in xs if (w[x] - z0 > 0.03 if k else w[x] > z1) and (x > x_post + 0.03 or z0 > self.B.w2)]
            if len(live) < 2:
                break
            for side, sg in (("", 1),) if k == 0 else ((" starboard", 1), (" port", -1)):
                # a board in a mast's way ends at its opening and goes on beyond it
                runs, parts, made = [(live[0], live[-1])], [live], []
                for a_, b_, za, zb in sorted(holes):
                    if max(min(sg * z0, sg * z1), za) < min(max(sg * z0, sg * z1), zb) - 1e-6 and runs[-1][0] < a_ and b_ < runs[-1][1]:
                        p, q = runs.pop()
                        runs += [(p, a_), (b_, q)]
                if len(runs) > 1:
                    parts = [[p] + [x for x in live if p + 1e-6 < x < q - 1e-6] + [q] for p, q in runs]
                for i, xs_ in enumerate(parts, 1):
                    full = [width(x) >= z1 for x in xs_]
                    # only the columns where its width changes, and the ends
                    keep = [x for j, x in enumerate(xs_) if j in (0, len(xs_) - 1) or not all(full[max(j - 1, 0):j + 2])]
                    rings = []
                    for x in keep:
                        za, zb = sorted((sg * z0, sg * min(z1, width(x))))
                        rings.append(np.array([[x, y0, za], [x, y0, zb], [x, y1, zb], [x, y1, za]]))
                    nm = f"{name} deck{tag} board {k}{f' part {i}' if len(parts) > 1 else ''}{side}"
                    if not ship.add(Timber(nm, "deck plank", 8, M.loft(rings), grain=(1, 0, 0), group=f"{name} deck")):
                        continue
                    made.append((nm, xs_[0], xs_[-1]))
                    zs = [q[:, 2] for q in rings]
                    for bn, b in beams:
                        along = min(b[1, 0], xs_[-1]) - max(b[0, 0], xs_[0])
                        across = min(b[1, 2], max(z.max() for z in zs)) - max(b[0, 2], min(z.min() for z in zs))
                        if min(along, across) > 0.01 and along * across > 0.0015:             # more than a pointed board's tip
                            ship.join(nm, bn, "fay", note="nailed to the beam")
                    for xe, sn in against.items():
                        if min(abs(xe - xs_[0]), abs(xe - xs_[-1])) < 1e-6:
                            ship.join(nm, sn, "butt", note="its end against the step's beam")
                    for on, p, q in below.get(side if k != 1 else "", []):    # the middle board is both sides' first
                        if min(q, xs_[-1]) - max(p, xs_[0]) > 0.01:
                            ship.join(nm, on, "seam", note="edge to edge, caulked")
                below[side] = made
        for o in self.I.openings.get(name, []):
            if "half" not in o and span[0] < self.I.hole(o, y1)[0] < span[1]:
                self._collar(ship, name, o, y1)
        for h in hatches:
            lo, hi = self._hatch_box(h, 0.002)
            for n, t in ship.timbers.items():
                q = t.mesh.bounds
                if t.kind == "deck plank" and n.startswith(f"{name} deck{tag} ") and q[1, 0] > lo and q[0, 0] < hi:
                    for part in self.PARTS:
                        c = f"{name} {h['name']} coaming {part}"
                        e = ship.timbers[c].mesh.bounds
                        if (np.minimum(q[1], e[1]) - np.maximum(q[0], e[0]) > [-1e-6, 0.01, -1e-6]).all() and \
                                np.sort((np.minimum(q[1], e[1]) - np.maximum(q[0], e[0]))[[0, 2]])[1] > 0.01:
                            ship.join(n, c, "butt", note="the boards end against the coaming")

    COLLAR = CHISEL, 0.1                                       # its thickness, and the wood beside the opening

    def _collar(self, ship, name, o, y):
        """The coat's coaming round a spar where it comes through the boards: two halves on the deck, close to its sides,
        over the wedges and the boards' square ends."""
        t, wood = self.COLLAR
        rings = [self.I.hole(o, h) for h in (y, y + t)]
        g = self.I.wedge - self.I.bed                        # close: the wedges are under it
        x0, x1 = min(c - l for c, l, _ in rings) - wood, max(c + l for c, l, _ in rings) + wood
        bw = self.C["decks"]["board"]                        # out over the first whole boards beside it
        half = (np.ceil((max(w for _, _, w in rings) + self.C["decks"]["clear"]) / bw - 0.5) + 0.5) * bw + 0.04
        a, names = np.linspace(np.pi, 0, SIDES // 2 + 1), []
        for side, sg in (("starboard", 1), ("port", -1)):
            R = [np.array([[x, h, sg * z] for x, z in [(x0, 0.0), *zip(c + (l - g) * np.cos(a), np.maximum((w - g) * np.sin(a), 0.0)), (x1, 0.0), (x1, half), (x0, half)]])
                 for h, (c, l, w) in zip((y, y + t), rings)]
            m, nm = M.loft(R), f"{name} {o['spar']} collar {side}"
            ship.add(Timber(nm, "coaming", 8, m if m.volume() > 0 else m.flipped(), grain=(1, 0, 0), group=f"{name} deck"))
            stand(ship, nm, y, "fay", "nailed to the deck round the spar, under its tarred coat")
            names.append(nm)
        ship.join(*names, "butt", note="its two halves")

    COAMING = 2 * CHISEL
    PARTS = ("starboard", "port", "aft", "fore")

    def _hatch_box(self, h, e=0.0):
        return h["x"][0] - self.COAMING - e, h["x"][1] + self.COAMING + e

    def _coaming(self, ship, name, h, edge, y0, y1):
        """Four boards on edge round an opening, on its framing, `coaming` over the deck; with a `groove` so wide along their inner upper
        edges, a cover's thickness deep, in which the covers rest."""
        nm, w, top = f"{name} {h['name']}", h["half"], y1 + h.get("coaming", 0.0)
        (a, b), g = self._hatch_box(h), h.get("groove", 0.0)

        def section(x, e, sg):                               # the groove ends in the corners
            i, j = (g, self.LID) if h["x"][0] - g < x + e < h["x"][1] + g else (0.0, 0.0)
            return np.array([(x, y, sg * z) for y, z in ((y0, w), (y0, edge), (top, edge), (top, w + i), (top - j, w + i), (top - j, w))])
        for side, sg in (("starboard", 1), ("port", -1)):
            z, cn = sorted((sg * w, sg * edge)), f"{nm} coaming {side}"
            m = M.box((a, y0, z[0]), (b, top, z[1]))
            if g:
                m = M.loft(stepped([a, h["x"][0] - g, h["x"][1] + g, b], lambda x, e: section(x, e, sg))[0])
            ship.add(Timber(cn, "coaming", 8, m, grain=(1, 0, 0), group=f"{name} deck"))
            ship.join(cn, f"{nm} carling {side}", "fay", note="on the carling")
        for end, p, q in (("aft", a, h["x"][0]), ("fore", h["x"][1], b)):
            cn = f"{nm} coaming {end}"
            m = M.box((p, y0, -w), (q, top, w))
            if g:
                u, v, i = (p, q - g, q) if end == "aft" else (q, p + g, p)       # its outer face, the groove's side, its inner face
                m = M.loft([np.array([(x, y, z) for x, y in ((u, y0), (i, y0), (i, top - self.LID), (v, top - self.LID), (v, top), (u, top))]) for z in (-w, w)])
            ship.add(Timber(cn, "coaming", 8, m, grain=(0, 0, 1), group=f"{name} deck"))
            ship.join(cn, f"{nm} {end} header", "fay", note="on the header")
            for side in ("starboard", "port"):
                ship.join(cn, f"{nm} coaming {side}", "butt", note="dovetailed at the corner")

    LID, CLEAT = CHISEL, (2 * CHISEL, CHISEL)                         # a cover's boards' thickness; its cleats' width and depth
    PLAY = 0.003                                             # a cover's in its coaming's groove

    def covers(self, ship):
        """The hatches' covers (`cover`: how many leaves; `off`: those that lie on the deck beside it): boards fore and aft on the
        coamings, or flush in their `groove`, on cleats that hold them between these."""
        bw = self.C["decks"]["board"]
        for deck, hs in self.I.hatches.items():
            for h in hs:
                if not h.get("cover"):
                    continue
                nm, w, (a, b) = f"{deck} {h['name']}", h["half"] - 0.01, self._hatch_box(h)
                edge = (np.ceil(h["half"] / bw - 0.5 + 1e-6) + 0.5) * bw
                deck_top = next(fl["top"] for fl in self.I.decks[deck] if (fl["x"][0] is None or fl["x"][0] < a) and (fl["x"][1] is None or b < fl["x"][1]))
                top, n, g = deck_top + h["coaming"], h["cover"], h.get("groove")
                kind, note = "fay", "lies loose on the coaming"
                if g:
                    kind, note = "rabbet", "rests loose in the coaming's groove"
                    top, edge, a, b = top - self.LID, h["half"] + g - self.PLAY, h["x"][0] - g + self.PLAY, h["x"][1] + g - self.PLAY
                cuts = np.linspace(a, b, n + 1)
                for i, (p, q) in enumerate(zip(cuts[:-1], cuts[1:]), 1):
                    off = i in h.get("off", [])
                    move = np.array([0.0, deck_top + self.CLEAT[1] - top, 2 * edge + 0.1]) if off else np.zeros(3)
                    add = lambda name, lo, hi, g: ship.add(Timber(name, "hatch cover", 9, M.box(np.array(lo) + move, np.array(hi) + move), grain=g, group="hatch covers"))
                    z = np.linspace(-edge, edge, int(np.ceil(2 * edge / bw - 1e-6)) + 1)
                    boards = [f"{nm} cover {i} board {k + 1}" for k in range(len(z) - 1)]
                    for k, bn in enumerate(boards):
                        add(bn, (p, top, z[k]), (q, top + self.LID, z[k + 1]), (1, 0, 0))
                        if k:
                            ship.join(bn, boards[k - 1], "seam", note="edge to edge")
                        if not off:
                            for c in self.PARTS:
                                e = ship.timbers[f"{nm} coaming {c}"].mesh.bounds
                                if min(q, e[1, 0]) - max(p, e[0, 0]) > 0.01 and min(z[k + 1], e[1, 2]) - max(z[k], e[0, 2]) > 0.01:
                                    ship.join(bn, f"{nm} coaming {c}", kind, note=note)
                            if i > 1:
                                ship.join(bn, f"{nm} cover {i - 1} board {k + 1}", "butt", note="leaf against leaf")
                    for k, x in enumerate((max(p, h["x"][0]) + 0.16, min(q, h["x"][1]) - 0.16), 1):
                        cn = f"{nm} cover {i} cleat {k}"
                        add(cn, (x - self.CLEAT[0] / 2, top - self.CLEAT[1], -w), (x + self.CLEAT[0] / 2, top, w), (0, 0, 1))
                        for bn in boards:
                            ship.join(bn, cn, "fay", note="nailed to the cleat")
                        for on, _ in near(ship, cn, ("deck plank",) if off else ("stair",), 1e-4):
                            ship.join(cn, on, "fay", note="lies on the deck" if off else "lies on the stair's head")
                        settle(ship, [cn])


class Rails:
    def __init__(self, hull, lat, transom, C):
        self.H, self.T, self.C, self.O = hull, transom, C, hull.O
        self.side = _Side(hull, C, lat)
        self.bed = 0.003

    def build(self, ship):
        R = self.R = self.O.open
        if not R:
            return
        XS, u = self.H.XS, self.O.under
        for name in R["castles"]:                            # the level part of its side
            y = self.O.decks[name]
            a, b = self.O.span(name)
            x0, x1 = (float(self.O.stern_x(y)), b) if a is None else (a + 0.25, self.O.stem_x(y))
            self._castle(ship, name, x0 + XS, x1 + XS, y - u)

    def _cap_ring(self, x, y, a, b):
        """A covering board's section (starboard): from a inside the frames' inner edge to b outside the planking, its
        underside level on the frames' heads and bevelled over the planks' edges, its top at y."""
        yc = y - self.R["cap"]
        t = self.C["scantlings"]["plank"]
        s = self.side.lean(x, yc)
        n = np.array([s, 1.0]) / np.hypot(1.0, s)            # out of the side: (up, out)
        head = np.array([yc, self.side.z(x, yc) - t])            # the frame's outer corner
        pi, po = head - (self.side.depth(x, yc) + a) * n, head + (t + b) * n
        up, zi = self.bed, max(pi[1], self.C["backbone"]["sided"] / 2 + 0.01)         # beside the stem
        return np.array([[x, yc + up, zi], [x, yc + up, head[1]], [x, min(max(po[0], yc) + up, y - 0.02), po[1]], [x, y, po[1]], [x, y, zi]])

    def _castle(self, ship, name, a, b, y):
        """A castle's covering boards and rails from a to b on its floor's level y."""
        R, flip = self.R, (lambda Q, sg: Q if sg > 0 else Q[::-1] * [1, 1, -1])
        rw, rh = R["rail"]
        h, up, d, yc = R["post"] / 2, R["height"], R["mid"], y - R["cap"]
        stern = name == self.O.at_stern
        cap = f"{name} stern cap"
        xc = a
        if stern:                                            # the covering board across the stern, the sides' against it
            xa = float(self.H.x_after(yc)) - self.side.plank - 0.03
            xc = xa + self.T.depth + 0.1
            zw = self.side.z(xc, y) + 0.02
            ship.add(Timber(cap, "rail", 9, M.box((xa, yc + self.bed, -zw), (xc, y, zw)), grain=(0, 0, 1), group="rails"))
            self._heads(ship, cap, xa, xc, yc, "")
            a = xc - 0.12
        zc = lambda x: self.side.head(x, y)                  # the rails' plan: over the frames' heads
        fan = lambda x: min(float(np.hypot(1.0, (zc(x + 0.02) - zc(x - 0.02)) / 0.04)), 2.5)     # square across its run
        bar = lambda x, w, y0, y1: np.array([[x, y0, zc(x) - w / 2 * fan(x)], [x, y0, zc(x) + w / 2 * fan(x)],
                                             [x, y1, zc(x) + w / 2 * fan(x)], [x, y1, zc(x) - w / 2 * fan(x)]])
        posts = [a + h + 0.02] + [x for x in np.arange(np.floor(a) + 0.5, b, R["every"]) if x > a + 0.5 and zc(x) > 0.3]
        end = b
        if stern:
            posts = [x for x in posts if b - x > 0.5] + [b - h - 0.02]
        else:                                                # on to the stem, where the two sides meet
            end = posts[-1]
            while zc(end + 0.02) > 1.25 * rw + 0.01:
                end += 0.02
        for side, sg in (("starboard", 1), ("port", -1)):
            cn, top = f"{name} cap {side}", f"{name} handrail {side}"
            rings = [self._cap_ring(x, y, 0.025, 0.03) for x in np.linspace(xc, b, int((b - xc) / 0.05) + 1)]
            rings = [q for q in rings if q[1, 2] > q[0, 2] + 0.03]
            ship.add(Timber(cn, "rail", 9, M.loft([flip(q, sg) for q in rings]), grain=(1, 0, 0), group="rails"))
            self._heads(ship, cn, xc, float(rings[-1][0, 0]), yc, side)
            if stern:
                ship.join(cn, cap, "butt", note="against the stern's covering board")
            ship.add(Timber(top, "rail", 9, M.loft([flip(bar(x, rw, y + up - rh, y + up), sg)
                                                    for x in np.linspace(a, end, int((end - a) / 0.25) + 2)]),
                            grain=(1, 0, 0), group="rails"))
            names = []
            for k, x in enumerate(posts, 1):
                pn, z = f"{name} rail post {k} {side}", zc(x)
                ship.add(Timber(pn, "rail", 9, M.box((x - h, y, sg * z - h), (x + h, y + up - rh, sg * z + h)),
                                grain=(0, 1, 0), group="rails"))
                names.append(pn)
                ship.join(pn, top, "tenon", note="its head in the handrail")
                ship.join(pn, cap if stern and x < xc else cn, "tenon", note="its heel on the covering board")
            ym = y + 0.5 * (up - rh + d)
            for k, (p, q) in enumerate(zip(posts[:-1], posts[1:]), 1):
                mn = f"{name} middle rail {k} {side}"
                ship.add(Timber(mn, "rail", 9, M.loft([flip(bar(x, d, ym - d, ym), sg) for x in np.linspace(p + h, q - h, 5)]),
                                grain=(1, 0, 0), group="rails"))
                ship.join(mn, names[k - 1], "tenon", note="let in between the posts")
                ship.join(mn, names[k], "tenon", note="let in between the posts")
        if stern:
            self._stern(ship, name, posts[0], y, zc)

    def _stern(self, ship, name, x, yc, zc):
        """Across the stern between the two corner posts."""
        rw, rh = self.R["rail"]
        h, y, z = self.R["post"] / 2, yc + self.R["height"] - rh, zc(x)
        top = ship.add(Timber("stern handrail", "rail", 9, M.box((x - rw / 2, y, -z + rw / 2 + 0.01), (x + rw / 2, y + rh, z - rw / 2 - 0.01)),
                              grain=(0, 0, 1), group="rails"))
        for s in ("starboard", "port"):
            ship.join(top.name, f"{name} handrail {s}", "butt", gap=0.012, note="let into the side's handrail")
        n = max(1, int(round(2 * z / self.R["every"])))
        zs = np.linspace(-z, z, n + 1)
        names = [f"{name} rail post 1 port"]
        for i, zp in enumerate(zs[1:-1], 1):
            nm = f"stern rail post {i}"
            ship.add(Timber(nm, "rail", 9, M.box((x - h, yc, zp - h), (x + h, y, zp + h)), grain=(0, 1, 0), group="rails"))
            ship.join(nm, "stern handrail", "tenon", note="its head in the handrail")
            ship.join(nm, f"{name} stern cap", "tenon", note="its heel on the covering board")
            names.append(nm)
        names.append(f"{name} rail post 1 starboard")
        d = self.R["mid"]
        ym = yc + 0.5 * (y - yc + d)
        for i, (a, b) in enumerate(zip(zs[:-1], zs[1:]), 1):
            nm = f"stern middle rail {i}"
            ship.add(Timber(nm, "rail", 9, M.box((x - d / 2, ym - d, a + h), (x + d / 2, ym, b - h)), grain=(0, 0, 1), group="rails"))
            ship.join(nm, names[i - 1], "tenon", note="let in between the posts")
            ship.join(nm, names[i], "tenon", note="let in between the posts")

    def _heads(self, ship, cap, a, b, y, side):
        """The covering board on what ends under it: the frames' heads, the planks' edges, the stern's timbers."""
        for n, t in list(ship.timbers.items()):
            if t.stage > 6 or t.kind in ("beam", "knee", "clamp") or (side and n.split()[-1] in ("starboard", "port") and not n.endswith(side)):
                continue
            V = t.mesh.V
            m = (V[:, 0] > a - 1e-6) & (V[:, 0] < b + 1e-6) & (V[:, 1] > y - 0.09) & (V[:, 1] < y + 0.09)
            if m.sum() >= 2 and y - 0.015 < V[m, 1].max() and V[:, 1].max() < y + 0.09 and np.ptp(V[m, 0]) > 0.02:
                ship.join(cap, n, "fay", gap=0.012, note="the covering board on its head")
