"""Stage 13: the standing rigging (`rigging` in rig.json): shrouds with their ratlines, stays, backstays and the topmasts' shrouds.

After Red Bay 24M (Parks Canada 2007 IV): hearts, not deadeyes. A chain (`fittings.Channels`) comes up over the channel's edge to
the strap of a lower heart; three turns of lanyard through the eyes tie it to the upper heart, which lies in a strop at the shroud's end,
seized. A shroud goes up to its eye round the masthead, under the top; ratlines run across the shrouds outside them, hitched to
each, `apart` (none without the key). A stay leads from a mast's fore side to a strap round another spar (`to`: a `share` of its length, a height `over` a
deck, or a height `y`), by a pair of greater hearts. On a mast without a top the eyes lie `eyes` metres
under its head. Where a raked mast's shrouds all lead aft, their eyes stand `eyePitch` radii apart. Topmast shrouds
stand on the top's rim, and under it futtock ropes hold the rim down to the shrouds. A mast's backstays go to the last chain of its channel. Ropes are straight and flat-sided.

`tackles`: a mast's shrouds without a channel, as lateen ships' (the Boa Esperanca): each ends in an eye with a block, and a tackle
draws it down to a ring in the side's inside, at `x`, `high` over the floor of `deck` (or with `in` on that floor, so far
inside the side); its fall is belayed to a cleat on a frame or a rail's post, `cleat` [along from the ring, over the floor]. The lee ones are
let go when the yard swings out. `long`: from ring to the shroud's eye.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .fastenings import Bight, Cleat, Hitch, eyebolt, inside
from .gear import SKIN, unit
from .parts import CHISEL, Timber, near, settle, stand
from .tops import Top



class Rope:
    """A straight line from a to b with the directions across it: `out` as near to `to` as may be, and `side`."""

    def __init__(self, a, b, to):
        self.a, self.b = np.asarray(a, float), np.asarray(b, float)
        self.d, to = unit(self.b - self.a), np.asarray(to, float)
        self.length = float(np.linalg.norm(self.b - self.a))
        self.out = unit(to - (to @ self.d) * self.d)
        self.side = np.cross(self.d, self.out)

    def at(self, s):
        return self.a + s * self.d

    def level(self, y):
        return self.at((y - self.a[1]) / self.d[1])

    def piece(self, s0, s1, r, n=8, off=0.0):
        """A rope `r` thick from its middle between two places on the line, `off` beside it."""
        t = (np.arange(n) + 0.5) * 2 * np.pi / n
        ring = r / np.cos(np.pi / n) * (np.cos(t)[:, None] * self.out + np.sin(t)[:, None] * self.side) + off * self.side
        return M.loft([self.at(s) + ring for s in (s0, s1)])

    def place(self, s, sg=1):
        """The line as a gear.Place: along it (or back along it), then across, in the ship's side's plane."""
        return G.Place(self.at(s), sg * self.d, self.side)


class Rigging:
    IRON = 0.05                                              # an iron strap's half thickness, in hearts
    TAIL, STRAP = 0.45, 0.27                                 # a strop's throat beyond its heart, in hearts; an iron strap's, over the channel's edge

    def __init__(self, rig, channels, offset):
        self.R, self.P, self.Ch, self.o = rig, rig.P.get("rigging"), channels, np.asarray(offset, float)
        self.ropes = {}                                      # every standing rope: (its line, its radius), for running.py

    def build(self, ship):
        if not self.P:
            return
        self.ship = ship
        for name in self.R.masts:
            if name in self.P.get("tackles", {}):
                self._tackled(name, self.P["tackles"][name])
            elif name in self.P["shrouds"]:
                self._shrouds(name)
            if f"{name} topmast" in self.R.spars and name in self.P["topmastShrouds"]["on"]:
                self._topmast_shrouds(name)
            if name in self.P.get("backstays", {}):
                self._backstays(name)
        for name, q in self.P["stays"].items():
            self._stay(name, q)

    def _add(self, name, m, grain, kind="rope", material="hemp"):
        self.ship.add(Timber(name, kind, 13, G.right(M.Mesh(m.V - self.o, m.F)), grain=grain, group="rigging", material="oak" if kind == "heart" else material))

    def _seizing(self, name, at, r, long):
        """The turns that hold a strop's two parts together."""
        o = G.around((2.12 * r + SKIN, r + SKIN), 0.35 * r)
        self._add(name, M.band([at(np.column_stack([np.full(8, u), 0.97 * o])) for u in (0, long)], [at(np.column_stack([np.full(8, u), o * 1.0 + np.sign(o) * 0.3 * r])) for u in (0, long)]), at.u)

    def _hearts(self, name, line, size, rope, after, joint, iron=True):
        """On a line's foot: a strap, its lower heart, the lanyard, the upper heart in its strop; gives the place where the rope begins."""
        P, (long, wide, thick), gap, t = self.P, size, self.P["lanyard"]["long"] * size[0], self.P["lanyard"]["rope"] * size[0] / 2
        strap = self.IRON * long if iron else rope
        tail = self.TAIL * long
        base = long + (self.STRAP if iron else tail)
        up0 = base + gap
        low, up, lan = f"{name} lower heart", f"{name} upper heart", f"{name} lanyard"
        for nm, at, r, note in ((low, line.place(base, -1), strap, "in its strap"), (up, line.place(up0), rope, "in its strop")):
            band, (m, eye) = iron and nm == low, G.heart(at, long, wide, thick)
            self._add(nm, m, line.d, "heart")
            sn = f"{nm} {'strap' if band else 'strop'}"
            self._add(sn, G.strop(at, long, wide, r, base - long if nm == low else tail, band), line.d, *(("iron", "iron") if band else ()))
            self.ship.join(nm, sn, "lashed", gap=0.004, note=note)
        self._seizing(f"{name} seizing", line.place(up0 + long * 1.12), rope, 0.28 * long)
        self.ship.join(f"{name} seizing", f"{up} strop", "lashed", gap=0.006, note="marled round both its parts")
        s0, s1, w = base - eye[0] - t - SKIN, up0 + eye[0] + t + SKIN, thick / 2 + t + SKIN
        turns = []
        for k in (-1, 0, 1):
            at = line.place(0.0).move(v=k * 2.9 * t)
            turns.append(G.grommet(at([(s0, 0, -w), (s0, 0, w), (s1, 0, w), (s1, 0, -w)]), t, 4))
        self._add(lan, M.concat(turns), line.d)
        for h in (low, up):
            self.ship.join(lan, h, "lashed", gap=0.004, note="the lanyard's turns through the hearts' eyes")
        self.ship.join(f"{low} {'strap' if iron else 'strop'}", after, "lashed", gap=joint, note="made fast to it")
        self.ship.join(name, f"{up} strop", "lashed", gap=0.004, note="the rope itself, turned round the heart")
        self.ropes[name] = line, rope
        return up0 + long + tail + SKIN

    def _line(self, foot, name, y, r, to):
        """A rope from a foot up to its eye, a turn round a spar at height y: its line, and the eye's mesh."""
        spar = self.R.spars[name]
        c, rm = spar.at(y)
        eye, start = Hitch(name, c, spar.dir, rm, turns=1).take(np.asarray(foot, float) - c, r)
        head = start + 2.4 * r * unit(start - c)             # out over the eyes under it before it turns down
        return Rope(foot, head, to), M.concat([eye, G.rope([start, head + 0.5 * r * unit(start - c)], r, 6)])

    def _rope(self, name, line, start, r, eye, on):
        """The rope from its heart up, spliced to its eye over the masthead."""
        self._add(name, M.concat([line.piece(start, line.length, r, 6), eye]), line.d)
        self.ship.join(name, on, "lashed", gap=0.004, note="its eye over the masthead")

    def segments(self):
        return [(q.a, q.b, r) for q, r in self.ropes.values()]

    # ------------------------------------------------------------------------------------------ shrouds
    def _chain(self, name, i, sg, heart):
        """Where the iron strap of a heart of a size hangs in a channel's chain, on the grid."""
        end, slope = self.Ch.chains[name][i]
        return (end + self.o - [0, slope * (self.Ch.LINK + self.IRON * self.P["hearts"][heart][0]) + SKIN, 0]) * [1, 1, sg]

    def _under_head(self, name):
        """The height the ropes' eyes lie under: the shoulder below a mast's top, or on a mast without one `eyes` under its head."""
        if name in self.R.P.get("tops", {}):
            return Top(self.R, name).low - self.R.P["tops"]["shoulder"]
        return self.R.spars[f"{name} mast"].b[1] - self.P["eyes"][name]

    def _shrouds(self, name):
        P = self.P
        r, n = P["shrouds"][name] / 2, len(self.Ch.chains[name]) - (name in P.get("backstays", {}))
        top, self.lines = self._under_head(name) - 0.19, {}
        for side, sg in (("starboard", 1), ("port", -1)):
            lines, names = [], []
            for i in range(n):
                y = top - self.P.get("eyePitch", 2.5) * r * (2 * i + (sg < 0))       # the eyes one on another, side and side about
                line, eye = self._line(self._chain(name, i, sg, "shroud"), f"{name} mast", y, r, (0, 0, sg))
                nm = f"{name} shroud {i + 1} {side}"
                s = self._hearts(nm, line, P["hearts"]["shroud"], r, f"{name} chain {i + 1} {side}", 0.011)
                self._rope(nm, line, s, r, eye, f"{name} mast")
                lines.append(line)
                names.append(nm)
            self.lines[side] = lines, names
            if "ratlines" in P:
                self._ratlines(name, side, lines, names, r, top, max(q.at(s)[1] for q in lines) + 0.25)

    def _side_ring(self, name, x, y, sg, r):
        """A ring in the side's inside by a place, on the nearest timber broad enough for its plate."""
        e, kinds = 0.94 * CHISEL, ("top", "futtock", "waterway")
        for d in sorted(np.arange(-0.5, 0.501, CHISEL / 4), key=abs):
            at = [[inside(self.ship, self.o, x + d + a, y + b, sg, kinds) for a in (-e, 0, e)] for b in (-e, e)]
            Z = np.array([[z for z, _ in row] for row in at])
            on = {n for row in at for _, n in row}
            if len(on) == 1 and None not in on:
                break
        else:
            raise AssertionError(f"{name}: no timber in the side for its ring at {x}")
        lean, turn = (Z[0] - Z[1]).mean() / (2 * e), (Z[:, 2] - Z[:, 0]).mean() / (2 * e)
        at = G.Place((x + d, y, sg * (Z.mean() - SKIN)), (0, 1, -sg * lean), (turn, 0, -sg))
        ring, m = eyebolt(name, at, r)
        ring.out = at.v
        self._add(name, m, at.v, "iron", "iron")
        for n, _ in near(self.ship, name, kinds, 0.01):
            self.ship.join(name, n, "fay", gap=0.004, note="its shank through the side, clenched")
        return ring

    def _deck_ring(self, name, x, y, z, sg, r):
        """A ring on a deck's floor, its shank through the board and the beam under it."""
        ring, m = eyebolt(name, G.Place((x, y, sg * z), (1, 0, 0), (0, 1, 0)), r)
        ring.out = np.array([0.0, 1.0, 0.0])
        self._add(name, m, (0, 1, 0), "iron", "iron")
        stand(self.ship, name, y - self.o[1], "fay", "its shank through the deck and the beam, clenched")
        return ring

    def _fall_cleat(self, x, y, sg):
        """A cleat's place, upright, on the nearest frame's inner face, or the nearest rail post's."""
        for d in sorted(np.arange(-0.4, 0.401, CHISEL / 4), key=abs):
            at = [[inside(self.ship, self.o, x + d + a, y + b, sg, ("top", "futtock", "rail")) for a in (-0.5 * CHISEL, 0.5 * CHISEL)] for b in (-1.5 * CHISEL, 1.5 * CHISEL)]
            on = {n for row in at for _, n in row}
            if len(on) == 1 and None not in on:
                Z = np.array([[z for z, _ in row] for row in at])
                return G.Place((x + d, y, sg * (Z.min(1).mean() - SKIN)), (0, 1, sg * (Z[1] - Z[0]).mean() / (3 * CHISEL)), (0, 0, -sg)), on.pop()
        raise AssertionError(f"no timber for a cleat at {x}")

    def _tackled(self, name, q):
        """Shrouds set up with tackles inside the side."""
        from .guns import Gear                               # (guns.py and running.py stand on this module's ropes)
        from .running import Block
        gear, r, t = Gear(self.ship, self.o), self.P["shrouds"][name] / 2, q["rope"] / 2
        top, new = self._under_head(name) - 0.19, []
        for side, sg in (("starboard", 1), ("port", -1)):
            for i, x in enumerate(q["x"]):
                nm = f"{name} shroud {i + 1} {side}"
                floor, on_floor = self.R.O.floor(q["deck"], x), "in" in q
                ring = (self._deck_ring(f"{nm} ring", x, floor, inside(self.ship, self.o, x, floor - 0.1, sg)[0] - q["in"], sg, t) if on_floor
                        else self._side_ring(f"{nm} ring", x, floor + q["high"], sg, t))
                y = top - self.P.get("eyePitch", 2.5) * r * (2 * i + (sg < 0))
                line, eye = self._line(ring.at, f"{name} mast", y, r, (0, 0, sg))
                s, R = q["long"], 3.4 * r                    # its own eye, spliced round the block's strop
                loop = G.grommet(G.arc(G.Place(line.at(s + R), line.d, line.out), R, 0, 330, 12), r, 6)
                self._add(nm, M.concat([loop, line.piece(s + 2 * R, line.length, r, 6), eye]), line.d)
                self.ship.join(nm, f"{name} mast", "lashed", gap=0.004, note="its eye over the masthead")
                self.ropes[nm] = line, r
                up = Block(Bight(nm, line.at(s), line.out, 1.2 * r, "through the shroud's eye"), q["block"], 0.08)
                (at, post), a, b = self._fall_cleat(ring.at[0] + q["cleat"][0], floor + q["cleat"][1], sg), *((-45, 45) if on_floor else (-110, -40))
                gear._reeve(f"{nm} tackle", [ring.at_side(a), up, Block(ring.at_side(b), q["block"], 0.08)], t, belay=at)
                gear._put(f"{nm} cleat", Cleat.mesh(gear.belays[f"{nm} tackle"]), "cleat", at.u, "oak", [(post, "fay", 0.003, "nailed on"), (f"{nm} tackle", "lashed", 0.004, "made fast on it")])
                new += gear.put(13, "rigging")
        settle(self.ship, new)

    def _ratlines(self, name, side, lines, names, r, top, y):
        """Outside the shrouds, with a hitch's lump at each."""
        P, t, k = self.P, self.P["ratlines"]["rope"] / 2, 0
        while y < top - P["ratlines"]["below"]:
            k += 1
            pts = [q.level(y) + (r + t + SKIN) * q.out for q in lines]
            rings = []
            at = lambda p, q, h: p + np.array([-t * q.out - t * q.d, (t + h) * (q.out - q.d), (t + h) * (q.out + q.d), -t * q.out + t * q.d])
            for i, (p, q) in enumerate(zip(pts, lines)):
                d = unit(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
                d = unit(d - (d @ q.out) * q.out)            # flat on the shroud
                rings += [at(p - 0.045 * d, q, 0.0), at(p - 0.02 * d, q, 0.7 * t), at(p + 0.02 * d, q, 0.7 * t), at(p + 0.045 * d, q, 0.0)]
            nm = f"{name} ratline {k} {side}"
            self._add(nm, M.loft(rings), (1, 0, 0))
            for s_ in names:
                self.ship.join(nm, s_, "lashed", gap=0.004, note="hitched round the shroud")
            y += P["ratlines"]["apart"]

    def _topmast_shrouds(self, name):
        P, T = self.P["topmastShrouds"], Top(self.R, name)
        r, tops = P["rope"] / 2, self.R.P["tops"]
        stave = tops["stave"][1]
        yard = self.R.spars[f"{name} topsail yard"]
        rim, y0 = T.inner(T.side) + stave / 2, T.floor + tops["high"]
        out = T.inner(T.side) + stave + 0.5 * (tops["rim"][0] - stave) + r + SKIN
        spots = {5: ((2, -0.5), (2, 0.1), (2, 0.7), (3, -0.5), (3, 0.2)), 4: ((2, -0.3), (2, 0.5), (3, -0.6), (3, 0.2)), 3: ((2, -0.5), (2, 0.4), (3, 0.0))}[P["on"][name]]
        for side, sg in (("starboard", 1), ("port", -1)):
            for i, (k, s) in enumerate(spots, 1):
                x, z = T.at(k, rim, s)
                y = yard.a[1] - yard.r.max() - 0.35 - 2.5 * r * (2 * i + (sg < 0))
                foot = np.array([x, y0 + SKIN, sg * z])
                line, eye = self._line(foot, f"{name} topmast", y, r, (0, 0, sg))
                foot[1] += 2.12 * r * np.hypot(*line.d[[0, 2]])     # its strop's square end on the rim by one edge
                line, eye = self._line(foot, f"{name} topmast", y, r, (0, 0, sg))
                nm, on = f"{name} topmast shroud {i} {side}", f"{name} top rim {(k if sg > 0 else (8 - k) % 8) + 1}"
                a = self._hearts(nm, line, self.P["hearts"]["topmast"], r, on, 0.004, False)
                self._rope(nm, line, a, r, eye, f"{name} topmast")
                # the futtock rope: from the rim down outside the basket and in under the floor to a shroud
                foot, (below, held) = T.at(k, T.inner(T.seat) + stave + tops["hoop"] + 1.16 * r + SKIN, s), self.lines[side]
                yl = T.low - tops["shoulder"] - 1.9 - 0.15 * (i % 2)
                j = int(round((i - 1) * (len(below) - 1) / max(len(spots) - 1, 1)))
                at = below[j].level(yl)
                x1, z1 = T.at(k, out, s)
                q = np.array([foot[0], T.seat - 0.03, sg * foot[1]])
                fn = f"{name} futtock rope {i} {side}"
                hitch, end = Hitch(held[j], at, below[j].d, self.P["shrouds"][name] / 2 / np.cos(np.pi / 6)).take(q - at, r)
                self._add(fn, M.concat([G.rope([[x1, y0 - 0.01, sg * z1], [x1, y0 - tops["rim"][1] - 0.02, sg * z1], q, end], r, 6), hitch]), (0, 1, 0))
                self.ship.join(fn, on, "lashed", gap=0.006, note="from the rim's hole")
                self.ship.join(fn, held[j], "lashed", gap=0.006, note="hitched to the shroud under the top")

    def _backstays(self, name):
        r = self.P["backstays"][name] / 2
        yard = self.R.spars[f"{name} topsail yard"]
        y = yard.a[1] - yard.r.max() - 0.27                  # between its parrel and the topmast's shrouds
        for side, sg in (("starboard", 1), ("port", -1)):
            n = len(self.Ch.chains[name])
            line, eye = self._line(self._chain(name, n - 1, sg, "topmast"), f"{name} topmast", y - (2.5 * r if sg < 0 else 0.0), r, (0, 0, sg))
            nm = f"{name} backstay {side}"
            s = self._hearts(nm, line, self.P["hearts"]["topmast"], r, f"{name} chain {n} {side}", 0.011)
            self._rope(nm, line, s, r, eye, f"{name} topmast")

    # ------------------------------------------------------------------------------------------ stays
    def _stay(self, name, q):
        on = f"{name} mast" if f"{name} mast" in self.R.spars else name
        mast, to, P = self.R.spars[on], self.R.spars[q["to"]], self.P
        r, size = q["rope"] / 2, P["hearts"][q.get("heart", "stay")]
        w, t = (k * size[0] / P["hearts"]["stay"][0] for k in P["strap"])
        y = self._under_head(name) - 0.065 if on != name else self.R.spars[f"{name.split()[0]} topsail yard"].a[1] + 0.75
        c, _ = mast.at(y)
        if "share" in q:
            a = q["share"]
        else:
            a = ((q["y"] if "y" in q else self.R.O.floor(*q["deck"]) + q["over"]) - to.a[1]) / (to.b[1] - to.a[1])
        foot, rs = to.a + a * (to.b - to.a), to.radius(a)
        d = unit(c - foot)
        n = unit(d - (d @ to.dir) * to.dir)                  # square to the spar, towards the mast
        loop = lambda k, s: np.array([foot + s * to.dir + k * (np.cos(v) * n + np.sin(v) * np.array([0, 0, 1.0])) for v in np.arange(16) * 2 * np.pi / 16])
        nm = f"{name} stay"
        self._add(f"{nm} collar", M.band([loop(rs + SKIN, s) for s in (-w / 2, w / 2)], [loop(rs + SKIN + t, s) for s in (-w / 2, w / 2)]), n)
        self.ship.join(f"{nm} collar", q["to"], "lashed", gap=0.004, note="round the spar")
        line, eye = self._line(foot + n * (rs + 2 * SKIN + t + 2.12 * r * abs(d @ to.dir)), on, y, r, (0, 0, 1))
        s = self._hearts(nm, line, size, r, f"{nm} collar", 0.004, False)
        self._rope(nm, line, s, r, eye, on)
