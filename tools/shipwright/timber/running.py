"""Stage 15: the running rigging and the sails (`running` in rig.json), as they stand for any wind.

How a yard is held (Palacio 1587; Red Bay 24M, Parks Canada 2007 IV): two ties go from its slings up over a sheave on each side of
the masthead and down abaft the mast to the ramshead, a block whose halyard runs to a knight on deck; a parrel of ribs and trucks
holds it to the mast; braces turn it, lifts carry its ends. A sail is laced to it by robands; its clews are held by sheets aft and
tacks forward (a topsail's by sheets to the lower yard's ends), bowlines pull its weather edge forward.

All of it is worked out from one `state`: the wind's angle off the bow (from starboard positive), and each yard's brace. `build`
puts the ship's parts as they stand with the wind right aft; `motions.py` asks for the same parts at other winds. A yard turns about its
mast and may be eased off it by the parrel's `slack`; how far it goes round is where it meets the lee shrouds or the stay.
"""
import copy
import functools

import numpy as np

from . import gear as G
from . import mesh as M
from .fastenings import Bight, Cleat, Hitch, Ring, eyebolt
from .gear import SKIN, Place, unit
from .parts import Timber, near, settle, stand
from .motions import Motion, turn
from .parallel import spread
from .performance import rest
from .sails import THICK, Cloth
from .tops import Top

UP = np.array([0.0, 1.0, 0.0])
SIDE = (("starboard", 1), ("port", -1))


class Block:
    """A block to be rove, hung from what `holds` it (fastenings.py) by a strop `by` long."""

    def __init__(self, hold, size, by=0.1):
        self.hold, self.size, self.by = hold, size, max(by, 0.06)
        self.hang = np.asarray(hold.at, float)

    @staticmethod
    def strop(at, size, r, by, wide=0.0):
        """Round a block lengthwise over its cheeks, its two parts together up to `by` over it (`wide`: to a flat end for two ropes)."""
        h, t, off, e = size[0] / 2, size[2] / 2, r + SKIN, max(1.1 * r, wide / 2)
        P = [(-h - by, e), (-h - off, t + off), (h + off, t + off), (h + off, -t - off), (-h - off, -t - off), (-h - by, -e)]
        return G.grommet(at([(u, 0, w) for u, w in P]), r, 6)


class Cheek:
    """A block bolted flat to a spar: its `place` is its middle, up the block, along the spar."""

    def __init__(self, on, place, size):
        self.on_, self.place, self.size, self.hang = on, place, size, place.o


