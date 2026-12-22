"""Stage 10: the bilge pump (`pump` in construction.json) and its motion.

After Red Bay 24M (Parks Canada 2007 III-154, 164 to 167, 204): one tube of a single log, square with its corners taken off, on the port
side close abaft the main mast's step, up through every deck. Its foot stands low on the keel, in a hollow hewn in the keelson's side and
in a floor, on a wooden valve with a leather flap that opens upwards; in its bore a rod with a stack of leather discs is drawn up and
pushed down. The water runs by a spout into the dale (Spanish *dala*), a hewn trough across the open deck from side to side, and out
through both, a lodging knee at each end. Nothing is left of her pump's head: the brake, a lever in a forked post strapped to the
tube, is the usual one of her time.

Ours stands at `x`, `z` on the grid between two beams, in the width of one deck board, to `top` over the deck; the dale lies close before
it and goes out between two frames.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .motions import Motion, turn
from .parts import Timber, near, settle, stand
from .ports import box_cut

UP = np.array([0.0, 1.0, 0.0])
VALVE = 0.15                                                 # the valve's height under the tube
EDGE = 0.18                                                  # what is off each of the tube's corners, of its breadth
ROOM = 0.004                                                 # round its foot


def pump_holes(C):
    """The openings in the boards round it: (None: every deck, aft end, fore end, port edge, starboard edge)."""
    P = C.get("pump")
    if not P:
        return []
    x, h = P["x"] - C["grid"]["offset"][0], P["wide"] / 2 + 0.003
    return [(None, x - h, x + h, P["z"] - h, P["z"] + h)]


def pump_hollow(C):
    """The hollow for its foot in the keelson's side, from aft forward: (x, how far from her middle the wood ends), its inner corners cut as the
    tube's."""
    P = C.get("pump")
    if not P:
        return []
    x, h, z = P["x"] - C["grid"]["offset"][0], P["wide"] / 2 + ROOM, abs(P["z"])
    c = EDGE * P["wide"] - ROOM
    return [(x - h, z - h + c), (x - h + c, z - h), (x + h - c, z - h), (x + h, z - h + c)]


def through_side(ship, name, box, e, note):
    """Lets a timber out through the side's planks: cuts them to a box (aft, fore, low, high) `e` wider than it."""
    a, b, c, d = box
    for n, t in near(ship, name, ("plank", "wale", "waterway"), 0.0):
        parts = box_cut(t.mesh, a - e, b + e, c - e, d + e)
        assert len(parts) == 1, f"{n}: {name} cuts it in {len(parts)}"
        t.mesh = parts[0]
        ship.join(name, n, "wedged", gap=e, note=note)


def trough(x, half, y, high, wall, deep):
    """A trough's section from below at its port-aft corner: (x, y) points, open above."""
    return [(x - half, y), (x - half, y + high), (x - half + wall, y + high), (x - half + wall, y + high - deep),
            (x + half - wall, y + high - deep), (x + half - wall, y + high), (x + half, y + high), (x + half, y)]


