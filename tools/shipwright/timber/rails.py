"""Stage 9 on a ship whose side's top stands on the grid (`grid.top`): `rails.top` in her outline.

The whole side ends under a covering board `cap` thick that runs with its top, sloping or level, one length between each two
of its corners. On the castles a handrail runs `height` over it, parallel to it, on posts, one to a block. So where the side
slopes and the floor inside it goes up in steps, the board and the rail go with the side, and no floor meets them but where it
lies level with the side's top. Across the castles' ends stand level rails, open where stairs come up
(`acrossRails` in the construction: the deck, x on the grid, which side of it the deck lies, and the openings, `gaps` [from, to]).
"""
import numpy as np

from . import mesh as M
from .decks import Rails, stern_cap
from .parts import Timber, near, settle, stand


class TopRails(Rails):
    def build(self, ship):
        O, self.ship = self.O, ship
        self.R = R = O.P["rails"]["top"]
        XS, u = self.H.XS, O.under
        knots, tops = np.array([p[:2] for p in O.P["grid"]["top"]], float).T + [[XS], [-u]]
        knots = list(knots)
        self.line = lambda x: np.interp(x, knots, tops)      # the side's finished top
        self.y_stern = self.line(knots[0])
        yc = self.y_stern - R["cap"]
        xa, self.xc = stern_cap(self.H, self.T, self.side.plank)
        xc = self.xc
        zw = self.side.z(xc, self.line(xc)) + 0.02
        ship.add(Timber("stern cap", "rail", 9, M.box((xa, yc + self.bed, -zw), (xc, self.y_stern, zw)), grain=(0, 0, 1), group="rails"))
        self._under(ship, "stern cap", xa, xc, "", lambda x: yc)
        for n, t in list(ship.timbers.items()):
            if t.kind == "deck plank" and abs(t.mesh.bounds[0, 0] - xc) < 1e-6 and t.mesh.bounds[1, 1] > yc + 0.01:
                ship.join(n, "stern cap", "butt", note="its end against the stern's covering board")
        self._trim(ship, [(k, self.line(k) - R["cap"]) for k in knots[-2:]], np.array([knots, tops - R["cap"]]).T)
        self._caps(ship, [xc] + [k for k in knots if k > xc + 0.05], self.C.get("gate"))
        self.across = [dict(a, at=round(a["x"] + XS + (self.R["post"] / 2 + 0.02) * a["in"], 6)) for a in self.C.get("acrossRails", [])]
        for name in [*O.aft[:1], *O.fore[-1:]]:
            a, b = O.span(name)
            self._side_rails(ship, name, xc - 0.12 if a is None else a + XS, O.span(O.aft[-1])[1] + XS if a is None else b + XS, knots, a is None)

    def _trim(self, ship, at, line):
        """The planks' ends at the bow cut along the side's last run to the stem: only planks that reach past the run's start,
        so a level last run does not cut the higher side aft. Not where the side rises ever steeper to the stem: that run
        carried on aft would cut the side under its own top."""
        (a, p), (b, q) = at
        if (line[-3:-1, 1] > p + (q - p) / (b - a) * (line[-3:-1, 0] - a) + 1e-6).any():
            return
        n = np.array([(p - q) / (b - a), 1.0, 0.0])
        for t in ship.timbers.values():
            if t.kind in ("plank", "wale") and t.mesh.V[:, 0].max() > a + 1e-6 and (t.mesh.V @ n).max() > n @ [a, p, 0.0] + 1e-6:
                m = M.split(t.mesh, n, float(n @ [a, p, 0.0]) / float(np.linalg.norm(n)))[0]
                used, F = np.unique(m.F, return_inverse=True)
                t.mesh = M.Mesh(m.V[used], F.reshape(-1, 3))

    def _under(self, ship, cap, a, b, side, yc):
        """What ends under a covering board: the frames' heads, the planks' edges, the stern's timbers."""
        for n, t in list(ship.timbers.items()):
            if t.stage > 6 and t.kind != "port frame" or t.kind in ("beam", "knee", "clamp", "partner") or (side and n.split()[-1] in ("starboard", "port") and not n.endswith(side)):
                continue
            V = t.mesh.V[(t.mesh.V[:, 0] > a - 1e-6) & (t.mesh.V[:, 0] < b + 1e-6)]
            if len(V) < 2:
                continue
            d = V[:, 1] - yc(V[:, 0])
            m = (np.abs(d) < 0.09) & ((V[:, 2] if side == "starboard" else -V[:, 2] if side else np.inf) > 0.1)
            if m.sum() >= 2 and -0.015 < d.max() < 0.09 and np.ptp(V[m, 0]) > 0.02:
                ship.join(cap, n, "fay", gap=0.006, note="the covering board on its head")

    def _caps(self, ship, knots, gate):
        way = []
        if gate:                                             # the boards stop at the gate
            xg = gate["cell"] + 0.5 + self.H.XS
            way = [xg - gate["wide"] / 2, xg + gate["wide"] / 2]
            knots = sorted([*knots, *way])
        flip = lambda Q, sg: Q if sg > 0 else Q[::-1] * [1, 1, -1]
        for side, sg in (("starboard", 1), ("port", -1)):
            last = "stern cap"
            for i, (a, b) in enumerate(((a, b) for a, b in zip(knots[:-1], knots[1:]) if [a, b] != way), 1):
                rings = [self._cap_ring(x, self.line(x), 0.025, 0.03) for x in np.linspace(a, b, int((b - a) / 0.05) + 2)]
                rings = [q for q in rings if q[1, 2] > q[0, 2] + 0.03]
                if len(rings) < 2:
                    break
                for q in rings:
                    q[3:, 1] = self._cap_top(q[0, 0])
                nm = f"cap {i} {side}"
                ship.add(Timber(nm, "rail", 9, M.loft([flip(q, sg) for q in rings]), grain=(1, 0, 0), group="rails"))
                if a not in way[1:]:
                    ship.join(nm, last, "butt", note="end to end at the side's corner")
                self._under(ship, nm, a, float(rings[-1][0, 0]), side, lambda x: self.line(x) - self.R["cap"])
                last = nm
        settle(ship, [n for n in ship.timbers if n.startswith("cap ")])

    def _cap_top(self, x):
        """The covering board's top: the side's line, and at the stern up against the board there, which lies level."""
        e, y = self.xc + 0.3, self.line(x)
        return y if x >= e else max(y, float(np.interp(x, [self.xc, e], [self.y_stern - 0.02, self.line(e)])))

    def _side_rails(self, ship, name, a, b, knots, stern):
        R = self.R
        (rw, rh), h, d = R["rail"], R["post"] / 2, R["mid"]
        foot = lambda x: self.y_stern if x < self.xc else self._cap_top(x)
        top = lambda x: self.line(x) + R["height"]
        zc = lambda x: self.side.head(x, self.line(x))                       # over the frames' heads
        own = [c for c in self.across if c["on"] in (self.O.aft if name in self.O.aft else [name])]
        ends = [round(a + h + 0.02, 6)] + [c["at"] for c in own]
        posts = sorted({*ends, *(x for x in np.arange(np.floor(a) + 0.5, b) if x > a and min(abs(x - e) for e in ends) > 0.4)})
        runs = [a] + [k for k in knots if a + 0.05 < k < b - 0.05] + [b]
        mid = lambda x: foot(x) + 0.5 * (top(x) - rh - foot(x) + d)

        fan = lambda x, p, q: min(float(np.hypot(1.0, (zc(min(x + 0.02, q)) - zc(max(x - 0.02, p))) / 0.04)), 1.4)         # square across its run
        inner = lambda x: min(zc(e) - rw / 2 * fan(e, a, b) for e in np.clip([x - rw / 2, x, x + rw / 2], a, b))             # the handrail's inner edge

        def bar(p, q, w, y0, y1, sg):
            rings = []
            for x in sorted({*np.linspace(p, q, int((q - p) / 0.25) + 2), *(k for k in knots if p < k < q)}):
                f = fan(x, p, q)
                z0, z1 = sorted((sg * (zc(x) - w / 2 * f), sg * (zc(x) + w / 2 * f)))
                rings.append(np.array([[x, y0(x), z0], [x, y0(x), z1], [x, y1(x), z1], [x, y1(x), z0]]))
            return M.loft(rings)
        for side, sg in (("starboard", 1), ("port", -1)):
            rails, names = [], []
            for i, (p, q) in enumerate(zip(runs[:-1], runs[1:]), 1):
                nm = f"{name} handrail {i} {side}"
                ship.add(Timber(nm, "rail", 9, bar(p, q, rw, lambda x: top(x) - rh, top, sg), grain=(1, 0, 0), group="rails"))
                if rails:
                    ship.join(nm, rails[-1][0], "butt", note="end to end at the side's corner")
                rails.append((nm, p, q))
            for k, x in enumerate(posts, 1):
                nm, z = f"{name} rail post {k} {side}", sg * zc(x)
                xs = sorted({x - h, x + h, *(e for e in (*knots, self.xc, self.xc - 1e-4, self.xc + 0.3) if x - h < e < x + h)})
                ship.add(Timber(nm, "rail", 9, M.loft([np.array([[e, foot(e), z - h], [e, foot(e), z + h], [e, top(e) - rh, z + h], [e, top(e) - rh, z - h]])
                                                       for e in xs]), grain=(0, 1, 0), group="rails"))
                names.append(nm)
                for r, p, q in rails:
                    if min(q, x + h) - max(p, x - h) > 0.01:
                        ship.join(nm, r, "tenon", note="its head in the handrail")
                for c, t in list(ship.timbers.items()):
                    q = t.mesh.bounds
                    if (c == "stern cap" or (c.startswith("cap ") and c.endswith(side))) and min(q[1, 0], x + h) - max(q[0, 0], x - h) > 0.01:
                        ship.join(nm, c, "tenon", note="its heel on the covering board")
                for c, _ in near(ship, nm, ("deck plank",), 1e-3):
                    ship.join(nm, c, "butt", note="the deck's outermost board against it")
            for k, (p, q) in enumerate(zip(posts[:-1], posts[1:]), 1):
                nm = f"{name} middle rail {k} {side}"
                ship.add(Timber(nm, "rail", 9, bar(p + h, q - h, d, lambda x: mid(x) - d, mid, sg), grain=(1, 0, 0), group="rails"))
                for e in names[k - 1:k + 1]:
                    ship.join(nm, e, "tenon", note="let in between the posts")
            settle(ship, names)
        corner = lambda x: f"{name} rail post {posts.index(x) + 1}"
        rail_at = lambda x: next(f"{name} handrail {i}" for i, (p, q) in enumerate(zip(runs[:-1], runs[1:]), 1) if p <= x <= q)
        if stern:
            x = posts[0]
            self._across(ship, "stern", x, self.y_stern, top(x), (zc(x), inner(x)), [], corner(x), rail_at(x), mid(x))
        for c in own:
            x = c["at"]
            y = self.O.floor(c["on"], x - self.H.XS) - self.O.under
            self._across(ship, f"{c['on']} {c['name']}", x, y, top(x), (zc(x), inner(x)), c.get("gaps", []), corner(x), rail_at(x), mid(x))

    def _across(self, ship, name, x, y0, y1, z, gaps, corner, side_rail, ym):
        """A level rail across her at x from one side's post to the other's, with openings `gaps`."""
        (rw, rh), h, d = self.R["rail"], self.R["post"] / 2, self.R["mid"]
        z, end = z[0], z[1] - 0.01
        ends = [-z, *(e for a, b in sorted(gaps) for e in (a - h, b + h)), z]
        parts = [(f" part {i + 1}" if gaps else "", a, b) for i, (a, b) in enumerate(zip(ends[::2], ends[1::2]))]
        for tag, a, b in parts:
            lo, hi = (-end if a == -z else a - h), (end if b == z else b + h)
            rail = f"{name} handrail{tag}"
            ship.add(Timber(rail, "rail", 9, M.box((x - rw / 2, y1 - rh, lo), (x + rw / 2, y1, hi)), grain=(0, 0, 1), group="rails"))
            zs = np.linspace(a, b, self.R.get("bays", {}).get(name, max(1, int(round(b - a)))) + 1)
            names = []
            for i, zp in enumerate(zs):
                if abs(zp) == z:
                    side = "starboard" if zp > 0 else "port"
                    names.append(f"{corner} {side}")
                    ship.join(rail, f"{side_rail} {side}", "butt", gap=0.012, note="let into the side's handrail")
                    continue
                nm = f"{name} post{tag} {i}"
                ship.add(Timber(nm, "rail", 9, M.box((x - h, y0, zp - h), (x + h, y1 - rh, zp + h)), grain=(0, 1, 0), group="rails"))
                ship.join(nm, rail, "tenon", note="its head in the handrail")
                stand(ship, nm, y0, "tenon", "its heel in the deck")
                names.append(nm)
            for i, (p, q) in enumerate(zip(zs[:-1], zs[1:]), 1):
                nm = f"{name} middle rail{tag} {i}"
                ship.add(Timber(nm, "rail", 9, M.box((x - d / 2, ym - d, p + h), (x + d / 2, ym, q - h)), grain=(0, 0, 1), group="rails"))
                for e in names[i - 1:i + 1]:
                    ship.join(nm, e, "tenon", note="let in between the posts")
