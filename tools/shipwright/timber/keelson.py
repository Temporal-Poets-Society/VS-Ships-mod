"""Stage 5: the keelson on the floors that cross the keel, and the main mast's step hewn in it (`mastStep` in construction.json).

After Red Bay 24M (Parks Canada 2007 III-152 to 157) and the other wrecks of the 1500s (Bendig 2016): the step is no block of its own. The
keelson, one log, swells where the mast stands, its underside `let` down between the floors ([under the step, under its arms]). The
mast's tenon stands in a long `mortise`, the rest of it filled by wedge blocks before and behind. `buttresses`, short chocks on the floors,
hold the step on both sides, their feet let into a `footWale` along the floors; thin `boards` lie over the gaps between them, and loose
`limber` boards beside the rest of the keelson, so that nothing falls into the water's way. From the step the keelson narrows to its ends, `keelsonSided`
both. The step's top is the main mast's `step.level`
in rig.json, its mortise as wide as the tenon there. Without `mastStep` the keelson is plain and spars.py lays a block over it.
"""
import numpy as np

from . import mesh as M
from .parts import Timber, near, settle
from .pump import pump_hollow


def stepped(xs, section):
    """(rings, which of them are in pairs) through the places xs: where the `section(x, e)` a hair e before x is another than the one after
    it, both stand on x, and the shape steps there."""
    rings, pairs = [], []
    for x in xs:
        p, q = section(x, -1e-6), section(x, 1e-6)
        if np.abs(p - q).max() > 1e-4 and len(rings):
            pairs += [len(rings), len(rings) + 1]
            rings += [p, q]
        else:
            rings.append(q if not rings else p)
    return rings, pairs


