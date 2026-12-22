"""Stage 10: the rudder, its irons and the tiller (`rudder` in construction.json).

A rudder post is laid over the transom's planks on the sternpost, proud of them, and the rudder hangs abaft it on pairs of
irons: a gudgeon on the post, and over it the pintle's strap on the rudder (the pins themselves are not drawn); with `letIn` they
lie flush in both timbers, and the rudder's straps go round its after edge (LetIn). The tiller
lies on the rudder's head, whose tenon stands up into it, and goes in over the wing transom by the helm port; with
`whipstaff` its end carries a pole that stands up through the deck above, in a `rowle`: a barrel turning on two pins in the deck's slot,
with a hole in which the pole slides (Palacio 1587's molinete; Vasa's). The helmsman leans the pole over, the rowle turns with it, and
its foot carries the tiller to the other side; the farther it leans, the deeper it slides, so it gives only `helm` degrees. Heights
here are the builder's (`bottom` above the keel's underside), x the builder's. Every piece is of flat faces with hard edges (the author, 15
December: no round shapes, the blocky style keeps its facets).
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .motions import Motion, turn
from .parts import Timber

EYE = 0.012                                                  # between the tiller's end and the whipstaff


def turned(V, helm, degrees):
    """Points turned with the rudder. Its axis leans aft with the sternpost, so the tiller's end swings on an arc that
    sinks to both sides, and the rudder's heel comes up."""
    o, u, a = np.asarray(helm["at"]), np.asarray(helm["axis"]), np.radians(degrees)
    W = V - o
    return o + W * np.cos(a) + np.cross(u, W) * np.sin(a) + np.outer(W @ u, u) * (1 - np.cos(a))


def swing_faults(ship, degrees, h=0.02):
    """What the rudder, its straps and the tiller run into when turned: the joint check on them and what is near."""
    from . import check
    moving = ship.helm["parts"]
    keep = {n: ship.timbers[n].mesh for n in moving}
    lo = np.min([m.V.min(0) for m in keep.values()], 0) - 0.5
    hi = np.max([m.V.max(0) for m in keep.values()], 0) + 0.5
    near = [n for n, t in ship.timbers.items() if n not in keep and (t.mesh.V.max(0)[:2] > lo[:2]).all() and (t.mesh.V.min(0)[:2] < hi[:2]).all()]
    try:
        for n, m in keep.items():
            ship.timbers[n].mesh = M.Mesh(turned(m.V, ship.helm, degrees), m.F)
        r = check.run(ship, [*moving, *near], h=h)
    finally:
        for n, m in keep.items():
            ship.timbers[n].mesh = m
    return [o for o in r["overlaps"]["list"] if o["fail"] and (o["a"] in keep) != (o["b"] in keep)]


def inset(plan, t):
    """A convex outline, counter-clockwise, with every edge moved t inward."""
    P = np.asarray(plan, float)
    e = np.roll(P, -1, 0) - P
    n = np.column_stack([-e[:, 1], e[:, 0]]) / np.linalg.norm(e, axis=1)[:, None]
    c = (P * n).sum(1) + t
    return np.array([np.linalg.solve(n[[i - 1, i]], c[[i - 1, i]]) for i in range(len(P))])


