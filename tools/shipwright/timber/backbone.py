"""Stages 1 and 2: the keel, the deadwood, the sternpost and the stem with its forefoot; the transom.

The backbone is one envelope first: on every column its section is the rectangle of the backbone's siding from its
bottom (the keel's underside, the post's after face, the stem's outer face) to its top (where the frames' heels
stand), with the rabbet cut in each side where the garboard's edge lies. Each timber is that envelope between two
of its joints: on a column a joint plane that contains the z axis (a scarf, the post's fore face, the keel's top) is
a level line, so each timber's section is the envelope's clamped between two heights. Neighbours clamp at the same
heights, so they share their faces.
"""
import numpy as np

from . import mesh as M
from .carved import CarvedKeel
from .parts import Timber, settle, settle_between
from .postknee import PostKnee
from .sternframe import Crotch, FashionPieces, counter_foot, dovetailed, over_post, wing


class Backbone:
    RING = 8
    CLEAR = 0.03

    def __init__(self, hull, lat, C):
        self.H, self.L, self.C = hull, lat, C
        bb = C["backbone"]
        self.w2 = bb["sided"] / 2.0
        self._hood = None
        self.kt = bb["keel"]["top"]
        self.carved = CarvedKeel(self, bb["keel"]["carved"]) if "carved" in bb["keel"] else None
        self.under = self.underside(C)
        p = bb["post"]
        self.k = p["rake"]
        self.D_after = p["afterFaceAtWaterline"] + self.k * C["levels"]["waterline"]
        self.D_fore = self.D_after + p["mouldedHorizontal"]
        T = C["transom"]
        self.yugo_bottom = T["yugo"]["bottom"]
        self.post_head = self.yugo_bottom
        s = bb["stem"]
        self.head = s["head"]
        self._stem_faces(s)
        if self.carved:
            self.outer = self.carved.forefoot(self.outer)
        self.x_start = float(hull.x_after(self.post_head))
        self.x_end = float(np.interp(self.head, self.outer[:, 1], self.outer[:, 0]))
        dw = bb["deadwood"]
        self.min_thick, self.ramp = dw["minThick"], dw["ramp"]
        self.stem_join = dw["stemJoin"]
        self.inner_post = p.get("inner", 0.0)            # the inner post's moulding, on the post's fore face
        self.knee = PostKnee.of(self, C)                 # the knee in their corner; None: a deadwood
        self.thin = None                                 # (height, the moulding left above it): where the transom's timbers lie over the post
        sc = bb["keel"]["scarfs"]
        self.scarfs = [(s_["x"], s_["length"]) for s_ in sc]
        if self.carved:
            self.scarfs = [(x, q) for (x, _), q in zip(self.scarfs, self.carved.P["scarfs"])]

    @staticmethod
    def underside(C):
        """The keel's underside, her lowest point, over the builder's zero (the outline's underside): a carved keel's lies higher."""
        return C["backbone"]["keel"].get("carved", {}).get("underside", 0.0)

    # ------------------------------------------------------------------------------------- outlines
    def _stem_faces(self, s):
        """The stem's outer face: its rabbet (carried to the centreline) offset outward, from the keel's depth below
        it at the forefoot to `proud` ahead of it on the straight; its inner face `moulded` inside the outer."""
        H = self.H
        if hasattr(H, "O"):
            return self._stem_faces_traced(s)
        R, a1 = s["radius"], np.radians(s["tangentDegrees"])
        x0, ykt = self.C["backbone"]["keel"]["fore"], self.kt
        a = np.linspace(0, a1, 120)
        S = np.stack([x0 + R * np.sin(a), ykt + R * (1 - np.cos(a))], 1)
        n = np.stack([np.sin(a), -np.cos(a)], 1)
        d_end = s["proud"] * np.sin(a1)
        d = s["outerAtKeel"] + (d_end - s["outerAtKeel"]) * a / a1
        top = 12.0
        L = (top - S[-1, 1]) / np.sin(a1)
        t = np.linspace(0, L, 40)[1:]
        S2 = S[-1] + t[:, None] * np.array([np.cos(a1), np.sin(a1)])
        n2 = np.tile(n[-1], (len(t), 1))
        S, n, d = np.vstack([S, S2]), np.vstack([n, n2]), np.concatenate([d, np.full(len(t), d_end)])
        self.outer = S + d[:, None] * n
        self.inner = S + (d - s["moulded"])[:, None] * n
        self.outer = np.vstack([[x0 - 0.01, 0.0], self.outer])

    def _stem_faces_traced(self, s):
        """The stem's faces from the hull's own stem line (an outline that bends forward as it rises): its outer
        face offset outward along the line's normal, from the keel's depth at the forefoot to `proud` above it;
        its inner face `moulded` inside the outer."""
        S = getattr(self.H, "stem_outer", None)
        if S is not None:                                       # the outline's line is the stem's outside
            d = np.gradient(S, axis=0)
            d /= np.linalg.norm(d, axis=1)[:, None]
            n = np.stack([d[:, 1], -d[:, 0]], 1)
            self.outer = S[S[:, 1] > 0.0]
            R = self.H.stem                                     # its inner face `moulded - rabbetBack` inside
            dr = np.gradient(R, axis=0)                         # the rabbet: the forefoot as deep again
            dr /= np.linalg.norm(dr, axis=1)[:, None]
            nr = np.stack([dr[:, 1], -dr[:, 0]], 1)
            self.inner = R - (s["moulded"] - s.get("rabbetBack", 0.16)) * nr
            self.inner = self.inner[np.argsort(self.inner[:, 0])]
            x0 = self.C["backbone"]["keel"]["fore"]
            self.outer = np.vstack([[x0 - 0.01, 0.0], self.outer])
            return
        S = self.H.stem
        S = S[S[:, 1] >= 0.0]
        d = np.gradient(S, axis=0)
        d /= np.linalg.norm(d, axis=1)[:, None]
        n = np.stack([d[:, 1], -d[:, 0]], 1)                    # outward (forward and down)
        u = np.clip((S[:, 1] - 0.0) / max(self.kt * 4, 1e-6), 0, 1)
        off = s["outerAtKeel"] + (s["proud"] - s["outerAtKeel"]) * u
        self.outer = S + off[:, None] * n
        self.inner = S + (off - s["moulded"])[:, None] * n
        x0 = self.C["backbone"]["keel"]["fore"]
        self.outer = np.vstack([[x0 - 0.01, 0.0], self.outer[self.outer[:, 1] > 0.0]])
        self.inner = self.inner[np.argsort(self.inner[:, 0])]

    def y_after(self, x):
        """Height where the post's after face (the transom's inside above it) is at x."""
        return float(self.H.y_after(x))

    def y_postfore(self, x):
        return (self.D_fore - x) / self.k

    def y_innerfore(self, x):
        return (self.D_fore + self.inner_post - x) / self.k

    def y_thin(self, x):
        """The posts' top where the transom's timbers stand on them and lie over what is left of the sternpost (`thin`)."""
        if self.thin is None or x > self.C["mould"]["master"]:
            return 99.0
        return max(self.thin[0], (self.D_after + self.thin[1] - x) / self.k)

    def y_bot(self, x):
        kf = self.C["backbone"]["keel"]["fore"]
        if x < float(self.H.x_after(self.under)):
            return float(self.y_after(x))
        if x <= kf:
            return self.under
        return float(np.interp(x, self.outer[:, 0], self.outer[:, 1]))

    def y_inner(self, x):
        return float(np.interp(x, self.inner[:, 0], self.inner[:, 1], left=-1e9, right=1e9))

    # ------------------------------------------------------------------------------------- the envelope
    def hood_edge(self, x):
        """Where the planks' hood ends leave the backbone's side on column x: their outside, a plank's thickness out
        square to the hull, which up the stem lies ahead of their inner edge and up the post abaft it. None between,
        where the rabbet is cut in the column's plane."""
        if not self.L.frozen:
            return None                                      # its columns are still being planned
        if self._hood is None:
            kb = self.C["backbone"]["keel"]
            self._hood = [self._hood_trace(self.L.xs[self.L.xs > kb["fore"]], 1),
                          self._hood_trace(self.L.xs[self.L.xs < kb["aft"] + 1.0][::-1], -1)]
        for E in self._hood:
            if len(E) and E[0, 0] <= x <= E[-1, 0]:
                return float(np.interp(x, E[:, 0], E[:, 1]))
        return None

    def hood_girth(self, c, t):
        """The girth where a plank t thick comes out of the backbone's side on column c; its edge's, if it does nowhere."""
        s = c.s_edge + np.linspace(0, 0.24, 49)
        z = c.out(s, t)[:, 2]
        k = int(np.argmax(z >= self.w2))
        return float(s[k - 1] + (self.w2 - z[k - 1]) / (z[k] - z[k - 1]) * (s[k] - s[k - 1])) if k else float(s[0])

    def _hood_trace(self, xs, d):
        E = []
        for xc in xs:
            c = self.L.col(xc)
            if c.free or not c.centre:
                continue
            t = self.L.plank + self.L.BED
            p = c.out(self.hood_girth(c, t), t)
            if (p[0] - xc) * d > 0.15 * self.L.plank and (not E or (p[0] - E[-1][0]) * d > 1e-4):
                E.append((p[0], p[1]))
        if E:
            x, y = E[-1]                                     # carried on a little past the last column
            q = E[-2] if len(E) > 1 else (x - d, y)
            E.append((x + 0.1 * d, y + 0.1 * d * (y - q[1]) / (x - q[0])))
        return np.array(E[::d]) if E else np.zeros((0, 2))

    def bed(self, x):
        """The floors' bed at x: the backbone's top across her, (z, y) from port to starboard. Level, or with carved strakes
        the trough between them and their insides up to their edges, where the hull's moulded surface runs on."""
        c = self.L.col(x)
        half = self.carved.bed(c) if self.carved and self.carved.over(x) else np.array([[self.w2, c.layer("SI", c.rows["side"])[0, 1]]])
        return np.vstack([half[::-1] * [-1, 1], half])

    @staticmethod
    def skin(col, s, d):
        """The points at girths s of the layer d out square to the hull, where the column's plane cuts it."""
        P = col.out(s, 0.0)
        n = (col.out(s, d) - P)[:, 1:]
        P[:, 1:] += n * (d * d / (n * n).sum(1))[:, None]
        return P

    def ring(self, col, plain=False):
        """The envelope's section on a column: (x, y, z) points, starboard side up, port side down; `plain`: without the carved
        strakes where they end."""
        L, w2, x = self.L, self.w2, col.x
        if self.carved and not plain and self.carved.over(x):
            st = self._over(self.carved.section(col, self.RING))
            return np.vstack([st, st[::-1] * [1, 1, -1]]), self.under, float(st[:, 1].max())
        yb = self.y_bot(x)
        r = col.rows
        nso = self.RING                                  # the rabbet's faces: a fixed number of points each, so
        if col.centre:                                   # every point runs along the same line from column to column
            si = np.linspace(r["rabbetIn"], r["side"], nso)
            SI = col.layer("SI", si)
            ye, t = self.hood_edge(x), L.plank + L.BED
            if ye is not None:                           # up the stem: from the planks' outer edge to their inner one
                Q = np.array([x, min(ye, SI[0, 1]), w2])
                SO = [Q + t * (SI[0] - Q) for t in np.linspace(0, 1, nso)]
            elif self.carved and L.frozen and col.out(col.s_edge, t)[2] < w2:    # the groove as the planks lie in it
                SO = self.skin(col, np.linspace(self.hood_girth(col, t), col.s_edge, nso), t)
                Q = SO[0] = [x, SO[0, 1], w2]
            else:
                Q, on_edge = col.rabbet_point()
                so = np.linspace(r["rabbetIn"], r["rabbetOut"], nso)[::-1]
                SO = np.tile(Q, (len(so), 1)) if on_edge else col.layer("SO", so)
            SI[-1, 2] = w2
            ytop = SI[-1, 1]
            # under floors that cross it, only up to their undersides, and a little clear of the end floors' faces
            crossed = L.throat_at_side and any(a - self.CLEAR - 1e-9 <= x <= b + self.CLEAR + 1e-9 for a, b in L.floor_spans or [])
            if crossed:
                pass
            elif r["deadwood"] > r["side"] + 1e-12:      # half floors: the deadwood rises between their heels
                ytop = max(ytop, float(col.layer("CSraw", r["deadwood"])[0, 1]))
            if crossed:
                pass
            elif x > self.C["backbone"]["keel"]["fore"]:   # the stem its full moulding, to its inner face: the frames'
                ytop = max(ytop, min(self.y_inner(x), self.head))   # heels against its sides
            elif x < self.C["mould"]["master"]:           # aft, the post and the inner post theirs, up to the wing
                ytop = max(ytop, min(self.y_innerfore(x), self.post_head))   # transom
            pts = [np.array([x, yb, w2]), Q] + list(SO) + list(SI) + [np.array([x, ytop, w2])]
        else:
            aft = x < self.C["mould"]["master"]
            ytop = min(self.y_innerfore(x), self.post_head) if aft else min(self.y_inner(x), self.head)
            ytop = max(ytop, yb)
            pts = [np.array([x, yb, w2])] + [np.array([x, ytop, w2])] * (1 + 2 * nso + 1)
        st = self._over(np.array(pts))
        st[:, 1] = np.maximum(st[:, 1], yb)
        port = st[::-1].copy()
        port[:, 2] *= -1
        return np.vstack([st, port]), yb, float(st[:, 1].max())

    def _over(self, st):
        """A half section with what stands on the floors' bed."""
        return self.knee.over(st) if self.knee else st

    # ------------------------------------------------------------------------------------- the joints' heights
    def scarf_line(self, i, x):
        xs, Ls = self.scarfs[i]
        return self.kt * (x - (xs - Ls / 2)) / Ls

    def f_kd(self, x):
        """The keel's top under the deadwood: the keel's siding level, rising steeply where the deadwood ends so the
        keel takes the thin middle whole."""
        a, f = self.dw_aft, self.dw_fore
        hi = 4.0
        if x <= a:
            return self.kt
        if x <= a + self.ramp:
            return self.kt + (hi - self.kt) * (x - a) / self.ramp
        if x >= f:
            return self.kt
        if x >= f - self.ramp:
            return self.kt + (hi - self.kt) * (f - x) / self.ramp
        return hi

    def stem_top(self, x):
        j0, j1 = self.stem_join
        foot = self.kt if self.carved else self.scarf_line(1, min(x, j0))
        if x <= j0:
            return foot
        if x <= j1:
            return foot + (14.0 - foot) * (x - j0) / (j1 - j0)
        return 14.0

    def pieces_at(self, x, y0, y1, least=1e-6, side=0):
        """The backbone's timbers whose share of column x, on a side of it (0: on any), reaches heights y0 to y1 (by more than
        `least`)."""
        out = []
        ring, yb, yt = self.ring(self.L.col(x))
        for name, (lo, hi, stage, kind) in self.pieces().items():
            if max(lo(x), y0, yb) < min(hi(x), y1, yt) - least and not (self.carved and not self.carved.holds(name, x, side)):
                out.append(name)
        return out

    def pieces(self):
        """name -> (lo(x), hi(x), stage, kind). A carved keel's scarfs are upright: no heights, its logs are cut apart before
        (`CarvedKeel.log`)."""
        BIG, m = 99.0, self.C["mould"]["master"]
        x0, L0 = self.scarfs[0]                         # the after keel ends at its scarf: its line rises no further, where floors
        aft = lambda x: self.scarf_line(0, x) if x <= x0 + L0 / 2 else BIG, self.f_kd     # running far forward leave no deadwood
        fore = self.stem_top, lambda x: min(self.scarf_line(0, x), self.f_kd(x))
        stem = lambda x: -BIG, self.stem_top
        if self.carved:
            aft = fore = lambda x: -BIG, self.f_kd
            stem = lambda x: -BIG, lambda x: max(self.f_kd(x), self.stem_top(x))
        if self.knee:
            corner = {self.knee.NAME: (lambda x: max(self.f_kd(x), self.y_postfore(x)), lambda x: self.knee.head if x < m else -BIG, 2, "knee"),
                      "inner post": (lambda x: max(self.knee.head, self.y_postfore(x)), lambda x: min(self.y_innerfore(x), self.y_thin(x)), 2, "post")}
        else:
            corner = {"inner post": (lambda x: max(self.f_kd(x), self.y_postfore(x)), lambda x: min(self.y_innerfore(x), self.y_thin(x)), 2, "post"),
                      "deadwood aft": (lambda x: max(self.f_kd(x), self.y_innerfore(x)), lambda x: BIG if x < m else -BIG, 2, "deadwood")}
        return {
            "keel aft": (*aft, 1, "keel"),
            "keel fore": (*fore, 1, "keel"),
            "sternpost": (self.f_kd, lambda x: min(self.y_postfore(x), self.y_thin(x)), 2, "post"),
            **corner,
            "stem": (*stem, 2, "stem"),
            "deadwood fore": (lambda x: max(self.f_kd(x), self.stem_top(x)), lambda x: BIG if x > m else -BIG, 2, "deadwood"),
        }

    def plan_columns(self):
        """Columns the backbone needs: its ends, its joints' corners, the stem beyond the hull."""
        H, L = self.H, self.L
        xs = [self.x_start, float(H.x_after(self.under)), float(H.x_after(self.kt)), self.C["backbone"]["keel"]["fore"],
              float(H.x_rabbet(self.C["transom"]["foot"]))]   # where the post's rabbet meets the transom's foot
        for xs_, Ls in self.scarfs:
            xs += [xs_ - Ls / 2, xs_ + Ls / 2]
        xs += list(self.stem_join)
        xs += [self.D_fore - self.k * self.kt, self.D_fore - self.k * self.post_head]
        L.add_columns(xs)
        # the deadwood's ends: where it is thick enough
        mid = self.C["mould"]["master"]
        probe = np.arange(2.0, 22.0, 0.1)
        th = []
        for x in probe:
            c = L.col(x)
            if c.free or not c.centre:
                th.append(9.0)
                continue
            ring, yb, yt = self.ring(c)
            th.append(yt - self.kt)
        th = np.array(th)
        aft = probe[(probe < mid) & (th >= self.min_thick)]
        fore = probe[(probe > mid) & (th >= self.min_thick)]
        self.dw_aft = float(aft.max()) if len(aft) else 2.0
        self.dw_fore = float(fore.min()) if len(fore) else 21.0
        L.add_columns([self.dw_aft, self.dw_aft + self.ramp, self.dw_fore - self.ramp, self.dw_fore])
        L.densify(self.x_start, self.x_end, 0.1)
        # where the stem's after face comes out on the backbone's top, so the deadwood ends on it
        j0, j1 = self.stem_join
        yt, y0 = self.ring(L.col(j0))[2], self.stem_top(j0)
        L.add_columns([j0 + (j1 - j0) * max(yt - y0, 0.0) / (self.stem_top(j1) - y0)])
        # beyond the hull the stem's outside, finer
        L.add_columns(np.linspace(self.x_end - 1.2, self.x_end, 13))

    # ------------------------------------------------------------------------------------- the timbers
    def clamp_ring(self, ring, lo, hi):
        R = ring.copy()
        y0 = R[:, 1].copy()
        R[:, 1] = np.clip(R[:, 1], lo, hi)
        hit = (np.abs(R[:, 1] - lo) < 1e-12) | (np.abs(R[:, 1] - hi) < 1e-12)
        if hit.all() and hi - lo > 1e-6 and y0.min() < lo - 1e-9:   # a thin slice cut above the envelope's
                                                         # bottom (a scarf): every point on its bottom or its top; the
            n = len(R)                                   # rabbet's notch kept, each run along a face to its ends
            y = R[:, 1]
            k0 = next((k for k in range(n) if abs(y[k] - y[k - 1]) > 1e-12), None)
            if k0 is None:
                return R
            i = 0
            while i < n:
                run = [(k0 + i) % n]
                i += 1
                while i < n and abs(y[(k0 + i) % n] - y[run[0]]) < 1e-12:
                    run.append((k0 + i) % n)
                    i += 1
                if len(run) >= 3:
                    for q in run[1:-1]:
                        R[q] = R[run[0]]
            return R
        if hit.all():
            z = np.where(R[:, 2] >= 0, R[:, 2].max(), R[:, 2].min())
            R[:, 2] = z
            return R
        n = len(R)
        k0 = int(np.nonzero(~hit)[0][0])
        i = 0
        while i < n:
            j = (k0 + i) % n
            if not hit[j]:
                i += 1
                continue
            run = []
            while i < n and hit[(k0 + i) % n]:
                run.append((k0 + i) % n)
                i += 1
            if len(run) >= 3 and abs(R[run[0], 1] - R[run[-1], 1]) < 1e-12:
                for q in run[1:-1]:
                    R[q] = R[run[0]]
        return R

    def _horn(self, ship):
        """The stem's head curving back over the rail (`backbone.stem.horn`): from the height `from` up to its top it leans `back` metres
        aft, ever more, and narrows to `taper` of its depth, its after face running in to its fore face."""
        Q, t = self.C["backbone"]["stem"].get("horn"), ship.timbers.get("stem")
        if not Q or t is None:
            return
        y0, m = Q["from"], t.mesh
        for y in np.linspace(y0, self.head, 9)[:-1]:
            m = M.creased(m, (0, 1, 0), y)
        V, up = m.V.copy(), m.V[:, 1] > y0
        y, x = V[up, 1], V[up, 0]
        u = (y - y0) / (self.head - y0)
        face = np.interp(y, self.outer[:, 1], self.outer[:, 0])
        V[up, 0] = face - (face - x) * (1 - (1 - Q["taper"]) * u) - Q["back"] * u * u
        t.mesh = M.Mesh(V, m.F)

    def _head_knee(self, ship):
        """The knee of the head on the stem's fore face (`backbone.headKnee`): level sections from its foot up, each
        from the stem's face, as the stem's own columns have it, out to the knee's curved fore edge; the last lie
        under the nose and along its top, which runs on in the rail's line."""
        K = self.C["backbone"].get("headKnee")
        if not K or "stem" not in ship.timbers:
            return
        face = np.array([[x, self.y_bot(x)] for x in self.L.xs if x > self.C["backbone"]["keel"]["fore"] + 0.05
                         and x <= self.x_end + 1e-9])
        y0, y1, D = K["from"], self.head, K["reach"]
        xf = lambda y: float(np.interp(y, face[:, 1], face[:, 0]))
        yn = y1 + K["slope"] * D - K["nose"]                 # the nose's underside
        ys = np.unique(np.round(np.r_[np.arange(y0, y1, 0.08), face[(face[:, 1] > y0) & (face[:, 1] < y1), 1], y1], 6))
        rings = []
        for y in ys:
            u = (y - ys[0]) / (y1 - ys[0])
            yo = y + u * u * (yn - y1)                       # its sections tip up from level to the nose
            d = 0.01 + (D - 0.01) * ((yo - ys[0]) / (yn - ys[0])) ** K["power"]
            rings.append((y, yo, d))
        tip = lambda d: self.w2 + (K["tip"] / 2 - self.w2) * d / D
        R = [np.array([[xf(y), y, self.w2], [xf(y) + d, yo, tip(d)], [xf(y) + d, yo, -tip(d)], [xf(y), y, -self.w2]])
             for y, yo, d in rings]
        x = xf(y1)
        R.append(np.array([[x, y1 + 1e-3, self.w2], [x + D, yn + K["nose"], tip(D)], [x + D, yn + K["nose"], -tip(D)],
                           [x, y1 + 1e-3, -self.w2]]))
        if ship.add(Timber("head knee", "stem", 2, M.loft(R), grain=_grain("stem", M.loft(R)), group="backbone")):
            ship.join("head knee", "stem", "fay", note="bolted through the stem")

    def build(self, ship, frames):
        L = self.L
        cols = [L.col(x) for x in L.xs if self.x_start - 1e-9 <= x <= self.x_end + 1e-9]
        env = []
        for c in cols:
            sections = [self.ring(c)]
            if self.carved and c.x in self.carved.ends:      # two there: the wings end square against the plain log
                sections.insert(c.x > self.carved.ends[0], self.ring(c, plain=True))
            env += [(c.x, ring, yb, min(yt, self.y_thin(c.x))) for ring, yb, yt in sections]
        self.envelope = env
        self.strays = []
        # the frames' heels stand on it: exact on their columns
        keep = frames.on_frames([e[0] for e in env]) + [i for i, e in enumerate(env) if self.carved and e[0] in self.carved.ends]
        keep += self.knee.columns([e[0] for e in env]) if self.knee else []
        solid = M.loft(M.slim([ring for _, ring, _, _ in env], tol=M.FAIR / 2, keep=keep))
        x0, x1 = env[0][0], env[-1][0]
        for name, (lo, hi, stage, kind) in self.pieces().items():
            m = None if any(M.edges_report(solid).values()) else _carve(self.carved.log(name, solid) if self.carved else solid, lo, hi, x0, x1)
            if m is not None:
                if kind == "deadwood" and np.ptp(m.V[:, 1]) < 0.03 or m.volume() < 1e-6:
                    continue
                ship.add(Timber(name, kind, stage, m, grain=_grain(kind, m), group="backbone"))
                continue
            rings, live = [], []
            for x, ring, yb, yt in env:
                a, b = max(lo(x), yb), min(hi(x), yt)
                a = min(a, yt)
                b = max(b, a)
                live.append(b - a > 1e-6)
                rings.append(self.clamp_ring(ring, a, b))
            live = np.array(live)
            if not live.any() or kind == "deadwood" and max(min(hi(x), yt) - max(lo(x), yb) for x, _, yb, yt in env) < 0.03:
                continue                                 # no deadwood where the floors cross the keel to the stem
            idx = np.nonzero(live)[0]
            # runs of live columns, each closed by the dead column beside it
            runs = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
            # one timber: its longest run of columns (a stray sliver elsewhere would be a fault in the outlines)
            hts = np.array([b - a for a, b in ((max(lo(x), yb), min(hi(x), yt)) for x, _, yb, yt in env)])
            xs_ = np.array([x for x, _, _, _ in env])
            run = max(runs, key=lambda r_: float(np.sum(hts[r_] * np.gradient(xs_)[r_])))   # the largest by area
            if len(runs) > 1:
                self.strays.append((name, [len(r_) for r_ in runs]))
            i0, i1 = max(run[0] - 1, 0), min(run[-1] + 1, len(env) - 1)
            m = M.loft(rings[i0:i1 + 1])
            ship.add(Timber(name, kind, stage, m, grain=_grain(kind, m), group="backbone"))
        self._horn(ship)
        self._head_knee(ship)
        # the joints
        j = ship.join
        if self.carved:
            j("keel aft", "keel fore", "scarf", note="flat scarf standing upright, its ends square, bolted across")
            j("keel fore", "stem", "scarf", note="the forefoot's scarf, upright, its ends square, bolted across")
        else:
            j("keel aft", "keel fore", "scarf", note="flat scarf, nibbed (one plane here)")
            j("keel fore", "stem", "scarf", note="the forefoot's scarf")
        j("keel aft", "sternpost", "tenon", note="the post's heel stepped on the keel (tenon not cut)")
        j("keel aft", "deadwood aft", "fay")
        j("keel fore", "deadwood fore", "fay")
        if self.knee:
            j("sternpost", "inner post", "fay", note="bolted to the post's fore face")
            self.knee.join(ship)
        elif "inner post" in ship.timbers:
            j("sternpost", "inner post", "fay", note="bolted to the post's fore face")
            j("keel aft", "inner post", "tenon", note="its heel stepped on the keel")
            j("inner post", "deadwood aft", "fay")
        else:
            j("sternpost", "deadwood aft", "fay")
        j("stem", "deadwood fore", "fay")


