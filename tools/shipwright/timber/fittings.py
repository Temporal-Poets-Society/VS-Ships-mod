"""Stage 7: what stands on the hull's outside.

The channels (mesas de guarnición): a board out from the side along one of the stern castle's `strake`s, or level at height
`y`, that carries the shrouds' deadeyes clear of the rail and spreads the shrouds; under it a bracket at every beam of its
`deck`, or at `knees`, bolted through the side, its foot on a wale where one is near, so the shrouds' pull goes into the beams
and frames.

With `uprights` a postario stands at each of the `knees` (Red Bay 24M; Chaves 1537): an upright `wide` and `thick` on the outside of the
planking, its foot on a wale's upper edge, notched `over` so many wales above that, its head under the channel; the knee is
bolted to its face, and `above` metres more of it stand on the channel. `notched`: its back is cut close over each wale it crosses.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .parts import Timber, settle


class Channels:
    def __init__(self, planking, C):
        self.P, self.C = planking, C
        self.bed = planking.bed
        self.chains = {}                                     # by channel: where its chains end, starboard (rigging.py)

    def _outside(self, x, y):
        """The planking's outside at height y on a column, whatever strake is there."""
        P, b = self.P, self._column(x, y)
        k = P.strake_at(x, y)
        t = P.t if k is None else P.thick(k[0], x)
        return float(P.point(b, P.s_at_height(b, y, t), t)[2])

    def _column(self, x, y):
        """The column whose planking has its outside at x: square to the hull, so in the bow's curve a little aft of it."""
        near = lambda q: P.base(q) or next(b for b in (P.base(e) for e in sorted(P.xs, key=lambda e: abs(e - q))) if b)
        P, xc = self.P, x
        b = near(x)
        for _ in range(3):
            d = float(P.point(b, P.s_at_height(b, y, P.t), P.t)[0]) - x
            if abs(d) < 2e-3:
                break
            xc -= d
            b = near(xc)
        return b

    def _strake_top(self, x, n):
        """The upper edge of the stern castle's strake n (0 the one above the bulwark's) on a column."""
        P = self.P
        k, b = len(P._laid) + P.n_bulwark + n, P.base(x)
        hi = P.band(x, k, k + 1)[1]
        return max(float(P.point(b, hi, d)[1]) for d in (P.t, P.thick(k, x)))

    def _planks(self, side, x0, x1, y0, y1):
        """The planks on one side (1, -1) whose outside passes between x0 and x1 at heights y0(x) to y1(x)."""
        out = []
        for pl in self.P.planks:
            nm = pl.get("names", {}).get(side)
            for x in np.linspace(max(x0, pl["x_lo"]) + 1e-4, min(x1, pl["x_hi"]) - 1e-4, 5):
                r = self.P._yrange(pl, x) if nm and x0 < x < x1 else None
                if r and min(r[1], y1(x)) - max(r[0], y0(x)) > 0.01:
                    out.append(nm)
                    break
        return out

    def _bracket(self, x, y, width, drop, arm):
        """A bracket's section on column x (starboard): its back down the planking and over the wale's edge onto the
        wale's face, its head under the channel, a straight brace between them."""
        P, b = self.P, self._column(x, y - 0.5 * drop)
        z = lambda s, t: P.point(b, s, t)[[2, 1]] + [self.bed, 0.0]
        back = [np.array([self._outside(x, y) + self.bed, y])]
        k, lo, hi = P.strake_at(x, y - 0.02)
        while True:                                          # down strake by strake to the first wale, or `drop`
            t, end = P.thick(k, x), P.s_at_height(b, y - drop, P.t)
            if t > P.t or lo <= end:
                if t > P.t and len(back) > 1:                # clear of the wale's upper edge
                    back[-1] = back[-1] + [0.0, 2 * self.bed]
                back += [z(s, t) + [0.0, self.bed] for s in np.linspace(min(hi, P.s_at_height(b, y, P.t)), max(end, lo + 0.04), 3)]
                break
            back.append(z(lo, t))
            k -= 1
            lo, hi = P.band(x, k, k + 1)
        foot, head = back[-1], back[0]
        front = [foot + [arm * 0.5, 0.0], np.array([head[0] + width - arm * 0.5, y - arm]), np.array([head[0] + width, y])]
        Q = np.array(back + front)
        return np.stack([np.full(len(Q), x), Q[:, 1], Q[:, 0]], 1)

    def _back(self, x, y0, y1, over):
        """The planking's outside down from y1 to y0, or to the upper edge of the wale after `over` of them: [z, y]."""
        P, b, g = self.P, self._column(x, 0.5 * (max(y0, y1 - 2.0) + y1)), self.bed
        z = lambda s, t: P.point(b, s, t)[[2, 1]] + [g, 0.0]
        k, lo, hi = P.strake_at(x, y1 - 0.01)
        beside = [min((q for q in P.xs if P.base(q)), key=lambda q: abs(q - x - e)) for e in (-0.15, 0.0, 0.15)]

        def clear(k, upper):                                 # a wale's edge runs on a slope past the timber's two sides
            y = [float(P.point(P.base(q), P.band(q, k, k + 1)[upper], P.t)[1]) for q in beside]
            return 3 * g + max(abs(y[0] - y[1]), abs(y[2] - y[1]))
        end, hi, out, last = P.s_at_height(b, y0, P.t), P.s_at_height(b, y1, P.t), [], None
        while True:
            t = P.thick(k, x)
            if t > P.t + 1e-6 and last is not None and last <= P.t + 1e-6:
                out[-1] = np.array([out[-1][0], z(hi, t)[1] + clear(k, 1)])                    # clear of the wale's upper edge
                if over == 0:
                    break
                over -= 1
            new = [z(s, t) for s in np.linspace(hi, max(lo, end), 3)]
            if last is not None and last > t + 1e-6:
                out[-1] = np.array([out[-1][0], z(hi, P.t)[1] - clear(k + 1, 0)])              # and of its lower one, square to the side
                new = new[1:] if new[0][1] >= out[-1][1] else new
                new.insert(0, np.array([float(np.interp(out[-1][1], [new[-1][1], new[0][1]], [new[-1][0], new[0][0]])), out[-1][1]]))
            out += new
            if lo <= end:
                break
            last, k = t, k - 1
            lo, hi = P.band(x, k, k + 1)
        return np.array(out)

    def _passed(self, x, y, over):
        """The strakes a post passes from height y down to the wale it stands on, that one last, `over` wales crossed."""
        P, (k, _, _) = self.P, self.P.strake_at(x, y - 0.01)
        out = [k]
        while P.thick(k, x) <= P.t + 1e-6 or over:
            over -= P.thick(k, x) > P.t + 1e-6
            k -= 1
            out.append(k)
        return out

    def _notched(self, x, y1, strakes):
        """The back of a post's side at x, cut close over the wales among the strakes it passes: [z, y] from y1 down,
        its foot on the last one's upper edge."""
        P, g, b = self.P, self.bed, self._column(x, y1 - 0.5)
        at = lambda s, t, d: P.point(b, s, t)[[2, 1]] + [g, d * g]
        top, out = P.s_at_height(b, y1, P.t), []
        for above, k, below in zip([None, *strakes], strakes[:-1], strakes[1:]):
            (lo, hi), t = P.band(b["x"], k, k + 1), P.thick(k, b["x"])
            wale = [q is not None and P.thick(q, b["x"]) > P.t + 1e-6 for q in (above, k, below)]
            ends = [1 if wale[1] else -1 if wale[0] else 0, -1 if wale[1] else 1 if wale[2] else 0]
            hi = top if above is None else hi
            out += [at(s, t, d) for s, d in zip(np.linspace(hi, min(lo, hi), 3), (ends[0], 0, ends[1]))]
        return np.array([*out, at(P.band(b["x"], below, below + 1)[1], P.thick(below, b["x"]), 1)])

    def _upright(self, ship, name, sg, x, back, wide, thick, shift, own=None, over=()):
        """A timber standing on the planking: its back as given, or `own` for each of its sides; its face straight. `over`: the wales
        it crosses, the last of them the one it stands on."""
        i = np.argsort(back[:, 1])
        y, z = back[i, 1], back[i, 0]
        a, b = z[0] + thick, z[-1] + thick
        least = max(z - (a + (b - a) * (y - y[0]) / (y[-1] - y[0]))) + 0.6 * thick
        a, b = a + max(least, 0.0), b + max(least, 0.0)

        def side(e):
            q = np.vstack([own(e) if own else back + [shift(e), 0.0], [[a + shift(e), y[0]], [b + shift(e), y[-1]]]])
            if own:                                          # its foot lies on the edge it stands on, out to its face
                (z1, y1), (z2, y2) = q[-4:-2]
                m, n = (y2 - y1) / (z2 - z1), (b - a) / (y[-1] - y[0])
                h = (y1 + m * (q[-2, 0] - n * y[0] - z1)) / (1 - m * n)
                q[-2] = q[-2, 0] + n * (h - y[0]), h
            return np.column_stack([np.full(len(q), e), q[:, 1], sg * q[:, 0]])
        m = M.loft([side(e) for e in (x - wide / 2, x + wide / 2)])
        ship.add(Timber(name, "postario", 7, m if m.volume() > 0 else m.flipped(), grain=(0, 1, 0), group="channels"))
        foot = y[0] - 0.03 if not own else float(m.V[:, 1].min()) - 0.05
        for pn in self._planks(sg, x - wide / 2, x + wide / 2, lambda e: foot, lambda e: y[-1]):
            wale = [k for k in over if ship.timbers[pn].group == f"strake {k + 1}"]
            if wale and wale[0] != over[-1]:
                ship.join(name, pn, "notch", gap=0.008, note="notched over the wale, nailed through it to the frames")
            elif wale:
                ship.join(name, pn, "butt", gap=0.008, note="its foot on the wale's upper edge")
            else:
                ship.join(name, pn, "fay", gap=0.008, note="nailed through the side to the frames")
        return lambda h: float(np.interp(h, [y[0], y[-1]], [a, b]))

    LINK, BOLT = 0.011, 0.015                                # an iron's and a bolt's radius

    @staticmethod
    def _under(ship, lo, hi):
        """The starboard planks and wales whose outside passes over a box from lo to hi (x, y)."""
        return [n for n, t in ship.timbers.items() if t.kind in ("plank", "wale") and n.endswith("starboard")
                and (t.mesh.bounds[0][:2] < hi).all() and (t.mesh.bounds[1][:2] > lo).all()]

    def _chains(self, ship, ch, XS, y0):
        """The shrouds' chains at `chains` (x on the grid): two links from a bolt through a plate on the side, `chainDrop`
        under the channel, out to its edge; a heart's strap comes down before the edge. Keeps where they end, for the straps."""
        name, r, ends, n = ch["name"], self.LINK, [], 2
        for i, xg in enumerate(ch.get("chains", []), 1):
            x, t = xg + XS, 0.018
            yc, yb = y0(x), y0(x) - ch["chainDrop"]
            face = lambda ys: max(self._outside(e, y) for e in np.linspace(x - 0.06, x + 0.06, 3) for y in ys) + self.bed
            under, ys, around = self._under(ship, (x - 0.05, yb - 0.08), (x + 0.05, yb + 0.08)), (yb - 0.08, yb, yb + 0.08), np.linspace(x - 0.05, x + 0.05, 5)
            s = np.array([max(skin(ship, under, e, y) if under else self._outside(e, y) for y in ys) for e in around])
            run = (s[-1] - s[0]) / (around[-1] - around[0])               # how fast her side comes in along the plate
            zb = float(np.max(s - run * (around - x))) + self.bed           # the plate's middle, clear of the side all along it
            zc = face((yc,)) + ch["width"]
            for side, sg in (("starboard", 1), ("port", -1)):
                along = G.unit((1.0, 0.0, sg * run))
                nrm = np.array([-sg * along[2], 0.0, sg * along[0]])          # out from the plate's face
                at = G.Place((x, yb, sg * zb), (0, 1, 0), (1, 0, 0))
                out = G.Place(at.o, nrm, (0, 1, 0))
                add = lambda nm, m, g: ship.add(Timber(nm, "iron", 7, G.right(m), grain=g, group="channels", material="iron")).name
                plate = add(f"{name} chain plate {i} {side}", G.box(G.Place(at.o, along, (0, 1, 0)), (-0.05, 0.05), (-0.08, 0.08), (0, t) if sg > 0 else (-t, 0)), (0, 1, 0))
                bolt = add(f"{name} chain bolt {i} {side}", G.turned(out, [(t, self.BOLT), (t + 2.6 * r + 0.006, self.BOLT), (t + 2.6 * r + 0.006, 1.9 * self.BOLT), (t + 2.6 * r + 0.016, 1.9 * self.BOLT)], 8), (0, 0, 1))
                ship.join(bolt, plate, "fay", note="through the plate and the side")
                for pn in under:
                    ship.join(plate, pn.replace("starboard", side), "fay", gap=self.bed, note="bolted through the plank to the frame")
                a = at.o + nrm * (t + 1.2 * r + 0.004) - [0.0, 1.09 * self.BOLT + 2.2 * r + 0.003, 0.0]
                e = np.array([x, yc - 0.05, sg * (zc + 0.085)])
                u, D = G.unit(e - a), float(np.linalg.norm(e - a))
                long, last = (D + (n - 1) * (4 * r + 0.004)) / n, bolt
                for k in range(n):
                    v = np.array([1.0, 0, 0]) if k % 2 == 0 else np.cross(u, [1.0, 0, 0])
                    link = f"{name} chain {i}{'' if k == n - 1 else f' link {k + 1}'} {side}"
                    add(link, G.link(G.Place(a + u * (long / 2 + k * (long - 4 * r - 0.004)), u, v), long, 0.11, r), u)
                    ship.join(link, last, "hinge", gap=0.006, note="hung on the bolt" if k == 0 else "link through link")
                    last = link
            ends.append((np.array([x, e[1] - r * u[1], abs(e[2] - r * u[2])]), 1.16 / u[1]))      # its last link's upper end, and how much more clear its slope asks
        self.chains[name] = ends
        settle(ship, [n for n in ship.timbers if n.startswith(f"{name} chain plate ")])

    def build(self, ship):
        G = self.C["grid"]
        XS = -G["offset"][0]
        for ch in self.C.get("channels", []):
            name, w, th = ch["name"], ch["width"], ch["thick"]
            x0, x1 = (x + XS for x in ch["x"])
            y0 = (lambda x: ch["y"] - G["offset"][1]) if "y" in ch else (lambda x: self._strake_top(x, ch["strake"]) + ch["overStrake"])
            y1 = lambda x: y0(x) + th
            xs = [x for x in self.P.xs if x0 - 1e-9 <= x <= x1 + 1e-9]
            at = [x + XS for x in ch["knees"]] if "knees" in ch else [0.5 * (b[0] + b[1]) for b in _beams(ship, ch["deck"])]
            for side, sg in (("starboard", 1), ("port", -1)):
                flip = lambda R: R if sg > 0 else R[::-1] * [1, 1, -1]
                rings = []
                for x in xs:
                    a, b = (self._outside(x, y) + self.bed for y in (y0(x), y1(x)))
                    rings.append(flip(np.array([[x, y0(x), a], [x, y0(x), a + w], [x, y1(x), a + w], [x, y1(x), b]])))
                nm = f"{name} channel {side}"
                ship.add(Timber(nm, "channel", 7, M.loft(rings), grain=(1, 0, 0), group="channels"))
                for pn in self._planks(sg, xs[0], xs[-1], y0, y1):
                    ship.join(nm, pn, "fay", gap=self.bed, note="its edge bolted to the side")
                i = 0
                for xm in at:
                    h = ch["bracketSided"] / 2
                    if xm - h < xs[0] or xm + h > xs[-1]:
                        continue
                    i += 1
                    bn = f"{name} channel bracket {i} {side}"
                    section = lambda x: self._bracket(x, y0(x), w * ch["bracketReach"], ch["bracketDrop"], ch["bracketThick"])
                    U = ch.get("uprights")
                    if U:
                        xc, up, un = min(self.P.xs, key=lambda e: abs(e - xm)), y1(xm) + self.bed, f"{name} postario {i} {side}"
                        shift = lambda e: self._outside(e, y0(xm)) - self._outside(xc, y0(xm)) + 0.004
                        by = self._passed(xc, y0(xm), U["over"]) if U.get("notched") else []
                        face = self._upright(ship, un, sg, xm, self._back(xc, 0.5, y0(xm), U["over"]), U["wide"], U["thick"], shift,
                                             by and (lambda e: self._notched(e, y0(xm), by)), [k for k in by if self.P.thick(k, xc) > self.P.t + 1e-6])
                        ship.join(un, nm, "fay", note="its head under the channel")
                        O = self.P.H.O
                        top = min(up + U["above"], float(O.line(np.array([xm - XS]))[0]) - O.under - O.cap - 0.05)
                        if top - up > 0.35:
                            cn = f"{name} counter postario {i} {side}"
                            self._upright(ship, cn, sg, xm, self._back(xc, up, top, 9), U["wide"], 0.75 * U["thick"],
                                          lambda e: self._outside(e, up) - self._outside(xc, up) + 0.004)
                            ship.join(cn, nm, "fay", gap=self.bed, note="stands on the channel")
                        y, drop, arm = y0(xm), ch["bracketDrop"], ch["bracketThick"]
                        out = self._outside(xc, y) + w * ch["bracketReach"]
                        own = np.array([[face(y), y], [face(y - drop), y - drop], [face(y - drop) + 0.5 * arm, y - drop], [out, y - 0.7 * arm], [out, y]])
                        R = [flip(np.column_stack([np.full(5, x), own[:, 1], own[:, 0] + shift(x)])) for x in (xm - h, xm + h)]
                        ship.add(Timber(bn, "knee", 7, M.loft(R), grain=(0, 1, sg), group="channels"))
                        ship.join(bn, nm, "fay", note="its head bolted under the channel")
                        ship.join(bn, un, "fay", gap=0.002, note="bolted to the postario")
                        continue
                    if "knees" in ch:                        # one section, on the column next to its middle, carried along the side
                        xc = min(self.P.xs, key=lambda e: abs(e - xm))
                        own, z = section(xc), lambda x: self._outside(x, y0(x))
                        R = [flip(np.column_stack([np.full(len(own), x), own[:, 1], own[:, 2] + z(x) - z(xc) + 0.004])) for x in (xc - h, xc + h)]
                    else:
                        R = [flip(section(x)) for x in (xm - h, xm + h)]
                    ship.add(Timber(bn, "knee", 7, M.loft(R), grain=(0, 1, sg), group="channels"))
                    ship.join(bn, nm, "fay", note="its head bolted under the channel")
                    foot = float(R[0][:, 1].min()) - (0.03 if "knees" in ch else 0.0)
                    for pn in self._planks(sg, xm - h, xm + h, lambda x: foot, y0):
                        ship.join(bn, pn, "fay", gap=max(2 * self.bed, 0.008 * ("knees" in ch)), note="bolted through the side to the deck's beam")
            self._chains(ship, ch, XS, y0)
            if "knees" in ch:
                settle(ship, [n for n in ship.timbers if n.startswith((f"{name} channel bracket ", f"{name} postario ", f"{name} counter postario "))])


def skin(ship, names, x, y):
    """How far out from her middle (|z|) the faces of these timbers lie at (x, y): the side as it is built, flat between its stations."""
    out = 0.0
    for n in names:
        T = ship.timbers[n].mesh.V[ship.timbers[n].mesh.F]
        a, b, c = T[:, 0], T[:, 1], T[:, 2]
        d = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        ok = np.abs(d) > 1e-12
        d = np.where(ok, d, 1.0)
        l1 = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / d
        l2 = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / d
        l3 = 1 - l1 - l2
        hit = ok & (l1 >= 0) & (l2 >= 0) & (l3 >= 0)
        if hit.any():
            out = max(out, float(np.abs(l1 * a[:, 2] + l2 * b[:, 2] + l3 * c[:, 2])[hit].max()))
    return out


def _beams(ship, deck):
    """A deck's beams' spans along the ship."""
    return sorted({tuple(t.mesh.bounds[:, 0]) for n, t in ship.timbers.items() if n.startswith(f"{deck} beam ")})
