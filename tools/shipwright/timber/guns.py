"""Stage 17: the heavy guns at her ports (`guns` in construction.json), what holds them, and how one recoils.

A wrought iron gun as a Basque merchant of 1565 carried it (Parks Canada 2007 IV-156, fig. 19.1.30): a tube of staves with hoops shrunk on,
its powder chamber a piece of its own behind it, both lying in a hollowed square baulk, the bed, without cheeks. Two rope lashings tie the
tube down; a wedge between the chamber and a raised block keeps the chamber home; an iron ring is on the baulk's tail. Hers has a pair of
small wheels under the bed, which the same text allows (it has them at the rear; here the tail must be free to be laid up and down), and a
chock and a quoin under its tail to lay it by.

How it is held is Palacio's (1587, f. 118v): a heavy iron ring each side of the port, through the side and clenched; from them a rope round the
tail, the breeching, so long that it stops the recoil, and a tackle each side that runs the gun out. The port's lid hangs by a rope over
the rail.

Everything of a gun is worked out for how far it has run in (`parts`), so its motion asks for the same parts at other places. A gun's own
measures go from its muzzle inboard, up from its axis and across.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .fastenings import Cleat, eyebolt
from .gear import SKIN, Place, unit
from .motions import Motion
from .parts import CHISEL, Timber, near, settle, stand
from .running import SIDE, UP, Block, Running

STAGE = 17
BED = 0.003                                                  # between iron and the wood it lies on


class Gear(Running):
    """Running's ropes and blocks without a rig: what is made is kept in `out`, on the grid, until it is put on the ship."""

    def __init__(self, ship, offset):
        self.ship, self.o, self.out, self.belays = ship, np.asarray(offset, float), [], {}

    def put(self, stage, group):
        made, self.out = self.out, []
        for name, kind, m, grain, material, _ in made:
            self.ship.add(Timber(name, kind, stage, M.Mesh(m.V - self.o, m.F), grain=grain, group=group, material=material))
        for name, *_, joints in made:
            for j in joints:
                self.ship.join(name, *j)
        return [n for n, *_ in made]


def corner(u, w, r, way=1):
    """Two points that take a rope's middle round a square edge at (u, w), r off both its faces; `way` -1 from the second face to the first."""
    return [(u + 0.42 * r, w + r), (u + r, w + 0.42 * r)][::way]