def _breaks(f, x0, x1, step=0.005):
    """Where a piecewise-linear function of x changes slope (or jumps), between x0 and x1."""
    xs = np.arange(x0, x1 + step / 2, step)
    ys = np.array([f(x) for x in xs])
    d = np.diff(ys) / step
    ch = [i for i in range(1, len(d)) if abs(d[i] - d[i - 1]) > 1e-6 * max(1.0, abs(d[i]))]
    out = []
    i = 0
    while i < len(ch):
        # a bend inside a sample's cell changes the slope twice (into the cell's mixed slope and out of it), one on a
        # sample once: the straight cells either side, l and r, are extended to where they meet (a jump, or lines
        # that do not meet within the cells between: the mixed cell's middle)
        j = ch[i]
        two = i + 1 < len(ch) and ch[i + 1] == j + 1
        l, r = j - 1, (j + 1 if two else j)
        i += 2 if two else 1
        xb = None
        if abs(d[l] - d[r]) > 1e-12:
            xb = (ys[r] - d[r] * xs[r] - ys[l] + d[l] * xs[l]) / (d[l] - d[r])
        jump = abs(ys[r] - ys[l + 1]) > 1.0
        if xb is None or jump or not (xs[l + 1] - 1e-9 <= xb <= xs[r] + 1e-9):
            xb = 0.5 * (xs[l + 1] + xs[r]) if two else xs[j]
        out.append(float(xb))
    return out