class Running:
    def __init__(self, rig, rigging, O, offset, trim):
        self.R, self.Rg, self.O, self.o, self.trim = rig, rigging, O, np.asarray(offset, float), trim
        self.P = rig.P.get("running")
        self.yards = [n for n in rig.sails if n in (self.P or {}).get("sails", {})]
        self.limits = {}

    # ------------------------------------------------------------------------------------------ the yards
    @staticmethod
    def _pivot(S):
        """What a yard swings about: its mast; or, slung under the bowsprit, square to that in its upright plane."""
        return S.dir if abs(S.dir[1]) > 0.8 else unit(UP - (UP @ S.dir) * S.dir)

    def pose(self, name, brace):
        """A yard's turn and shift: (R, t) from where it stands square."""
        S, yard = self.R.spars[self.R.yards[f"{name} yard"]], self.R.spars[f"{name} yard"]
        c = 0.5 * (yard.a + yard.b) if abs(yard.dir[2]) > 0.9 else yard.a + self.R.P["sails"][name].get("hang", 0.5) * (yard.b - yard.a)
        p = S.a + ((c - S.a) @ S.dir) * S.dir
        R = turn(self._pivot(S), -brace)
        out = unit((c - p) * [1, 0, 1]) if abs(S.dir[1]) > 0.8 else np.zeros(3)
        return R, p - R @ p + self.slack(name, abs(brace)) * (R @ out)

    @functools.cached_property
    def standing(self):
        """The standing rigging's straight parts: (from, along, half thickness), a row each."""
        a, b, r = zip(*self.Rg.segments())
        return np.array(a), np.array(b) - np.array(a), np.array(r, float)

    def _room(self, name, brace, slack):
        """The least space between the yard and the standing rigging round it."""
        S, yard = self.R.spars[self.R.yards[f"{name} yard"]], self.R.spars[f"{name} yard"]
        c = 0.5 * (yard.a + yard.b)
        p = S.a + ((c - S.a) @ S.dir) * S.dir
        R, t = turn(self._pivot(S), -brace), np.linspace(0, 1, 121)
        P = p + (yard.a + t[:, None] * (yard.b - yard.a) - p) @ R.T + slack * (R @ unit((c - p) * [1, 0, 1]))
        a, d, rr = self.standing
        q = P[None] - a[:, None]                             # every point of the yard from every rope's start
        k = np.clip((q @ d[:, :, None])[..., 0] / (d * d).sum(1)[:, None], 0, 1)
        q -= k[..., None] * d[:, None]
        return float((np.sqrt((q * q).sum(2)) - np.interp(t, yard.t, yard.r) - rr[:, None]).min())

    def _limit(self, name):
        """By whole degrees: how far the parrel must be eased for the yard to clear the rigging; it ends where no slack is enough."""
        if name not in self.limits:
            out = [0.0]
            if self.R.P["sails"][name].get("cut") != "lateen":
                for d in range(1, 76):
                    free = [e for e in np.arange(out[-1], self.P["slack"] + 1e-9, 0.025) if min(self._room(name, d, e), self._room(name, -d, e)) > 0.03]
                    if not free:
                        break
                    out.append(float(free[0]))
            self.limits[name] = np.array(out)
        return self.limits[name]

    def slack(self, name, brace):
        s = self._limit(name)
        return float(np.interp(brace, np.arange(len(s)), s))

    def limit(self, name):
        """The farthest a yard braces round, degrees from square; a lateen's yard from her middle line."""
        q = self.R.P["sails"][name]
        return float(q["swing"]) if q.get("cut") == "lateen" else float(len(self._limit(name)) - 1)

    def state(self, wind):
        return {"wind": wind, **self.trim(wind, {n: self.limit(n) for n in self.yards})}

    # ------------------------------------------------------------------------------------------ everything, for a state
    def parts(self, state):
        """[(name, kind, mesh, grain, material, joints)], and the yards' poses."""
        self.out, self.st = [], state
        self.poses = {n: self.pose(n, state["brace"][n]) for n in self.yards}
        self.cloth, self.bolt, self.rings = {}, {}, {}       # each sail's cloth; its bolt-rope (path, radius, its meshes); its cringles
        for n in self.yards:
            self.cloth[n] = (self._lateen if self.R.P["sails"][n].get("cut") == "lateen" else self._square)(n)
        for n in self.yards:
            (self._lateen_gear if self.R.P["sails"][n].get("cut") == "lateen" else self._square_gear)(n, self.P["sails"][n])
            self._put(f"{n} bolt-rope", M.concat(self.bolt[n][2]), joints=[(f"{n} sail", "lashed", 0.004, "sewn to its edge")])
        return self.out

    def build(self, ship):
        if not self.P:
            return
        self.ship, self.belays, self.stood = ship, {}, {}
        parts = self.parts(rest({n: self.R.P["sails"][n].get("cut") for n in self.yards}))
        for name, kind, m, grain, material, _ in parts:
            ship.add(Timber(name, kind, 16 if kind == "sail" else 15, M.Mesh(m.V - self.o, m.F), grain=grain, group="sails" if kind == "sail" else "running", material=material))
        for name, *_, joints in parts:
            for j in joints:
                ship.join(name, *j)
        for nm, at in self.belays.items():
            self._cleat(nm, at)
        for n, q in self.P["sails"].items():
            if "knight" in q:
                self.stood[f"{n} knight"] = self.O.floor(q["knight"]["deck"], q["knight"]["x"]), "butt", "through the deck to the beam (tenon not cut)"
        for n, (y, kind, note) in self.stood.items():
            stand(ship, n, y - self.o[1], kind, note)

    def frame(self, wind):
        out = {n: m.V for n, _, m, *_ in self.parts(self.state(wind))}
        for n in self.yards:
            R, t = self.poses[n]
            out[f"{n} yard"] = self.spars[n] @ R.T + t
        return out

    def motion(self, ship):
        """The whole rig as the wind goes round her, trimmed for each."""
        alone, winds = copy.copy(self), range(-165, 181, 15)
        alone.ship, alone.Rg = None, copy.copy(self.Rg)      # each core gets the rig without the ship
        alone.Rg.ship, alone.spars = None, {n: ship.timbers[f"{n} yard"].mesh.V for n in self.yards}
        frames = dict(zip(winds, spread(alone, "frame", [(w,) for w in winds]))).get
        return Motion("wind", "Wind off the bow", winds, 180, "°").record(ship, frames)

    def _put(self, name, m, kind="rope", grain=(0, 1, 0), material="hemp", joints=()):
        self.out.append((name, kind, G.right(m), grain, material, joints))
        return name

    # ------------------------------------------------------------------------------------------ ropes and blocks
    def _reeve(self, name, seq, r, sag=0.0, belay=None):
        """A rope through points and blocks, each drawn with its strop. It begins at what holds it (fastenings.py), and ends at another or on
        a cleat (`belay`, a place). `sag`: how far its longest part hangs."""
        ends, tail = {}, []
        if belay is not None:
            before = seq[-1].hang if isinstance(seq[-1], (Block, Cheek)) else seq[-1].at if hasattr(seq[-1], "on") else seq[-1]
            if (before - belay.o) @ belay.w < 0:             # it comes to the cleat's side that it arrives at
                belay = Place(belay.o, -belay.u, belay.v)
            way, eight = Cleat.belay(belay, r)
            seq, tail, self.belays[name] = [*seq, *way], [eight], belay
        turns = {i: q for i, q in enumerate(seq) if isinstance(q, (Block, Cheek))}
        held = {i: q for i, q in enumerate(seq) if hasattr(q, "on")}
        mid = [np.asarray(q.hang if i in turns else q.at if i in held else q, float) for i, q in enumerate(seq)]
        come, go = [None, *mid[:-1]], [*mid[1:], None]       # what each block sees its rope come from and go to
        ways = {}
        for _ in range(8):                                   # a block lies in the plane of its rope's two parts, which end on the next one's sheave
            for i, q in held.items():
                to = i + 1 if i == 0 else i - 1
                to = ways[to][1][0 if i == 0 else -1] if to in ways else mid[to]
                ends[i] = q.take(to - mid[i], r)
                for k, side in ((i + 1, come), (i - 1, go)):
                    if 0 <= k < len(seq):
                        side[k] = ends[i][1]
            for i, q in turns.items():
                long, wide, _ = q.size
                if isinstance(q, Cheek):
                    at = q.place
                else:
                    at = self._hang(q, come[i], go[i], r)
                R, c, e = G.groove(0.4 * wide, r), at.move(u=long * 0.03).o, []
                for d in (come[i] - c, go[i] - c):
                    x, y = d @ at.u, d @ at.v
                    e.append((np.arctan2(y, x) + np.sign(y if abs(y) > 1e-9 else 1) * np.arccos(min(R / np.hypot(x, y), 1.0))) % (2 * np.pi))
                s = np.linspace(*e, 7)                       # round the sheave's side that is towards the strop
                k = np.r_[1.0, np.full(5, 1 / np.cos((s[1] - s[0]) / 2)), 1.0] * R
                ways[i] = at, c + (k * np.cos(s))[:, None] * at.u + (k * np.sin(s))[:, None] * at.v
            for i in turns:
                if i - 1 in turns:
                    come[i] = ways[i - 1][1][-1]
                if i + 1 in turns:
                    go[i] = ways[i + 1][1][0]
        path, joints = [], []
        for i in range(len(seq)):
            if i in held:
                path.append(ends[i][1])
                tail.append(ends[i][0])
                joints.append((held[i].on, "lashed", 0.004, held[i].note))
                continue
            if i not in turns:
                path.append(mid[i])
                continue
            (at, way), q = ways[i], turns[i]
            path += list(way)
            wood, sheave = G.shell(at, *q.size, r)
            nm = f"{name} block{'' if len(turns) == 1 else f' {list(turns).index(i) + 1}'}"
            self._put(nm, wood, "block", at.u, "oak", [])
            self._put(f"{nm} sheave", sheave, "block", at.u, "oak", [(nm, "hinge", 0.004, "turns on its pin (not drawn)")])
            if isinstance(q, Cheek):
                joints.append((f"{nm} sheave", "lashed", 0.004, "rove through it"))
                self.out[-2][5].append((q.on_, "fay", 0.004, "bolted to the spar's side"))
                continue
            turns_ = q.hold.outside(at.u, 0.9 * r)[0]
            self._put(f"{nm} strop", M.concat([q.strop(at, q.size, 0.9 * r, q.by), turns_]), "rope", at.u, joints=[(nm, "lashed", 0.004, "round it"), (q.hold.on, "lashed", 0.004, q.hold.note)])
            joints.append((f"{nm} sheave", "lashed", 0.004, "rove through it"))
        path = np.array(path)
        k = int(np.argmax(np.linalg.norm(np.diff(path, axis=0), axis=1)))
        t = np.linspace(0, 1, 7)[:, None]
        run = path[k] + t * (path[k + 1] - path[k]) - 4 * sag * t * (1 - t) * UP
        path = np.vstack([path[:k], run, path[k + 2:]])
        self._put(name, M.concat([G.rope(path, r, 6), *tail]), "rope", path[-1] - path[0], joints=joints)

    @staticmethod
    def _hang(q, come, go, r):
        """A block's place between its rope's two parts: down it, then across its face."""
        a, b = unit(come - q.hang), unit(go - q.hang)
        q.hang = q.hold.outside(a + b + 1e-6, 0.9 * r)[1]
        by = q.by + q.size[0] / 2
        o = q.hang + unit(a + b + 1e-6) * by
        w = np.cross(unit(come - o), unit(go - o))
        w = unit(w) if np.linalg.norm(w) > 1e-3 else unit(np.cross(o - q.hang, [0.3, 0.2, 1.0]))
        u = unit(o - q.hang - ((o - q.hang) @ w) * w)
        return Place(q.hang + u * by, u, np.cross(w, u))

    def _lead(self, q, sg, r, slot=0.5):
        """What a rope of radius r is led to: a ring on a side's rail at x, or turns round a spar or a stay; each rope there has its own slot."""
        if "rail" in q:
            return self._ring(q["rail"], sg, r)
        slot = sg * slot * 14 * r
        if "spar" in q:
            S = self.R.spars[q["spar"]]
            t = q["share"] if "share" in q else (q["y"] - S.a[1]) / (S.b[1] - S.a[1])
            return Hitch(q["spar"], S.a + t * (S.b - S.a), S.dir, S.radius(t), slot)
        line, thick = self.Rg.ropes[f"{q['stay']} stay"]
        return Hitch(f"{q['stay']} stay", line.at(q["share"] * line.length), line.d, thick / np.cos(np.pi / 6), slot)

    def _ring(self, x, sg, r):
        """An eyebolt on the rail at x; ropes led to one place share it."""
        nm = f"eyebolt {'starboard' if sg > 0 else 'port'} {x:.1f}"
        if nm not in self.rings:
            at, on = self._rail(x, sg)
            self.rings[nm], m = eyebolt(nm, at.move(v=G.SKIN), r)
            self._put(nm, m, "iron", at.u, "iron", [(on, "fay", 0.002, "its shank through the rail, clenched")])
        return self.rings[nm]

    def _rail(self, x, sg):
        """(a place on the middle of the rail's top at x: along it, up from it, outboard; the rail's name): the handrail's where there is one,
        else the covering board's."""
        if not hasattr(self, "rails"):
            self.rails = [(n[:-len("starboard")], t.mesh.V + self.o, t.mesh.F) for n, t in self.ship.timbers.items() if t.kind == "rail" and n.endswith("starboard") and ("handrail" in n or n.startswith("cap ")) and np.ptp(t.mesh.V[:, 0]) > 0.5]

        def top(V, F, x):
            """The section's highest level at x, and its middle there."""
            E = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
            a, b = V[E[:, 0]], V[E[:, 1]]
            k = (a[:, 0] - x) * (b[:, 0] - x) < 0
            a, b = a[k], b[k]
            p = a + ((x - a[:, 0]) / (b[:, 0] - a[:, 0]))[:, None] * (b - a)
            z = p[p[:, 1] > p[:, 1].max() - 1e-4, 2]
            return np.array([x, p[:, 1].max(), 0.5 * (z.min() + z.max())])
        near_ = [(float(np.clip(x, V[:, 0].min() + 0.2, V[:, 0].max() - 0.2)) + 1e-5, n, V, F) for n, V, F in self.rails]         # off the rails' ends
        least = min(abs(q[0] - x) for q in near_)
        x, n, V, F = max((q for q in near_ if abs(q[0] - x) < least + 0.01), key=lambda q: top(*q[2:], q[0])[1])
        flip, (a, b, c) = [1, 1, sg], (top(V, F, x + e) for e in (-0.09, 0.0, 0.09))
        along = unit((c - a) * flip)
        return Place(b * flip, sg * along, np.cross([0, 0, sg], along * sg)), n + ("starboard" if sg > 0 else "port")

    def _rail_cleat(self, q, sg):
        return self._rail(q["belay"] if "belay" in q else q["rail"], sg)[0]

    def _mast_cleat(self, name, up, sg, face):
        """A cleat's place on the side of a mast, `up` over its deck, on its flat `face` sixteenths of a turn from ahead."""
        mast = self.R.yards[f"{name} yard"].split()[0]
        S = self.R.spars[f"{mast} mast"]
        floor = max(self.O.floor(d, S.a[0]) for d, ops in self.R.openings().items() if any(o["spar"] == f"{mast} mast" for o in ops))
        c, r = S.at(floor + up)
        f = np.radians(22.5 * (face + 0.5))
        out = np.array([np.cos(f), 0, sg * np.sin(f)])
        return Place(c + r * np.cos(np.pi / 16) * out, S.dir, out)

    def _cleat(self, name, at):
        """The cleat itself, nailed on, with the rope that comes to it."""
        ship, nm = self.ship, f"{name} cleat"
        ship.add(Timber(nm, "cleat", 15, G.right(Cleat.mesh(Place(at.o - self.o, at.u, at.v))), grain=at.u, group="running"))
        for n, _ in near(ship, nm, ("rail", "mast"), 0.012):
            ship.join(nm, n, "fay", gap=0.003, note="nailed on")
        settle(ship, [nm])
        ship.join(name, nm, "lashed", gap=0.004, note="made fast on it")

    # ------------------------------------------------------------------------------------------ sails
    def _behind(self, name):
        """What stands abaft a square sail: its mast, the shrouds and backstays, and a top under it."""
        on = self.R.yards[f"{name} yard"]
        mast = on.split()[0]
        out = [(S.a, S.b, float(S.r.max())) for n, S in self.R.spars.items() if n in (f"{mast} mast", f"{mast} topmast")]
        out += [(q.a, q.b, r) for n, (q, r) in self.Rg.ropes.items() if n.startswith(mast + " ") and "stay " not in n + " " or n.startswith(f"{mast} backstay")]
        if on.endswith("topmast"):
            T, P = Top(self.R, mast), self.R.P["tops"]
            for y, d in ((T.floor + P["high"] - 0.03, T.inner(T.side) + P["stave"][1]), (T.seat, T.inner(T.seat) + P["stave"][1])):
                q = [np.array([x, y, z]) for x, z in T.octagon(d)]
                out += [(a, b, 0.05) for a, b in zip(q, q[1:] + q[:1])]
        return out

    def _ahead(self, name):
        mast = self.R.yards[f"{name} yard"]
        key = f"{mast} stay" if mast.endswith("topmast") else f"{mast.split()[0]} stay"
        return [(q.a, q.b, r + 0.03) for n, (q, r) in self.Rg.ropes.items() if n == key]

    def _square(self, name):
        yard, s, q = self.R.spars[f"{name} yard"], self.R.sails[name], self.R.P["sails"][name]
        (R, t), c, (w0, w1) = self.poses[name], 0.5 * (yard.a + yard.b), s["width"]
        put = lambda p: (R @ p.T).T + t
        k = np.linspace(-1, 1, 17)
        r = np.interp(0.5 + 0.5 * k * w0 / yard.length, yard.t, yard.r)
        head = put(np.column_stack([np.full(17, c[0]), c[1] - r - 0.08, 0.5 * w0 * k]))
        over = self.P["sails"][name].get("sheetOn")
        drop, easy = c[1] - s["foot"], 0.0
        if over:                                             # its clews over the lower yard's arms
            low = self.R.spars[f"{over} yard"]
            R1, t1 = self.poses[over]
            clew = np.array([R1 @ [low.a[0] + 0.05, s["foot"], 0.5 * w1 * e] + t1 for e in (-1, 1)])
        else:
            easy = 0.1 * drop * (1 - abs(self.st["brace"][name]) / max(self.limit(name), 1))
            clew = put(np.array([[c[0], s["foot"], 0.5 * w1 * e] for e in (-1, 1)]))
        f = 0.5 * (1 + k)[:, None]
        foot = clew[0] + f * (clew[1] - clew[0]) + (s["arch"] * (1 - k ** 2))[:, None] * UP
        d = np.linspace(0, 1, 12)[:, None, None]
        P = (1 - d) * head + d * foot
        chord = unit(head[-1] - head[0]) + unit(clew[1] - clew[0])
        N = np.cross(UP, chord)
        N = N if N @ (R @ [1.0, 0, 0]) > 0 else -N
        fixed = np.zeros(P.shape[:2], bool)
        fixed[0], fixed[-1, [0, -1]] = True, True
        held = np.zeros(P.shape[:2])
        held[-1, [0, -1]] = easy
        return Cloth(P, N, fixed, held).blow(self.st["fill"][name] * 0.13 * w0, self._behind(name), self._ahead(name))

    def _lateen(self, name):
        yard, (R, t) = self.R.spars[f"{name} yard"], self.poses[name]
        share = 0.5 * (1 - self.R.P["yards"]["sailShare"])
        k = np.linspace(share, 1 - share, 15)
        r = np.interp(k, yard.t, yard.r)[:, None]
        down = unit(np.cross(yard.dir, [0, 0, 1.0]))
        down = down if down[1] < 0 else -down
        head = yard.a + k[:, None] * (yard.b - yard.a) + (r + 0.08) * down
        z = head[0, 2]
        clew = np.array([*self.R.sails[name]["corners"][2], z])
        d = np.linspace(0, 1, 13)[:, None, None]
        end = clew + (np.linspace(0, 1, 15)[:, None] - 0.5) * 0.12 * unit(head[-1] - head[0])
        P = (1 - d) * head + d * end
        fixed = np.zeros(P.shape[:2], bool)
        fixed[0] = fixed[-1] = True
        c = Cloth((P.reshape(-1, 3) @ R.T + t).reshape(P.shape), R @ [0, 0, 1.0], fixed)
        S = self.R.spars[self.R.yards[f"{name} yard"]]
        return c.blow(self.st["fill"][name] * 0.1 * np.linalg.norm(clew - head[0]), [(S.a, S.b, float(S.r.max()) + 0.045)])   # with its bolt-rope

    def _cringle(self, name, sg, row, r):
        """The ring worked into a sail's edge at a row of its leech on one side, -1 the clew, for ropes of radius r."""
        key = name, sg, row
        if key not in self.rings:
            (E, rb, meshes), V = self.bolt[name], self.cloth[name].V
            rows, j, i = len(V), -1 if sg > 0 else 0, -2 if sg > 0 else 1
            p = E[row % rows] if sg < 0 else E[len(E) - 1 - row % rows]
            out = unit(V[row, j] - V[row, i]) + (unit(V[-1, j] - V[-2, j]) if row == -1 else 0)
            self.rings[key] = self._worked(name, p, unit(out), self.cloth[name].N, r)
        return self.rings[key]

    def _worked(self, name, p, out, normal, r):
        k, rb = 0.012, self.bolt[name][1]
        R = 3.2 * r + k
        ring = Ring(f"{name} bolt-rope", p + (rb + R) * out, np.cross(np.cross(out, normal), out), R, k, "through the sail's cringle", out)
        self.bolt[name][2].append(ring.mesh(out))
        return ring

    def _bend(self, name, every=0.75):
        """The sail, its bolt-rope and the robands that lace it to its yard."""
        C, yard, (R, t) = self.cloth[name], self.R.spars[f"{name} yard"], self.poses[name]
        bonnet = self.P["sails"][name].get("bonnet")
        rows = len(C.V)
        cut = rows - 1 - bonnet if bonnet else rows - 1
        self._put(f"{name} sail", C.mesh(slice(0, cut + 1)), "sail", (0, 1, 0), "canvas")
        if bonnet:                                           # laced under it, taken off first when it blows
            V = C.V.copy()
            V[cut] += 0.03 * (V[cut + 1] - V[cut]) / np.linalg.norm(V[cut + 1] - V[cut], axis=1)[:, None]
            C.V, keep = V, C.V
            self._put(f"{name} bonnet", C.mesh(slice(cut, rows)), "sail", (0, 1, 0), "canvas")
            # its latchings: one line to and fro over the seam
            k, rr = np.arange(2 * V.shape[1] - 1), 0.008
            rows_ = lambda v: v / np.linalg.norm(v, axis=1)[:, None]
            along = rows_(V[cut][np.r_[1:V.shape[1], -1]] - V[cut][np.r_[0, 0:V.shape[1] - 1]])
            way = [rows_(d - (d * along).sum(1)[:, None] * along) for d in (V[cut - 1] - V[cut], V[cut + 1] - V[cut])]
            out = [np.cross(along, way[1]), np.cross(way[0], along)]
            out = [-n * np.sign(n @ C.N)[:, None] for n in out]            # each cloth's own lee side along the seam
            line = [V[cut] + by * w + (0.5 * THICK + 1.5 * rr + SKIN) * n for by, w, n in zip((0.1, 0.07), way, out[::-1])]
            line = [np.column_stack([np.interp(np.clip(k / 2, 0.25, V.shape[1] - 1.25), np.arange(V.shape[1]), q[:, i]) for i in range(3)]) for q in line]
            self._put(f"{name} latchings", G.rope(np.where((k % 2 == 0)[:, None], *line), rr, 4, C.N), joints=[(f"{name} sail", "lashed", 0.004, "through the eyelets in its foot"), (f"{name} bonnet", "lashed", 0.004, "and in the bonnet's head")])
            C.V = keep
        r = 0.02
        self.bolt[name] = C.edge(r), r, [G.rope(C.edge(r), r, 6)]
        P0, P1 = C.V[0, 0], C.V[0, -1]
        n = max(3, int(np.linalg.norm(P1 - P0) / every))
        a, b = R @ yard.a + t, R @ yard.b + t
        u, loops, rr, at_head = unit(b - a), [], 0.008, np.linspace(0, 1, C.V.shape[1])
        S = self.R.spars[self.R.yards[f"{name} yard"]]
        kept = self._kept(name)
        hung = yard.length * (self.R.P["sails"][name].get("hang", 0.5) + (-0.45 / yard.length if abs(yard.dir[2]) < 0.9 else 0))
        for share in np.linspace(0.02, 0.98, n):
            p = np.array([np.interp(share, at_head, C.V[0, :, i]) for i in range(3)])
            s = (p - a) @ u
            if S.kind == "mast" and abs(s - hung) < (S.at(p[1])[1] + 0.2 if abs(yard.dir[2]) > 0.9 else 0.15):
                continue                                     # the slings are there
            z = s - 0.5 * yard.length
            for k in kept:
                if abs(abs(z) - k) < 0.11:                   # beside another rope's turns
                    s += np.copysign(0.11, abs(z) - k or 1.0) * np.sign(z) + (np.sign(z) * k - z)
                    p = p + (s - 0.5 * yard.length - z) * u
                    break
            o, rad = a + s * u, yard.radius(s / yard.length) + rr + SKIN
            at = Place(o, unit(o - p - ((o - p) @ u) * u), u)    # u away from the sail, w square to both
            g = 0.5 * THICK + rr + SKIN
            f = np.linspace(-1, 1, 9) * (np.pi - np.arccos(min(rad / np.linalg.norm(p - o), 1.0)))
            rad /= np.cos(f[1] / 2 - f[0] / 2)
            arc = np.column_stack([rad * np.cos(f), 0 * f, rad * np.sin(f)])
            hang = unit([np.interp(share, at_head, C.V[1, :, i] - C.V[0, :, i]) for i in range(3)])
            n_ = unit(np.cross(u, hang)) * np.sign(np.cross(u, hang) @ at.w)
            leg = lambda sg: np.array([p + 0.05 * hang + sg * g * n_, p - 0.005 * hang + sg * g * n_])
            loops.append(G.rope(np.vstack([leg(-1), at(arc), leg(1)[::-1]]), rr, 4, u))
        self._put(f"{name} robands", M.concat(loops), joints=[(f"{name} yard", "lashed", 0.005, "over the yard"), (f"{name} sail", "lashed", 0.004, "through the sail's head")])

    def _kept(self, name):
        """How far from a yard's middle the turns of its other gear lie."""
        q, half = self.P["sails"][name], 0.5 * self.R.spars[f"{name} yard"].length
        out = [half - 0.12] + [half - 0.3] * ("lift" in q) + ([q["clewline"]] if "clewline" in q else [])
        return out + [z for n, o in self.P["sails"].items() if o.get("sheetOn") == name for z in (0.9,)]

    # ------------------------------------------------------------------------------------------ what holds a yard
    def _calces(self, name, S, y, sides, size, r):
        """Cheeks on the masthead with a sheave for each tie, beside it; a single tie's is before it and runs athwart, from the yard's side
        of the mast to the other. Gives the ties' middles over them."""
        (c, rm), out = S.at(y), {}
        long, wide, thick = size
        on = self.R.yards[f"{name} yard"]
        for side, sg in sides:
            out_ = S.at(y - 0.5 * long)[1] + SKIN + thick / 2
            at = Place(c + [0.09, 0, sg * out_], -S.dir, (1, 0, 0)) if len(sides) > 1 else Place(c + [out_, 0, 0], -S.dir, (0, 0, 1))
            wood, sheave = G.shell(at, long, wide, thick, r)
            nm = f"{name} tie sheave {side}"
            self._put(nm, wood, "block", S.dir, "oak", [(on, "fay", 0.004, "bolted to the masthead")])
            self._put(f"{nm} wheel", sheave, "block", S.dir, "oak", [(nm, "hinge", 0.004, "turns on its pin (not drawn)")])
            out[sg] = at.move(u=long * 0.03)
        return out

    def _ties(self, name, ram, sides=SIDE):
        """From their turns round the yard (its slings) up over the sheaves and down abaft the mast to what holds them at the ramshead, `ram`."""
        P, yard, (R, t) = self.P, self.R.spars[f"{name} yard"], self.poses[name]
        S, r = self.R.spars[self.R.yards[f"{name} yard"]], self._tie(name)
        size = np.array(P["sheaves"]) * ([0.8, 0.8, 1.0] if r < P["rope"]["tie"] / 2 else 1.0)
        lateen = abs(yard.dir[2]) < 0.9
        c = 0.5 * (yard.a + yard.b) if not lateen else yard.a + self.R.P["sails"][name].get("hang", 0.5) * (yard.b - yard.a)
        wheels = self._calces(name, S, c[1] + P["sails"][name]["tieOver"], sides, size, r)
        W, apart = G.groove(0.4 * size[1], r), S.at(c[1])[1] + 0.07
        for side, sg in sides:
            at = wheels[sg]
            slung = c + (sg * apart * yard.dir if not lateen else -0.45 * yard.dir * np.sign(yard.dir[1]))
            ends = [Hitch(f"{name} yard", R @ slung + t, R @ yard.dir, yard.radius((slung - yard.a) @ yard.dir / yard.length), turns=4, note="its turns round the yard, the slings"), ram(sg)]
            where = [e.at for e in ends]
            for _ in range(4):
                a = []
                for p in where:                              # (u down, v forward)
                    x, y = (p - at.o) @ at.u, (p - at.o) @ at.v
                    a.append(np.arctan2(y, x) + np.sign(y) * np.arccos(min(W / np.hypot(x, y), 1)))
                a = np.linspace(a[0], a[1] + 2 * np.pi, 7)
                k = np.r_[1.0, np.full(5, 1 / np.cos((a[1] - a[0]) / 2)), 1.0] * W
                way = at.o + (k * np.cos(a))[:, None] * at.u + (k * np.sin(a))[:, None] * at.v
                held = [e.take(way[i] - w, r) for e, w, i in zip(ends, where, (0, -1))]
                where = [h[1] for h in held]
            self._put(f"{name} tie {side}", M.concat([G.rope(np.vstack([where[0], way, where[1]]), r, 6), *(h[0] for h in held)]),
                      joints=[(f"{name} tie sheave {side} wheel", "lashed", 0.004, "over the sheave at the masthead"), *((e.on, "lashed", 0.004, e.note) for e in ends)])

    def _tie(self, name):
        return self.P["rope"]["tie"] / 2 * (0.75 if self.R.yards[f"{name} yard"].endswith("topmast") else 1.0)

    def _halyard(self, name, q):
        """The ties' end in the ramshead, and its halyard down to a knight, or to a block made fast under it."""
        S, P = self.R.spars[self.R.yards[f"{name} yard"]], self.P
        r, sides = P["rope"]["halyard"] / 2, SIDE if "knight" in q else SIDE[:1] if "one" in q else SIDE
        if "knight" in q:
            k = q["knight"]
            foot = np.array([k["x"], self.O.floor(k["deck"], k["x"]), k.get("z", 0.0)])
            wide, deep, high = P["knight"]
            low = foot + [0, high - 0.32, 0]
            top = low + [k.get("lean", 0.0), k["over"], 0]
            at = Place(low, UP, (1, 0, 0))
            R = deep / 2 + 0.005                             # the sheaves stand out of the post, so the rope runs clear of it
            s, h = G.MORTISE / 2 * r, R + 2.4 * r + 0.01
            turns = G.lashing(Place(foot + [0, high - 0.1, 0], UP, (1, 0, 0)), (deep / 2 + SKIN, wide / 2 + SKIN), r, 3)
            post = [G.box(at, u, (-deep / 2, deep / 2), (-wide / 2, wide / 2)) for u in ((0.32 - high, -h), (h, 0.3))]
            post += [G.box(at, (-h, h), (-deep / 2, deep / 2), w) for w in ((-wide / 2, -wide / 4 - s), (-wide / 4 + s, wide / 4 - s), (wide / 4 + s, wide / 2))]
            nm = f"{name} knight"
            self._put(nm, M.concat(post), "bitt", UP, "oak")
            self._put(f"{nm} sheaves", M.concat([G.sheave(Place(at.o + at.w * z, at.w, at.u), R, r) for z in (-wide / 4, wide / 4)]),
                      "bitt", UP, "oak", [(nm, "hinge", 0.006, "turn on their pin (not drawn)")])
            zs, on = (-wide / 4, wide / 4), f"{nm} sheaves"
        else:
            k = q["purchase"]
            low = np.array([k["x"], k["y"], k.get("z", 0.0)])
            top, R, zs = low + [0, k["over"], 0], 0.4 * P["block"][1], (0.0,)
            at = Place(low, UP, (1, 0, 0))
            wood, sheave = G.shell(at, *P["block"], r)
            nm = f"{name} halyard block"
            self._put(nm, wood, "block", UP, "oak")
            self._put(f"{nm} sheave", sheave, "block", UP, "oak", [(nm, "hinge", 0.006, "turns on its pin (not drawn)")])
            bolt, m = eyebolt(f"{name} halyard eyebolt", Place([low[0], k["floor"], low[2]], (1, 0, 0), UP), r)
            self._put(bolt.on, m, "iron", UP, "iron")
            if self.ship:
                self.stood[bolt.on] = k["floor"], "fay", "its shank through the floor, clenched"
            loop, eye = bolt.take(UP, 0.9 * r)
            strop = Block.strop(Place(low, UP, (1, 0, 0)), P["block"], 0.9 * r, low[1] - eye[1] - P["block"][0] / 2)
            self._put(f"{nm} strop", M.concat([strop, loop]), joints=[(nm, "lashed", 0.004, "round it"), (bolt.on, "lashed", 0.004, bolt.note)])
            on, at = f"{nm} sheave", at.move(u=P["block"][0] * 0.03)
        # the ramshead over it, its sheaves in line with the lower ones
        size = (0.42, 0.26, 2 * (zs[-1] - zs[0]) if len(zs) > 1 else P["block"][2])
        Rt = 0.4 * size[1]
        s = G.MORTISE * r
        if len(zs) > 1:                                      # the mortises' places: webs and slots share the thickness
            size = (size[0], size[1], 3 * (zs[1] - zs[0] - s) + 2 * s)
        ram = Place(top, -unit(top - low), (1, 0, 0))
        wood, sheaves = G.shell(ram, *size, r, len(zs))
        nm = f"{name} ramshead"
        self._put(nm, wood, "block", UP, "oak")
        self._put(f"{nm} sheaves", sheaves, "block", UP, "oak", [(nm, "hinge", 0.006, "turn on their pin (not drawn)")])
        c1, c0 = ram.move(u=size[0] * 0.03).o, at.o
        loops = []
        for z in zs:
            a1, a0 = np.radians(np.linspace(0, 180, 7)), np.radians(np.linspace(180, 360, 7))
            g1, g0 = (G.groove(q, r) / np.cos(np.pi / 12) for q in (Rt, R))
            e = [c1 + [g1 * np.cos(a), g1 * np.sin(a), z] for a in a1] + [c0 + [g0 * np.cos(a), g0 * np.sin(a), z] for a in a0]
            loops.append(G.grommet(np.array(e), r, 6))
        ends = [(f"{nm} sheaves", "lashed", 0.004, "rove through the ramshead"), (on, "lashed", 0.004, "and the sheaves under it")]
        if "knight" in q:
            loops.append(turns)
            ends.append((f"{name} knight", "lashed", 0.004, "made fast round its head"))
        self._put(f"{name} halyard", M.concat(loops), joints=ends)
        rt = self._tie(name)
        flat, by = (9 if len(sides) > 1 else 4.6) * rt, 0.16
        self._put(f"{nm} strop", Block.strop(ram, size, rt, by, flat), joints=[(nm, "lashed", 0.004, "round it")])
        eye = ram.move(u=-size[0] / 2 - by)
        self._ties(name, lambda sg: Bight(f"{nm} strop", eye.move(w=sg * ram.w[2] * (2.1 * rt if len(sides) > 1 else 0.0)).o, ram.w, rt, "spliced round the ramshead's strop"), sides)

    def _parrel(self, name):
        """Two ropes round the mast from the yard, with trucks that roll on it and ribs that keep the rows apart."""
        yard, (R, t) = self.R.spars[f"{name} yard"], self.poses[name]
        S = self.R.spars[self.R.yards[f"{name} yard"]]
        c = R @ (0.5 * (yard.a + yard.b)) + t
        p = S.a + ((c - S.a) @ S.dir) * S.dir
        _, rm = S.at(p[1])
        out = unit(c - p)
        at = Place(p, S.dir, out)                            # u up the mast, v to the yard, w along it
        ry, r, truck, gap = yard.radius(0.5 + (rm + 0.22) / yard.length), self.P["rope"]["parrel"] / 2, 0.046, 0.085
        Ry = ry + r + SKIN
        D, z0 = float((c - p) @ out) - np.sqrt(Ry ** 2 - gap ** 2), rm + 0.22          # on the turns that hold it to the yard
        D0 = D - self.slack(name, abs(self.st["brace"][name]))

        def touch(D, Q):
            """Where a line from (D, z0) first meets the way round the mast."""
            return np.pi / 2 - np.arcsin(Q / np.hypot(D, z0)) - np.arctan2(D, z0)
        Q = rm + truck + SKIN
        n = 2 * max(2, int(Q * (np.pi - 2 * touch(D0, Q)) / 0.2))
        for _ in range(3):
            f = touch(D, Q)
            Q = (rm + truck + SKIN) / np.cos((np.pi - 2 * f) / n / 2)
        a = np.linspace(f, np.pi - f, n + 1)
        ring = np.column_stack([-Q * np.sin(a), Q * np.cos(a)])   # (v, w), round the back
        ropes, trucks, ribs = [], [], []
        for h in (-gap, gap):
            path = np.vstack([[[h, D, z0]], np.column_stack([np.full(n + 1, h), ring]), [[h, D, -z0]]])
            ropes.append(G.rope(at(path), r, 6))
        for i in range(n):
            m, d = 0.5 * (ring[i] + ring[i + 1]), unit(ring[i + 1] - ring[i])
            q = Place(at([[0, *m]])[0], at([[0, *d]])[0] - at.o, at.u)
            step = np.linalg.norm(ring[i + 1] - ring[i])
            if i % 2:                                        # a rib: a board on edge with a hole for each rope
                o, b = [(-0.085, -0.045), (0.085, -0.045), (0.085, 0.045), (-0.085, 0.045)], 1.16 * r
                ribs += [G.pierced(Place(q.move(v=h).o, q.v, q.w), o, [(-b, -b), (b, -b), (b, b), (-b, b)], -0.015, 0.015) for h in (-gap, gap)]
            else:
                w = min(0.08, 0.7 * step) / 2
                trucks += [G.pierced(Place(q.move(v=h).o, q.v, q.w), G.circle(8, truck), G.circle(8, 1.16 * r), -w, w) for h in (-gap, gap)]
        nm = f"{name} parrel"
        on = self.R.yards[f"{name} yard"]
        at_yard = lambda z: Place(R @ (0.5 * (yard.a + yard.b) + [0, 0, z]) + t, UP, R @ [-1.0, 0, 0])
        hold = [G.grommet(G.arc(at_yard(s * z0 + k * 2.06 * r), Ry / np.cos(np.pi / 16), 0, 337.5, 16), r, 6) for s in (-1, 1) for k in (-1, 0, 1)]
        self._put(nm, M.concat(ropes + hold), joints=[(f"{name} yard", "lashed", 0.004, "made fast to the yard")])
        self._put(f"{nm} trucks", M.concat(trucks), "block", S.dir, "oak", [(nm, "lashed", 0.005, "threaded on it"), (on, "lashed", 0.004, "roll on the mast")])
        self._put(f"{nm} ribs", M.concat(ribs), "block", S.dir, "oak", [(nm, "lashed", 0.005, "threaded on it")])

    def _truss(self, name):
        """What holds a lateen's yard to its mast: turns of rope round both, that slip round the mast as the yard swings."""
        yard, (R, t) = self.R.spars[f"{name} yard"], self.poses[name]
        on = self.R.yards[f"{name} yard"]
        S, r = self.R.spars[on], self.P["rope"]["parrel"] / 2
        c = yard.a + self.R.P["sails"][name].get("hang", 0.5) * (yard.b - yard.a)
        f, rings = np.arange(0, 360, 24), []
        for k in (-1, 0, 1):
            q = c + [0, k * 2.1 * r, 0]
            q = q + ((q - c) @ UP) / yard.dir[1] * (yard.dir - UP * yard.dir[1])                  # the yard's middle at that height
            o, rm = S.at(q[1])
            d = np.column_stack([np.cos(np.radians(f)), 0 * f, np.sin(np.radians(f))])
            flat = np.linalg.norm(yard.dir[[0, 2]]) / yard.dir[1]
            far = yard.r.max() * np.hypot(d[:, 2], np.hypot(1, flat) * d[:, 0])          # the yard's slanting section, an ellipse
            reach = np.maximum((o - q) @ d.T + rm, far) + r + SKIN                           # a belt pulled tight round the two
            m = np.linalg.inv(np.stack([d[:, [0, 2]], np.roll(d, -1, 0)[:, [0, 2]]], 1)) @ np.stack([reach, np.roll(reach, -1)], 1)[..., None]
            rings.append(G.grommet(np.column_stack([q[0] + m[:, 0, 0], np.full(len(f), q[1]), q[2] + m[:, 1, 0]]) @ R.T + t, r, 6))
        self._put(f"{name} truss", M.concat(rings), joints=[(on, "lashed", 0.004, "turns round the mast"), (f"{name} yard", "lashed", 0.004, "and round its yard")])

    # ------------------------------------------------------------------------------------------ a square sail's gear
    def _square_gear(self, name, q):
        P, yard, (R, t), C = self.P, self.R.spars[f"{name} yard"], self.poses[name], self.cloth[name]
        c, half, w = 0.5 * (yard.a + yard.b), yard.length / 2, self.st["wind"]
        small = 0.8 if "sheetOn" in q else 1.0
        rope = {k: v / 2 * small for k, v in P["rope"].items()}
        size = [v * small for v in P["block"]]
        at = lambda z, dy=0.0, dx=0.0: R @ (c + [dx, dy, z]) + t
        S = self.R.spars[self.R.yards[f"{name} yard"]]
        self._bend(name)
        if S.kind == "mast":
            self._halyard(name, q)
            self._parrel(name)
        weather = np.sign(w) if 1 < abs(w) < 179 else 0      # the side the wind comes from
        arm = lambda sg, z, side=None: Hitch(f"{name} yard", at(sg * z), R @ yard.dir, yard.radius(0.5 + z / yard.length), note="turns round the yard", side=side)
        for side, sg in SIDE:
            lee, sharp = weather and sg != weather, abs(self.st["brace"][name]) / max(self.limit(name), 1)
            # the brace, double: it stands by its lead and runs through a block on the yardarm
            b, r = q["brace"], rope["brace"]
            pendant = Block(arm(sg, half - 0.12), size, b.get("pendant", 0.7))
            if "rail" in b:
                seq = [self._ring(b["rail"] + 0.5, sg, r), pendant]
            else:
                seq = [self._lead(b, sg, r, 1.5), pendant, Block(self._lead(b, sg, r), size)]
            self._reeve(f"{name} brace {side}", seq, r, belay=self._rail_cleat(b, sg))
            if "lift" in q:                                  # to a ring under the top's floor
                x, y, z = S.at(q["lift"])[0] + [-S.at(q["lift"])[1] * 0.75, 0, S.at(q["lift"])[1] + 0.45]
                nm, r = f"{name} lift eyebolt {side}", rope["lift"]
                ring, m = eyebolt(nm, Place([x, self._under_top(name, x, sg * z)[1], sg * z], (1, 0, 0), -UP), r)
                self._put(nm, m, "iron", UP, "iron", [(self._under_top(name, x, sg * z)[0], "fay", 0.002, "its shank through the top, clenched")])
                self._reeve(f"{name} lift {side}", [arm(sg, half - 0.3), ring], r)
            # the clews
            if "sheetOn" in q:
                on = q["sheetOn"]
                low, (R1, t1) = self.R.spars[f"{on} yard"], self.poses[on]
                wood, r = 0.8 * P["block"][2], rope["sheet"]
                z, zq = 0.5 * self.R.sails[name]["width"][1] - 0.1, 0.9
                cheek = Place(R1 @ (0.5 * (low.a + low.b) + [-low.radius(0.5 + z / low.length) - SKIN - wood / 2, -0.04, sg * z]) + t1, UP, R1 @ [0, 0, 1.0])
                quarter = Block(Hitch(f"{on} yard", R1 @ (0.5 * (low.a + low.b) + [0, 0, sg * zq]) + t1, R1 @ low.dir, low.radius(0.5 + zq / low.length), note="turns round the lower yard", side=R1 @ [-1.0, -1.0, 0.0]), size, 0.08)
                self._reeve(f"{name} sheet {side}", [self._cringle(name, sg, -1, r), Cheek(f"{on} yard", cheek, size), quarter], r, belay=self._mast_cleat(name, 1.5, sg, 2))
            else:
                r = max(rope["sheet"], rope["tack"])
                clew = self._cringle(name, sg, -1, r)
                fore = np.sign(np.cross(clew.normal, clew.out)[1] or 1.0) * sg           # (which way round the ring lies the foot)
                fast = self._ring(q["sheet"]["rail"] + 0.5, sg, rope["sheet"])
                self._reeve(f"{name} sheet {side}", [fast, fast.at + [0, 0.16, 0.28 * sg], Block(clew.at_side(62 * sg * fore), size, 0.12)], rope["sheet"], belay=self._rail_cleat(q["sheet"], sg), sag=0.0 if not weather or lee else 0.1 * sharp)
                if "tack" in q:
                    k, sag = q["tack"], 0.03 if sg == weather and sharp > 0.5 else q["tack"].get("sag", 0.9)
                    seq = [clew.at_side(-80 * sg * fore)] + ([] if "rail" in k else [self._lead(k, sg, rope["tack"])])
                    self._reeve(f"{name} tack {side}", seq, rope["tack"], belay=self._rail_cleat(k, sg) if "rail" in k else None, sag=sag)
            if "bowline" in q:                               # its bridle on the leech's middle
                b, nb, r = q["bowline"], f"{name} bowline {side}", rope["bowline"]
                across = sg * unit(C.V[6, -1] - C.V[6, 0])
                e1, e2 = (self._cringle(name, sg, i, r) for i in (5, 8))
                lead = self._ring(b["rail"] + 0.5, sg, r) if "rail" in b else self._lead(b, sg, r)
                mid = 0.5 * (e1.at + e2.at)
                way = unit(lead.at - mid)
                knot = mid + 0.9 * unit(way + max(0.0, 0.2 - way @ across) * across)            # clear of the sail's edge
                (m1, p1), (m2, p2) = (e.take(knot - e.at, r) for e in (e1, e2))
                self._put(f"{nb} bridle", M.concat([G.rope([p1, knot, p2], r, 6), m1, m2]), joints=[(f"{name} bolt-rope", "lashed", 0.004, "its legs to cringles on the leech")])
                start, made = Bight(f"{nb} bridle", knot, p1 - p2, 1.25 * r), "belay" in b
                self._reeve(nb, [start, Block(lead, size) if made else lead], r, belay=self._rail_cleat(b, sg) if made else None, sag=0.04 if sg == weather and sharp > 0.5 else 0.7)
            if "clewline" in q:
                self._reeve(f"{name} clewline {side}", [clew.at_side(-28 * sg * fore), Block(arm(sg, q["clewline"], R @ [-0.5, -1.0, 0.0]), size, 0.12)], rope["clewline"], belay=self._mast_cleat(name, 0.75, sg, 3), sag=0.15)

    def _under_top(self, name, x, z):
        """(what of a course's top is lowest over (x, z), its underside)."""
        if not hasattr(self, "tops"):
            self.tops = {}
        if (name, z > 0) not in self.tops:
            best = None
            for n, t in self.ship.timbers.items():
                lo, hi = t.mesh.bounds + self.o
                if n.startswith(f"{name} top ") and lo[0] - 0.02 < x < hi[0] + 0.02 and lo[2] < z < hi[2] and (best is None or lo[1] < best[1]):
                    best = n, lo[1]
            self.tops[name, z > 0] = best
        return self.tops[name, z > 0]

    def _lateen_gear(self, name, q):
        P, C, (R, t), yard = self.P, self.cloth[name], self.poses[name], self.R.spars[f"{name} yard"]
        rope, w = {k: v / 2 for k, v in P["rope"].items()}, self.st["wind"]
        self._bend(name)
        self._halyard(name, q)
        self._truss(name)
        ns, r = f"{name} sheet", rope["sheet"]
        E = self.bolt[name][0]
        k = int(np.argmin(np.linalg.norm(E - C.V[-1, 7], axis=1)))
        hook = Block(self._worked(name, E[k], unit(C.V[-1, 7] - C.V[-2, 7]), C.N, r), P["block"], 0.12)
        if "spar" in q["sheet"]:                           # double, to the boomkin's end, and in from there
            self._reeve(ns, [self._lead(q["sheet"], 1, r), hook, Block(self._lead(q["sheet"], -1, r), P["block"])], r, belay=self._rail_cleat(q["sheet"], -1))
        else:
            self._reeve(ns, [self._ring(q["sheet"]["rail"] + 0.5, 1, r), hook], r, belay=self._rail_cleat(q["sheet"], 1))
        for side, sg in SIDE:                                # its fore end is hauled to either side
            fore = Hitch(f"{name} yard", R @ (yard.a + 0.014 * yard.length * yard.dir) + t, R @ yard.dir, yard.radius(0.014), -sg * 3.3 * rope["tack"], note="turns round the yard's fore end")
            self._reeve(f"{name} tack {side}", [fore], rope["tack"], belay=self._rail_cleat(q["tack"], sg), sag=0.1)
