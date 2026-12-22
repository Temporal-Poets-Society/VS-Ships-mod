"""The lattice every timber that follows the hull is cut from.

A column is a plane x = const. On it the hull's moulded surface SI (the frames' outside, the planking's inside) is a
curve from its lowest point up; a row is a place on that curve, given by its girth parameter v (hull.Hull, "strakes").
Some rows are constant v (the strakes' seams, the futtocks' butts); some are found on each column (the rabbet's edges,
the deck lines, the sheer). Layers are the curve offset along its normal in the column's plane: SO the planking's
outside, bedded, W a wale's outside, CS the frames' inside (never nearer the centreline than the backbone's side), CC a
stringer's or a clamp's inside.

Every timber that meets another takes the shared points from here, so its faces are the same triangles as its
neighbour's (mesh.quad).
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d

from .ribs import Ribs


class Col:
    """One column: the section's points, their girth parameter and normals, and the rows found on it."""
    EVEN = 0.12                                      # m along the ship over which a plank's normals are evened out

    def __init__(self, L, x):
        self.L, self.x = L, float(x)
        H, C = L.hull, L.C
        P = H.section(self.x)                       # (n, 3): x, y, z from the lowest point up
        self.rows = {}
        self.free = len(P) < 3
        self.v0 = 0.0                                # the row the throat's depth is counted from
        if not self.free:
            v = H.v_of(P)
            top = H.sheer(np.array([self.x]))[0] + L.above_sheer
            k = int((P[:, 1] < top - 1e-6).sum())           # a level at the top itself gives no second point
            if 0 < k < len(P):
                t = (top - P[k - 1, 1]) / (P[k, 1] - P[k - 1, 1])
                P = np.vstack([P[:k], P[k - 1] + t * (P[k] - P[k - 1])])
                v = np.concatenate([v[:k], [v[k - 1] + t * (v[k] - v[k - 1])]])
            elif k == 0:
                P, v = P[:1], v[:1]
            self.free = len(P) < 3 or (P[:, 1].max() - P[:, 1].min()) < 1e-3
        self.P = P
        if self.free:                                # beyond the hull: only the stem's or the post's outside
            self.centre = False
            return
        self.v = v
        zy = P[:, [2, 1]]
        s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(zy, axis=0), axis=1))])
        self.s = s
        T = np.gradient(zy, s, axis=0, edge_order=1) if len(s) > 2 else np.tile(zy[-1] - zy[0], (len(s), 1))
        T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
        N = np.stack([T[:, 1], -T[:, 0]], 1)         # outward: (z, y) rotated
        # the normals smoothed along the girth, so an inside offset by a frame's depth does not fold at a tight turn
        sig = L.normal_smoothing
        if sig > 0 and len(s) > 3:
            k = max(int(np.ceil(s[-1] / (sig / 8))), 8)
            g = np.linspace(0.0, s[-1], k + 1)               # evened out at equal steps of girth
            E = gaussian_filter1d(np.stack([np.interp(g, s, N[:, a]) for a in (0, 1)], 1), sig * k / s[-1], axis=0, mode="nearest", truncate=3.0)
            N = np.stack([np.interp(s, g, E[:, a]) for a in (0, 1)], 1)
            N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        self.N = N
        self.centre = H.y_low(self.x) is not None
        self._rows()
        self._raw = self._n3 = None
        self.s_edge = float(np.interp(self.rows["rabbetIn"], v, s))     # where the planking's edge lies

    # --------------------------------------------------------------------------------------- points
    def si(self, v):
        v = np.atleast_1d(np.asarray(v, float))
        return np.stack([np.full(len(v), self.x), np.interp(v, self.v, self.P[:, 1]), np.interp(v, self.v, self.P[:, 2])], 1)

    def normal(self, v):
        v = np.atleast_1d(np.asarray(v, float))
        nz, ny = np.interp(v, self.v, self.N[:, 0]), np.interp(v, self.v, self.N[:, 1])
        n = np.stack([np.zeros(len(v)), ny, nz], 1)
        return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)

    @property
    def square(self):
        """The hull's own outward normals (x, y, z) at the section's points: the section's normal turned by how fast
        the hull narrows along the ship, measured to the nearest point of the column 5 cm nearer midships. `normal`
        stays in the column's plane, for timbers sawn to it; a plank's thickness is square to the hull (where the bow
        closes on the stem the hull faces mostly forward)."""
        if self._raw is None:
            x1 = self.x + (0.05 if self.x < self.L.C["mould"]["master"] else -0.05)
            S, P, Q = self.s, self.P[:, 1:], self.L.hull.section(x1)[:, 1:]
            s = np.unique(np.r_[np.linspace(0.0, S[-1], int(S[-1] / 0.03) + 2), self.s_edge])      # a place every 3 cm
            P = np.stack([np.interp(s, S, P[:, i]) for i in (0, 1)], 1)
            N = np.stack([np.interp(s, S, self.N[:, i]) for i in (0, 1)], 1)
            lo = self.s_edge                             # not over the bottom's corner on the backbone
            a = np.minimum(np.clip(s - 0.03, lo, s[-1]), s[-1] - 0.06)
            b = np.maximum(np.clip(s + 0.03, lo, s[-1]), a + 0.06)
            T = np.stack([np.interp(b, s, P[:, i]) - np.interp(a, s, P[:, i]) for i in (0, 1)], 1)
            T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
            kf = self.L.C["backbone"]["keel"]["fore"]        # along the keel as the rabbet is cut, by `normal`
            w = float(np.clip((self.x - kf) / 2.0, 0.0, 1.0))
            T = w * T + (1 - w) * np.stack([N[:, 0], -N[:, 1]], 1)
            e = np.interp(np.maximum(s, lo), s, P[:, 0]), np.interp(np.maximum(s, lo), s, P[:, 1])
            q0, q1 = Q[:-1], Q[1:]
            d = q1 - q0
            r = np.stack(e, 1)[:, None] - q0                 # from every point to every segment's nearest
            r = r - np.clip((r * d).sum(2) / np.maximum((d * d).sum(1), 1e-18), 0, 1)[..., None] * d
            D = r[np.arange(len(s)), np.argmin((r * r).sum(2), axis=1)]
            dx = self.x - x1
            # cross((dx, D), (0, T)), turned outward: up the section the hull lies to the right
            n = np.stack([D[:, 0] * T[:, 1] - D[:, 1] * T[:, 0], -dx * T[:, 1], dx * T[:, 0]], 1)
            n *= np.where(n[:, 2] * T[:, 0] - n[:, 1] * T[:, 1] < 0, -1.0, 1.0)[:, None]
            n = np.stack([np.interp(S, s, n[:, i] / np.linalg.norm(n, axis=1)) for i in range(3)], 1)
            self._raw = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        return self._raw

    @property
    def fair(self):
        """`square` evened out along the ship over the columns beside it, girth for girth from the planking's edge: where
        the hull turns hollow on the post, one section's normals swing from the next one's, and no board does that."""
        if not self.L.frozen:                            # the columns beside it are not all there yet
            return self.square
        if self._n3 is None:
            near = [c for c in self.L.span(self.x - 2 * self.EVEN, self.x + 2 * self.EVEN) if not c.free and c.centre == self.centre]
            if len(near) < 3:
                return self.square
            x = np.array([c.x for c in near])
            w = np.exp(-0.5 * ((x - self.x) / self.EVEN) ** 2) * np.gradient(x)
            g = self.s - self.s_edge
            n = sum(k * np.stack([np.interp(g, c.s - c.s_edge, c.square[:, a]) for a in range(3)], 1) for k, c in zip(w, near))
            self._n3 = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        return self._n3

    def out(self, s, d):
        """The points at girths s (one or an array), d out square to the hull."""
        N = self.fair
        p = np.stack([np.interp(s, self.s, self.P[:, a]) for a in range(3)], -1)
        n = np.stack([np.interp(s, self.s, N[:, a]) for a in range(3)], -1)
        return p + d * n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)

    def depth(self, v):
        """How deep the frames are at rows v (their moulding)."""
        L = self.L
        if L.ribs is None:
            return L.moulded(v - self.v0)
        s = np.interp(v, self.v, self.s)
        # under the counter, where no section reaches the backbone, as far up as the same strake lies elsewhere
        return L.ribs.depth(s - np.interp(self.rows["side"], self.v, self.s) if self.centre else v * L.hull.G, self.s[-1] - s)

    def layer(self, name, v):
        """Points of a layer at rows v: (k, 3) as (x, y, z)."""
        v = np.atleast_1d(np.asarray(v, float))
        p, n = self.si(v), self.normal(v)
        L = self.L
        if name == "SI":
            return p
        if name == "SO":
            return p + (L.plank + L.BED) * n
        if name == "W":
            return p + (L.plank + L.wale) * n
        if name == "CS":
            q = p - self.depth(v)[:, None] * n
            hit = q[:, 2] < L.w2
            q[:, 2] = np.maximum(q[:, 2], L.w2)
            if hit.any():                            # against the backbone's side the inside only rises
                o = np.argsort(v, kind="stable")
                y = q[o, 1]
                q[o, 1] = np.where(hit[o], np.maximum.accumulate(y), y)
            return q
        if name == "CSraw":
            return p - self.depth(v)[:, None] * n
        if name == "CC":
            q = self.layer("CS", v)
            return q - L.ceiling * n
        raise KeyError(name)

    def v_at_height(self, y, layer="SI"):
        """The row where a layer reaches height y (first crossing from the bottom); None if it never does."""
        if layer == "SI":
            ys, vs = self.P[:, 1], self.v
        else:
            vs = self.v
            ys = self.layer(layer, vs)[:, 1]
        k = np.nonzero(ys >= y)[0]
        if len(k) == 0:
            return None
        k = int(k[0])
        if k == 0:
            return float(vs[0])
        t = (y - ys[k - 1]) / (ys[k] - ys[k - 1])
        return float(vs[k - 1] + t * (vs[k] - vs[k - 1]))

    def _first(self, vals, target):
        k = np.nonzero(vals >= target)[0]
        if len(k) == 0:
            return float(self.v[-1])
        k = int(k[0])
        if k == 0:
            return float(self.v[0])
        t = (target - vals[k - 1]) / (vals[k] - vals[k - 1])
        return float(self.v[k - 1] + t * (self.v[k] - self.v[k - 1]))

    def _rows(self):
        L = self.L
        vb = float(self.v[0])
        r = self.rows
        r["bottom"] = vb
        if self.centre:
            z_si = self.P[:, 2]
            r["rabbetIn"] = max(self._first(z_si, L.hull.edge_half(self.x) - 1e-9), vb)                         # the planks' edge
            r["side"] = max(self._first(z_si, L.w2), r["rabbetIn"])                 # SI leaves the backbone's side
            if L.throat_at_side:
                self.v0 = r["side"]
            so = self.layer("SO", self.v)[:, 2]
            r["rabbetOut"] = min(max(self._first(so, L.w2), r["rabbetIn"]), r["side"])  # SO meets the side
            # where the bottom is flat enough for a floor's throat to cross the keel (its inside does not pass the
            # centreline), the floors stand on the backbone; elsewhere the deadwood rises between the half floors to
            # where the frames' inside leaves the backbone's side
            fs = L.floor_spans
            if fs is not None:
                flat = any(a - 1e-9 <= self.x <= b + 1e-9 for a, b in fs)
            else:
                flat = float(self.layer("CSraw", r["side"])[0, 2]) >= 0.0
            if flat:
                r["deadwood"] = r["side"]
            else:
                cs = self.layer("CSraw", self.v)[:, 2]
                r["deadwood"] = max(self._first(cs, L.w2), r["side"])
        else:
            for k in ("rabbetIn", "side", "rabbetOut", "deadwood"):
                r[k] = vb
        r["top"] = float(self.v[-1])                 # the section is cut at the sheer

    def rabbet_point(self):
        """Where the backbone's side meets the planking: on SO beyond the plank's edge, or on the edge itself."""
        L = self.L
        r = self.rows
        e_in, e_out = self.layer("SI", r["rabbetIn"])[0], self.layer("SO", r["rabbetIn"])[0]
        if e_out[2] >= L.w2 - 1e-12 and r["rabbetOut"] <= r["rabbetIn"] + 1e-12:
            t = (L.w2 - e_in[2]) / max(e_out[2] - e_in[2], 1e-12)
            t = float(np.clip(t, 0, 1))
            return e_in + t * (e_out - e_in), True
        return self.layer("SO", r["rabbetOut"])[0], False