def _carve(solid, lo, hi, x0, x1):
    """The part of a closed solid between heights lo(x) and hi(x) (both piecewise linear in x), cut by exact planes:
    the solid is split at every x where lo or hi bends, each slab cut by its two planes, and the slabs joined again
    (their shared faces dropped). None if the result does not close."""
    xb = []
    cols = np.unique(solid.V[:, 0])
    for x in sorted([x0 - 1.0] + _breaks(lo, x0, x1) + _breaks(hi, x0, x1) + [x1 + 1.0]):
        k = int(np.argmin(np.abs(cols - x)))             # a break a hair off one of the solid's columns is on it: two
        x = float(cols[k]) if abs(cols[k] - x) < 1e-5 else x    # cuts that close leave points the weld cannot sort
        if not xb or x - xb[-1] > 1e-6:                  # lo's and hi's bends at one place: one break
            xb.append(x)
    parts = []
    rest = solid
    for a, b in zip(xb[:-1], xb[1:]):
        if b < x1 + 0.5:
            slab, rest = M.split(rest, (1, 0, 0), b)
        else:
            slab, rest = rest, None
        if len(slab.F) == 0:
            if rest is None:
                break
            continue
        xa, xc = max(a, x0), min(b, x1)                  # the planes through the function's values at the slab's
        if xc <= xa:                                     # ends, so neighbouring slabs meet on the same line
            xa = xc = 0.5 * (xa + xc)
        def ends(f):                                     # exact at the ends; a jump's end taken just inside
            u, w = f(xa), f(xc)
            if abs(u) > 50 and abs(f(xa + 1e-4)) < 50:
                u = f(xa + 1e-4)
            if abs(w) > 50 and abs(f(xc - 1e-4)) < 50:
                w = f(xc - 1e-4)
            return u, w
        (la, lb), (ha, hb) = ends(lo), ends(hi)
        mid = 0.5 * (xa + xc)                            # past a jump found a hair early: what holds over the slab
        if max(ha, hb) < -50 or hi(mid) < -50 or lo(mid) > 50 or min(la, lb) > 50 or (ha <= la and hb <= lb):
            if rest is None:
                break
            continue
        piece = slab
        for (ya, yb_, keep) in ((la, lb, "above"), (ha, hb, "below")):
            if abs(ya) > 50:
                continue
            # the plane through (xa, ya) and (xc, yb_), level across: y - s x = d
            sl = (yb_ - ya) / (xc - xa) if xc > xa else 0.0
            n = np.array([-sl, 1.0, 0.0])
            d = ya - sl * xa
            nn = np.linalg.norm(n)
            below, above = M.split(piece, n / nn, d / nn)
            piece = above if keep == "above" else below
            if len(piece.F) == 0:
                break
        if len(piece.F):
            parts.append((a, b, piece))
        if rest is None:
            break
    if not parts:
        return None
    # two neighbouring pieces' caps on the plane between them: where both cover the same region (the same corners,
    # the same area) both are dropped whole, however each was triangulated; elsewhere (a jump in lo or hi) only the
    # faces the two share are dropped, below
    drop = [np.zeros(len(p.F), bool) for _, _, p in parts]
    for i in range(len(parts) - 1):
        (_, xs, p), (xq, _, q) = parts[i], parts[i + 1]
        if xs != xq:
            continue
        cp, cq = _cap(p, xs), _cap(q, xs)
        if cp.any() and cq.any() and _same_cap(p, cp, q, cq):
            drop[i] |= cp
            drop[i + 1] |= cq
    m = M.weld(M.concat([M.Mesh(p.V, p.F[~d]) for (_, _, p), d in zip(parts, drop)]))
    key = np.sort(m.F, 1)
    uk, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    m = M.Mesh(m.V, m.F[cnt[inv.reshape(-1)] == 1])       # any other faces the slabs share, now inside: dropped
    m = M.weld(m)
    used = np.unique(m.F)
    remap = np.full(len(m.V), -1)
    remap[used] = np.arange(len(used))
    m = M.Mesh(m.V[used], remap[m.F])
    if any(M.edges_report(m).values()):
        return None
    if m.volume() < 0:
        m = m.flipped()
    return m