def slack_rope(a, b, long, floor, aside, waves=6, n=48):
    """A rope `long` from a to b, farther than they are apart: it falls to the floor and lies there in waves, its middle `aside`
    (a vector) of the straight way. The shorter its slack the flatter; just taut it is straight. It has as many points at any slack."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    t, e = np.linspace(0, 1, n + 1), (b - a) * [1, 0, 1]
    ease = lambda q: np.clip(q, 0, 1) ** 2 * (3 - 2 * np.clip(q, 0, 1))
    side = unit(np.cross(e, UP))
    side = side if side @ aside > 0 else -side

    def path(dip, turn):
        s = t[1:] - 0.5 / n
        way = turn * np.sin(np.pi * s) * np.sin(2 * np.pi * waves * s)
        along, off = (np.r_[0, np.cumsum(f(way))] / np.cos(way).sum() for f in (np.cos, np.sin))
        fall = dip * ease(along / 0.2) * ease((1 - along) / 0.2)
        P = a + along[:, None] * (b - a) + (np.linalg.norm(e) * off)[:, None] * side + (dip * np.sin(np.pi * along))[:, None] * aside
        P[:, 1] -= fall * (P[:, 1] - floor)
        return P
    size = lambda P: np.linalg.norm(np.diff(P, axis=0), axis=1).sum()

    def most(f, hi):                                         # the largest value whose rope is no longer than it is
        lo = 0.0
        if size(f(hi)) <= long:
            return hi
        for _ in range(40):
            m = 0.5 * (lo + hi)
            lo, hi = (m, hi) if size(f(m)) <= long else (lo, m)
        return lo
    dip = most(lambda q: path(q, 0.0), 1.0)
    return path(dip, most(lambda q: path(dip, q), 2.3))


class Guns:
    def __init__(self, hull, C):
        self.O, self.C, self.P, self.o = hull.O, C, C.get("guns"), np.asarray(C["grid"]["offset"], float)

    def build(self, ship):
        P = self.P
        if not P:
            return
        self.ship, self.gear, self.held = ship, Gear(ship, self.o), {}
        for i, q in enumerate(P["places"], 1):
            for side, sg in SIDE:
                self._gun(i, side, sg, q)
        name, sg, q = self.held[P["moves"]]["of"]
        ship.moving.append(lambda s: self.motion(s, name, sg, q))

    def _gun(self, i, side, sg, q):
        ship, name = self.ship, f"gun {i} {side}"
        deck = self.O.floor(self.P["deck"], q["muzzle"][0])
        self.held[name] = {"of": (name, sg, q), "deck": deck}
        self._rings(name, sg, q, deck)
        self._lid_rope(name, f"gun port {i} lid {side}", sg, q)
        fixed = self.gear.put(STAGE, "guns")
        for n in fixed:
            if n.endswith(("ring fore", "ring aft")):
                for t, _ in near(ship, n, ("top", "futtock", "port frame", "plank", "wale"), 0.01):
                    ship.join(n, t, "fay", gap=BED, note="its shank through the side, clenched")
            if n.endswith("cleat"):
                for t, _ in near(ship, n, ("rail",), 0.01):
                    ship.join(n, t, "fay", gap=BED, note="nailed on")
        self.parts(name, sg, q, 0.0)
        made = self.gear.put(STAGE, "guns")
        y = deck - self.o[1]
        for n in made:
            if n.endswith(("wheel fore", "wheel aft", "chock")):
                stand(ship, n, y, "butt", "on the deck")
            if n.endswith("breeching"):
                for t, _ in near(ship, n, ("deck plank",), 0.01):
                    ship.join(n, t, "lashed", gap=BED, note="its slack on the deck")
        settle(ship, fixed + [n for n in made if n.endswith("breeching")])

    # ------------------------------------------------------------------------------------------ in the side
    def _face(self, x, y, sg):
        """(how far out the side's inside stands at a place, the timber there): a frame, or a plank between two of them."""
        least = np.inf, None
        for n, t in self.ship.timbers.items():
            if t.kind not in ("top", "futtock", "port frame", "plank", "wale"):
                continue
            p = t.mesh.bounds + self.o
            if p[0, 0] > x or p[1, 0] < x or p[0, 1] > y or p[1, 1] < y or sg * p.sum(0)[2] < 0:
                continue
            T = t.mesh.V[t.mesh.F] + self.o
            a, b, c = T[:, 0], T[:, 1], T[:, 2]
            d = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
            k = np.abs(d) > 1e-12
            a, b, c, d = a[k], b[k], c[k], d[k]
            p = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / d
            q = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / d
            k = (p >= 0) & (q >= 0) & (p + q <= 1)
            if k.any():
                least = min(least, (float((sg * (p * a[:, 2] + q * b[:, 2] + (1 - p - q) * c[:, 2])[k]).min()), n))
        return least

    def _rings(self, name, sg, q, deck):
        """The ring each side of the port, on the nearest timber of the side that is as deep as the port's own posts and as broad as its plate."""
        R, x0, e = self.P["rings"], q["muzzle"][0], 0.94 * CHISEL
        y, port = deck + R["high"], self.C["ports"]["wide"] / 2 + CHISEL / 2
        for tag, way in (("fore", 1), ("aft", -1)):
            post, _ = self._face(x0 + way * port, y, sg)
            for d in np.arange(port + 1.5 * CHISEL, 1.0, CHISEL / 4):
                x = x0 + way * d
                at = [[self._face(x + a, y + b, sg) for a in (-e, 0, e)] for b in (-e, e)]
                Z = np.array([[z for z, _ in row] for row in at])
                if len({n for row in at for _, n in row}) == 1 and Z.max() < post + 0.06:
                    break
            else:
                raise AssertionError(f"{name}: no timber for its ring {tag}")
            lean = (Z[0] - Z[1]).mean() / (2 * e)
            at = Place((x, y, sg * (Z.mean(0).min() - SKIN)), (0, 1, -sg * lean), (0, 0, -sg))
            ring, m = eyebolt(f"{name} ring {tag}", at, R["for"])
            ring.out = at.v
            self.gear._put(ring.on, m, "iron", at.v, "iron")
            self.held[name][tag] = ring, d

    def _lid_rope(self, name, lid, sg, q):
        """From a ring by the lid's lower edge, uppermost while it is open, over the rail to a cleat."""
        if lid not in self.ship.timbers:
            return
        V, r = self.ship.timbers[lid].mesh.V + self.o, self.P["rope"]["lid"] / 2
        V = V[np.argsort(sg * V[:, 2])]
        inner, outer = (W[np.argsort(W[:, 1])][-2:].mean(0) for W in (V[:4], V[4:]))            # the middles of its upper face's two edges
        d = unit(outer - inner)
        ring, m = eyebolt(f"{name} lid ring", Place(outer - 1.5 * CHISEL * d, (1, 0, 0), UP - (UP @ d) * d), r)
        self.gear._put(ring.on, m, "iron", UP, "iron", [(lid, "fay", 0.002, "its shank through the lid, clenched")])
        at, rail = self.gear._rail(q["lidCleat"], sg)
        W = self.ship.timbers[rail].mesh.V + self.o
        W = W[(W[:, 1] > at.o[1] - 0.005) & (sg * W[:, 2] > sg * at.o[2])]
        W = W[np.argsort(W[:, 0])]
        x = 0.5 * (at.o[0] + ring.at[0])
        edge = np.array([x, at.o[1] + 1.16 * r + SKIN, np.interp(x, W[:, 0], W[:, 2]) + sg * 0.5 * r])
        self.gear._reeve(f"{name} lid rope", [ring, edge], r, belay=at)
        n, at = f"{name} lid cleat", self.gear.belays[f"{name} lid rope"]
        self.gear._put(n, Cleat.mesh(at), "cleat", at.u, "oak", [(f"{name} lid rope", "lashed", 0.004, "made fast on it")])
        self.gear.out[-2][5].append((rail, "lashed", 0.006, "over the rail"))

    # ------------------------------------------------------------------------------------------ the gun itself
    def parts(self, name, sg, q, run):
        """Everything that moves with it, `run` in from where it stands run out."""
        P, put, deck = self.P, self.gear._put, self.held[name]["deck"]
        at = Place(np.asarray(q["muzzle"], float) * [1, 1, sg] - [0, 0, sg * run], (0, 0, -sg), UP)
        low = deck - at.o[1]                                 # the deck under its axis
        B, (tube, r), (wide, hoop) = P["bed"], P["tube"], P["hoop"]
        iron = lambda what, m, joints=(): put(f"{name} {what}", m, "iron", at.u, "iron", list(joints))
        wood = lambda what, m, joints=(), grain=at.u: put(f"{name} {what}", m, "gun bed", grain, "oak", list(joints))
        bed, block = f"{name} bed", f"{name} bed block"
        # its iron
        rings = [(0.0, 2 * wide)] + [(u, u + wide) for u in np.arange(1.5, tube / P["hoops"] - 1) * P["hoops"] if min(abs(u + wide / 2 - e) for e in P["lashings"]) > 0.08] + [(tube - wide, tube)]
        bore = P["bore"] / 2
        S = [(0.35, bore), (0.0, bore), *[p for a, b in rings for p in ((a, r), (a, hoop), (b, hoop), (b, r))][1:-1]]       # no neck before the first hoop nor behind the last
        iron("tube", G.turned(at, S, 16), [(bed, "fay", BED, "its hoops lie in the bed's hollow")])
        a, b = tube + SKIN, tube + P["chamber"][0]
        rc = P["chamber"][1]
        S = [(a, rc), (a + wide / 2, rc), (a + wide / 2, hoop), (a + 1.5 * wide, hoop), (a + 1.5 * wide, rc), (b - 1.5 * wide, rc), (b - 1.5 * wide, hoop), (b - wide / 2, hoop), (b - wide / 2, rc), (b, rc)]
        grip = [(a + wide, 0.9 * hoop, 0), (a + wide, hoop + 1.25 * CHISEL, 0), (b - wide, hoop + 1.25 * CHISEL, 0), (b - wide, 0.9 * hoop, 0)]
        iron("chamber", M.concat([G.turned(at, S, 16), G.rope(at(grip), 0.2 * CHISEL, 6)]), [(bed, "fay", BED, "in the bed's hollow"), (f"{name} tube", "butt", 0.002, "its mouth against the tube's breech")])
        # its bed: the hollow runs out at the tail, where the raised block fills it
        h, deep, (u0, tail) = B["half"], B["deep"], B["x"]
        hollow = lambda R: [(R, 0.0), *((R / np.cos(np.pi / 16) * np.sin(f), -R / np.cos(np.pi / 16) * np.cos(f)) for f in np.radians(np.arange(78.75, -80, -22.5))), (-R, 0.0)]
        ring = lambda u, p: at([(f(v) if callable(f := u) else u, v, w) for w, v in p])
        sect = lambda d: [(-h, -d), (h, -d), (h, 0.0), *hollow(hoop + BED), (-h, 0.0)]
        wood("bed", M.loft([ring(u, sect(d)) for u, d in ((u0, deep), (B["bevel"][0], deep), (B["bevel"][1], deep - CHISEL), (tail, deep - CHISEL))]))
        face = lambda v: b + 1.5 * CHISEL + 0.2 * (v + 0.1)  # the block's fore face, sloped for the wedge
        own = [(-h, B["block"]), (-h, 0.0), *hollow(hoop + BED - SKIN)[::-1], (h, 0.0), (h, B["block"])]
        wood("bed block", M.loft([ring(face, own), ring(tail, own)]), [(bed, "fay", 0.0, "let into the hollow's end")])
        wood("wedge", G.plate(at, [(b + SKIN, -0.1), (face(-0.1) - SKIN, -0.1), (face(0.25) - SKIN, 0.25), (b + SKIN, 0.25)], -0.09, 0.09),
             [(f"{name} chamber", "fay", 0.002, "driven down behind it"), (block, "fay", 0.002, "against the raised block")], UP)
        strap = lambda g: [(-h - g, -deep + CHISEL - g), (h + g, -deep + CHISEL - g), (h + g, B["block"] + g), (-h - g, B["block"] + g)]
        iron("bed strap", G.pierced(Place(at([(B["strap"], 0, 0)])[0], at.w, at.v), strap(0.015), strap(BED), -wide / 2, wide / 2), [(bed, "fay", BED, "driven on"), (block, "fay", BED, "holds the block down")])
        # what it stands on
        self._carriage(name, at, low, run, wood)
        for k, u in enumerate(P["lashings"], 1):
            put(f"{name} lashing {k}", self._lashing(at, u, r, h, deep), joints=[(bed, "lashed", 0.004, "four turns round both"), (f"{name} tube", "lashed", 0.004, "ties the tube down")])
        # what holds it
        eyes = {}
        for tag, way in (("fore", 1), ("aft", -1)):
            out = way * at.w * np.sign(at.w[0])
            c = Place(at([(P["eye"], -CHISEL, 0)])[0] + h * out, at.u, out)
            eyes[tag], m = eyebolt(f"{name} eye {tag}", c, P["rope"]["tackle"] / 2)
            eyes[tag].out = out
            iron(f"eye {tag}", m, [(bed, "fay", 0.0, "its shank through the bed, clenched")])
        self._breeching(name, at, low, iron)
        for tag, eye in eyes.items():
            fast, r_ = self.held[name][tag][0], P["rope"]["tackle"] / 2
            self.gear._reeve(f"{name} tackle {tag}", [fast.at_side(-70), Block(eye.at_side(70), P["block"], 0.086), Block(fast.at_side(-10), P["block"], 0.086), eye.at_side(0)], r_)
        return self.gear.out

    def _carriage(self, name, at, low, run, wood):
        """The axle under the bed with its wheels, which turn as it runs; a chock on the deck, and the quoin between it and the bed."""
        P, h, deep = self.P, self.P["bed"]["half"], self.P["bed"]["deep"]
        (R, thick), u = P["wheel"], P["axle"]
        c, half, arm = at.move(u=u, v=low + R), -deep - low - R, 0.034
        out = h + 0.25 * CHISEL
        arms = [G.turned(Place(c.o, sg * c.w, c.v), [(h, arm), (out + thick + 0.6 * CHISEL, arm)], 8) for sg in (1, -1)]
        pins = [G.box(c, (-0.1 * CHISEL, 0.1 * CHISEL), (-CHISEL, CHISEL), sorted((sg * (out + thick + 0.1 * CHISEL), sg * (out + thick + 0.3 * CHISEL)))) for sg in (1, -1)]
        wood("axle", M.concat([G.box(c, (-CHISEL, CHISEL), (-half, half), (-h, h)), *arms, *pins]), [(f"{name} bed", "fay", 0.0, "bolted under it")], at.w)
        a = -run / P["recoil"] * np.radians(22.5) * round(P["recoil"] / (R * np.radians(22.5)))                # whole sides of the wheel in the whole run
        for tag, way in (("fore", 1), ("aft", -1)):
            z = sorted(way * np.sign(at.w[0]) * e for e in (out, out + thick))
            spun = Place(c.o, np.cos(a) * c.u + np.sin(a) * c.v, np.cos(a) * c.v - np.sin(a) * c.u)
            wood(f"wheel {tag}", G.pierced(spun, G.circle(16, R), G.circle(16, arm + 0.005), *z), [(f"{name} axle", "hinge", 0.005, "turns on its arm, a pin before it")], UP)
        u0, u1 = P["chock"]
        top = lambda u: low + 3 * CHISEL - 0.2 * (u - u0)    # the slope the quoin is driven in on
        wood("chock", G.plate(at, [(u0, low), (u1, low), (u1, top(u1)), (u0, top(u0))], -2.5 * CHISEL, 2.5 * CHISEL), (), at.w)
        quoin = G.plate(at, [(u0, top(u0) + SKIN), (u1 + CHISEL, top(u1 + CHISEL) + SKIN), (u1 + CHISEL, -deep), (u0, -deep)], -1.5 * CHISEL, 1.5 * CHISEL)
        grip = G.box(at, (u1 + CHISEL, u1 + 3 * CHISEL), (-deep - 2 * CHISEL, -deep - CHISEL), (-CHISEL / 2, CHISEL / 2))
        wood("quoin", M.concat([quoin, grip]), [(f"{name} bed", "fay", 0.0, "lays the gun"), (f"{name} chock", "fay", 0.002, "driven in on it")])

    def _lashing(self, at, u, r, h, deep):
        """Four turns round the bed and over the tube, drawn down on it."""
        e = self.P["rope"]["lashing"] / 2
        off, n = 1.16 * e + SKIN, 5
        R = r / np.cos(np.pi / 16) + off
        low, top = corner(-deep, h, off), (0.42 * off, h + off)                             # (v, w)
        low = [(2 * -deep - v, w) for v, w in low]           # under the bed's edge: the other way up
        f0 = np.arctan2(*top) + np.arccos(R / np.hypot(*top))
        f = np.linspace(f0, np.pi - f0, n)
        k = np.r_[1.0, np.full(n - 2, 1 / np.cos((f[1] - f[0]) / 2)), 1.0] * R
        L = [*low[::-1], top, *zip(k * np.sin(f), k * np.cos(f)), (top[0], -top[1]), *((v, -w) for v, w in low)]
        return M.concat([G.grommet(at([(u + (i - 1.5) * 2.06 * e, v, w) for v, w in L]), e, 6) for i in range(4)])

    def _breeching(self, name, at, low, iron):
        """One rope from ring to ring round the bed's tail and through the ring there: as long as the gun may run in."""
        P, (_, tail), h = self.P, self.P["bed"]["x"], self.P["bed"]["half"]
        r, v = P["rope"]["breeching"] / 2, -P["bed"]["deep"] + 2 * CHISEL
        eye = Place(at([(tail, v, 0)])[0], at.v, at.u)
        ring, m = eyebolt(f"{name} tail ring", eye, r)
        iron("tail ring", m, [(f"{name} bed", "fay", 0.0, "its shank into the baulk"), (f"{name} bed block", "fay", 0.0, "its plate over both")])
        off, q = 1.16 * r + SKIN, (ring.at - eye.o) @ at.u - ring.radius + ring.thick + 1.16 * r + SKIN                   # drawn against the ring
        run = (at.o - np.asarray(self.held[name]["of"][2]["muzzle"], float) * [1, 1, np.sign(at.o[2])]) @ at.u
        halves, loops, joints = [], [], [(ring.on, "lashed", 0.004, "through it")]
        for tag, way in (("fore", 1), ("aft", -1)):
            sg, fast = way * np.sign(at.w[0]), self.held[name][tag][0]
            last = at([(tail - 2 * CHISEL, v, sg * (h + off + 0.017)), *((u, v, sg * w) for u, w in corner(tail, h, off))])
            full = last[0] + (P["recoil"] - run) * at.u                                   # the same place when she has run right in
            (loop, a), (_, b) = (fast.at_side(70).take(p - fast.at, r) for p in (last[0], full))
            long = np.linalg.norm(full - b) + 0.02
            deck = at.o[1] + low + 1.16 * r + BED
            halves.append(np.vstack([slack_rope(a, last[0], long, deck, 0.04 * sg * at.w), last[1:], at([(tail + q, v, sg * CHISEL)])]))
            loops.append(loop)
            joints.append((fast.on, "lashed", 0.004, "spliced round it"))
        path = np.vstack([halves[0], halves[1][::-1]])
        self.gear._put(f"{name} breeching", M.concat([G.rope(path, r, 6), *loops]), "rope", at.w, joints=joints + [(f"{name} bed", "lashed", 0.004, "round its tail")])

    # ------------------------------------------------------------------------------------------ how it recoils
    def motion(self, ship, name, sg, q):
        """One gun's run in: its breeching straightens, its tackles draw out."""
        n = int(round(self.P["recoil"] / (self.P["wheel"][0] * np.radians(22.5))))

        def frames(run):
            self.gear.out = []
            return {n: m.V for n, _, m, *_ in self.parts(name, sg, q, run)}
        m = Motion("gun", f"{name[0].upper()}{name[1:]}, recoil", np.linspace(0, self.P["recoil"], n + 1), 0, " m").record(ship, frames)
        self.gear.out = []
        return m