class Lattice:
    BED = 0.003                                      # the rabbet is cut wider than a plank's thickness by its bedding

    def __init__(self, hull, C, xs, rows_const):
        self.hull, self.C = hull, C
        bb, sc = C["backbone"], C["scantlings"]
        self.w2 = bb["sided"] / 2.0
        self.c = self.w2 - bb["rabbetDepth"]
        self.plank = sc["plank"]
        self.wale = sc["wale"]["thick"]
        self.ceiling = sc["ceiling"]
        self.above_sheer = 0.0
        self.normal_smoothing = 0.08
        self.ribs = Ribs.of(C)
        self._m = None if self.ribs else [sc["frame"][k] for k in ("moulded", "throat", "throatV")]
        self.throat_at_side = self.ribs is not None or "overlap" in C["framing"]      # a frame deepest at its throat, wherever the bottom lies
        self.floor_spans = None          # where floors cross the keel (Frames.plan_columns decides, by station)
        self.xs = np.array(sorted(set(np.round(xs, 6))))
        self.cols = {}
        self.frozen = False
        self.const = sorted(set(float(v) for v in rows_const))
        self.height_rows = {}

    def moulded(self, v):
        m, th, tv = self._m
        return m + (th - m) * np.clip(1 - np.asarray(v, float) / tv, 0, 1)

    def add_columns(self, xs):
        assert not self.frozen, "columns are fixed once timbers are cut"
        self.xs = np.array(sorted(set(np.round(np.concatenate([self.xs, np.asarray(xs, float)]), 6))))

    def densify(self, x0, x1, step):
        """Columns between x0 and x1 no further apart than step."""
        xs = self.xs[(self.xs >= x0) & (self.xs <= x1)]
        xs = np.unique(np.concatenate([[x0], xs, [x1]]))
        extra = []
        for a, b in zip(xs[:-1], xs[1:]):
            n = int(np.ceil((b - a) / step - 1e-9))
            extra += list(a + (b - a) * np.arange(1, n) / n)
        self.add_columns(np.concatenate([xs, extra]))

    def col(self, x):
        k = round(float(x), 6)
        if k not in self.cols:
            self.cols[k] = Col(self, k)
        return self.cols[k]

    def span(self, x0, x1):
        """The columns from x0 to x1 inclusive (both must be columns)."""
        a, b = round(x0, 6), round(x1, 6)
        sel = self.xs[(self.xs >= a - 1e-9) & (self.xs <= b + 1e-9)]
        return [self.col(x) for x in sel]

    def rows(self, col, lo, hi, extra=()):
        """Every row of the lattice on a column, clamped into [lo, hi] and sorted: a timber's ring takes these, so
        neighbours share their points. `extra` are more rows (values) to include."""
        r = col.rows
        vals = [r["rabbetIn"], r["rabbetOut"], r["side"], r["deadwood"], r["top"]]
        vals += [max(v, r["bottom"]) for v in self.const]
        vals += [h(col) for h in self.height_rows.values()]
        vals += list(extra)
        vals = np.clip(np.array(vals, float), lo, hi)
        return np.concatenate([[lo], np.sort(vals), [hi]])