class Keelson:
    ROOM = 0.005                                             # under a tenon in its mortise

    def __init__(self, inner, C):
        self.I, self.C = inner, C
        self.sided, self.moulded = C["inner"].get("keelsonSided", [inner.B.w2 * 2] * 2), C["inner"].get("keelsonMoulded", 0.32)

    @property
    def P(self):
        return self.C.get("mastStep")

    def X(self, x):
        return x - self.C["grid"]["offset"][0]

    def build(self, ship):
        if not self.I.F.flat:
            return
        self._keelson(ship)
        if self.P:
            for side, sg in (("starboard", 1), ("port", -1)):
                self._foot_wale(ship, side, sg)
                for i, x in enumerate(self.P["buttresses"]["x"], 1):
                    self._buttress(ship, i, side, sg, self.X(x))
                self._cover(ship, side, sg)
                self._limber(ship, side, sg)

    # ------------------------------------------------------------------------------------------ its shape
    def _swell(self, x):
        """How far the keelson has swollen into the step at x: 0 on its arms, 1 along the step."""
        if not self.P:
            return 0.0
        (a, b), s = map(self.X, self.P["x"]), self.P["shoulder"]
        return float(np.interp(x, [a - s, a, b, b + s], [0, 1, 1, 0]))

    def _half(self, x):
        """Half its breadth beside the step: it narrows from there to its ends."""
        (a, b), (w, end) = self.I.F.flat, self.sided
        mid = [self.X(self.P["x"][0]) - self.P["shoulder"], self.X(self.P["x"][1]) + self.P["shoulder"]] if self.P else [0.5 * (a + b)]
        return 0.5 * float(np.interp(x, [a, *mid, b], [end, *[w] * len(mid), end]))

    def _step(self):
        return self.I.rig.P["masts"]["main"]["step"]

    def _level(self):
        return self._step()["level"] - self.C["grid"]["offset"][1]

    def _floor(self, x):
        """The floors' tops over the keel."""
        c = self.I.L.col(x)
        return float(c.layer("CS", c.rows["side"])[0, 1])

    def _top(self, x):
        k = self._swell(x)
        return (1 - k) * (self._floor(x) + self.moulded) + (k * self._level() if k else 0.0)

    def top(self, x0, x1):
        """The highest it stands between two places; None beyond its ends."""
        a, b = self.I.F.flat
        return max((self._top(x) for x in (x0, x1, *self._turns()) if x0 - 1e-9 <= x <= x1 + 1e-9 and a <= x <= b), default=None)

    def _turns(self):
        """Where its shape turns: the step's shoulders and mortise, the pump's hollow."""
        out = [x for x, _ in pump_hollow(self.C)]
        if self.P:
            (a, b), s = map(self.X, self.P["x"]), self.P["shoulder"]
            out += [a - s, a, b, b + s, *map(self.X, self.P["mortise"])]
        return [round(x, 6) for x in out]

    def _section(self, x, e, floors):
        """Its section a hair (e) beside x, from its port foot round by starboard: (x, y, z)."""
        k, y, top, u = self._swell(x), self._floor(x), self._top(x), x + e
        w = (1 - k) * self._half(x) + (0.5 * k * self.P["wide"] if k else 0.0)
        if self.P and not any(a < u < b for a, b in floors):
            y -= self.P["let"][0 if k == 1 else 1]
        edge, H = {1: w, -1: w}, pump_hollow(self.C)
        if H and H[0][0] < u < H[-1][0]:                     # hewn away round the pump's foot
            edge[np.sign(self.C["pump"]["z"])] = min(w, float(np.interp(x, *zip(*H))))
        s, deep = 0.0, top
        if self.P:
            (a, b), (_, across, down) = map(self.X, self.P["mortise"]), self._step()["tenon"]
            s, deep = across / 2, top - down - self.ROOM if a < u < b else top
        return np.array([(x, y, -edge[-1]), (x, y, edge[1]), (x, top, edge[1]), (x, top, s), (x, deep, s), (x, deep, -s), (x, top, -s), (x, top, -edge[-1])])

    def _keelson(self, ship):
        F, L = self.I.F, self.I.L
        a, b = F.flat
        floors, turns = [F.faces(xc, "A") for xc in F.stations], self._turns()
        xs = sorted({*(round(float(x), 6) for x in L.xs if a - 1e-9 <= x <= b + 1e-9), *turns})
        rings, stay = stepped(xs, lambda x, e: self._section(x, e, floors))
        keep = {*stay, *F.on_frames([r[0, 0] for r in rings]), *(i for i, r in enumerate(rings) if r[0, 0] in turns)}
        if ship.add(Timber("keelson", "keelson", 5, M.loft(M.slim(rings, 1, keep=keep)), grain=(1, 0, 0), group="keelson")):
            for xc in F.stations:
                nm = f"frame {xc:.2f} floor"
                if nm in ship.timbers and a - 1e-9 <= F.faces(xc, "A")[0] and xc <= b + 1e-9:
                    ship.join("keelson", nm, "notch", note="the keelson let down over the floor")

    # ------------------------------------------------------------------------------------------ what holds the step
    def _foot_wale(self, ship, side, sg):
        """A plank along the floors, pocketed for the buttresses' feet."""
        W, I, bed = self.P["footWale"], self.I, self.I.bed
        a, b = map(self.X, W["x"])
        z0, z1, w = W["inner"], W["inner"] + W["wide"], self.P["buttresses"]["wide"] / 2
        pockets = [(self.X(x) - w, self.X(x) + w) for x in self.P["buttresses"]["x"]]

        def ring(x, e):
            z, t = z0 + (W["let"] if any(p < x + e < q for p, q in pockets) else 0.0), W["thick"]
            y0, y1 = (I.inside_y(x, q) + bed for q in (z0, z1))
            y = y0 + (y1 - y0) * (z - z0) / (z1 - z0)
            return np.array([[x, y, sg * z], [x, y1, sg * z1], [x, y1 + t, sg * z1], [x, y + t, sg * z]])
        xs = {a, b, *(x for x in I.L.xs if a < x < b), *(round(x, 6) for p in pockets for x in p)}
        nm = f"foot wale {side}"
        rings, stay = stepped(sorted(xs), ring)
        ship.add(Timber(nm, "ceiling", 5, M.loft(M.slim(rings, 1, keep=stay)), grain=(1, 0, 0), group="keelson"))
        for n, _ in near(ship, nm, ("floor", "futtock")):
            ship.join(nm, n, "fay", gap=bed, note="nailed on the frames' inside")

    def _buttress(self, ship, i, side, sg, x):
        """A chock on a floor, its head against the step, its foot lower and let into the foot wale."""
        B, I = self.P["buttresses"], self.I
        z0, w, (h0, h1) = self.P["wide"] / 2, B["wide"] / 2, B["high"]
        z1 = self.P["footWale"]["inner"] + self.P["footWale"]["let"]
        zs = np.linspace(z0, z1, 4)
        y = lambda q: [I.inside_y(q, z) + I.bed for z in zs]
        rings = [np.array([[q, *p] for p in (*zip(y(q), sg * zs), (y(q)[-1] + h1, sg * z1), (y(q)[0] + h0, sg * z0))]) for q in (x - w, x + w)]
        nm = f"mast step buttress {i} {side}"
        ship.add(Timber(nm, "step", 5, M.loft(rings), grain=(0, 0, 1), group="keelson"))
        ship.join(nm, "keelson", "butt", note="its head against the mast step's side, nailed")
        ship.join(nm, f"foot wale {side}", "notch", note="its foot let into the foot wale")
        for n, _ in near(ship, nm, ("floor", "futtock")):
            ship.join(nm, n, "fay", gap=I.bed, note="on the floor")
        settle(ship, [nm])                               # a futtock's thin heel beside it lies lower

    def _cover(self, ship, side, sg):
        """Boards from buttress to buttress, two in breadth."""
        B, K, I = self.P["buttresses"], self.P["boards"], self.I
        z0, z1, (h0, h1) = self.P["wide"] / 2, self.P["footWale"]["inner"] + self.P["footWale"]["let"], B["high"]
        edges = np.linspace(z0 + K["clear"], self.P["footWale"]["inner"] - K["clear"], 3)
        on = lambda x, z: np.interp(z, [z0, z1], [I.inside_y(x, z0) + I.bed + h0, I.inside_y(x, z1) + I.bed + h1])
        for i, (p, q) in enumerate(zip(B["x"], B["x"][1:]), 1):
            for j, (za, zb) in enumerate(zip(edges, edges[1:]), 1):
                a, b = self.X(p), self.X(q)
                sec = lambda x, y: np.array([[x, on(y, za), sg * za], [x, on(y, zb - K["clear"]), sg * (zb - K["clear"])], [x, on(y, zb - K["clear"]) + K["thick"], sg * (zb - K["clear"])], [x, on(y, za) + K["thick"], sg * za]])
                nm = f"mast step board {i} {'inner' if j == 1 else 'outer'} {side}"
                ship.add(Timber(nm, "ceiling", 5, M.loft([sec(a + 0.5 * K["clear"], a), sec(b - 0.5 * K["clear"], b)]), grain=(1, 0, 0), group="keelson"))
                for k in (i, i + 1):
                    ship.join(nm, f"mast step buttress {k} {side}", "fay", gap=I.bed, note="nailed over the gap between two")

    def _limber(self, ship, side, sg):
        """Loose boards beside the keelson, but for the step and the pump's foot: the inner edge on the floors against the keelson's side,
        the outer one `over` the foot wale's edge."""
        Q, W, I, (a, b) = self.P["limber"], self.P["footWale"], self.I, map(self.X, self.P["x"])
        s, H, (p, q) = self.P["shoulder"], pump_hollow(self.C), map(self.X, W["x"])
        stop = min(a - s, H[0][0]) if H and np.sign(self.C["pump"]["z"]) == sg else a - s
        z1, outer, k = W["inner"] + Q["over"], W["inner"] + W["wide"], 0

        def wale(x, y):                                      # how high its edge lies on the foot wale, the inner one being at y
            u, v = (I.inside_y(x, z) + W["thick"] + 2 * I.bed for z in (W["inner"], outer))
            over = (z1 - W["inner"]) / (W["inner"] - self._half(x) - I.bed)
            return max(u + (u - y) * over, u + (v - u) * Q["over"] / W["wide"])
        for e, f in ((p, stop - Q["clear"]), (b + s + Q["clear"], q)):
            cuts = np.linspace(e, f, int(np.ceil((f - e) / Q["long"])) + 1)
            for x0, x1 in zip(cuts, cuts[1:]):
                k += 1
                ends = x0 + 0.5 * Q["clear"], x1 - 0.5 * Q["clear"]
                xs = [ends[0], *(x for x in I.L.xs if x0 + 0.02 < x < x1 - 0.02), ends[1]]
                z0 = [self._half(x) + I.bed for x in ends]
                low = self._bearing(xs, [I.inside_y(x, self._half(x) + I.bed) + I.bed for x in xs])
                edge = low, self._bearing(xs, [wale(x, np.interp(x, ends, low)) for x in xs])
                rings = [np.array([[x, y, sg * z], [x, u, sg * z1], [x, u + Q["thick"], sg * z1], [x, y + Q["thick"], sg * z]]) for x, z, y, u in zip(ends, z0, *edge)]
                nm = f"limber board {k} {side}"
                ship.add(Timber(nm, "ceiling", 5, M.loft(rings), grain=(1, 0, 0), group="keelson"))
                ship.join(nm, "keelson", "fay", gap=I.bed, note="its edge against the keelson, to be lifted when the water's way is cleaned")
                ship.join(nm, f"foot wale {side}", "fay", gap=I.bed, note="its edge rests on the foot wale")
                for n, _ in near(ship, nm, ("floor", "futtock"), 0.03):
                    ship.join(nm, n, "fay", gap=I.bed, note="loose on the floor")
                settle(ship, [nm])

    @staticmethod
    def _bearing(xs, ys):
        """The ends' heights of a straight edge that rests on the heights ys at xs."""
        line = np.interp(xs, [xs[0], xs[-1]], [ys[0], ys[-1]])
        up = float((np.array(ys) - line).max())
        return ys[0] + up, ys[-1] + up

    def wedges(self, ship, mast):
        """The blocks that fill the mortise before and behind the mast's tenon."""
        (a, b), x, top = map(self.X, self.P["mortise"]), self.X(self.I.rig.spars[mast].a[0]), self._level()
        along, across, deep = self._step()["tenon"]
        for end, p, q in (("aft", a, x - along / 2), ("fore", x + along / 2, b)):
            nm = f"{mast} wedge {end}"
            ship.add(Timber(nm, "step", 11, M.box((p, top - deep - self.ROOM, -across / 2), (q, top, across / 2)), grain=(1, 0, 0), group="rig"))
            ship.join(nm, "keelson", "fay", note="driven into the step's mortise")
            ship.join(nm, mast, "wedged", note="it holds the tenon fore and aft")