class LetIn:
    """The rudder irons let in flush (Red Bay 24M): a slot as deep as the strap is thick, square to the rudder's axis, round the rudder
    post's after face and its two sides, and one all round the rudder. Places here are (along the axis, forward of it, across)."""
    NAIL = 0.012

    def __init__(self, steering, t):
        self.S, self.t = steering, t
        P, u = steering.P, steering.axis[1]
        self.c, self.lean = float(u[1]), float(-u[0])
        self.g, self.hold = 0.5 * P["gap"] * self.c, P["post"] - 0.02
        r, a = self.g - 0.002, np.radians([22.5, 67.5])      # the heads' eight corners: smaller than the gap, so neither touches the other timber
        (p1, p2), (q1, q2) = r * np.cos(a), r * np.sin(a)
        self.head = [(p2, q2), (p1, q1), (p1, -q1), (p2, -q2)]

    def _at(self, s, plan):
        """Points (forward, across) on the plane square to the axis at s."""
        o, u = self.S.axis
        return np.array([o + u * s + [self.c * d, self.lean * d, z] for d, z in plan])

    def _of(self, x, y):
        """(along, forward) of points in the ship's middle plane."""
        o = self.S.axis[0]
        x, y = np.asarray(x, float) - o[0], np.asarray(y, float) - o[1]
        return np.stack([y * self.c - x * self.lean, x * self.c + y * self.lean], -1)

    def places(self):
        """The gudgeons' lower faces along the axis, evenly from where the lowest strap clears the rudder's heel to the post's head."""
        S, h = self.S, self.S.P["iron"]
        y = S.B.under + S.P["bottom"]
        heel = self._of(S.fore(y) - S.width(y), y)[0]
        return np.linspace(heel + 0.05 - h, (S.y1 - 0.12 - S.axis[0][1]) / self.c - 2 * h, S.P["irons"])

    def _loft(self, low, high, spans, outline, cut, bends=()):
        """A timber between its end rings with a slot over each of the spans: `outline` and `cut` its sections at s, `bends` its own
        rings more: (s, their order there, what the section takes besides)."""
        rings = [(s, k, outline(s)) if k in (0, 3) else (s, k, cut(s)) for a, b in spans for s, k in ((a, 0), (a, 1), (b, 2), (b, 3))]
        for s, k, at in bends:
            rings.append((s, k, (cut if any(a < s < b for a, b in spans) else outline)(s, at)))
        return M.loft([*low, *(r for _, _, r in sorted(rings, key=lambda q: q[:2])), *high])

    def rudder(self, ys, rings):
        """The rudder's mesh from its level rings: its outline's on the heights ys, where its after edge turns, then its head's."""
        S, P, g, t, h = self.S, self.S.P, self.g, self.t, self.S.P["iron"]
        edge = self._of([S.fore(y) - S.width(y) for y in ys], ys)

        def plan(s):
            d = float(np.interp(s, edge[:, 0], edge[:, 1]))
            k = [(-g, S.nose), (-g - P["bevel"] * self.c, S.half(0.0)), (d, S.half((-g - d) / self.c - P["bevel"]))]
            return k + [(d, -z) for d, z in k[::-1]]
        spans = [(s + h, s + 2 * h) for s in self.places()]
        turns = list(edge[1:-1, 0])
        self.straps = []
        for a, b in spans:
            ss = [a, *(s for s in turns if a < s < b), b]
            inner = [self._at(s, np.vstack([q, q[[5, 5, 5, 0, 0, 0]]])) for s in ss for q in [inset(plan(s), t)]]
            outer = [self._at(s, [*plan(s), (-self.head[3][0], self.head[3][1]), *self.head[::-1], (-self.head[0][0], self.head[0][1])]) for s in ss]
            z, d = S.half(0.3), -g - (P["bevel"] + 0.3) * self.c
            nails = [("nail", *self._at(0.5 * (a + b), [(d, k * z), (d, k * 0.2 * z)]), self.NAIL) for k in (1, -1)]
            self.straps.append((M.weld(M.band(inner, outer)), nails))
        return self._loft(rings[:1], rings[len(ys) - 1:], spans, lambda s, _=None: self._at(s, plan(s)),
                          lambda s, _=None: self._at(s, inset(plan(s), t)), [(s, 0, None) for s in turns])

    def post(self, rings, bends):
        """The rudder post's mesh from its level rings, of which the ends stay; `bends`: (height, its fore face's x) from end to end where
        that turns, two where it steps."""
        w, g, t, h = self.S.w, self.g, self.t, self.S.P["iron"]
        hold = g + self.hold * self.c
        fore = np.array([[*self._of(x, y), y] for y, x in bends])
        step = next((i for i in range(1, len(fore)) if fore[i][2] == fore[i - 1][2]), 0)

        def ring(s, at, inner):
            run = fore[step:] if step and s > fore[step - 1][0] else fore[:step] if step else fore
            q = at if at is not None else (s, float(np.interp(s, run[:, 0], run[:, 1])))
            F = [self._at(q[0], [(q[1], z)])[0] for z in (-w, w)]
            k, e = (w - t, g + t) if inner else (w, g)
            return np.vstack([F, self._at(s, [(hold, w), (hold, k), (e, k), (e, -k), (hold, -k), (hold, -w)])])
        level = lambda R: np.array([R[3], R[2], *[0.5 * (R[2] + R[1])] * 2, R[1], R[0], *[0.5 * (R[0] + R[3])] * 2])
        spans = [(s, s + h) for s in self.places()]
        eye = [(hold, w), (g, w), (g, self.head[0][1]), *[(-d, z) for d, z in self.head][:2]]
        eye = eye + [(d, -z) for d, z in eye[::-1]] + [(hold, t - w), (g + t, t - w), (g + t, w - t), (hold, w - t)]
        self.eyes = []
        for a, b in spans:
            m = M.loft([self._at(s, eye) for s in (a, b)])
            nails = [("nail", *self._at(0.5 * (a + b), [(g + 0.07, k * w), (g + 0.07, k * 0.4 * w)]), self.NAIL) for k in (1, -1)]
            self.eyes.append((m, nails))
        at = [(fore[i - 1 if i == step else i][0], i, fore[i][:2]) for i in range(1, len(fore) - 1)]
        return self._loft([level(rings[0])], [level(rings[-1])], spans, lambda s, q=None: ring(s, q, False), lambda s, q=None: ring(s, q, True), at)

    def _irons(self, ship):
        """The irons, as the slots for them in `post` and `rudder` were cut."""
        for i, ((eye, a), (strap, b)) in enumerate(zip(self.eyes, self.straps), 1):
            for nm, m, on, nails in ((f"gudgeon {i}", eye, "rudder post", a), (f"pintle {i}", strap, "rudder", b)):
                ship.add(Timber(nm, "iron", 10, m, grain=(0, 0, 1), group="rudder", material="iron"))
                ship.join(nm, on, "notch", note="let in flush and nailed to the " + on, pins=nails)
            ship.join(f"pintle {i}", f"gudgeon {i}", "hinge", note="the pintle on its gudgeon")


