"""The moulded surface of a framed ship: the frames' outside, which is the planking's inside (SI).

It is made the way the shipwrights made it. The master mould (a flat of floor, a bilge sweep to the greatest breadth,
the tumblehome above) gives the designed frames by rising and narrowing (the mezza-luna: a quarter circle divided
into as many parts as there are frames between the master and a tail frame). Beyond the tail frames, end moulds and
the posts' outlines. The ribbands that faired the ends are the waterlines: at each height one smooth curve of
half-breadth along x through every section, from the post's rabbet (or the transom's edge) to the stem's, limited so
it never overshoots. The hull's shape is that field of waterlines alone.

v is the girth from the centreline (z = 0) to a point, over the girth to the strake line `sheer.ref` at that section:
the strakes are laid to it, so a seam is a line of constant v. At the posts the sections are the outlines the
planking lands on (the sternpost's and the stem's rabbet, carried to the centreline; the transom's edge above its
foot), measured the same way along the outline, so every strake lands on the post or the stem at its own height.

A column is a plane x = const. The surface's points on a column are found per row v on the loft's dense curves.
"""
import numpy as np
from scipy.interpolate import CubicHermiteSpline, PchipInterpolator

from . import shapes


class Hull:
    def __init__(self, C):
        self.C = C
        bb = C["backbone"]
        self.w2 = bb["sided"] / 2.0
        self.c = self.w2 - bb["rabbetDepth"]
        self.ykt = bb["keel"]["top"]
        self.top = C["mould"]["top"]
        p = bb["post"]
        self.wl = C["levels"]["waterline"]
        self.post_x0, self.post_k = p["afterFaceAtWaterline"], p["rake"]
        self.rabbet_aft = p["rabbetFromAfterFace"]
        self.foot = C["transom"]["foot"]
        self.ref = C["sheer"]["ref"]
        self._build()
        self._strake_param()

    # ------------------------------------------------------------------------------------------- outlines
    def knuckles(self):
        """The heights of the stern's edges (`transom.lean` from and to): none for a flat transom."""
        L = self.C["transom"].get("lean")
        return [float(L["y"][0]), float(L.get("head", L["y"][-1]))] if L else []

    def bends(self):
        """Every height where the stern's after face changes slope: its edges and the counter's plank seams between."""
        L = self.C["transom"].get("lean")
        return [float(y) for y in L["y"]] if L else []

    def lean(self, y):
        """How far abaft the post's plane the stern's after face is at height y (`transom.lean`, points `y` and
        `aft`): none up to the wing transom, growing to the upper transom, then held."""
        y = np.asarray(y, float)
        L = self.C["transom"].get("lean")
        if not L:
            return np.zeros_like(y)
        return np.interp(y, L["y"], L["aft"])

    def x_after(self, y):
        """The after face (the transom planking's inside): the sternpost's after face and the lower transom, one
        plane, up to the wing transom; above it the counter curving out, one flat plank after another, to the upper
        transom, and the upper stern parallel to the post."""
        return self.post_x0 + self.post_k * (self.wl - np.asarray(y, float)) - self.lean(y)

    def y_after(self, x):
        """The height at which the after face is at x (it runs aft as it rises, so there is one)."""
        ys = np.array([-100.0] + self.bends() + [100.0])
        return np.interp(x, self.x_after(ys)[::-1], ys[::-1])

    def transom_half(self, y):
        t = np.array(self.C["transom"]["halfWidth"], float)
        return np.interp(y, t[:, 0], t[:, 1])

    def y_ref(self, x):
        """The line the frames' rows are measured from."""
        return self._sheer_line(self.ref, x)

    def y_wale(self, x):
        """The line the strakes are laid from, the upper edge of the highest wale."""
        return self._sheer_line(self.C["sheer"].get("wale", self.ref), x)

    @staticmethod
    def _sheer_line(r, x):
        x = np.asarray(x, float)
        a, b = r.get("level") or (r["mid"], r["mid"])        # level between them
        u_aft = np.clip((a - x) / (a - r["aftX"]), 0, None)
        u_fore = np.clip((x - b) / (r["foreX"] - b), 0, None)
        return r["y"] + r["riseAft"] * u_aft ** 2 + r["riseFore"] * u_fore ** 2

    def stem_curve(self, n=200):
        """The stem's rabbet carried to the centreline: an arc tangent to the keel, then straight to the head."""
        s = self.C["backbone"]["stem"]
        x0 = self.C["backbone"]["keel"]["fore"]
        R, a1 = s["radius"], np.radians(s["tangentDegrees"])
        a = np.linspace(0, a1, n)
        arc = np.stack([x0 + R * np.sin(a), self.ykt + R * (1 - np.cos(a))], 1)
        d = np.array([np.cos(a1), np.sin(a1)])
        L = (self.top - arc[-1, 1]) / d[1]
        line = arc[-1] + np.linspace(0, L, 40)[1:, None] * d
        return np.vstack([arc, line])

    # ------------------------------------------------------------------------------------------- sections
    def mould(self, plan, rise, half_beam, ymb, centre_rise):
        """A designed section (z, y) from the centreline up: the floor's line, the bilge sweep, the tumblehome."""
        M = self.C["mould"]
        yc = self.ykt + centre_rise
        yf = self.ykt + M["planRise"] + rise
        floor = shapes.line((0.0, yc), (plan, yf), 24)
        d0 = np.array([plan, yf - yc]); d0 /= np.linalg.norm(d0)
        P0, P3 = np.array([plan, yf]), np.array([half_beam, ymb])
        k = M["bilgeTangent"] * np.linalg.norm(P3 - P0)
        k0 = min(k, 0.9 * (P3[0] - P0[0]) / max(d0[0], 1e-9), 0.6 * (P3[1] - P0[1]) / max(d0[1], 1e-9))
        P1 = P0 + k0 * d0
        k1 = min(k, 0.9 * (P3[1] - P1[1]))                           # the sweep rises all the way: y stays monotone
        bilge = shapes.bezier(P0, P1, P3 - k1 * np.array([0.0, 1.0]), P3, 60)
        T = M["tumble"]
        ys = np.linspace(ymb, self.top, 80)
        a = T["toRail"] / max(T["railHeight"] - ymb, 1e-6) ** 2
        dz = np.where(ys <= T["railHeight"], a * (ys - ymb) ** 2,
                      T["toRail"] + np.minimum(2 * a * (T["railHeight"] - ymb), T["slopeAbove"]) * (ys - T["railHeight"]))
        side = np.stack([half_beam - dz, ys], 1)
        return shapes.dedupe(np.vstack([floor, bilge[1:], side[1:]]))

    def _stations(self):
        """The designed frames and the end moulds: (x, name, (z, y) mould, centre height)."""
        M, D = self.C["mould"], self.C["designed"]
        out = []
        for side, n, sgn in (("aft", D["aft"], -1), ("fore", D["fore"], 1)):
            for j in range(0 if side == "aft" else 1, n + 1):
                f = 1.0 - np.cos(0.5 * np.pi * j / n)              # mezza-luna: the share of the whole rise
                x = M["master"] + sgn * j * D["spacing"]
                rise = D["rise"][side] * f
                plan = M["halfPlan"] - D["narrowPlan"][side] * f
                hb = M["halfBeam"] - D["narrowBeam"][side] * f
                cr = D["deadwoodShare"] * 0.5 * rise
                out.append((x, "master" if j == 0 else f"designed {side} {j}",
                            self.mould(plan, rise, hb, M["maxBeamHeight"], cr), self.ykt + cr))
        for e in self.C["ends"]["endMoulds"]:
            cr = 0.5 * e["rise"]
            out.append((e["x"], f"end mould {e['of']}",
                        self.mould(e["plan"], e["rise"], e["halfBeam"], e["maxBeamHeight"], cr), self.ykt + cr))
        return sorted(out, key=lambda t: t[0])

    def _build(self):
        C = self.C
        E = C["ends"]
        self.stations = self._stations()
        sx = np.array([s[0] for s in self.stations])
        sy = np.array([s[3] for s in self.stations])
        # the rising line: the hull's lowest centre line from the post's junction to the stem's
        self.jy_aft, self.jy_fore = E["junctionAft"], E["junctionFore"]
        self.stem = self.stem_curve()
        ja = (float(self.x_rabbet(self.jy_aft)), self.jy_aft)
        jf = (float(np.interp(self.jy_fore, self.stem[:, 1], self.stem[:, 0])), self.jy_fore)
        rx = np.concatenate([[ja[0]], sx, [jf[0]]])
        ry = np.concatenate([[ja[1]], sy, [jf[1]]])
        self.rising = PchipInterpolator(rx, ry)
        self.rx = rx
        # levels: fine near the floor's flat
        L = E["levels"]
        lv = [np.arange(self.ykt, self.ykt + L["fineTo"], L["fine"])]
        lv.append(np.arange(lv[-1][-1] + L["fine"], L["midTo"], L["mid"]))
        lv.append(np.arange(lv[-1][-1] + L["mid"], self.top + 1e-9, L["coarse"]))
        self.levels = np.concatenate(lv)
        self.levels[0] = self.ykt + 1e-4
        x0, x1 = float(self.x_after(self.top)) - 0.3, float(self.stem[:, 0].max()) + 0.3
        self.xg = np.arange(x0, x1, E["dx"])
        Z = np.full((len(self.levels), len(self.xg)), np.nan)
        ends = np.zeros((len(self.levels), 2))
        for li, y in enumerate(self.levels):
            xs, zs, d0, d1 = self._waterline(y)
            ends[li] = xs[0], xs[-1]
            dz = PchipInterpolator(xs, zs).derivative()(xs)
            # the end angles, limited to three times the end secants so the waterline cannot overshoot (Fritsch-Carlson)
            if d0 is not None:
                dz[0] = min(d0, 3.0 * (zs[1] - zs[0]) / (xs[1] - xs[0]))
            if d1 is not None:
                dz[-1] = max(d1, 3.0 * (zs[-1] - zs[-2]) / (xs[-1] - xs[-2]))
            f = CubicHermiteSpline(xs, zs, dz)
            m = (self.xg >= xs[0]) & (self.xg <= xs[-1])
            Z[li, m] = np.maximum(f(self.xg[m]), 0.0)
        self.Z, self.ends = Z, ends

    def x_rabbet(self, y):
        """The sternpost's rabbet carried to the centreline."""
        return self.x_after(y) + self.rabbet_aft

    def _waterline(self, y):
        """Points (x, half-breadth) of the waterline at height y, aft to fore, and its end slopes (None: free)."""
        E = self.C["ends"]
        pts = []
        if y < self.foot:
            if y <= self.jy_aft:
                xa = self._rising_x(y, aft=True)
            else:
                xa = float(self.x_rabbet(y))
            pts.append((xa, 0.0))
            u = np.clip((y - self.jy_aft) / (self.foot - self.jy_aft), 0, 1)
            th = np.radians(E["postAngle"][0] + (E["postAngle"][1] - E["postAngle"][0]) * u ** 2)
            d0 = np.tan(th)
        else:
            xa = float(self.x_after(y)) - self.C["transom"]["plank"]
            pts.append((xa, float(self.transom_half(y))))
            d0 = None
        if y <= self.jy_fore:
            xf = self._rising_x(y, aft=False)
        else:
            xf = float(np.interp(y, self.stem[:, 1], self.stem[:, 0]))
        u = np.clip((y - self.jy_fore) / (self.top - self.jy_fore), 0, 1)
        th = np.radians(E["stemAngle"][0] + (E["stemAngle"][1] - E["stemAngle"][0]) * np.sqrt(u))
        d1 = -np.tan(th)
        for x, name, zy, yc in self.stations:
            if xa + 0.05 < x < xf - 0.05 and y > yc:
                pts.append((x, float(np.interp(y, zy[:, 1], zy[:, 0]))))
        pts.append((xf, 0.0))
        pts = np.array(sorted(pts))
        return pts[:, 0], pts[:, 1], d0, d1

    def _rising_x(self, y, aft):
        """Where the rising line is at height y, aft or forward of the lowest station."""
        xs = np.linspace(self.rx[0], self.rx[-1], 4000)
        ys = self.rising(xs)
        k = int(np.argmin(ys))
        if aft:
            seg_x, seg_y = xs[:k + 1][::-1], ys[:k + 1][::-1]
        else:
            seg_x, seg_y = xs[k:], ys[k:]
        if y <= seg_y[0]:
            return float(seg_x[0])
        return float(np.interp(y, seg_y, seg_x))

    def z_at(self, x, y):
        """The moulded half-breadth at (x, y) from the waterline field (NaN outside the hull)."""
        i0 = min(max(int(np.searchsorted(self.levels, y, "right")) - 1, 0), len(self.levels) - 2)
        j0 = min(max(int((x - self.xg[0]) / (self.xg[1] - self.xg[0])), 0), len(self.xg) - 2)
        a = (y - self.levels[i0]) / (self.levels[i0 + 1] - self.levels[i0])
        b = (x - self.xg[j0]) / (self.xg[j0 + 1] - self.xg[j0])
        Z = self.Z
        return float((Z[i0, j0] * (1 - b) + Z[i0, j0 + 1] * b) * (1 - a) + (Z[i0 + 1, j0] * (1 - b) + Z[i0 + 1, j0 + 1] * b) * a)

    # ------------------------------------------------------------------------------------------- columns
    def y_low(self, x):
        """The hull's lowest point on column x: on the rising line, the post or the stem (z = 0), or None where the
        column's lowest point is not on the centreline (under the transom)."""
        if x < self.rx[0]:
            if x >= float(self.x_rabbet(self.foot)):
                return float(self.jy_aft + (self.rx[0] - x) / self.post_k)  # up the post's rabbet
            return None
        if x > self.rx[-1]:
            return float(np.interp(x, self.stem[:, 0], self.stem[:, 1]))
        return float(self.rising(x))

    def edge_half(self, x):
        """How far out the planks' inner edge lies on column x: in the rabbet, which runs out to the post's side over
        its last quarter metre under the transom's foot."""
        out = np.clip(1.0 - (x - float(self.x_rabbet(self.foot))) / 0.25, 0.0, 1.0)
        return self.c + (self.w2 - self.c) * out

    def edge_breadth(self, x, y):
        """The half-breadth at heights y of column x where the waterline field has none (NaN: none there either)."""
        return np.full(len(y), np.nan)

    def section(self, x):
        """The column's section as (n, 3) points from its lowest point up, z >= 0."""
        k = np.searchsorted(self.xg, x)
        t = (x - self.xg[k - 1]) / (self.xg[k] - self.xg[k - 1])
        z = self.Z[:, k - 1] * (1 - t) + self.Z[:, k] * t
        yl, ys = self.y_low(x), self.levels
        if yl is not None:
            ys, z = ys[ys > yl + 1e-6], z[ys > yl + 1e-6]
            n = int(np.argmax(np.r_[~np.isnan(z), True]))
            edge = np.r_[yl + 1e-6, ys[:n]]                  # the field's last cell is cut by the post's or the stem's line
            ys, z = np.r_[yl, edge, ys[n:]], np.r_[0.0, self.edge_breadth(x, edge), z[n:]]
            lip = z[1] - self.edge_half(x) if x < self.rx[0] else 0.0
            if lip > 0.0:                                    # a bluff end on the post: the boards cut its corner
                keep = ys > yl + 2.0 * lip
                ys, z = np.r_[yl, edge[0], ys[keep]], np.r_[0.0, self.edge_half(x), z[keep]]
        ok = ~np.isnan(z)
        ys, zs = ys[ok], z[ok]
        P = np.stack([np.full(len(ys), x), ys, zs], 1)
        return shapes.dedupe(P)

    # ------------------------------------------------------------------------------------------- strakes
    def _boundary(self):
        """The outlines the strakes land on, aft and fore, as (sigma, x, y, z) from their junctions up."""
        ys = np.linspace(self.jy_aft, self.foot, 60)
        post = np.stack([self.x_rabbet(ys), ys, 0 * ys], 1)
        ye = np.unique(np.concatenate([np.linspace(self.foot, self.top, 80),
                                       [k for k in self.bends() if self.foot < k < self.top]]))
        edge =np.stack([self.x_after(ye) - self.C["transom"]["plank"], ye, self.transom_half(ye)], 1)
        foot = np.stack([np.full(40, edge[0, 0]), np.full(40, self.foot), np.linspace(0, edge[0, 2], 40)], 1)
        aft = shapes.dedupe(np.vstack([post, foot[1:], edge[1:]]))
        k = int(np.searchsorted(self.stem[:, 1], self.jy_fore))
        x0 = float(np.interp(self.jy_fore, self.stem[:, 1], self.stem[:, 0]))
        fore = np.vstack([[[x0, self.jy_fore, 0.0]],
                          np.stack([self.stem[k:, 0], self.stem[k:, 1], 0 * self.stem[k:, 0]], 1)])
        return aft, shapes.dedupe(fore)

    def _strake_param(self):
        self.b_aft, self.b_fore = self._boundary()
        self.G = None
        sm = self.section(self.C["mould"]["master"])
        self.G = self._girth_to_ref(sm)
        out = []
        for B in (self.b_aft, self.b_fore):
            sig = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(B, axis=0), axis=1))])
            out.append((sig, self._girth_to_ref(B, sig)))
        (self.sig_aft, self.S_aft), (self.sig_fore, self.S_fore) = out

    def _girth_to_ref(self, P, s=None):
        if s is None:
            s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        f = P[:, 1] - self.y_ref(P[:, 0])
        i = int(np.nonzero(f >= 0)[0][0])
        if i == 0:
            return 0.0
        t = f[i - 1] / (f[i - 1] - f[i])
        return float(s[i - 1] + t * (s[i] - s[i - 1]))

    def v_bottom(self, P):
        """v at a section's lowest point: 0 on the rising line; along the post and the stem by their outline."""
        p = P[0]
        x = p[0]
        if self.rx[0] <= x <= self.rx[-1] and abs(p[2]) < 1e-9:
            return 0.0
        aft = x < self.C["mould"]["master"]
        B, sig, S = (self.b_aft, self.sig_aft, self.S_aft) if aft else (self.b_fore, self.sig_fore, self.S_fore)
        d = np.linalg.norm(B - p, axis=1)
        i = int(np.argmin(d))
        # the nearest point on the polyline's two segments at i
        best, sb = d[i], sig[i]
        for j in (i - 1, i):
            if 0 <= j < len(B) - 1:
                a, b = B[j], B[j + 1]
                t = float(np.clip(np.dot(p - a, b - a) / np.dot(b - a, b - a), 0, 1))
                q = a + t * (b - a)
                dd = np.linalg.norm(p - q)
                if dd <= best:
                    best, sb = dd, sig[j] + t * (sig[j + 1] - sig[j])
        a = float(self.C.get("planking", {}).get("fair", 0.0) or 0.0)
        if sb <= S and a > 0:
            # the seams' ends start up the stem and the post slowly (zero slope where they leave the keel), so a
            # seam does not kink there: s^2 (S + a) / ((s + a) S^2), 0 at the keel and 1 at the reference line
            return sb * sb * (S + a) / ((sb + a) * S * S)
        return sb / S if sb <= S else 1.0 + (sb - S) / self.G

    def v_of(self, P):
        """v at every point of a column's section, counted from where the section meets the hull's aft or fore
        outline. Under the counter the section's lowest point is only where the waterline field's sampling ends
        (it steps from column to column), so there v is counted from the point at the transom's edge height."""
        s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        p0, s0 = P[0], 0.0
        x = float(P[0, 0])
        if abs(P[0, 2]) > 1e-9 and x < float(self.x_rabbet(self.foot)):
            ye = float(self.y_after(x + self.C["transom"]["plank"]))
            k = np.nonzero(P[:, 1] >= ye)[0]
            if P[0, 1] < ye and len(k):
                k = int(k[0])
                t = (ye - P[k - 1, 1]) / (P[k, 1] - P[k - 1, 1])
                p0 = P[k - 1] + t * (P[k] - P[k - 1])
                s0 = s[k - 1] + t * (s[k] - s[k - 1])
        vb = self.v_bottom(p0[None])
        u = s - s0
        if vb >= 1.0:
            return vb + u / self.G
        sref = self._girth_to_ref(P, s) - s0
        return np.where(u <= sref, vb + (1 - vb) * u / max(sref, 1e-9), 1.0 + (u - sref) / self.G)

    def at(self, x, v):
        """Points of rows v (array) on column x: (n, 3); NaN where a row is not on the column."""
        P = self.section(x)
        vv = self.v_of(P)
        v = np.atleast_1d(np.asarray(v, float))
        out = np.stack([np.interp(v, vv, P[:, a]) for a in range(3)], 1)
        out[(v < vv[0] - 1e-12) | (v > vv[-1] + 1e-12)] = np.nan
        return out

    # ------------------------------------------------------------------------------------------- the sheer
    def sheer(self, x):
        segs = self.C["sheer"]["segments"]
        x = np.asarray(x, float)
        y = np.full_like(x, segs[-1]["top"])
        x0, top0 = -np.inf, segs[0].get("from", segs[0]["top"])
        for n, s in enumerate(segs):
            x1, t = s["to"], s["top"]
            m = (x <= x1) if n == 0 else ((x > x0) & (x <= x1))
            if n == 0:
                xs0 = float(self.x_after(self.top))
                u = np.clip((x[m] - xs0) / (x1 - xs0), 0, 1)
                y[m] = top0 + (t - top0) * u
            else:
                u = (x[m] - x0) / (x1 - x0)
                y[m] = shapes.ease(s["ease"], top0, t, u)
            x0, top0 = x1, t
        return y
