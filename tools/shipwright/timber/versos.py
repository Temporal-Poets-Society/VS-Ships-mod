"""Stage 17: the versos (`versos` in construction.json), small breech-loading swivel guns on the castles' rails.

After the one found by Red Bay 24M (Parks Canada 2007 IV-157 to 160, figs. 19.1.31 to 39): a wrought iron barrel with an open holder
behind it, in which a chamber with a handle is held fast by a wedge, so that a spare one goes in at once; it turns on its trunnions in a
forked iron set in the rail, and is laid by a long iron tiller.

A verso's own measures go from its trunnions outboard, up and across.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .gear import SKIN, Place
from .guns import STAGE, Gear
from .parts import CHISEL, Timber
from .running import SIDE, UP

PLAY = 0.002                                                 # between two irons that fit


class Versos:
    def __init__(self, C):
        self.P, self.o = C.get("versos"), np.asarray(C["grid"]["offset"], float)

    def build(self, ship):
        P = self.P
        if not P:
            return
        self.ship, rails = ship, Gear(ship, self.o)
        for i, x in enumerate(P["x"], 1):
            for side, sg in SIDE:
                at, rail = rails._rail(x, sg)
                self._verso(f"verso {i}", side, sg, Place(at.o - self.o, at.u, at.v), rail)

    def _add(self, name, m, grain, *joints):
        self.ship.add(Timber(name, "iron", STAGE, G.right(m), grain=grain, group="versos", material="iron"))
        for on, kind, gap, note in joints:
            self.ship.join(name, on, kind, gap=gap, note=note)
        return name

    def _verso(self, name, side, sg, foot, rail):
        P, r = self.P, self.P["radius"]
        at = Place(foot.o + P["high"] * UP, (0, 0, sg), UP)  # its trunnions, and which way it looks
        w = r[1] + PLAY                                      # half the width between the fork's arms, and the holder's cheeks
        pin, t = 0.0105, 0.2 * CHISEL
        arms = [G.cut(G.box(at, (-1.3 * t, 1.3 * t), (-w - t, 0.5 * CHISEL), sorted((s * (w + 0.5 * t), s * (w + 2.2 * t)))), at, pin + PLAY, pin + PLAY)[0] for s in (1, -1)]
        yoke = G.box(at, (-1.3 * t, 1.3 * t), (-w - 2.5 * t, -w - t), (-w - 2.2 * t, w + 2.2 * t))
        stem = G.turned(Place(foot.o, UP, (1, 0, 0)), [(0.2 * CHISEL, 1.5 * t), (P["high"] - w - 2.5 * t, 1.5 * t)], 8)
        plate = G.box(foot, (-CHISEL, CHISEL), (SKIN, 0.4 * CHISEL), (-CHISEL, CHISEL))
        fork = self._add(f"{name} fork {side}", M.concat([plate, stem, yoke, *arms]), UP, (rail, "fay", PLAY, "its shank through the rail, clenched"))
        # the barrel, from the bore's bottom out to the muzzle and back along its outside
        back, long = P["back"], P["barrel"]
        fore, b, R = long - back, P["bore"] / 2, lambda u: float(np.interp(u, [-back, long - back], r[::-1]))
        S = [(fore - 0.4, b), (fore, b), (fore, r[0] + 0.1 * CHISEL), (fore - CHISEL, r[0] + 0.1 * CHISEL), (fore - CHISEL, R(fore - CHISEL))]
        for u in P["hoops"]:
            S += [(u + CHISEL / 2, R(u)), (u + CHISEL / 2, R(u) + 0.1 * CHISEL), (u - CHISEL / 2, R(u) + 0.1 * CHISEL), (u - CHISEL / 2, R(u))]
        pins = G.turned(Place(at.o - (w + 2.6 * t) * at.w, at.w, UP), [(0, pin), (2 * (w + 2.6 * t), pin)], 8)
        barrel = self._add(f"{name} barrel {side}", M.concat([G.turned(at, [*S, (-back, r[1])], 8), pins]), at.u, (fork, "hinge", PLAY, "its trunnions in the fork"))
        # the holder behind it, and the tiller
        end, lap = -back - P["holder"], 1.2 * CHISEL
        cheeks = [G.box(at, (end, -back + lap), (-w - t, 0.5 * r[1]), sorted((s * w, s * (w + t)))) for s in (1, -1)]
        floor = G.box(at, (end, -back + lap), (-w - t, -w), (-w, w))
        close = G.box(at, (end - 1.5 * t, end), (-w - t, 0.7 * r[1]), (-w - t, w + t))
        T = P["tiller"]
        tail = G.rope(at([(end, 0, 0), (end - 0.3 * T, 0, 0), (end - 0.9 * T, -0.14 * T, 0), (end - T, -0.24 * T, 0)]), t, 6, at.w)
        holder = self._add(f"{name} holder {side}", M.concat([*cheeks, floor, close, tail]), at.u, (barrel, "fay", PLAY, "forged on round the breech"))
        # its chamber and the wedge
        c = -back - P["chamber"]
        body = G.turned(at, [(-back - PLAY, 0.6 * r[1]), (-back - 0.5 * CHISEL, 0.6 * r[1]), (-back - 0.5 * CHISEL, 0.82 * r[1]), (c + 0.5 * CHISEL, 0.82 * r[1]), (c + 0.5 * CHISEL, r[1]), (c, r[1])], 8)
        grip = G.rope(at([(c + 0.25 * CHISEL, 0.7 * r[1], 0), (c + 0.25 * CHISEL, r[1] + 0.8 * CHISEL, 0), (-back - CHISEL, r[1] + 0.8 * CHISEL, 0), (-back - CHISEL, 0.6 * r[1], 0)]), 0.1 * CHISEL, 6, at.w)
        chamber = self._add(f"{name} chamber {side}", M.concat([body, grip]), at.u, (holder, "fay", PLAY, "lies in the holder"), (barrel, "butt", PLAY, "its mouth in the barrel's breech"))
        self._add(f"{name} wedge {side}", G.plate(at, [(end + SKIN, -w + PLAY), (c - SKIN, -w + PLAY), (c - SKIN, 2.2 * r[1]), (end + SKIN, 2.2 * r[1])], -0.5 * r[1], 0.5 * r[1]), UP,
                  (chamber, "fay", PLAY, "driven down behind it"), (holder, "fay", PLAY, "against the holder's end"))