def _cap(p, xs):
    """The faces of a piece lying in the plane x = xs."""
    return np.all(np.abs(p.V[p.F][:, :, 0] - xs) < 1e-9, axis=1)


def _same_cap(p, cp, q, cq, tol=1e-7):
    """Whether two caps in one plane cover the same region: the same corners and the same area."""
    def corners_area(m, c):
        T = m.V[m.F[c]]
        area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1).sum()
        return m.V[np.unique(m.F[c])], area
    (A, aa), (B, ab) = corners_area(p, cp), corners_area(q, cq)
    if abs(aa - ab) > 1e-9 + 1e-6 * aa:
        return False
    d = np.linalg.norm(A[:, None, :] - B[None, :, :], axis=2)
    return bool((d.min(axis=1) < tol).all() and (d.min(axis=0) < tol).all())


def _grain(kind, m):
    if kind in ("keel", "deadwood"):
        return (1.0, 0.0, 0.0)
    return principal(m.V)


def principal(V):
    c = V - V.mean(0)
    w, U = np.linalg.eigh(c.T @ c)
    return U[:, -1]


class Transom:
    """The stern (Red Bay 24M, Parks Canada 2007 vol. III ch. 14.5; the Nao Victoria replica): its planks across the
    after face from the tuck to the top, laid level on each of its flat faces with a seam at each edge (the lower
    transom on the post's plane; where `transom.lean` is given, the counter sloping out over the wing transom and the
    upper stern above it). Inboard of them, from the tuck to the wing transom, the lower transoms (horizontal beams in
    two halves against the post's sides, or with `transom.whole` one timber each, halved over the post: sternframe.py)
    between the fashion pieces, the transom's side edges where the hull's
    planking ends; the wing transom (yugo) across the head of the post. Above it the side counter timbers (the
    fashion pieces carried up to the horns) and between them the counter timbers standing on the wing transom; at
    the counter's head the upper transom across, the stern timbers standing on it. The frames stand on the
    transom's timbers."""

    def __init__(self, hull, bb, C):
        self.H, self.B, self.C = hull, bb, C
        T = C["transom"]
        self.t = T["plank"]
        self.foot = T["foot"]
        self.width = T["plankWidth"]
        Y = T["yugo"]
        self.yb, self.yh, self.ys = Y["bottom"], Y["height"], Y["sided"]
        self.top = T.get("top", 9.4)
        F = T.get("framing", {})
        self.depth = F.get("depth", 0.2)                     # the lower transoms' and fashion pieces' depth inboard
        self.bh = F.get("beamHeight", 0.2)
        self.pitch = F.get("pitch", 0.4)
        self.fs = F.get("fashionSided", 0.18)
        self.whole = T.get("whole")
        self.beam_h = self.whole["high"] if self.whole else self.bh
        self.st_sided = F.get("sternTimberSided", 0.16)
        self.st_pitch = F.get("sternTimberPitch", 0.7)
        self.horn = F.get("hornAbove", 0.0)                  # the fashion pieces carried above the transom's top
        P = T.get("helmPort", {})
        self.port_w, self.port_h = P.get("width", 0.0), P.get("height", 0.0)
        self.lintel_h = P.get("lintel", 0.2)
        self.chevron = T.get("chevron", False)
        self.port_over = P.get("over", 0.0)                  # its sill over the wing transom's top

    def plan(self):
        """The fashion pieces' lowest height (where the transom's edge is wide enough for them) and the column at
        their forward face there, abaft which the frames stand on the transom."""
        y0 = self.foot
        while y0 < self.yb and self._edge(y0, False)[1, 2] - self._edge(y0, False)[0, 2] < 0.6 * self.fs:
            y0 += 0.02
        self.fp_y0, self.beams_from = y0, y0 + 0.04
        if self.whole:
            self.crotch = Crotch(self, self.whole["crotch"])
            self.beams_from = self.crotch.top
            self.B.thin = self.crotch.foot, self.whole["halved"]
        self.spans, yb1 = [], self.yb - self.pitch + self.beam_h          # the lower transoms, the highest under the wing transom
        while yb1 - self.beam_h >= self.beams_from:
            self.spans.insert(0, (yb1 - self.beam_h, yb1))
            yb1 -= self.pitch
        self.fashion = None
        if self.whole and "fashion" in self.whole:
            self.fashion = FashionPieces(self, self.whole["fashion"])
            self.fashion.plan(self.spans)
        return [float(self.H.x_after(y0)) + self.depth]

    def _ring(self, y, depth, x0=0.0):
        """A board's section at height y: from x0 inboard of the post's after face (the planks' inside) to depth
        beyond, across the hull's inside (SI) at both faces."""
        H = self.H
        xa = float(H.x_after(y))
        xo = xa - self.t + x0 if x0 == 0.0 else xa + x0
        xi = xo + depth
        if x0 == 0.0:                                  # the planking: as wide as the hull's outside at the post's
            zo = zi = self._outside(xa, y)                 # after face, covering the side strakes' ends
        else:
            zo, zi = H.z_at(xo, y), H.z_at(xi, y)
        if not np.isfinite(zo):
            zo = float(H.transom_half(y))
        if not np.isfinite(zi):
            zi = zo
        n = 1 if depth < 0.1 else 16                   # the side follows the hull's curve over a deep timber
        side = [[xo, y, zo]]
        for k in range(1, n):
            xk = xo + depth * k / n
            zk = H.z_at(xk, y)
            side.append([xk, y, zk if np.isfinite(zk) else zo + (zi - zo) * k / n])
        side.append([xi, y, zi])
        side = np.array(side)
        other = side[::-1].copy()
        other[:, 2] *= -1
        return np.vstack([side[:1] * [1, 1, -1], side, other[:-1]])

    def _outside(self, x, y):
        """The planking's outside (SO) at height y on the column x; the outline's transom width where the column
        does not reach that height."""
        c = self.B.L.col(round(float(x), 6))
        v = None if c.free else c.v_at_height(y, "SO")
        return float(c.layer("SO", v)[0, 2]) if v is not None else float(self.H.transom_half(y))

    def _board(self, y0, y1, depth, x0=0.0):
        bps = [p[0] for p in self.C["transom"]["halfWidth"] if y0 < p[0] < y1]
        ys = [y0] + bps + [y1]
        return M.loft([self._ring(y, depth, x0) for y in ys])

    def _half_board(self, y0, y1, zmin, sg):
        """A transom plank's half beside the helm port: from zmin out to the hull's outside, on side sg."""
        bps = [p[0] for p in self.C["transom"]["halfWidth"] if y0 < p[0] < y1]
        rings = []
        for y in [y0] + bps + [y1]:
            xa = float(self.H.x_after(y))
            xo, zo = xa - self.t, self._outside(xa, y)
            R = np.array([[xo, y, zmin], [xo, y, zo], [xa, y, zo], [xa, y, zmin]])
            rings.append(self._side(R, sg))
        return M.loft(rings)

    def _slanting(self, ship, seams):
        """The lower transom's planks slanting down and out from the post at 45 degrees, in two halves: [(name, lowest, highest)].
        The panel on each side is cut by planes `plankWidth` apart."""
        y0, y1, out = seams[0], seams[-1], []
        m = float(np.cos(np.arctan(self.B.k)))               # the face leans: 45 degrees along it
        for side, sg in (("starboard", 1), ("port", -1)):
            rest, last = self._half_board(y0, y1, 0.0, sg), None
            rest = M.Mesh(rest.V * 1.0, rest.F)
            n = np.array([0.0, 1.0, sg * m])
            top = float((rest.V @ n).max())
            pitch = self.width * np.sqrt(2.0) * m            # across the plank to up the post
            cuts = [c for c in np.arange(y0 + pitch, top, pitch) if top - c > 0.5 * pitch]
            for i, c in enumerate([*cuts, None], 1):
                piece, rest = M.split(rest, n / np.linalg.norm(n), c / np.linalg.norm(n)) if c is not None else (rest, None)
                nm = f"transom plank slanting {i} {side}"
                used, F = np.unique(piece.F, return_inverse=True)
                piece = M.Mesh(piece.V[used], F.reshape(-1, 3))
                ship.add(Timber(nm, "transom plank", 2, piece, grain=(-self.B.k, 1, -sg), group="transom"))
                if last:
                    ship.join(nm, last, "seam", note="edge to edge, caulked")
                b = piece.bounds[:, 1]
                out.append((nm, float(b[0]), float(b[1])))
                last = nm
        for (p, a0, a1) in out:                              # the two halves' ends on the middle of the post
            for (q, b0, b1) in out:
                if p.endswith("starboard") and q.endswith("port") and p.split()[-2] == q.split()[-2]:
                    ship.join(p, q, "butt", note="the two sides' ends meet on the post")
        return out

    def _box(self, z0, z1, ys):
        """A timber inside the transom's planks, `depth` inboard, between z0 and z1, over heights ys."""
        rings = []
        for y in ys:
            xa = float(self.H.x_after(y))
            rings.append(np.array([[xa, y, z0], [xa, y, z1], [xa + self.depth, y, z1], [xa + self.depth, y, z0]]))
        return M.loft(rings)

    def _si_z(self, x, y):
        """The hull's inside (SI) at (x, y) as the planks have it: on the lattice's columns either side of x, at
        height y, and straight between them; the hull's field where a column does not reach y."""
        L = self.B.L
        xs = L.xs
        k = int(np.searchsorted(xs, x))
        if k == 0 or k >= len(xs):
            return float(self.H.z_at(x, y))
        zz = []
        for xc in (xs[k - 1], xs[k]):
            c = L.col(xc)
            v = None if c.free else c.v_at_height(y)
            zz.append(float(c.layer("SI", v)[0, 2]) if v is not None else np.nan)
        if not np.all(np.isfinite(zz)):
            return float(self.H.z_at(x, y))
        t = (x - xs[k - 1]) / (xs[k] - xs[k - 1])
        return zz[0] + t * (zz[1] - zz[0])

    def _edge(self, y, lattice=True):
        """The fashion piece's section at height y (starboard): its outer face on the hull's inside, `fs` wide,
        between the planks' inside and `depth` inboard."""
        H = self.H
        xa = float(H.x_after(y))
        n = 6                                          # the outer face follows the hull's turn over the depth
        xs = xa + self.depth * np.linspace(0, 1, n + 1)
        xs[0] += 1e-4
        zf = self._si_z if lattice else H.z_at
        zs = np.array([zf(x, y) for x in xs], float)
        if not np.isfinite(zs[0]):
            zs[0] = float(H.transom_half(y))
        for k in range(1, len(zs)):
            if not np.isfinite(zs[k]):
                zs[k] = zs[k - 1]
        xs[0] = xa
        w = self.B.w2
        ia, ib = max(zs[0] - self.fs, w), max(zs[-1] - self.fs, w)
        return np.array([[xa, y, ia]] + [[x, y, z] for x, z in zip(xs, zs)] + [[xa + self.depth, y, ib]])

    def at(self, y, z):
        """The transom timber whose forward face (the plane `depth` inside the planks) holds the point (y, |z|), or
        None where that face is open (between the lower transoms, between the stern timbers)."""
        z = abs(z)
        yt = self.yb + self.yh
        if self.yb + 5e-3 <= y <= yt - 5e-3:
            return "yugo"
        e = self._edge(y)
        side = "starboard"
        if z >= min(e[0, 2], e[-1, 2]) - 1e-3:
            return self.fashion_at(side, y) if y < self.yb else f"side counter timber {side}"
        if y < self.yb:
            if z <= self.B.w2 + 1e-3 and not self.whole:
                return "sternpost"
            for nm, a, b in getattr(self, "beams", []):
                if a - 1e-3 <= y <= b + 1e-3 and (self.whole or nm.endswith(side)):
                    return nm
            return None
        U = getattr(self, "upper", None)
        if U and U[1] - 1e-3 <= y <= U[2] + 1e-3:
            return U[0]
        for nm, zc, y0, y1 in getattr(self, "stern_z", []):
            if abs(abs(zc) - z) <= self.st_sided / 2 + 1e-3 and y0 - 1e-3 <= y <= y1 + 1e-3:
                return nm
        L = getattr(self, "lintel", None)
        if L and L[1] - 1e-3 <= y <= L[2] + 1e-3 and z <= self.port_w / 2 + 1e-3:
            return L[0]
        return None

    def fashion_at(self, side, y):
        """The fashion piece on one side, or its length whose fore face is at height y."""
        return self.fashion.fore(side, y) if self.fashion else f"fashion piece {side.strip()}"

    def fashion_over(self, side, y0, y1):
        """The fashion piece on one side, or its lengths between two heights."""
        return [n for n, a, b in self.fashion_spans(side) if min(y1, b) - max(y0, a) > 0.005]

    def fashion_spans(self, side):
        """The same with the heights they stand between: [(name, from, to)]."""
        F = self.fashion
        return [(F.name(k, side), a, b) for k, (a, b) in enumerate(F.spans)] if F else [(f"fashion piece {side.strip()}", self.foot, self.yb)]

    @staticmethod
    def _side(R, sg):
        if sg > 0:
            return R
        R = R[::-1].copy()
        R[:, 2] *= -1
        return R

    def _stern_timber(self, zc, ys):
        """A stern timber at z = zc: `st_sided` wide, from the upper planks' inside `depth` inboard."""
        h = self.st_sided / 2
        rings = []
        for y in ys:
            xa = float(self.H.x_after(y))
            rings.append(np.array([[xa, y, zc - h], [xa, y, zc + h], [xa + self.depth, y, zc + h],
                                   [xa + self.depth, y, zc - h]]))
        return M.loft(rings)

    def _half_beam(self, ys, sg):
        """One half of a lower transom over the heights ys: from the post's side to the fashion piece's inner face."""
        w = self.B.w2
        rings = []
        for y in ys:
            E = self._edge(y)
            xa, xb = E[0, 0], E[-1, 0]
            R = np.array([[xa, y, w], [xa, y, E[0, 2]], [xb, y, E[-1, 2]], [xb, y, w]])
            if sg < 0:
                R = R[::-1].copy()
                R[:, 2] *= -1
            rings.append(R)
        return M.loft(rings)

    def _lower(self, ship, spans, ys):
        """The lower transoms over the heights `spans`, whole or in halves, on the fashion pieces' own heights ys: [(name, from, to)]."""
        out = []
        for k, (a, b) in enumerate(spans, 1):
            at = ys[(ys > a - 1e-5) & (ys < b + 1e-5)]
            if self.whole:
                made = [(f"transom {k}", over_post(self, at), (" starboard", " port"))]
            else:
                made = [(f"transom {k}{sname}", self._half_beam(at, sg), (sname,)) for sname, sg in ((" starboard", 1), (" port", -1))]
            for nm, m, sides in made:
                if not ship.add(Timber(nm, "transom", 2, m, grain=(0, 0, 1), group="transom")):
                    continue
                out.append((nm, a, b))
                if self.whole:
                    ship.join(nm, "sternpost", "notch", note="halved over the post, nailed to it")
                else:
                    ship.join(nm, "sternpost", "butt", note="against the post's side, its mortise over the post")
                for sname in sides:
                    for fp in self.fashion_over(sname, a, b):
                        ship.join(nm, fp, "butt", note="housed in the fashion piece")
        return out

    def _wing(self, ship, yt):
        """The wing transom across the post's head, inboard of the planks."""
        if self.whole:
            W = self.whole["wing"]
            t = ship.timbers["sternpost"]
            t.mesh = dovetailed(t.mesh, self.yb - W["deeper"], self.yb + W["dovetail"]["high"], W["dovetail"]["neck"], self.B.k)
            ship.add(Timber("yugo", "wing transom", 2, wing(self, W, yt), grain=(0, 0, 1), group="transom"))
            ship.join("yugo", "sternpost", "tenon", note="the post's head a dovetail in the mortise of its after face, bolted")
            return
        ship.add(Timber("yugo", "wing transom", 2, self._board(self.yb, yt, self.ys, x0=1e-4),
                        grain=(0, 0, 1), group="transom"))
        ship.join("yugo", "sternpost", "butt", note="the post's head (its tenon) under the wing transom")

    def _seams(self):
        """The planks' seams: each flat face of the stern (between its bends) planked level in boards about
        `plankWidth` wide along the face, so a seam lies on each bend."""
        H = self.H
        ks = [self.foot] + [k for k in H.bends() if self.foot < k < self.top] + [self.top]
        e = []
        for a, b in zip(ks[:-1], ks[1:]):
            slant = float(np.hypot(b - a, float(H.x_after(b)) - float(H.x_after(a))))
            n = max(1, int(round(slant / self.width)))
            e += list(np.linspace(a, b, n + 1)[:-1])
        return np.array(e + [self.top])

    def _upper(self):
        """The upper transom's heights: `beamHeight` about the stern's upper edge (None without one)."""
        ks = self.H.knuckles()
        if len(ks) < 2:
            return None
        return ks[1] - self.bh / 2, ks[1] + self.bh / 2

    def _beam(self, ys):
        """A beam across the stern between the side counter timbers' inner faces, `depth` inboard of the planks."""
        rings = []
        for y in ys:
            E = self._edge(y)
            xa, xb, ia, ib = E[0, 0], E[-1, 0], E[0, 2], E[-1, 2]
            rings.append(np.array([[xa, y, -ia], [xa, y, ia], [xb, y, ib], [xb, y, -ib]]))
        return M.loft(rings)

    def _heights(self, y0, y1):
        """Rings' heights from y0 to y1: close, with one on each edge of the stern, so the timbers follow its faces exactly."""
        n = int(np.ceil((y1 - y0) / 0.05)) + 1
        return np.array(sorted(set(np.round(np.linspace(y0, y1, n), 9)) | {k for k in self.H.bends() if y0 < k < y1}))

    def _counter_places(self, yt):
        """Where across her the counter timbers stand, and the stern timbers over them."""
        zin, h = min(float(self._edge(y)[0, 2]) for y in self._heights(yt, self.top)), self.st_sided / 2
        if self.port:                                    # the port's timbers either side of it, the rest outboard
            za = self.port_w / 2 + h
            m = max(1, int(round((zin - za) / self.st_pitch)))
            zs = [za + (zin - za) * k / m for k in range(m)]
            zs = [z for z in zs if z == za or z < zin - h - 0.15]
            return sorted([-z for z in zs] + zs)
        n_st = max(1, int(round(2 * zin / self.st_pitch)))
        zcs = [-zin + 2 * zin * i / n_st for i in range(1, n_st)]
        return [z for z in zcs if abs(z) <= zin - h - 0.15]

    def build(self, ship):
        names = []
        self.stern_z = []
        yt = self.yb + self.yh
        e = self._seams()
        # the helm port: the tiller's way in through the planks, from the plank seam nearest the wing transom's top
        # up by its height; its planks are cut in two halves beside it
        self.port = None
        if self.port_w > 0 and self.port_h > 0:
            i0 = int(np.argmin(np.abs(e - yt - self.port_over)))
            i1 = int(np.argmin(np.abs(e - (e[i0] + self.port_h))))
            if i1 > i0:
                self.port = (float(e[i0]), float(e[i1]))
        levels = []
        for i, (a, b) in enumerate(zip(e[:-1], e[1:])):
            nm = f"transom plank {i + 1}"
            lv = []
            if self.chevron and b <= self.H.bends()[0] + 1e-6:
                levels.append(lv)
                continue
            if self.port and self.port[0] - 1e-9 <= a and b <= self.port[1] + 1e-9:
                for sname, sg in ((" starboard", 1), (" port", -1)):
                    if ship.add(Timber(nm + sname, "transom plank", 2, self._half_board(a, b, self.port_w / 2, sg),
                                       grain=(0, 0, 1), group="transom")):
                        lv.append(nm + sname)
            else:
                ship.add(Timber(nm, "transom plank", 2, self._board(a, b, self.t), grain=(0, 0, 1), group="transom"))
                lv.append(nm)
            names += [(n_, a, b) for n_ in lv]
            levels.append(lv)
        slant = self._slanting(ship, [x for x in e if x <= self.H.bends()[0] + 1e-6]) if self.chevron else []
        for n_ in [q for q, _, b in slant if abs(b - self.H.bends()[0]) < 1e-6]:
            for nb in next(lv for lv in levels if lv):
                ship.join(n_, nb, "butt", note="its end against the counter's lowest plank")
        names += slant
        for la, lb in zip(levels[:-1], levels[1:]):
            for na in la:
                for nb in lb:
                    if not ({na.split()[-1], nb.split()[-1]} == {"starboard", "port"}):
                        ship.join(na, nb, "seam")
        zcs, own = self._counter_places(yt), self.C["transom"].get("counterTimbers")
        if own and not self._upper():
            raise AssertionError("transom.counterTimbers: they need an upper transom to stand under")
        self.counter_z = sorted([-z for z in own] + own) if own else zcs         # a stern port's posts, not under the stern timbers
        self._wing(ship, yt)
        # the fashion pieces, from the tuck to the wing transom; the lower transoms between them, from just above
        # the tuck to below the wing transom at the pitch, top down so the highest lies under the wing transom
        y0, spans = self.fp_y0, self.spans
        ys = set(np.round(np.linspace(y0, self.yb, 28), 6))
        ys = {y for y in ys if all(abs(y - v) > 0.01 for ab in spans for v in ab)}
        ys = np.array(sorted(ys | {round(v, 6) for ab in spans for v in ab}))
        fps = self.fashion.build(ship, ys) if self.fashion else []
        for sname, sg in () if self.fashion else ((" starboard", 1), (" port", -1)):
            nm = f"fashion piece{sname}"
            if ship.add(Timber(nm, "fashion piece", 2, M.loft([self._side(self._edge(y), sg) for y in ys]),
                               grain=(0, 1, 0), group="transom")):
                fps.append(nm)
                ship.join(nm, "yugo", "butt", note="the fashion piece's head under the wing transom")
                on = [y for y in ys if self._edge(y)[:, 2].min() < self.B.w2 + 1e-6]
                if len(on) > 1 and on[-1] - on[0] > 0.05:    # where the stern is narrow its heel lies on the post's side
                    ship.join(nm, "sternpost", "fay", note="its heel against the post's side")
        beams = self._lower(ship, spans, ys)
        if self.whole:
            beams.append(self.crotch.build(ship, ys))
        # above the wing transom: the side counter timbers (the fashion pieces carried up to the horns); between
        # them the counter timbers standing on the wing transom up to the upper transom at the counter's head, and
        # the stern timbers standing on that to the top (without a counter, the stern timbers run up from the wing
        # transom)
        ks, heights = [k for k in self.H.bends() if yt < k < self.top + self.horn], self._heights
        hys = heights(yt, self.top + self.horn)
        for sname, sg in ((" starboard", 1), (" port", -1)):
            nm = f"side counter timber{sname}"
            if ship.add(Timber(nm, "fashion piece", 2, M.loft([self._side(self._edge(y), sg) for y in hys]),
                               grain=(0, 1, 0), group="transom")):
                fps.append(nm)
                ship.join(nm, "yugo", "butt", note="its heel on the wing transom")
        up = self._upper()
        self.upper = None
        if up:
            nm = "upper transom"
            if ship.add(Timber(nm, "transom", 2, self._beam(heights(*up)), grain=(0, 0, 1), group="transom")):
                self.upper = (nm, up[0], up[1])
                for fp in fps:
                    if fp.startswith("side counter timber"):
                        ship.join(nm, fp, "butt", note="housed in the side counter timber")
        st, h = [], self.st_sided / 2
        # (name, heel on, the heights it stands between)
        runs = ([("counter timber", "yugo", yt, self.upper[1]), ("stern timber", self.upper[0], self.upper[2], self.top)]
                if self.upper else [("stern timber", "yugo", yt, self.top)])
        for base, heel, y0, y1 in runs:
            for i, zc in enumerate(self.counter_z if heel == "yugo" else zcs, 1):
                nm = f"{base} {i}"
                let = heel == "yugo" and self.whole and "feet" in self.whole["wing"]
                if ship.add(Timber(nm, "stern timber", 2, counter_foot(self, zc, heights(y0, y1)) if let else self._stern_timber(zc, heights(y0, y1)), grain=(0, 1, 0),
                                   group="transom")):
                    st.append(nm)
                    self.stern_z.append((nm, zc, y0, y1))
                    if let:
                        foot = np.array([float(self.H.x_after(yt)) + self.depth, yt - 0.5 * self.whole["wing"]["feet"]["deep"], zc])
                        ship.join(nm, heel, "notch", note="its foot let into the wing transom's upper fore edge, nailed", pins=[("nail", foot, foot - [0.25, 0, 0], 0.012)])
                    else:
                        ship.join(nm, heel, "butt", note="its heel on the " + ("wing transom" if heel == "yugo" else heel))
                    if self.upper and heel == "yugo":
                        ship.join(nm, self.upper[0], "butt", note="its head under the upper transom")
        self.lintel = None
        if self.port:                                    # the lintel over the port, between its timbers
            y0_, y1_ = self.port[1], self.port[1] + self.lintel_h
            nm = "helm port lintel"
            if ship.add(Timber(nm, "transom", 2, self._box(-self.port_w / 2, self.port_w / 2, [y0_, *(k for k in ks if y0_ < k < y1_), y1_]),
                               grain=(0, 0, 1), group="transom")):
                self.lintel = (nm, y0_, y1_)
                for sn, zc, a_, b_ in self.stern_z:
                    if abs(abs(zc) - (self.port_w / 2 + h)) < 1e-6 and a_ < y1_ and b_ > y0_:
                        ship.join(nm, sn, "butt", note="housed in the port's timbers")
                st.append(nm)
        zof = {nm_: zc for nm_, zc, _, _ in self.stern_z}

        def apart(pl, other):                            # a half plank and a timber on the other side
            sd = pl.split()[-1]
            if sd not in ("starboard", "port"):
                return False
            if other in zof:
                return (zof[other] > 0) != (sd == "starboard")
            return other.split()[-1] in ("starboard", "port") and other.split()[-1] != sd

        for nm, a, b in names:
            for fp in fps:
                if apart(nm, fp):
                    continue
                lo, hi = ship.timbers[fp].mesh.bounds[:, 1]
                if a < hi and b > lo:
                    ship.join(nm, fp, "fay", note="nailed to the fashion piece")
            for sn in st:
                if apart(nm, sn):
                    continue
                lo, hi = ship.timbers[sn].mesh.bounds[:, 1]
                if b > yt and a < hi - 1e-6 and b > lo + 1e-6:
                    ship.join(nm, sn, "fay", note="nailed to the stern timber")
            if a < self.yb + self.yh and b > self.yb - (self.whole["wing"]["deeper"] if self.whole else 0.0):     # (its middle hangs lower)
                ship.join(nm, "yugo", "fay", note="nailed to the wing transom")
            if self.upper and a < self.upper[2] and b > self.upper[1]:
                ship.join(nm, self.upper[0], "fay", note="nailed to the upper transom")
            for bn, b0, b1 in beams:
                if a < b1 and b > b0 and not apart(nm, bn):
                    ship.join(nm, bn, "fay", note="nailed to the transom")
            if a < self.B.post_head and ("slanting" not in nm or abs(ship.timbers[nm].mesh.V[:, 2]).min() < self.B.w2 - 0.01):
                ship.join(nm, "sternpost", "fay", note="nailed to the post's after face")
        if slant:                                            # a slanting plank crosses some of what its heights reach
            settle(ship, [n_ for n_, _, _ in slant])
        if self.fashion:                                     # a fashion piece in lengths: a plank by a scarf lies on one of them only
            settle_between(ship, [n_ for n_, _, _ in names], fps + ["yugo"])
        self.names = ([n_ for n_, _, _ in names] + fps + [b_ for b_, _, _ in beams] + st
                      + ([self.upper[0]] if self.upper else []))
        self.beams = beams
        self.fps = fps
