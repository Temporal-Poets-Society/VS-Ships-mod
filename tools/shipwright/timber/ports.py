"""Stage 7: gun ports and the gate (`ports`, `gate` in construction.json) cut through the planking and the frames behind it.

A port is `wide` and from `y[0]` to `y[1]` high in the middle of a block. The planks in its way are notched or end at it. The
frames' timbers in the block end under its sill; instead of them two posts as deep as the frames stand on it, up to the side's
top, and a lintel lies between them. Its `lid`, so thick, hangs outside from the port's upper edge, swung open.

The gate is an opening like it up through the side's top, the way on board. Its posts are deeper at the foot, so that their inner
edge is upright and the leaf shuts against them though the side leans in. Its `leaf` of boards on two battens is hung on the after
post and swung inboard, and `steps`, at heights on the grid, are nailed to the side under it.
"""
import numpy as np

from . import mesh as M
from .parts import Timber, near, settle


def box_cut(m, x0, x1, y0, y1):
    """A closed mesh less the box x0..x1, y0..y1 through its whole width: closed meshes, one to a piece left."""
    cols = M.split(m, (1, 0, 0), x0)
    parts = [cols[0], *M.split(cols[1], (1, 0, 0), x1)] if len(cols[1].F) else [cols[0]]
    cells = {}
    for i, c in enumerate(parts):
        if not len(c.F):
            continue
        lo, rest = M.split(c, (0, 1, 0), y0)
        mid, hi = M.split(rest, (0, 1, 0), y1) if len(rest.F) else (rest, rest)
        for j, p in enumerate((lo, mid, hi)):
            if len(p.F) and p.volume() > 1e-9 and (i, j) != (1, 1):
                cells[i, j] = p
    out, left = [], set(cells)
    while left:                                              # cells side by side are one piece: the faces between them go
        grp, todo = set(), [min(left)]
        while todo:
            c = todo.pop()
            if c in left:
                left.discard(c)
                grp.add(c)
                todo += [(c[0] + a, c[1] + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        V, F, n = [], [], 0
        for c in grp:
            p = cells[c]
            T = p.V[p.F]
            drop = np.zeros(len(T), bool)
            for (a, b), ax, at in (((1, 0), 0, x1 if c[0] == 1 else x0), ((-1, 0), 0, x0 if c[0] == 1 else x1),
                                   ((0, 1), 1, y0 if c[1] == 0 else y1), ((0, -1), 1, y0 if c[1] == 1 else y1)):
                if (c[0] + a, c[1] + b) in grp:
                    drop |= (np.abs(T[:, :, ax] - at) < 1e-7).all(1)
            V.append(p.V)
            F.append(p.F[~drop] + n)
            n += len(p.V)
        m = M.split_tjunctions(M.weld(M.Mesh(np.vstack(V), np.vstack(F))))
        used, F = np.unique(m.F, return_inverse=True)
        out.append(M.Mesh(m.V[used], F.reshape(-1, 3)))
    return out


class Ports:
    APART = 2e-4                                             # each port so much lower than the last: two notches in one plank not in one plane
    CLEAR = 0.002                                            # the planks end beside the lattice's columns, not on them

    def __init__(self, lat, inner, C, side=None):
        self.L, self.I, self.C, self.S = lat, inner, C, side           # side: Channels, which knows the planking's outside

    def build(self, ship):
        P = self.C.get("ports")
        if not P:
            return
        XS, u = -self.C["grid"]["offset"][0], self.C["grid"]["offset"][1]
        new = []
        top = lambda x: float(self.I.H.sheer(np.array([x]))[0])
        for i, c in enumerate(P["cells"], 1):
            y0, y1 = (y - u - i * self.APART for y in P["y"])
            a, b = c + 0.5 + XS - P["wide"] / 2, c + 0.5 + XS + P["wide"] / 2
            for side, sg in (("starboard", 1), ("port", -1)):
                new += self._port(ship, f"gun port {i}", side, sg, a, b, y0, y1, P["lining"], c + XS + 0.02, c + XS + 0.98, top)
                if "lid" in P:
                    new += self._lid(ship, f"gun port {i} lid", side, sg, a, b, y1, y1 - y0, P["lid"])
        G = self.C.get("gate")
        if G:
            a, b = (G["cell"] + 0.5 + XS + e * G["wide"] / 2 for e in (-1, 1))
            for side, sg in (("starboard", 1), ("port", -1)):
                new += self._port(ship, "gate", side, sg, a, b, G["y"] - u, None, G["lining"], G["cell"] + XS + 0.02, G["cell"] + XS + 0.98, top)
                new += self._leaf(ship, side, sg, a, b, G["y"] - u, top(a), G["leaf"])
                new += self._steps(ship, side, sg, 0.5 * (a + b), [y - u for y in G["steps"]])
        settle(ship, new)

    def _port(self, ship, name, side, sg, a, b, y0, y1, t, xa, xb, top):
        cut, end_, y1 = [], y1 is not None, 99.0 if y1 is None else y1                # no height: open to the side's top
        ga, gb = a - t, b + t
        for n, q in list(ship.timbers.items()):
            p = q.mesh.bounds
            if sg * p.sum(0)[2] < 0 or p[0, 2] * p[1, 2] < 0 or p[1, 1] < y0 or p[0, 1] > y1 or p[1, 0] < xa or p[0, 0] > xb:
                continue
            if q.kind in ("plank", "wale"):
                box = (a - self.CLEAR, b + self.CLEAR, y0, y1)
            elif q.group == "frames" or q.kind in ("top", "futtock"):
                box = (ga, gb, y0 - t, 99.0)
            else:
                continue
            if p[1, 0] <= box[0] + 1e-6 or p[0, 0] >= box[1] - 1e-6 or p[1, 1] <= box[2] + 1e-6 or p[0, 1] >= box[3] - 1e-6:
                continue
            pieces = [m for m in box_cut(q.mesh, *box) if m.volume() > 2e-5]
            held = [(j["b"] if j["a"] == n else j["a"], j) for j in ship.joints.values() if n in (j["a"], j["b"])]
            del ship.timbers[n]
            ship.joints = {k: j for k, j in ship.joints.items() if n not in k}
            stem, end = (n[:-len(side) - 1], " " + side) if n.endswith(" " + side) else (n, "")
            for k, m in enumerate(pieces):
                nm = n if k == 0 else f"{stem} over port{'' if k == 1 else ' ' + str(k)}{end}"
                while nm in ship.timbers:
                    nm = nm.replace(" over port", " over port again", 1)
                ship.add(Timber(nm, q.kind, q.stage, m, q.grain, q.group, q.material))
                cut.append(nm)
                for o, j in held:
                    q_, r_ = ship.timbers[o].mesh.bounds, m.bounds
                    if min(q_[1, 1], r_[1, 1]) - max(q_[0, 1], r_[0, 1]) > 0.015:          # more than its end's edge
                        ship.join(nm, o, j["kind"], j["gap"], j["note"])
        # the lining, between the planks' inside and the frames'
        C = [x for x in self.L.xs if ga + 1e-6 < x < gb - 1e-6]
        def piece(nm, x0, x1, ya, yb, upright=False):
            rings = []
            for x in [x0, *(x for x in C if x0 + 1e-3 < x < x1 - 1e-3), x1]:
                hs = np.linspace(ya, yb if yb is not None else top(x) - 0.004, 6)
                f = self._faces(x, hs)
                f[:, 0] = f[:, 0].min() if upright else f[:, 0]
                inn, out = [[x, h, z[0] + 0.004] for h, z in zip(hs, f)], [[x, h, z[1] - 0.004] for h, z in zip(hs, f)]
                R = np.array(inn + out[::-1])
                rings.append(R if sg > 0 else R[::-1] * [1, 1, -1])
            m = M.loft(rings)
            m = m if m.volume() > 0 else M.loft([r[::-1] for r in rings])
            ship.add(Timber(nm, "port frame", 7, m, grain=(1, 0, 0) if x1 - x0 > 2 * t else (0, 1, 0), group="ports"))
            return nm
        sill = piece(f"{name} sill {side}", ga, gb, y0 - t, y0)
        posts = [piece(f"{name} post {w} {side}", x0, x0 + t, y0, None, not end_) for w, x0 in (("aft", ga), ("fore", b))]
        own = [sill, *posts] + ([piece(f"{name} lintel {side}", a, b, y1, y1 + t)] if end_ else [])
        for p in posts:
            ship.join(p, sill, "butt", note="stands on the sill")
            for q in own[3:]:
                ship.join(p, q, "tenon", note="carries the lintel")
            for n, _ in near(ship, p, ("port frame",)):
                if n not in own:
                    ship.join(p, n, "fay", note="beside the next opening's")
        for p in own:
            q = ship.timbers[p].mesh.bounds
            for n, o in list(ship.timbers.items()):
                r = o.mesh.bounds
                if o.kind in ("plank", "wale") or o.kind in ("top", "futtock"):
                    over = np.minimum(q[1], r[1]) - np.maximum(q[0], r[0])
                    if (over > -0.012).all() and (o.kind not in ("plank", "wale") or over[1] > 0.04):
                        ship.join(p, n, "fay" if o.kind in ("plank", "wale") else "butt", gap=0.008 if o.kind in ("plank", "wale") else 0.0,
                                  note="behind the planking" if o.kind in ("plank", "wale") else "the cut frame's end on it")
        return [*cut, *own]

    def _lid(self, ship, name, side, sg, a, b, y1, high, t):
        """The lid, hung from the port's upper edge and swung up past the level, on two straps that go on up the planking."""
        zx = lambda x, y: self.S._outside(x, y) + 0.004
        z = lambda y: max(zx(a, y), zx(b, y))
        r = np.radians(8.0)
        out, up = np.array([np.sin(r), np.cos(r)]), np.array([np.cos(r), -np.sin(r)])          # (y, z)
        o, e = np.array([y1 + 0.015, z(y1 + 0.015) + 0.012]), 0.02
        box = lambda x0, x1, P: [np.array([[x, y, sg * q] for y, q in P]) for x in (x0, x1)]

        def put(nm, x0, x1, P, kind, **k):
            m = M.loft(box(x0, x1, P))
            return ship.add(Timber(nm, kind, 7, m if m.volume() > 0 else m.flipped(), group="ports", **k)).name
        lid = put(f"{name} {side}", a - e, b + e, [o, o + (high + e) * out, o + (high + e) * out + t * up, o + t * up], "port lid", grain=(1, 0, 0))
        new = [lid]
        for k, x in (("aft", a + 0.14), ("fore", b - 0.14)):
            q, s, y2 = o + (t + 0.002) * up, 0.015, y1 + 0.24
            z = lambda y, x=x: max(zx(x - 0.03, y), zx(x + 0.03, y))
            P = [[y2, z(y2)], *([y, z(y)] for y in np.linspace(y2, q[0] + 0.01, 4)[1:]), q, q + 0.8 * high * out, q + 0.8 * high * out + s * up]
            P += [[q[0] + 0.01 + s, max(z(q[0] + 0.01 + s), q[1]) + s], [y2, z(y2) + s]]
            new.append(put(f"{name} strap {k} {side}", x - 0.03, x + 0.03, P, "iron", grain=(0, 1, 0), material="iron"))
            ship.join(new[-1], lid, "fay", gap=0.004, note="nailed to the lid")
            for n, _ in near(ship, new[-1], ("plank", "wale"), 0.03):
                ship.join(new[-1], n, "hinge", gap=0.03, note="its eye nailed to the planking over the port")
        for n, _ in near(ship, lid, ("plank", "wale"), 0.03):
            ship.join(lid, n, "hinge", gap=0.03, note="hung before the port")
        return new

    def _leaf(self, ship, side, sg, a, b, y0, y1, t):
        """The gate's leaf, swung square inboard from the after post."""
        xa, zo, wide = a + 0.012, min(float(self._faces(a, [y])[0][0]) for y in np.linspace(y0, y1 - 0.01, 5)) - 0.02, b - a - 0.04      # shut, 1 cm clear of the fore post
        new, n = [], 4
        y0, y1 = y0 + 0.02, y1 + self.I.H.O.cap
        for i in range(n):
            z = sorted(sg * (zo - wide * k / n) for k in (i, i + 1))
            nm = f"gate board {i + 1} {side}"
            ship.add(Timber(nm, "gate", 7, M.box((xa, y0, z[0]), (xa + t, y1, z[1])), grain=(0, 1, 0), group="ports"))
            if new:
                ship.join(nm, new[-1], "seam", note="edge to edge")
            new.append(nm)
        for k, y in (("lower", y0 + 0.2), ("upper", y1 - 0.35)):
            z = sorted(sg * (zo - e) for e in (-0.018, wide - 0.06))
            nm = f"gate batten {k} {side}"
            ship.add(Timber(nm, "gate", 7, M.box((xa + t, y, z[0]), (xa + t + 0.05, y + 0.12, z[1])), grain=(0, 0, 1), group="ports"))
            for q in new[:n]:
                ship.join(nm, q, "fay", note="nailed across the boards")
            new.append(nm)
        post = f"gate post aft {side}"
        inner = ship.timbers[post].mesh.bounds[0 if sg > 0 else 1][2]
        for k, y in (("lower", y0 + 0.2), ("upper", y1 - 0.35)):
            nm = f"gate pintle {k} {side}"
            z = sorted((sg * (zo - 0.05), inner + sg * 0.03))
            ship.add(Timber(nm, "iron", 7, M.box((a, y, z[0]), (xa, y + 0.12, z[1])), grain=(0, 0, 1), group="ports", material="iron"))
            ship.join(nm, post, "fay", note="driven into the post")
            ship.join(nm, f"gate board 1 {side}", "hinge", note="the leaf turns on it")
        return new

    def _steps(self, ship, side, sg, x, ys):
        """Steps down the side, each within one strake."""
        new, h, w, deep = [], 0.08, 0.3, 0.12
        own = lambda y: [self.S.P.strake_at(q, y) for q in (x - w, x + w)]
        for i, y in enumerate(ys, 1):
            y = min((y + d for d in np.arange(-0.16, 0.17, 0.02) if own(y + d) == own(y + d + h)), key=lambda v: abs(v - y), default=y)
            R = []
            for q in (x - w, x, x + w):
                z = [self.S._outside(q, v) + 0.004 for v in (y, y + h)]
                P = np.array([[q, y, z[0]], [q, y, max(z) + deep], [q, y + h, max(z) + deep], [q, y + h, z[1]]])
                R.append(P if sg > 0 else P[::-1] * [1, 1, -1])
            nm = f"gate step {i} {side}"
            ship.add(Timber(nm, "gate", 7, M.loft(R), grain=(1, 0, 0), group="ports"))
            new.append(nm)
            for n, _ in near(ship, nm, ("plank", "wale"), 0.02):
                ship.join(nm, n, "fay", gap=0.008, note="nailed to the side")
        return new

    def _faces(self, x, hs):
        """The frames' inside and the planks' at heights hs on any x, from the columns either side of it."""
        xs = self.L.xs
        k = int(np.clip(np.searchsorted(xs, x), 1, len(xs) - 1))

        def z(layer, c, h):                                  # past the column's own top on in its line
            p = layer(c, h)
            if p is None:
                d = next(d for d in np.arange(0.02, 0.5, 0.02) if layer(c, h - d) is not None)
                a, b = layer(c, h - d)[2], layer(c, h - d - 0.1)[2]
                return a + (a - b) * d / 0.1
            return p[2]
        F = [[(z(self.I._cs, self.L.col(q), h), z(self.I._si, self.L.col(q), h)) for h in hs] for q in (xs[k - 1], xs[k])]
        s = (x - xs[k - 1]) / (xs[k] - xs[k - 1])
        return (1 - s) * np.array(F[0]) + s * np.array(F[1])