class Steering:
    def __init__(self, hull, backbone, transom, C):
        self.H, self.B, self.T, self.C = hull, backbone, transom, C
        self.P = C.get("rudder")

    def build(self, ship):
        P, T = self.P, self.T
        if not P or not T.port:
            return
        self.w = self.B.w2
        self.line = lambda y: self.B.D_after - self.B.k * y  # the sternpost's after face, carried on straight
        self.a = T.t + P["post"]                             # the rudder post's after face abaft it
        self.nose = 0.1 * P["thick"][0]                       # the rudder's fore edge, half its width between the bevels
        k, y = self.B.k, self.B.under + P["bottom"]          # the axis: the irons' pins, in the middle of the gap
        self.axis = np.array([self.fore(y) + 0.5 * P["gap"], y, 0.0]), np.array([-k, 1, 0]) / np.hypot(k, 1)
        self.y1 = T.port[0]
        self.let = LetIn(self, P["letIn"]) if "letIn" in P else None
        self._post(ship)
        self._rudder(ship)
        self._tiller(ship)
        (self.let or self)._irons(ship)
        ship.helm = {"at": self.axis[0].tolist(), "axis": self.axis[1].tolist(), "swing": P["swing"], "tip": self.tip, "parts": [n for n, t in ship.timbers.items() if n in ("rudder", "tiller") or n.startswith("pintle ")]}
        ship.moving.append(self.motion)

    # ------------------------------------------------------------------------------------------ the post
    def _post(self, ship):
        """The rudder post, from the keel's end to the helm port's sill; below the transom's foot it lies on the
        sternpost itself, above it on the planks."""
        T, w = self.T, self.w
        y1 = self.y1
        ys = sorted({self.B.under + 0.02, y1, *[y for y in self.H.bends() if T.foot < y < y1], *np.linspace(T.foot, y1, 12)[1:-1]})

        def ring(y, t):
            xf, xa = float(self.H.x_after(y)) - t, self.line(y) - self.a
            return np.array([[xa, y, -w], [xa, y, w], [xf, y, w], [xf, y, -w]])
        R = [ring(y, 0.0) for y in ys if y < T.foot] + [ring(T.foot, 0.0), ring(T.foot, T.t)] + \
            [ring(y, T.t) for y in ys if y > T.foot]
        m = M.loft(R)
        if self.let:
            x = lambda y, t: float(self.H.x_after(y)) - t
            m = self.let.post(R, [(y, x(y, 0.0)) for y in [*(y for y in ys if y < T.foot), T.foot]] + [(y, x(y, T.t)) for y in [T.foot, *(y for y in self.H.bends() if T.foot < y < y1), y1]])
            m.rings = R
        ship.add(Timber("rudder post", "post", 10, m, grain=(-self.B.k, 1, 0), group="rudder"))
        for n in ("keel aft", "sternpost"):
            ship.join("rudder post", n, "fay", note="bolted to the sternpost")
        for n, t in ship.timbers.items():
            if t.kind == "transom plank" and t.mesh.bounds[0, 1] < y1 - 1e-6 and t.mesh.bounds[0, 2] < w - 0.01 and t.mesh.bounds[1, 2] > 0.01 - w:
                ship.join("rudder post", n, "fay", note="over the plank's middle, bolted through to the sternpost")

    # ------------------------------------------------------------------------------------------ the rudder
    def fore(self, y):
        """The rudder's fore edge."""
        return self.line(y) - self.a - self.P["gap"]

    def width(self, y):
        P = self.P
        return float(np.interp(y, P["turnsIn"], [P["wide"], P["narrow"]]))

    def half(self, d):
        """Half the rudder's thickness, d abaft its fore edge's bevels: a wedge, thickest at its after edge."""
        P, (t0, t1) = self.P, self.P["thick"]
        return 0.5 * (t0 + (t1 - t0) * d / (P["wide"] - P["bevel"]))

    def _rudder(self, ship):
        P, Q, b, e = self.P, self.P["tiller"], self.P["bevel"], self.nose
        self.head = self.T.yb + self.T.yh + self.T.port_over + Q["over"]        # the tiller's underside

        def ring(y):
            f, a, w0, w1 = self.fore(y), self.fore(y) - self.width(y), self.half(0.0), self.half(self.width(y) - b)
            return np.array([[f, y, e], [f - b, y, w0], [a, y, w1], [a, y, -w1], [f - b, y, -w0], [f, y, -e]])
        ys = np.unique(np.r_[self.B.under + P["bottom"], P["turnsIn"], self.head])
        # the tenon on its head, for the tiller
        xm, s, hz = self.fore(self.head) - 0.5 * self.width(self.head), 0.1, 0.05
        self.mortise = (xm - s, xm + s, hz)
        sq = lambda y: np.array([[xm + s, y, hz], [xm, y, hz], [xm - s, y, hz], [xm - s, y, -hz], [xm, y, -hz], [xm + s, y, -hz]])
        R = [ring(y) for y in ys] + [sq(self.head), sq(self.head + Q["tenon"])]
        ship.add(Timber("rudder", "rudder", 10, self.let.rudder(ys, R) if self.let else M.loft(R), grain=(-self.B.k, 1, 0), group="rudder"))
        ship.join("rudder", "rudder post", "hinge", gap=P["gap"], note="hung on the post by its irons")

    def _tiller(self, ship):
        Q, y0 = self.P["tiller"], self.head
        m0, m1, hz = self.mortise
        xa = self.fore(y0) - self.width(y0) - 0.02
        W = self.C.get("whipstaff")                          # or as far as the pole through the deck above
        x1 = W["x"] - self.C["grid"]["offset"][0] - W["thick"] / 2 - EYE if W else self.line(y0) + Q["length"]
        xt = m1 + 0.25                                       # full size over the rudder's head, then tapering

        def ring(x, cut):
            d = np.interp(x, [xt, x1], [Q["deep"], Q["thin"]])
            z, up = d / 2, y0 + d
            yc = y0 + Q["tenon"] + 0.005 if cut else y0
            return np.array([[x, y0, -z], [x, y0, -hz], [x, yc, -hz], [x, yc, hz], [x, y0, hz], [x, y0, z], [x, up, z], [x, up, -z]])
        R = [ring(*k) for k in ((xa, False), (m0, False), (m0, True), (m1, True), (m1, False), (xt, False), (x1, False))]
        ship.add(Timber("tiller", "rudder", 10, M.loft(R), grain=(1, 0, 0), group="rudder"))
        ship.join("tiller", "rudder", "tenon", note="the rudder's head in its mortise")
        self.tip = [float(x1), float(y0 + Q["thin"] / 2), 0.0]
        if W:
            self._whipstaff(ship, W, x1, y0 + Q["thin"] / 2, Q["thin"] / 2)

    # ------------------------------------------------------------------------------------------ the whipstaff
    def _whipstaff(self, ship, W, x1, y, t):
        """The pole: an iron eye on its foot turns and slides on a long pin in the tiller's end, which an iron band keeps from splitting."""
        O, o, r = self.H.O, self.C["grid"]["offset"], W["thick"] / 2
        add = lambda nm, m, grain=(0, 1, 0), iron=False: ship.add(Timber(nm, "iron" if iron else "rudder", 10, G.right(m), grain=grain, group="rudder", material="iron" if iron else "oak"))
        x, pin, flat = x1 + EYE + r, 0.018, G.SQUARE
        ring = lambda q, e: np.array([[e, y + q * a, q * b] for a, b in flat])
        band = M.band([ring(t + 0.003, e) for e in (x1 - 0.1, x1 - 0.06)], [ring(t + 0.013, e) for e in (x1 - 0.1, x1 - 0.06)])
        add("tiller band", band, (1, 0, 0), True)
        ship.join("tiller band", "tiller", "fay", gap=0.003, note="driven on the tiller's end")
        along = G.Place((x1, y, 0), (1, 0, 0), (0, 1, 0))
        add("tiller pin", G.turned(along, [(0.002, 0.034), (0.008, 0.034), (0.008, pin), (W["pin"], pin), (W["pin"], 2.2 * pin), (W["pin"] + 0.015, 2.2 * pin)], 8), (1, 0, 0), True)
        ship.join("tiller pin", "tiller", "butt", gap=0.002, note="driven into the tiller's end (its shank not drawn)")
        face = G.Place((x, y, 0), (0, 1, 0), (0, 0, 1))      # w along her
        eye = [G.pierced(face, G.circle(8, 2.3 * pin), G.circle(8, pin + 0.009), 0.012 - r, r - 0.012)]
        eye += [G.box(face, (2.3 * pin + 0.004, 0.2), (-0.018, 0.018), sorted((s * (r + 0.002), s * (r + 0.009)))) for s in (-1, 1)]
        eye += [G.box(face, (2.0 * pin, 2.3 * pin + 0.004), (-0.018, 0.018), (-r - 0.009, r + 0.009))]
        add("whipstaff eye", M.concat(eye), iron=True)
        ship.join("whipstaff eye", "tiller pin", "hinge", gap=0.009, note="turns and slides on it: pushed over, the pole swings the tiller")
        up, yb = W["top"] - o[1] - y, 2.3 * pin + 0.007
        pole = G.turned(G.Place((x, y, 0), (0, 1, 0), (1, 0, 0)), [(yb, r), (yb + 1.2, r), (up - 0.06, 0.72 * r), (up, 0.5 * r)], 8)
        add("whipstaff", pole)
        ship.join("whipstaff", "whipstaff eye", "fay", gap=0.003, note="its foot between the eye's two straps")
        slot = next(q for q in self.C["hatches"] if q["name"] == "whipstaff")
        self._rowle(ship, W, slot, add, x, O.floor(slot["deck"], W["x"]) - o[1], r)
        self.foot = np.array([x, y, 0.0]) + o

    def _rowle(self, ship, W, slot, add, x, y, r):
        """The barrel in the deck's slot, hooped with iron beside its hole, on two pins in iron plates at the slot's ends."""
        R, pin = W["rowle"]
        a, b = (q - self.C["grid"]["offset"][0] for q in slot["x"])
        at = G.Place((x, y, 0), (1, 0, 0), (0, 0, 1))        # u along her, w down
        hole = r + 0.004
        lo, hi = a + pin - x, b - pin - x
        (barrel,) = G.cut(G.turned(at, [(lo, R - 0.012), (hi, R - 0.012)], 8), at, hole, hole)
        add("whipstaff rowle", barrel, (1, 0, 0))
        ship.join("whipstaff rowle", "whipstaff", "hinge", gap=0.004, note="the pole slides in its hole")
        turned_ = lambda e: G.Place(at.o + at.u * e, (0, 1, 0), (0, 0, 1))
        for end, e, p, s in (("aft", lo, a - x, -1), ("fore", hi, b - x, 1)):
            q = sorted((e - s * 0.004, e - s * 0.034))
            nm = f"whipstaff rowle hoop {end}"
            add(nm, G.pierced(turned_(0), G.circle(8, R), G.circle(8, R - 0.009), *q), (0, 0, 1), True)
            ship.join(nm, "whipstaff rowle", "fay", gap=0.003, note="driven on")
            plate, axle = f"whipstaff rowle plate {end}", f"whipstaff rowle pin {end}"
            add(plate, G.pierced(turned_(0), G.SQUARE * 0.05, G.SQUARE * 0.0225, *sorted((p - s * 0.002, p - s * 0.026))), (0, 1, 0), True)
            ship.join(plate, f"{slot['deck']} whipstaff coaming {end}", "fay", gap=0.002, note="nailed to the slot's end")
            add(axle, G.turned(at, sorted([(e + s * 0.001, 0.0195), (p - s * 0.003, 0.0195)]), 8), (1, 0, 0), True)
            ship.join(axle, "whipstaff rowle", "tenon", gap=0.001, note="driven into the barrel's end")
            ship.join(axle, plate, "hinge", gap=0.003, note="turns in the plate")

    def motion(self, ship):
        """The helm put over: the rudder's turn, the pole's lean through the rowle that gives it, and how far it slides down."""
        W = self.C.get("whipstaff")
        s = W["helm"] if W else self.P["swing"]
        make = lambda frames: Motion("helm", "Helm", np.linspace(-s, s, 7), 0, "°").record(ship, frames)
        if not W:
            return make(lambda a: {n: turned(ship.timbers[n].mesh.V, ship.helm, a) for n in ship.helm["parts"]})
        f = self.foot
        V = lambda n: ship.timbers[n].mesh.V
        c = np.array([f[0], self.H.O.floor(next(q for q in self.C["hatches"] if q["name"] == "whipstaff")["deck"], W["x"]), 0.0])
        rowle = [n for n in ship.timbers if n.startswith("whipstaff rowle") and "plate" not in n]
        moved = [*ship.helm["parts"], "tiller band", "tiller pin"]

        def frames(a):
            out = {n: turned(V(n), ship.helm, a) for n in moved}
            tip, on = turned(np.array([f, f + [1, 0, 0]]), ship.helm, a)
            tip = tip + (f[0] - tip[0]) / (on - tip)[0] * (on - tip)                  # the eye slides on the pin, so the pole stays in its plane
            d = c - tip
            R = turn((1, 0, 0), np.degrees(np.arctan2(d[2], d[1])))
            for n in ("whipstaff", "whipstaff eye"):
                out[n] = (V(n) - f) @ R.T + tip
            for n in rowle:
                out[n] = (V(n) - c) @ R.T + c
            return out
        return make(frames)

    # ------------------------------------------------------------------------------------------ the irons
    def _irons(self, ship):
        """The irons lie square to the rudder's axis, so that they turn on each other without rising: an eye on a strap
        round the post, and over it the pintle's head on a strap round the rudder. Both heads are eight-sided and smaller
        than the gap, so neither touches the other timber as the rudder turns."""
        P, w, t, (o, u) = self.P, self.w, 0.015, self.axis
        c = u[1]
        h, g, b, e = P["iron"], 0.5 * P["gap"] * c, P["bevel"] * c, self.nose
        a = np.radians([22.5, 67.5])
        r = (g - 0.002)
        (p1, p2), (q1, q2) = r * np.cos(a), r * np.sin(a)    # a head's corners, fore and aft and across
        hold = g + (P["post"] - 0.02) * c
        eye = [(hold, w), (hold, w + t), (g - t, w + t), (g - t, q1), (-p2, q2), (-p1, q1)]
        eye += [(d, -z) for d, z in eye[::-1]] + [(g, -w), (g, w)]
        back = -g - b - 0.28
        k, j = self.half(0.0), self.half(0.28 / c)
        head = [(back, j), (back, j + t), (-g - b, k + t), (-g + t, e + t), (-g + t, q2), (p2, q2), (p1, q1)]
        head += [(d, -z) for d, z in head[::-1]] + [(-g - b, -k), (-g, -e), (-g, e), (-g - b, k)]
        across = np.array([c, -u[0], 0.0])                   # forward, square to the axis

        def at(plan, y):
            return np.array([o + u * (y - o[1]) / c + d * across + [0, 0, z] for d, z in plan])
        for i, y in enumerate(np.linspace(0.35, self.y1 - 2 * h - 0.12, P["irons"]), 1):
            for nm, plan, y0, on in ((f"gudgeon {i}", eye, y, "rudder post"), (f"pintle {i}", head, y + h * c, "rudder")):
                m = M.loft([at(plan, y0), at(plan, y0 + h * c)])
                ship.add(Timber(nm, "iron", 10, m if m.volume() > 0 else m.flipped(), grain=(0, 0, 1), group="rudder", material="iron"))
                ship.join(nm, on, "fay", note="its straps nailed to the " + on)
            ship.join(f"pintle {i}", f"gudgeon {i}", "hinge", note="the pintle on its gudgeon")
