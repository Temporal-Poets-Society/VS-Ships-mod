"""Stage 14: how the starboard anchor is let go and weighed (`anchoring` in construction.json), and the messenger it is hove in by.

After Red Bay 24M (Parks Canada 2007 IV-73 to 80): the arm's lashing is cast off and the anchor hangs by the cat under the cathead; the
hook is slipped and it falls, its cable running out by the hawse hole; she drops back and rides to the cable at her bitts. To weigh, a
lighter rope, the messenger, is nipped to the cable inside the hawse hole and led along the deck, under the sterncastle, three turns
round the capstan; when the anchor is up the cat takes it again, and its crown is hauled up to the side. At rest the messenger lies coiled.

One value runs through it all (`STAGES`). Where the anchor is at each is a row of poses, between which it turns and sinks evenly.
"""
import numpy as np

from . import gear as G
from .gear import unit
from .motions import Motion, matrix, quaternion, turn
from .parts import Timber, near, settle

STAGES = ((0, "stowed for sea"), (1, "hanging by the cat"), (2, "let go"), (3, "riding to her cable"), (4, "hove short by the capstan"))
UP = np.array([0.0, 1.0, 0.0])


class Anchoring:
    SIDE = "starboard"

    def __init__(self, hull, cables, anchors, C):
        self.O, self.cables, self.A, self.C, self.P = hull.O, cables, anchors, C, C.get("anchoring")
        self.o = np.asarray(C["grid"]["offset"], float)

    def build(self, ship):
        if not self.P:
            return
        self.r = self.P["messenger"]["rope"] / 2
        self.rigged = self._messenger()
        coil = self._coil(len(self.rigged))
        ship.add(Timber("messenger", "rope", 14, G.rope(coil, self.r, 6), grain=(1, 0, 0), group="cables", material="hemp"))
        for n, _ in near(ship, "messenger", ("deck plank",), 0.01):
            ship.join("messenger", n, "fay", gap=0.003, note="coiled by the capstan")
        self.coil = coil
        settle(ship, ["messenger"])
        ship.moving.append(self.motion)

    # ------------------------------------------------------------------------------------------ the messenger
    def _messenger(self):
        """From its nip on the cable aft past the bitts, the hatch and the mast, round the capstan and off to the deck on the other side."""
        K, S, r = self.C["capstan"], self.P["messenger"], self.r
        B = self.C["cables"]["bitts"]
        deck = self.O.decks["main"] - self.o[1]
        way = self.cables.turn(self.C["cables"]["rope"] / 2)
        nip = way[0] + 0.3 * (way[1] - way[0]) + UP * (self.C["cables"]["rope"] * 0.6 + 1.2 * r)
        over = deck + B["beam"]["over"] + B["beam"]["thick"][0] + 2 * r
        xb = B["x"] - self.o[0] - B["post"][0] / 2 - B["beam"]["thick"][1] / 2
        P = [nip, (xb + 0.3, over + 0.02, B["z"] - 0.36), (xb - 0.3, over, B["z"] - 0.38)]
        P += [(x - self.o[0], deck + y, z) for x, y, z in S["by"]]
        x = K["cell"] + 0.5 - self.o[0]
        R = (K["across"] / 2 + K["whelp"][1] + 1.2 * r) / np.cos(np.pi / 12)
        n = int(12 * S["turns"])
        a = np.pi / 2 + np.arange(n + 1) * np.pi / 6
        P += [(x + R * np.cos(q), deck + S["high"] + 2.4 * r * i / 12, R * np.sin(q)) for i, q in enumerate(a)]
        P += [(x + 0.6, deck + 0.3, -R - 0.1), (x + 1.0, deck + 1.2 * r, -R - 0.4), (x + 1.2, deck + 1.2 * r, -R - 0.9)]
        return np.array(P, float)

    def _coil(self, n):
        x, z = self.P["messenger"]["coil"]
        a = np.arange(n) * np.pi / 7
        R = 0.16 + 2.5 * self.r * a / (2 * np.pi)
        y = self.O.floor("main", x) - self.o[1] + 1.16 * self.r + 0.003
        return np.column_stack([x - self.o[0] + R * np.cos(a), np.full(n, y), z + R * np.sin(a)])

    # ------------------------------------------------------------------------------------------ the anchor
    def _poses(self, q):
        """(value, its frame (shank, arms, stock), its ring's middle) at the turning points."""
        P, (d, e, s), c = self.P, q["frame"], q["ring"]
        F = lambda d_, e_: np.column_stack([unit(d_), e_, np.cross(unit(d_), e_)])
        F0, (ax, az) = np.column_stack([d, e, s]), unit(P["swingOut"])              # its crown swung level, clear of the side
        swung = turn(UP, np.degrees(np.arctan2(-az, ax) - np.arctan2(-d[2], d[0]))) @ F0
        e1 = swung[:, 1]
        ground, low = P["ground"] + 0.35 - self.o[1], P["lower"]
        ahead = F([1.0, -0.08, 0], np.array([0, 1.0, 0.08]) / np.hypot(1, 0.08))
        bed = np.array([c[0], ground, c[2]])
        return [(0, F0, c), (0.35, swung, c), (0.7, F([ax, 0, az], e1), c - UP * 0.5 * low), (1, F(-UP, e1), c - UP * low),
                (1.2, F(-UP, e1), c - UP * low), (1.6, F(-UP, e1), 0.5 * (c + bed)), (2, ahead, bed),
                (3, ahead, bed + [P["scope"], 0, 0]), (3.1, ahead, bed + [P["scope"], 0, 0]), (4, ahead, bed + [P["short"], 0, 0])]

    def motion(self, ship):
        side, P, o = self.SIDE, self.P, self.o
        q = self.A.sides[side]
        keys = self._poses(q)
        at = np.array([k[0] for k in keys])
        F0 = keys[0][1]
        quats = [quaternion(F @ F0.T) for _, F, _ in keys]
        for a, b in zip(quats, quats[1:]):
            if a @ b < 0:
                b *= -1
        V = lambda n: ship.timbers[n].mesh.V - o             # worked out in the builder's frame
        names = lambda pre: [n for n in ship.timbers if n.startswith(pre) and n.endswith(side)]
        hung = [n for n in names("anchor ") if n != f"anchor lashing {side}"]
        cat = [f"cat block {side}", f"cat block sheave {side}", f"cat hook {side}"]
        barrel = [n for n in ship.timbers if n.startswith("capstan") and n != "capstan step" and "partner" not in n]
        axis = np.array([self.C["capstan"]["cell"] + 0.5 - o[0], 0, 0])
        k0 = np.arctan2(-F0[1, 2], -F0[1, 0])                # where the cable's end sits on the ring, from the shank's way towards the stock's
        lash, post = V(f"anchor lashing {side}"), q["lashing"]
        drop = turn(np.cross(post[1], -UP), np.degrees(np.arccos(-post[1][1])) * 0.85)

        def frames(v):
            k = int(np.clip(np.searchsorted(at, v) - 1, 0, len(at) - 2))
            f = np.clip((v - at[k]) / (at[k + 1] - at[k]), 0, 1)
            R = matrix((1 - f) * quats[k] + f * quats[k + 1])
            c = (1 - f) * keys[k][2] + f * keys[k + 1][2]
            out = {n: (V(n) - q["ring"]) @ R.T + c for n in hung}
            down = np.interp(v, [0.35, 1, 1.3, 1.6], [0, P["lower"], P["lower"], 0.1]) * UP
            out.update({n: V(n) - down for n in cat})
            out[f"cat fall {side}"] = q["fall"](down[1]).V
            # the cable's end: from the hawse hole in one curve to its clinch, which goes round the ring to pull straight
            end = q["cable"][-7:]
            slip = turn(F0[:, 1], -np.degrees(np.interp(v, [1, 2], [0, np.copysign(np.pi, k0) - k0])))
            end = (end - q["ring"]) @ slip.T @ R.T + c
            a, b = (np.array([np.interp(v, range(5), w) for w in zip(*P["cable"][e])]) for e in ("from", "to"))
            out[f"cable end {side}"] = self.A.cable_end(q["cable"][:2], a, b, end).V
            out[f"anchor lashing {side}"] = (lash - post[0]) @ drop.T + post[0] if v > 0.05 else lash
            out["messenger"] = G.rope(self.rigged if v > 3.05 else self.coil, self.r, 6).V
            spin = turn(UP, -360 * P["turns"] * np.clip((v - 3.1) / 0.9, 0, 1))
            out.update({n: (V(n) - axis) @ spin.T + axis for n in barrel})
            return {n: U + o for n, U in out.items()}
        values = [0, 0.12, 0.2, 0.27, 0.35, 0.5, 0.7, 0.85, 1, 1.2, 1.4, 1.6, 1.8, 2, 2.25, 2.5, 2.75, 3, 3.1, *np.linspace(3.1, 4, 4 * P["turns"] + 1)[1:]]
        m = Motion("anchor", "Starboard anchor", values, 0).record(ship, frames, {n: axis + o for n in barrel})
        m.stages, m.ground = STAGES, P["ground"]
        return m