class Pump:
    def __init__(self, inner, side, C):
        self.I, self.side, self.C, self.P = inner, side, C, C.get("pump")

    def build(self, ship):
        P, I = self.P, self.I
        if not P:
            return
        self.ship, self.o = ship, np.asarray(self.C["grid"]["offset"], float)
        self.x, self.z, self.h, self.b = P["x"] - self.o[0], P["z"], P["wide"] / 2, P["bore"] / 2
        self.deck = I.H.O.floor(P["deck"], P["x"]) - self.o[1]
        self.top = self.deck + P["top"]
        x, z, h = self.x, self.z, self.h
        self.foot = max(I.inside_y(a, abs(c), "SI") for a in (x - h, x, x + h) for c in np.linspace(z - h, z + h, 5)) + 0.002
        self._seat()
        self._valve()
        self._tube()
        self._brake()
        self._dale()
        ship.moving.append(self.motion)

    def _add(self, name, m, grain=(0, 1, 0), material="oak"):
        return self.ship.add(Timber(name, "iron" if material == "iron" else "pump", 10, G.right(m), grain=grain, group="pump", material=material)).name

    # ------------------------------------------------------------------------------------------ under the tube, and in it
    def _seat(self):
        """The floors in its way notched down to the keel."""
        e = self.h + ROOM
        self.notched = [n for n, t in self.ship.timbers.items() if t.kind == "floor" and t.mesh.bounds[0, 0] < self.x + e and t.mesh.bounds[1, 0] > self.x - e]
        for n in self.notched:
            t = self.ship.timbers[n]
            parts = G.cut(t.mesh, G.Place((self.x, 0, self.z), (1, 0, 0), (0, 0, 1)), e, e)
            assert len(parts) == 1, f"{n}: the pump's foot cuts it in {len(parts)}"
            t.mesh = parts[0]

    def _valve(self):
        """A squat stool on the keel and the garboard, bored, its neck in the tube's foot; four ways in under it, a leather flap on its top."""
        at, r = G.Place((self.x, self.foot, self.z), UP, (1, 0, 0)), self.h - 0.015
        low, bore = 0.065, 0.0325
        feet = [G.box(at, (0, low), (a * r - 0.03, a * r + 0.03), (c * r - 0.03, c * r + 0.03)) for a, c in ((-0.68, -0.68), (-0.68, 0.68), (0.68, -0.68), (0.68, 0.68))]
        flat = G.Place(at.o, (1, 0, 0), (0, 0, -1))          # w upwards
        ring = lambda q, a, b: G.pierced(flat, G.circle(8, q), G.circle(8, bore), a, b)
        nm = self._add("pump valve", M.concat([*feet, ring(r, low, VALVE - 0.003), ring(self.b - 0.006, VALVE - 0.003, VALVE + 0.06)]))
        for n, _ in near(self.ship, nm, ("keel", "garboard", "plank")):
            self.ship.join(nm, n, "fay", gap=0.004, note="it stands low in the bilge, on the keel and the planking")
        settle(self.ship, [nm])
        hinge = G.Place(at.o + [-0.048, VALVE + 0.0605, 0], (1, 0, 0), UP)
        flap = self._add("pump valve flap", G.plate(hinge, [(0, 0), (0.096, 0), (0.096, 0.01), (0, 0.01)], -0.034, 0.034), (1, 0, 0), "leather")
        self.ship.join(flap, nm, "hinge", note="nailed by its tab, opens upwards")

    def _tube(self):
        ship, P, x, z, h, b = self.ship, self.P, self.x, self.z, self.h, self.b
        y0, y1, cut = self.foot + VALVE, self.top, P["wide"] * EDGE
        whole = M.band([loop(x, y, z, b, b * 0.5) for y in (y0, y1)], [loop(x, y, z, h, cut) for y in (y0, y1)])
        self.spout = y1 - 0.3
        out = G.Place((x, self.spout, z), (0, 0, 1), UP)     # w aft
        rest, fore = M.split(whole, (1, 0, 0), x)            # one log, drawn in halves for the spout's hole
        e = 0.057
        nm = self._add("pump tube", M.concat([rest, *G.cut(fore, out, e, e)]))
        ship.join(nm, "pump valve", "fay", gap=0.003, note="its foot over the valve's neck")
        for n in ("keelson", *self.notched):
            ship.join(nm, n, "notch", gap=ROOM, note="its foot in a hollow hewn for it")
        for n, _ in near(ship, nm, ("deck plank",), 0.02):
            ship.join(nm, n, "wedged", gap=0.005, note="wedged and caulked in the deck")
        self.hoop = self.deck + P["dale"]["high"] + 0.03     # just over the dale
        flat = G.Place((x, self.hoop, z), (1, 0, 0), (0, 0, 1))
        ring = lambda g: loop(0, 0, 0, h + g, cut + 0.4 * g)[:, [0, 2]]
        self._add("pump tube hoop", G.pierced(flat, ring(0.015), ring(0.003), -0.02, 0.02), (1, 0, 0), "iron")
        ship.join("pump tube hoop", nm, "fay", gap=0.003, note="driven on against splitting")
        out = self._add("pump spout", G.pierced(out, G.SQUARE * 0.055, G.SQUARE * 0.036, -h - 0.11, -b - 0.004))
        ship.join(out, nm, "wedged", gap=0.002, note="let into the tube")

    # ------------------------------------------------------------------------------------------ its head
    def _brake(self):
        """A forked post strapped to the tube's after side, the lever in it on a pin, and the rod hung from the lever's nose."""
        ship, B, x, z = self.ship, self.P["brake"], self.x, self.z
        d, w, slot = B["post"], 0.085, 0.037
        xp, yp = x - self.h - 0.003 - d / 2, self.top + B["up"]
        self.pivot, arm = np.array([xp, yp, z]), x - xp
        at = G.Place(self.pivot, (1, 0, 0), UP)              # w to starboard
        yb, q_ = self.hoop + 0.024 - yp, 0.0165
        post = self._add("pump post", M.concat([G.box(at, (-d / 2, d / 2), (yb, -0.12), (-w, w)), *(G.cut(G.box(at, (-d / 2, d / 2), (-0.12, 0.07), q), at, q_, q_)[0] for q in ((-w, -slot), (slot, w)))]))
        ship.join(post, "pump tube", "fay", gap=0.003, note="strapped to the tube")
        o = G.Place((x, 0, z), (1, 0, 0), (0, 0, 1))
        h = self.h
        hoop = lambda g: [(h + g, -h - g), (h + g, h + g), (-h - d - 0.003 - g, h + g), (-h - d - 0.003 - g, -h - g)]
        for k, y in enumerate((self.deck + 0.32, self.top - 0.035), 1):
            nm = self._add(f"pump strap {k}", G.pierced(G.Place((x, y, z), o.u, o.v), hoop(0.014), hoop(0.003), -0.022, 0.022), (1, 0, 0), "iron")
            ship.join(nm, "pump tube", "fay", gap=0.003, note="round the tube and its post")
            ship.join(nm, post, "fay", gap=0.003, note="round the tube and its post")
        # the lever, and its cross bar
        L, q = B["long"], 0.016
        ring = lambda u, a, c: at([(u, -a, -c), (u, -a, c), (u, a, c), (u, a, -c)])
        lever = M.loft([ring(u, a, c) for u, a, c in ((arm + 0.045, 0.028, 0.03), (0, 0.048, 0.033), (-0.35 * L, 0.04, 0.03), (-L, 0.028, 0.026))])
        for u, e in ((0.0, q), (arm, 0.011)):
            (lever,) = G.cut(lever, at.move(u=u), e, e)
        lever = self._add("pump brake", lever, (1, 0, 0))
        pin = self._add("pump brake pin", G.turned(G.Place(at.o - at.w * 0.1, at.w, UP), [(0, 0.02), (0.012, 0.02), (0.012, 0.0125), (0.2, 0.0125)], 8), (0, 0, 1), "iron")
        ship.join(lever, pin, "hinge", gap=0.0035, note="turns on it")
        ship.join(pin, post, "butt", gap=0.004, note="through the fork")
        bar = self._add("pump brake bar", G.turned(G.Place(at.o + at.u * (-L - 0.026) - at.w * B["bar"] / 2, at.w, UP), [(0, 0.02), (0.08, 0.025), (B["bar"] - 0.08, 0.025), (B["bar"], 0.02)], 8), (0, 0, 1))
        ship.join(bar, lever, "tenon", gap=0.001, note="for two men's hands")
        # the hanger, and the rod with its leathers
        k, r = B["hanger"], 0.024
        side = [G.box(at, (arm - 0.016, arm + 0.016), (-k - 0.025, 0.025), z_) for z_ in ((-0.046, -0.038), (0.038, 0.046))]
        pins = [G.turned(G.Place(at.o + at.u * arm + UP * y - at.w * 0.038, at.w, UP), [(0, 0.008), (0.076, 0.008)], 6) for y in (0.0, -k)]
        hanger = self._add("pump rod hanger", M.concat(side + pins), (0, 1, 0), "iron")
        ship.join(hanger, lever, "hinge", gap=0.003, note="on a pin through the lever's nose")
        yh, yl = yp - k + 0.03, self.foot + B["piston"]
        rod = G.turned(G.Place((x, yl, z), UP, (1, 0, 0)), [(0, 0.0125), (0.11, 0.0125), (0.11, r), (yh - yl, r)], 8)
        (rod,) = G.cut(rod, G.Place((x, yp - k, z), (1, 0, 0), UP), 0.011, 0.011)
        rod = self._add("pump rod", rod)
        ship.join(hanger, rod, "hinge", gap=0.003, note="on a pin through the rod's head")
        flat = G.Place((x, yl, z), (1, 0, 0), (0, 0, -1))
        rings, n = [], 14                                    # leather discs: the upper half fills the bore, the lower half narrows
        for i in range(n):
            R = self.b - 0.004 if i >= n // 2 else np.interp(i, [0, n // 2], [0.024, self.b - 0.006])
            rings.append(G.pierced(flat, G.circle(8, R), G.circle(8, 0.0142), 0.016 + i * 0.0066, 0.016 + i * 0.0066 + 0.0056))
        leathers = self._add("pump leathers", M.concat(rings), material="leather")
        ship.join(leathers, rod, "fay", gap=0.0015, note="threaded on the rod between its shoulder and a pin")
        self.arm = arm
        settle(ship, [post, rod])

    def motion(self, ship):
        """The brake worked up and down: the rod keeps to the bore, its hanger leans between the two."""
        B, p = self.P["brake"], self.pivot + self.o
        V = lambda n: ship.timbers[n].mesh.V

        def frames(a):
            R = turn((0, 0, 1), a)
            nose = p + R @ [self.arm, 0, 0]
            lean = np.arcsin((p[0] + self.arm - nose[0]) / B["hanger"])
            head = nose[1] - B["hanger"] * np.cos(lean)
            out = {n: (V(n) - p) @ R.T + p for n in ("pump brake", "pump brake pin", "pump brake bar")}
            out["pump rod hanger"] = (V("pump rod hanger") - p - [self.arm, 0, 0]) @ turn((0, 0, 1), np.degrees(lean)).T + nose
            for n in ("pump rod", "pump leathers"):
                out[n] = V(n) + [0, head - (p[1] - B["hanger"]), 0]
            return out
        s = B["swing"]
        return Motion("pump", "Pump", np.linspace(-s, s, 7), 0, "°").record(ship, frames)

    # ------------------------------------------------------------------------------------------ where its water goes
    def _dale(self):
        """A hewn trough on the deck from side to side under the spout, narrower from the frames' insides out between them."""
        ship, D, x = self.ship, self.P["dale"], self.x + self.P["dale"]["off"]
        y, w, n, high = self.deck + 0.004, D["wide"] / 2, D["neck"] / 2, D["high"]
        out = 0.07 + max(self.side.z(x + a, y + c) for a in (-n, n) for c in (0, high))
        step = min(self._frames(x + a, y + high) for a in (-w, w)) - 0.01
        ring = lambda q, half, wall, e: np.array([[a, c, e] for a, c in trough(x, half, y, q, wall, q - high + D["deep"])])
        body, neck = lambda e: ring(high, w, 0.045, e), lambda e: ring(0.8 * high, n, 0.018, e)
        nm = self._add("dale", M.loft([neck(-out), neck(-step), body(-step), body(step), neck(step), neck(out)]), (0, 0, 1))
        through_side(ship, nm, (x - n, x + n, y, y + 0.8 * high), 0.003, "through the side, caulked")
        for d, _ in near(ship, nm, ("deck plank",), 0.01):
            ship.join(nm, d, "fay", gap=0.004, note="nailed on the deck, in pitch")
        knees = [self._dale_knee(side, sg, x + w) for side, sg in (("starboard", 1), ("port", -1))]
        settle(ship, [nm, *knees])

    def _dale_knee(self, side, sg, x):
        """A lodging knee on the deck in the corner between the dale's fore side and the frames."""
        ship, K = self.ship, self.P["dale"]["knee"]
        t, toe, r, rings = K["thick"], 0.6 * K["thick"], 0.2, []
        for y in (self.deck, self.deck + K["high"]):
            z = min(self._frames(x + a, y) for a in (0, K["along"])) - 2 * self.I.bed
            P = [(0, z), (K["along"], z), (K["along"], z - toe), (t + r, z - t), (t, z - t - r), (toe, z - K["across"]), (0, z - K["across"])]
            rings.append(np.array([[x + a, y, sg * c] for a, c in P]))
        nm = self._add(f"dale knee {side}", M.loft(rings), (1, 0, sg))
        ship.join(nm, "dale", "knee", note="bolted to the dale")
        stand(ship, nm, self.deck, "fay", "bolted to the deck")
        for n, _ in near(ship, nm, ("futtock", "top")):
            ship.join(nm, n, "knee", gap=2 * self.I.bed, note="bolted to the frames")
        return nm

    def _frames(self, x, y):
        """How far out the frames' inside lies."""
        return float(self.I._cs(self.I.L.col(x), y)[2])


def loop(x, y, z, h, cut):
    """A square's corners at height y, `cut` off each."""
    P = ((h - cut, -h), (h, cut - h), (h, h - cut), (h - cut, h), (cut - h, h), (-h, h - cut), (-h, cut - h), (cut - h, -h))
    return np.array([[x + a, y, z + b] for a, b in P])
