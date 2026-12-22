"""Stage 14: what the anchors' cables run through (`cables` in construction.json).

After Red Bay 24M (Parks Canada 2007 IV-73 to 80): a hawse hole a side just over the open deck (hawse.py); abaft the fore
mast two riding bitts, posts in a `step` (along her, across, high) that lies across the deck below, bolted to a beam, a cross beam over them and a knee before each. A cable comes in by its hawse hole, takes a turn and a half round its bitt and goes down
a scuttle to its coil on the deck below. Places are on the grid; `z` is a side's distance from the middle.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .hawse import Hawse
from .parts import Timber, near, settle, stand, step


def bitt_holes(C):
    """The openings in the boards for the bitts and the cables' scuttles: (deck, aft end, fore end, port edge, starboard edge)."""
    P, XS = C.get("cables"), -C["grid"]["offset"][0]
    out = []
    for B in (P["bitts"], P["scuttle"]) if P else ():
        a, b = (q / 2 + 0.003 for q in B["post"])
        out += [(P["deck"], B["x"] + XS - a, B["x"] + XS + a, sg * B["z"] - b, sg * B["z"] + b) for sg in (-1, 1)]
    return out


def lip(C):
    """The height, in the builder's frame, of a cable's middle that lies on its hawse hole's lower lip."""
    P = C["cables"]
    return P["hawse"]["y"] - C["grid"]["offset"][1] - P["hawse"]["bore"] / 2 + P["rope"] / 2 + G.SKIN


class Cables:
    def __init__(self, inner, C):
        self.I, self.C, self.P = inner, C, C.get("cables")
        self.o = np.asarray(C["grid"]["offset"], float)

    def build(self, ship):
        if not self.P:
            return
        self.ship = ship
        O = self.I.H.O
        self.deck = O.decks[self.P["deck"]] - self.o[1]
        self.below = O.decks[self.P["below"]] - self.o[1]
        self._bitts()
        hawse = Hawse(self.C)
        for side, sg in (("starboard", 1), ("port", -1)):
            self.hole = hawse.build(ship, side, sg)          # where it begins and ends along her
            self._cable(side, sg)

    def _add(self, name, kind, m, grain, material="oak", group="cables"):
        self.ship.add(Timber(name, kind, 14, G.right(m), grain=grain, group=group, material=material))
        return name

    # ------------------------------------------------------------------------------------------ the bitts
    def _bitts(self):
        ship, B = self.ship, self.P["bitts"]
        a, b = (q / 2 for q in B["post"])
        x, top, yb = B["x"] - self.o[0], self.deck + B["high"], self.deck + B["beam"]["over"]
        bt, bd = B["beam"]["thick"]
        foot = "bitts step"
        deep = step(lambda nm, m, grain: self._add(nm, "step", m, grain), foot, x, self.below, B["step"])
        stand(ship, foot, self.below, "fay", "bolted through the deck to its beams")
        cross = self._add("bitts cross beam", "bitt", M.box((x - a - bd, yb, -B["z"] - B["beam"]["past"]), (x - a, yb + bt, B["z"] + B["beam"]["past"])), (0, 0, 1))
        for side, sg in (("starboard", 1), ("port", -1)):
            at = G.Place((x, self.below + deep, sg * B["z"]), (0, 1, 0), (1, 0, 0))
            sq = lambda u, k: at([[u, p * k * a, q * k * b] for p, q in ((-1, -1), (-1, 1), (1, 1), (1, -1))])
            u = top - self.below - deep                      # its head: a neck and a pommel over it
            nm = self._add(f"riding bitt {side}", "bitt", M.loft([sq(0, 1), sq(u - 0.2, 1), sq(u - 0.16, 0.78), sq(u - 0.1, 0.78), sq(u - 0.07, 1), sq(u - 0.03, 1), sq(u, 0.7)]), (0, 1, 0))
            ship.join(nm, foot, "tenon", note="its foot in the step on the deck below")
            ship.join(nm, cross, "fay", note="the cross beam let in and bolted to it")
            for n, _ in near(ship, nm, ("beam",), 0.012):
                ship.join(nm, n, "fay", note="bolted to the deck's beam")
            for n, _ in near(ship, nm, ("deck plank",), 0.012):
                ship.join(nm, n, "wedged", gap=0.005, note="wedged and caulked in the deck")
            K = B["knee"]
            kn = G.Place((x + a, self.deck, sg * B["z"]), (1, 0, 0), (0, 1, 0))
            t = 0.15
            knee = self._add(f"riding bitt knee {side}", "bitt", G.plate(kn, [(0, 0), (K["long"], 0), (K["long"], 0.6 * t), (t + 0.22, t), (t, t + 0.2), (0.8 * t, K["high"]), (0, K["high"])],
                                                                            -K["thick"] / 2, K["thick"] / 2), (1, 0.4, 0))
            ship.join(knee, nm, "fay", note="bolted before it, against the cable's pull")
            stand(ship, knee, self.deck, "fay", "bolted through the deck to the beams")
            settle(ship, [nm, knee])

    # ------------------------------------------------------------------------------------------ the cable inboard
    def turn(self, r):
        """The cable's way inboard, starboard, from its hawse hole to the coil's edge."""
        B, H, S, K = self.P["bitts"], self.P["hawse"], self.P["scuttle"], self.P["coil"]
        a, b = (q / 2 + 1.085 * r + G.SKIN for q in B["post"])
        x, z, y = B["x"] - self.o[0], B["z"], self.deck + B["beam"]["over"] + B["beam"]["thick"][0] + r + G.SKIN
        c, up = 0.45 * r, 2.18 * r + 0.008                          # a turn's corners cut, and its rise
        P = [(self.hole[0] - 0.02, lip(self.C), H["z"]), (x + a + 0.12, y, z - b)]
        loop = [(a - c, -b), (c - a, -b), (-a, c - b), (-a, b - c), (c - a, b), (a - c, b), (a, b - c), (a, c - b)]
        for i, (p, q) in enumerate(loop + loop[:3]):
            P.append((x + p, y + up * np.clip((i - 1) / 7, 0, 1), z + q))
        yb, xs = y + up, S["x"] - self.o[0]
        d = B["beam"]["thick"][1]
        P += [(x - a, yb, z + 0.04), (x - a - d, yb - 0.02, z + 0.04), (xs + 0.45, self.deck + 0.32, S["z"] + 0.02), (xs + 0.14, self.deck + 0.17, S["z"]),
              (xs + 0.03, self.deck + 0.02, S["z"]), (xs, self.deck - 0.15, S["z"]), (xs, self.below + K["turns"][0] * 2 * r + 0.25, S["z"]),
              (xs + 0.04, self.below + (2 * K["turns"][0] + 1) * r + 0.03, S["z"] + 0.06)]
        return np.array(P)

    def _cable(self, side, sg):
        ship, r, S, K = self.ship, self.P["rope"] / 2, self.P["scuttle"], self.P["coil"]
        flip = np.array([1.0, 1.0, sg])
        nm = self._add(f"cable {side}", "rope", G.rope(self.turn(r) * flip, r, 8), (1, 0, 0), "hemp")
        ship.join(nm, f"riding bitt {side}", "lashed", gap=0.004, note="a turn and a half round the bitt")
        ship.join(nm, "bitts cross beam", "lashed", gap=0.004, note="over the cross beam")
        # the scuttle's coaming
        a, b = (q / 2 for q in S["post"])
        at = G.Place((S["x"] - self.o[0], self.deck, sg * S["z"]), (1, 0, 0), (0, 0, 1))
        c = self._add(f"cable scuttle {side}", "coaming", G.pierced(at, [(p * (a + 0.07), q * (b + 0.07)) for p, q in ((1, -1), (1, 1), (-1, 1), (-1, -1))],
                                                                    [(p * a, q * b) for p, q in ((1, -1), (1, 1), (-1, 1), (-1, -1))], 0.0, -0.06), (1, 0, 0))
        stand(ship, c, self.deck, "fay", "nailed round the scuttle")
        # the coil: rings of rope on one another, the cable's end on the topmost
        n, m = K["turns"]
        for i in range(n):
            for j in range(m):
                R = K["radius"] - j * (2 * r + 0.002) / np.cos(np.pi / 16)
                p = G.Place((K["at"][0] - self.o[0], self.below + r + G.SKIN + i * (2 * r + G.SKIN), sg * K["at"][1]), (1, 0, 0), (0, 0, 1))
                cn = self._add(f"cable coil {i * m + j + 1} {side}", "rope", G.grommet(G.arc(p, R, 0, 360 * (1 - 1 / 16), 16), r, 8), (1, 0, 0), "hemp")
                if i == 0:
                    for d, _ in near(ship, cn, ("deck plank",), 0.01):
                        ship.join(cn, d, "fay", gap=0.003, note="coiled on the deck")
                else:
                    ship.join(cn, f"cable coil {(i - 1) * m + j + 1} {side}", "fay", gap=0.003, note="turn on turn")
                if j:
                    ship.join(cn, f"cable coil {i * m + j} {side}", "fay", gap=0.004, note="turn beside turn")
        settle(ship, [f"cable coil {k + 1} {side}" for k in range(n * m)])
