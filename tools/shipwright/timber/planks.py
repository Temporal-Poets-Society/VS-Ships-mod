"""Stage 6: the hull's planking, strake by strake, laid off at the master section and run fore and aft as bent boards.

Seams. They are laid off by `lining`: from the wale's line (`sheer.wale`, level with the main deck's floor through the
waist) down to the keel's rabbet, strake by strake, each a straight-running board against the one before; where they end
on the stem, the post and the transom follows from the hull. Above the wale's line the bulwark's strakes run alongside
it up to the waist's rail, and the castles' lie evenly between those and the sheer's rails (see `_castles`).

Planks. A strake is present on a column where its lower seam is above the boundary (the rabbet, or the transom's
plane) and it is at least `nib` wide below the sheer. Where it gets narrower than that it ends square on the last
frame station before, and the strake below (the garboard's neighbour above) takes its width from there on: that
plank is butted there too and continues wider (nibbing, never a sliver). A strake is cut along the sheer where that
comes down over it. Each plank is lofted through rings on the lattice's columns: points evenly in girth between its two
edges on the moulded surface (bedded `bed` outward) and the same points a plank's thickness out along the section's
normal, so it has four long edges and smooth faces; where the section turns into a hollow sharper than `crossTurn`
degrees across the plank (beside the post, at the transom's corner) the board spans it. Where its lower seam meets
the boundary the plank runs on along it, its lower edge in the rabbet or cut on the transom's plane, column by column
until its upper edge meets the boundary too: a hood end that narrows to an edge (`mesh.ends` names those rings for
the shape check). The strakes named in `planking.wales` are wales: laid in the same seams, `scantlings.wale.thick`
thicker, standing proud of their neighbours, their lengths joined by `wales.scarf`, where it is given. Strakes are cut into planks `butts.plankLength`
long, butted on frame stations, the butts of neighbouring strakes `butts.shift` frames apart.
"""
from functools import partial

import numpy as np

from scipy.interpolate import CubicSpline
from scipy.optimize import brentq

from . import lining
from . import mesh as M
from .parts import Timber, settle, settle_between


def _line(r, x):
    """The height at x of the straight line through (r[0], r[1]) and (r[2], r[3])."""
    return r[1] + (r[3] - r[1]) * (x - r[0]) / (r[2] - r[0])


class Scarf:
    """A flat level scarf between two lengths of a wale: the after one lies under the fore one, from x0 to x1, on one straight slanting
    face that ends in a square nib each way, `nib` of the wale's height."""

    def __init__(self, x, x0, x1, nib):
        self.x, self.x0, self.x1, self.nib = x, x0, x1, nib

    def face(self, x, lo, hi):
        """The girth of the two lengths' common face on column x of a wale from lo to hi."""
        return lo + (hi - lo) * float(np.interp(x, [self.x0, self.x1], [1 - self.nib, self.nib]))


class Planking:
    def __init__(self, hull, lat, bb, transom, frames, C, seams=None):
        self.H, self.L, self.B, self.T, self.F, self.C = hull, lat, bb, transom, frames, C
        P = C.get("planking", {})
        P = P if isinstance(P, dict) else {}
        Bt = P.get("butts", {})
        self.width = P.get("width", 0.30)
        self.nib = P.get("nib", 0.10)
        self.edge_set = P.get("edgeSet", 0.02)
        self.wale_tol = P.get("waleTol", 0.02)
        self.cross = P.get("crossTurn", 12.0)
        self.castle_width = P.get("castleWidth", self.width)
        self.bed = P.get("bed", 0.003)
        self.length = Bt.get("plankLength", 7.5)
        self.stagger = int(Bt.get("shift", 3))
        self.from_end = Bt.get("fromEnd", 1.5)               # no butt nearer a strake's end than this
        self.t = lat.plank
        self.wales = P.get("wales", {})                      # strakes: hull down from the wale's line, castles up from it
        self.tw = lat.plank + lat.wale
        self.tc = lat.plank + self.wales.get("castleThick", lat.wale)
        self.ykt = hull.ykt
        self.master = C["mould"]["master"]
        self.dense, self.dense_fore = 0.03, 0.05
        self._base, self._arcs = {}, {}
        self.turns = set()                                   # the columns at the corners of the side's top

    # ------------------------------------------------------------------------------------------ columns
    def plan_columns(self):
        """Closer columns where the strakes run out against the raked post and transom aft and along the stem
        forward. Call before the lattice is frozen."""
        L, B = self.L, self.B
        x1 = float(self.H.x_after(self.T.foot)) + self.T.depth + 0.6
        x2 = self.C["backbone"]["keel"]["fore"] - 0.5
        top = []                                             # where the side's top turns, and closer where it is steep
        if hasattr(self.H, "O") and "top" in self.H.O.P["grid"]:
            K = [(p[0] + self.H.XS, p[1]) for p in self.H.O.P["grid"]["top"]]
            top = [x for (a, p), (b, q) in zip(K[:-1], K[1:]) for x in np.linspace(a, b, 41 if abs(q - p) > 0.4 * (b - a) else 2)]
            self.turns = {round(x, 6) for x, _ in K}
        L.add_columns(list(np.arange(L.xs[0], x1, self.dense)) + list(np.arange(x2, float(B.outer[:, 0].max()), self.dense_fore)) +
                      [x for x in top if L.xs[0] < x < L.xs[-1]])
        self._layout()

    def _plane_y(self, x):
        """The height of the post's after face (the transom planking's inside) at x."""
        return float(self.H.y_after(x))

    def base(self, x):
        """A column's section for the planking: arc s, heights, the boundary below (rabbet or transom plane) and
        the top (the sheer). None where there is no planking."""
        key = round(float(x), 6)
        if key in self._base:
            return self._base[key]
        c = self.L.col(key)
        out = None
        if not c.free:
            y, s = c.P[:, 1], c.s
            if np.all(np.diff(y) > 0):
                # the rabbet's inner edge; off the post's rabbet (under the counter) the post's side itself
                v_rab = c.rows["rabbetIn"] if c.centre else c._first(c.P[:, 2], self.L.w2)
                s_rab = float(np.interp(v_rab, c.v, s))
                y_rab = float(np.interp(s_rab, s, y))
                yp = self._plane_y(key) if key < self.master else -np.inf
                plane = yp > y_rab
                yb = max(y_rab, yp)
                if yb < y[-1] - 1e-3:
                    out = dict(c=c, x=key, y=y, s=s, s_rab=s_rab, y_rab=y_rab, yb=yb, plane=plane,
                               sb=float(np.interp(yb, y, s)), st=float(s[-1]), yt=float(y[-1]))
        self._base[key] = out
        return out

    @staticmethod
    def s_of(b, y):
        return float(np.interp(y, b["y"], b["s"]))

    @staticmethod
    def y_of(b, s):
        return float(np.interp(s, b["s"], b["y"]))

    @staticmethod
    def point(b, s, d):
        """The points at arcs s on a column's section, d out square to the hull."""
        return b["c"].out(s, d)

    def s_at_height(self, b, y, d):
        """The arc s where the layer d out from the section reaches height y (first crossing from below)."""
        c = b["c"]
        n = np.stack([c.N[:, 1], c.N[:, 0]], 1)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        q = c.P[:, 1] + d * n[:, 0]
        k = np.nonzero(q >= y)[0]
        if len(k) == 0 or k[0] == 0:
            return self.s_of(b, y)
        k = int(k[0])
        t = (y - q[k - 1]) / (q[k] - q[k - 1])
        return float(c.s[k - 1] + t * (c.s[k] - c.s[k - 1]))

    # ------------------------------------------------------------------------------------------ the seams
    def _layout(self):
        """The seams, numbered up from the keel's rabbet: the strakes lined off below the wale's line, that line, and
        the castles' above it."""
        H = self.H
        y = lambda x: float(H.y_wale(x))
        xa, xf = self.master, self.master                    # the line from the stern's after face to the stem
        while xa > float(H.x_after(y(xa))):
            xa -= 0.01
        while xf < float(np.interp(y(xf), H.stem[:, 1], H.stem[:, 0])):
            xf += 0.01
        cols = lining.columns(xa + 0.05, xf - 0.03)
        yw = lining.wale(H.section, cols, np.array([y(x) for x in cols]), 0.5 * self.edge_set, self.wale_tol)
        self._wale = CubicSpline(cols, yw, bc_type="natural")
        self._wale_x = (float(cols[0]), float(cols[-1]))
        S = lining.Sections(H.section, cols, yw, 1.25 * float(self._section(self.master)[0][-1]))
        g = float(np.interp(self.master, cols, S.low))
        n = max(1, int(round(g / self.width)))
        kb = self.C["backbone"]["keel"]
        carved, room = self.B.carved, None
        if carved:
            room = np.array([self._rabbet_s(x) + carved.strake(x) for x in cols]), carved.P["strakes"]
        G, self.lining = lining.line_off(S, (kb["aft"], kb["fore"]), n, g / n, self.edge_set, garboard=room)
        self._laid = []
        for q in G[::-1]:                                    # from the garboard's upper seam up to the wale's line
            ok = np.isfinite(q)
            self._laid.append((float(cols[ok][0]), float(cols[ok][-1]), CubicSpline(cols[ok], q[ok])) if ok.sum() > 3
                              else None)
        self._laid = [f for f in self._laid if f is not None]
        self.kinds = [("keel", None)] + [("laid", i) for i in range(len(self._laid))]
        self._castles()
        self.kinds += [("castle", k) for k in range(1, self.n_castle + 1)]

    def thick(self, k, x):
        """Strake k's thickness at x: a wale's, or a plank's."""
        n = len(self._laid)                                  # the strakes below the wale's line: 0 .. n - 1
        if k < n:
            w = (n - 1 - k) in self.wales.get("hull", [])
        else:
            return self.tc if (k - n - self.n_bulwark) in self.wales.get("aft" if x < self.x_waist else "fore", []) else self.t
        return self.tw if w else self.t

    def strake_at(self, x, y):
        """(strake, its arc span) at height y on column x; None off the planking."""
        b, S = self.base(x), self.seams(x)
        if b is None:
            return None
        s = self.s_at_height(b, y, self.t)
        for k in range(len(S) - 1):
            if np.isfinite(S[k]):
                lo, hi = self.band(x, k, k + 1)
                if lo <= s < hi:
                    return k, lo, hi
        return None

    def wale_y(self, x):
        """The wale's line at x, carried on straight past its ends."""
        a, b = self._wale_x
        e = min(max(x, a), b)
        return float(self._wale(e) + (x - e) * self._wale(e, 1))

    def _section(self, x):
        """A column's whole section, uncut by the sheer: girth from its lowest point, heights."""
        k = round(float(x), 6)
        if k not in self._arcs:
            Q = self.H.section(k)
            self._arcs[k] = (np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))], Q[:, 1])
        return self._arcs[k]

    def _rabbet_s(self, x):
        """The girth where a section comes out of the backbone."""
        z, half = self.H.section(round(float(x), 6))[:, 2], self.H.edge_half(x)
        k = int(np.argmax(z >= half)) + 1
        return float(np.interp(half, z[:k], self._section(x)[0][:k]))

    def garboard_edge(self, x):
        """The girth of the lowest strake's upper seam at x."""
        return self._seam_s(x, "laid", 0)

    def _over_wale(self, h, x):
        return self.wale_y(x) + h

    def _castles(self):
        """The strakes above the wale's line. First the bulwark's, alongside the wale's line at its own width up to the
        waist's rail, so the waist's seams are level with its deck, and the same strakes on to both ends. Above them the
        castles'. The sheer is drawn as rails (level or straight sloping runs) joined by ramps; the
        waist's rail is the lowest. Each castle is a stack of tiers, each from one rail's line to the next one's
        above it (the waist to the quarterdeck, the quarterdeck to the poop; the waist to the forecastle), the
        lines carried straight on over the ramps and the ship. A tier is divided into whole strakes near
        `castleWidth` wide at the middle of its upper rail, its seams evenly between its two lines, the lowest
        the bulwark's top; each strake runs until the sheer's ramp cuts it, and ends cut along the ramp."""
        H = self.H
        rails = []
        if hasattr(H, "O"):                                  # the outline's lines, in the builder's frame
            rails = [(a + H.XS, b - H.O.under, c + H.XS, d - H.O.under) for a, b, c, d in H.O.strake_lines().values()]
            segs = []
        else:
            segs = self.C["sheer"]["segments"]
            x0, y0 = float(H.x_after(H.top)), segs[0].get("from", segs[0]["top"])
        for sg in segs:
            x1, y1 = float(sg["to"]), float(sg["top"])
            if sg["ease"] in ("level", "line"):
                rails.append((x0, y0, x1, y1))
            x0, y0 = x1, y1
        waist = min(rails, key=lambda r: r[1] + r[3])
        self.x_waist = 0.5 * (waist[0] + waist[2])
        h = _line(waist, self.x_waist) - self.wale_y(self.x_waist)
        self.n_bulwark = nb = int(round(h / self.castle_width))
        rail = partial(self._over_wale, h) if nb else self.wale_y
        self.tiers = {}
        n_max = 0
        for end, side in (("aft", lambda r: r[2] <= waist[0] + 1e-6), ("fore", lambda r: r[0] >= waist[2] - 1e-6)):
            up = sorted((r for r in rails if side(r)), key=lambda r: 0.5 * (r[1] + r[3]))
            lo, tiers, k = rail, [(0, nb, self.wale_y, rail)], nb
            for hi in up:
                xm = 0.5 * (hi[0] + hi[2])
                top = partial(_line, hi)
                n = max(1, int(round((top(xm) - lo(xm)) / self.castle_width)))
                tiers.append((k, n, lo, top))
                k += n
                lo = top
            self.tiers[end] = tiers
            n_max = max(n_max, k)
        self.n_castle = n_max

    def _castle_y(self, x, k):
        """The height of seam k above the wale's line (1 the lowest) on column x; inf above the castle's top rail, and where
        the rail, carried on over the waist, lies below the one under it: there is no castle there."""
        for k0, n, lo, hi in self.tiers["aft" if x < self.x_waist else "fore"]:
            if k0 < k <= k0 + n:
                return np.inf if hi(x) <= lo(x) else float(lo(x) + (k - k0) / n * (hi(x) - lo(x)))
        return np.inf

    def seams(self, x):
        """The seams' arc positions on a column: nan where a seam has ended (below the boundary), inf above the
        sheer."""
        b = self.base(x)
        if b is None:
            return None
        if "S" in b:
            return b["S"]
        S = np.full(len(self.kinds), np.nan)
        for j, (kind, val) in enumerate(self.kinds):
            if kind == "keel":
                S[j] = b["sb"] if (not b["plane"] if self.B.carved else b["yb"] <= self.ykt + 3e-3) else np.nan
                continue
            s = self._seam_s(b["x"], kind, val)
            if s > b["st"] - 1e-3:
                S[j] = np.inf
            elif s > b["sb"] + 1e-4:
                S[j] = s
        b["S"] = S
        return S

    def _seam_s(self, x, kind, val):
        """A seam's girth on a column's section, counted from its lowest point and uncut by the sheer; nan where it
        does not run."""
        s, y = self._section(x)
        if kind == "castle":
            return float(np.interp(self._castle_y(x, val), y, s, right=np.inf))
        a, b, f = self._laid[val]
        e = min(max(x, a), b)
        if abs(x - e) > 0.5:
            return np.nan
        return float(np.interp(self.wale_y(x), y, s) - f(e) - (x - e) * f(e, 1))      # straight on past its ends

    def present(self, x, j):
        S = self.seams(x)
        if S is None or not np.isfinite(S[j]):
            return False
        return j == 0 or S[j] > self.base(x)["sb"] + 1e-5

    def _gone(self, x, j):
        """Seam j has run into the boundary on column x (not merely above the sheer)."""
        S = self.seams(x)
        return S is None or np.isnan(S[j]) or (not np.isinf(S[j]) and not self.present(x, j))

    def band(self, x, a, top):
        """Arc span on column x from seam a to seam `top` (None: the sheer), cut by the sheer."""
        b = self.base(x)
        S = self.seams(x)
        lo = S[a]
        hi = b["st"] if top is None or top >= len(S) else S[top]
        hi = b["sb"] if np.isnan(hi) else min(hi, b["st"])
        return lo, hi

    # ------------------------------------------------------------------------------------------ runs
    def _runs(self, xs, k):
        """The strake's runs: (first, last) station indices and each end's kind: 'boundary' (it ends along the
        backbone or the transom), 'sheer' (it runs out under the sheer, cut along it), 'nib', or 'wing': the lowest strake
        square against the one carved in the keel."""
        ok, carved = [], self.B.carved if k == 0 else None
        for x in xs:
            if not self.present(x, k) or carved and carved.over(x, inside=True):
                ok.append(False)
                continue
            lo, hi = self.band(x, k, k + 1)
            S = self.seams(x)
            cut = k + 1 < len(S) and np.isinf(S[k + 1])          # its upper edge cut by the sheer
            ok.append(hi - lo >= self.nib or (cut and hi - lo > 1e-4))
        runs, i = [], 0
        stations = set(self.stations[k])
        while i < len(xs):
            if not ok[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(xs) and ok[j + 1]:
                j += 1
            ends = []
            for idx, d in ((i, -1), (j, 1)):
                nb = idx + d
                if carved and 0 <= nb < len(xs) and carved.over(xs[nb], inside=True):
                    ends.append("wing")
                elif carved or nb < 0 or nb >= len(xs) or self._gone(xs[nb], k):      # (a sawn garboard lies in its groove to its tip)
                    ends.append("boundary")
                elif np.isinf(self.seams(xs[nb])[k]):
                    ends.append("sheer")
                else:
                    ends.append("nib")
            a, b_ = i, j
            if ends[0] == "nib":
                cand = [q for q in range(i, j + 1) if round(xs[q], 6) in stations]
                a = cand[0] if cand else j + 1
            if ends[1] == "nib":
                cand = [q for q in range(i, j + 1) if round(xs[q], 6) in stations]
                b_ = cand[-1] if cand else i - 1
            if b_ > a and xs[b_] - xs[a] >= 0.4:
                runs.append([a, b_, ends[0], ends[1]])
            i = j + 1
        return runs

    def _landing(self, xc, k):
        """Where strake k may end on a station's frame (Frames.landing)."""
        b = self.base(xc)
        if b is None or not self.present(xc, k):
            return xc
        lo, hi = self.band(xc, k, k + 1)
        return self.F.landing(xc, float(np.interp(0.5 * (lo + hi), b["c"].s, b["c"].v)))

    def _covered(self, k, x):
        return any(self.xs[r[0]] - 1e-9 <= x <= self.xs[r[1]] + 1e-9 for r in self.runs.get(k, []))

    def _top(self, k, x):
        """The seam a plank of strake k reaches up to at x: its own upper seam, or beyond the strakes above it that
        are not planked there (they ran out narrow: it takes their width)."""
        j = k + 1
        while j < len(self.kinds) - 1:
            if self._covered(j, x):
                return j
            j += 1
        return None

    def _under_sheer(self, k, x, top):
        """The seam a plank of strake k reaches up to on column x: its piece's, or lower where a strake above that
        runs out under the sheer has begun (its width grows from nothing there, so the edge does not jump)."""
        for j in range(k + 1, len(self.kinds) - 1 if top is None else top):
            for r in self.runs.get(j, []):
                if "sheer" in r[2:] and self.xs[r[0]] - 1e-9 <= x <= self.xs[r[1]] + 1e-9:
                    return j
        return top

    # ------------------------------------------------------------------------------------------ rings
    def _ring(self, b, lo, hi, m, t, lo_o=None):
        """A plank's section on a column: m points evenly in girth from lo to hi on the moulded surface (bedded),
        and the same out by the plank's thickness t (from lo_o where its edge is cut on the transom's plane). Where
        the surface turns into a hollow sharper than a board bends across its width (beside the post, at the
        transom's corner) the board spans it. A wale's edges have one point more, where a plank's outside would be: it
        lies in the rabbet like a plank and stands proud only outside it."""
        hood = b["c"].centre and self.B.hood_edge(b["x"]) is not None
        if hood:                                             # a hood end's outside starts where it comes out of the rabbet
            lo_o = min(hi, max(lo, self.B.hood_girth(b["c"], t)))
        u = np.linspace(lo, hi, m)
        n = np.array([0.0, np.interp(0.5 * (lo + hi), b["c"].s, b["c"].N[:, 1]),
                      np.interp(0.5 * (lo + hi), b["c"].s, b["c"].N[:, 0])])
        si = self._span(self.point(b, u, self.bed), n)
        so = self._span(self.point(b, u if lo_o is None else np.linspace(lo_o, hi, m), t), n)
        parts = [si, so[::-1]]
        if t > self.t:
            lo_m = lo if lo_o is None else hi if lo_o >= hi else min(hi, max(lo, self.B.hood_girth(b["c"], self.t))) if hood \
                else self.s_at_height(b, b["yb"], self.t)
            parts = [si, self.point(b, hi, self.t)[None], so[::-1], self.point(b, lo_m, self.t)[None]]
        if hood:
            for p in parts[1:]:
                p[:, 2] = np.maximum(p[:, 2], self.L.w2)         # a hood end's outside lies on the stem's side
        return np.vstack(parts)

    def _span(self, Q, n):
        """A section's points with every hollow corner sharper than `cross` spanned straight, respaced evenly."""
        d = np.diff(Q, axis=0)
        d = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        if ((d[:-1] * d[1:]).sum(1) > np.cos(np.radians(self.cross))).all():
            return Q
        keep = [0]
        for i in range(1, len(Q)):
            keep.append(i)
            while len(keep) >= 3:
                a, c, e = Q[keep[-3]], Q[keep[-2]], Q[keep[-1]]
                d1, d2 = c - a, e - c
                l1, l2 = np.linalg.norm(d1), np.linalg.norm(d2)
                if l1 < 1e-9 or l2 < 1e-9:
                    break
                turn = np.degrees(np.arccos(np.clip(d1 @ d2 / (l1 * l2), -1, 1)))
                if turn > self.cross and (c - 0.5 * (a + e)) @ n < 0:
                    del keep[-2]
                else:
                    break
        if len(keep) == len(Q):
            return Q
        P = Q[keep]
        sl = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        f = np.linspace(0, sl[-1], len(Q))
        return np.stack([np.interp(f, sl, P[:, a]) for a in range(3)], 1)

    def _lower(self, b, a, t):
        """A plank's lower edge on a column: its seam, or the boundary once the seam has run into it; with the
        outside's start (on the transom's plane the cut is in the plane) and whether it is on the boundary."""
        S = self.seams(b["x"])
        if a != 0 and np.isfinite(S[a]) and S[a] > b["sb"] + 1e-5:
            return S[a], None, False
        lo_o = self.s_at_height(b, b["yb"], t) if b["plane"] else None
        return b["sb"], lo_o, True

    def _sheer_end(self, i_b, k, d, m, t):
        """Where its lower seam runs into the sheer (a castle's ramp): the plank's end is cut along the ramp, out to
        an edge there."""
        x0, x1 = self.xs[i_b], self.xs[i_b + d]
        f0, f1 = (self.base(x)["yt"] - self._seam_y(x, k) for x in (x0, x1))
        if not np.isfinite(f1):
            f1 = -1.0
        xe = x0 + (x1 - x0) * np.clip(f0 / max(f0 - f1, 1e-9), 0.0, 1.0)
        be = self.base(xe)
        if be is None:
            return []
        return [self._ring(be, be["st"], be["st"], m, t)]

    def _seam_y(self, x, k):
        kind, val = self.kinds[k]
        if kind == "castle":
            return self._castle_y(x, val)
        s, y = self._section(x)
        return float(np.interp(self._seam_s(x, kind, val), s, y))

    def _clear(self, R):
        """Aft, no point of a plank's end abaft the transom's planking plane."""
        if R[0, 0] < self.master:
            R = R.copy()
            R[:, 0] = np.maximum(R[:, 0], self.H.x_after(R[:, 1]))
        return R

    def _leave(self, j, x0, x1):
        """Where seam j runs into the backbone's rabbet between two columns (x0 nearer midships): the planks on both
        sides of it have their corner there. None where it does not, or on the transom."""
        if j is None or not 0 < j < len(self.kinds):
            return None
        b0, b1 = self.base(x0), self.base(x1)
        if b0 is None or b1 is None or b0["plane"] or b1["plane"]:
            return None
        g0, g1 = (self._seam_s(x, *self.kinds[j]) - b["sb"] for x, b in ((x0, b0), (x1, b1)))
        if not (g0 > 0.0 and g1 < 0.0):
            return None
        return brentq(lambda x: self._seam_s(x, *self.kinds[j]) - self.base(x)["sb"], x0, x1, xtol=1e-6)

    def _end_rings(self, i_b, a, top, d, m, t):
        """Beyond the last column where its lower seam is clear of the boundary (d = -1 aft, +1 fore), the plank
        runs on along the boundary, its lower edge there (in the rabbet, or cut on the transom's plane), on every
        column until its upper edge meets the boundary (inside or outside, whichever first): there it ends in an
        edge."""
        xs = self.xs
        lo, hi = self.band(xs[i_b], a, top)
        prev_x, prev_w = xs[i_b], hi - lo
        rings, bpts = [], []
        j = i_b + d
        xl = self._leave(a, xs[i_b], xs[j]) if 0 <= j < len(xs) else None
        xu = self._leave(top, xs[i_b], xs[j]) if xl is not None else None
        if xl is not None and (xu is None or (xu - xl) * d > 0):     # the corner where its lower edge leaves its seam
            b = self.base(xl)
            lo, hi = b["sb"], self.band(xl, a, top)[1]
            if hi - lo > 1e-4:
                rings.append(self._ring(b, lo, hi, m, t))
                bpts.append((xl, b["yb"], False, True))
                prev_x, prev_w = xl, hi - lo
        while 0 <= j < len(xs):
            x = xs[j]
            b = self.base(x)
            if b is None:
                break
            if round(x, 6) not in self.fair:
                j += d
                continue
            lo, lo_o, on = self._lower(b, a, t)
            hi = self.band(x, a, top)[1]
            w = hi - max(lo, lo if lo_o is None else lo_o)
            if w <= 1e-4:
                xe = self._leave(top, prev_x, x)
                xe = prev_x + (x - prev_x) * prev_w / (prev_w - w) if xe is None else xe
                be = self.base(xe)
                if be is not None:
                    hi = self.band(xe, a, top)[1]
                    rings.append(self._clear(self._ring(be, hi, hi, m, t, hi)))
                    bpts.append((xe, self.y_of(be, hi), bool(be["plane"]), bool(be["c"].centre)))
                break
            rings.append(self._clear(self._ring(b, lo, hi, m, t, lo_o)))
            if on:
                bpts.append((x, b["yb"], bool(b["plane"]), bool(b["c"].centre)))
            prev_x, prev_w = x, w
            j += d
        return rings, bpts

    # ------------------------------------------------------------------------------------------ build
    def build(self, ship):
        L, F = self.L, self.F
        xs = [float(x) for x in L.xs if self.base(x) is not None]
        self.xs = xs
        nk = len(self.kinds) - 1
        self.stations = {k: sorted(round(self._landing(s, k), 6) for s in F.stations) for k in range(nk)}
        near = lambda x: min(xs, key=lambda q: abs(q - x))   # a butt lies on a column the planks have
        self.stations = {k: sorted({round(near(x), 6) if abs(near(x) - x) < 0.06 else x for x in v}) for k, v in self.stations.items()}
        self.runs = {k: self._runs(xs, k) for k in range(nk)}
        # the pieces: each run split where a strake above it runs out narrow (it widens there) and at the butts
        nib_x = {k: [xs[r[0]] for r in rs if r[2] == "nib"] + [xs[r[1]] for r in rs if r[3] == "nib"]
                 for k, rs in self.runs.items()}
        per = max(1, int(round(self.length / F.spacing)))
        self.planks = []
        for k in range(nk):
            k0, st_list = (k * self.stagger) % per, self.stations[k]
            for r in self.runs[k]:
                x0, x1 = xs[r[0]], xs[r[1]]
                cuts = sorted({x for j in range(k + 1, nk) for x in nib_x[j] if x0 + 1e-6 < x < x1 - 1e-6})
                pieces, prev = [], x0
                for x in cuts + [x1]:
                    pieces.append([prev, x])
                    prev = x
                for p in pieces:
                    p.append(self._top(k, 0.5 * (p[0] + p[1])))
                merged = [pieces[0]]
                for p in pieces[1:]:
                    if p[2] == merged[-1][2]:
                        merged[-1][1] = p[1]
                    else:
                        merged.append(p)
                fixed = [x for p in merged for x in (p[0], p[1])]
                out = []
                for p in merged:
                    butts = [s for i, s in enumerate(st_list) if (i - k0) % per == 0 and p[0] + 1e-6 < s < p[1] - 1e-6
                             and min(abs(s - f) for f in fixed) >= self.from_end]
                    edges = [p[0]] + butts + [p[1]]
                    for a_, b_ in zip(edges[:-1], edges[1:]):
                        out.append(dict(k=k, x0=a_, x1=b_, top=p[2],
                                        aft=(r[2] == "boundary" and abs(a_ - x0) < 1e-9),
                                        fore=(r[3] == "boundary" and abs(b_ - x1) < 1e-9),
                                        sheer=((r[2] == "sheer" and abs(a_ - x0) < 1e-9),
                                               (r[3] == "sheer" and abs(b_ - x1) < 1e-9))))
                self._scarf(out)
                for i, pl in enumerate(out):
                    pl["prev"] = i > 0
                    pl["next"] = i < len(out) - 1
                self.planks += out
        self._fair()
        self._make(ship)
        self._joints(ship)

    def _scarf(self, pls):
        """The lengths of one wale made to lie over each other where they meet, with `planking.wales.scarf`: as near the butt as
        leaves the channels' posts, which are let in over it, `clear`."""
        P, o = self.wales.get("scarf"), self.C["grid"]["offset"][0]
        posts = [(x - o, ch["uprights"]["wide"] / 2) for ch in self.C.get("channels", []) for x in ch.get("knees", []) if "uprights" in ch]
        near = lambda x: min(self.xs, key=lambda q: abs(q - x))
        for a, b in zip(pls[:-1], pls[1:]):
            x = a["x1"]
            if P and abs(x - b["x0"]) < 1e-9 and a["top"] == b["top"] and self.thick(a["k"], x) > self.t:
                lo, hi = self.band(x, a["k"], self._under_sheer(a["k"], x, a["top"]))
                half = P["long"] * (hi - lo) / 2
                m = min((m for m in self.xs if all(abs(m - p) > half + w + P["clear"] for p, w in posts)), key=lambda m: abs(m - x))
                a["over"] = b["under"] = q = Scarf(x, near(m - half), near(m + half), P["nib"])
                a["x1"], b["x0"] = q.x1, q.x0

    def _tails(self, pl, m, t):
        """A wale's ends in its scarfs: (the rings before its whole length, those after it), up to the seam its body reaches
        there (`_under_sheer`), so a scarf under a higher side does not climb over the strakes begun above it."""
        out = []
        for key, piece in (("under", lambda q, x, lo, hi: (q.face(x, lo, hi), hi)), ("over", lambda q, x, lo, hi: (lo, q.face(x, lo, hi)))):
            q = pl.get(key)
            xs = [x for x in self.xs if q and round(x, 6) in self.fair and q.x0 - 1e-9 <= x <= q.x1 + 1e-9]
            out.append([self._ring(self.base(x), *piece(q, x, *self.band(x, pl["k"], self._under_sheer(pl["k"], x, pl["top"]))), m, t) for x in xs])
        return out

    def _fair(self):
        """The columns the planks are drawn on: where they end, and between as few as the hull's curve needs (`mesh.spare`),
        the same for all of them, so that two planks meet along one seam."""
        scarfs = [p["over"] for p in self.planks if "over" in p]
        ends = {round(x, 6) for p in self.planks for x in (p["x0"], p["x1"])} - {round(x, 6) for q in scarfs for x in (q.x0, q.x1)} | {q.x for q in scarfs} | self.turns
        bs = [self.base(x) for x in self.xs]
        f = np.linspace(0.0, 1.0, 25)
        P = np.stack([self.point(b, b["sb"] + f * (b["st"] - b["sb"]), 0.0) for b in bs], 1)
        keep = [i for i, b in enumerate(bs) if round(b["x"], 6) in ends or b["plane"] != bs[max(i - 1, 0)]["plane"]]
        self.fair = {round(self.xs[i], 6) for i in M.spare(P, M.FAIR, keep)} | {round(x, 6) for q in scarfs for x in (q.x0, q.x1)}

    def _make(self, ship):
        xs = np.array(self.xs)
        count = {}
        for pl in self.planks:
            k, top = pl["k"], pl["top"]
            x0, x1 = pl["under"].x1 if "under" in pl else pl["x0"], pl["over"].x0 if "over" in pl else pl["x1"]      # its whole breadth
            idx = np.array([i for i in np.nonzero((xs >= x0 - 1e-9) & (xs <= x1 + 1e-9))[0] if round(xs[i], 6) in self.fair])
            tops = [self._under_sheer(k, xs[i], top) for i in idx]
            spans = [(xs[i], self.band(xs[i], k, t)) for i, t in zip(idx, tops)]
            pl["tops"] = sorted(set(t for t in tops if t is not None))
            wmax = max(hi - lo for _, (lo, hi) in spans)
            m = int(np.clip(np.ceil(wmax / 0.05) + 1, 6, 14))
            t = self.thick(k, 0.5 * (pl["x0"] + pl["x1"]))
            body = [self._clear(self._ring(self.base(x), lo, hi, m, t)) for x, (lo, hi) in spans]
            bpts = [(x, self.base(x)["yb"], False, True) for x, _ in spans[::4]] if k == 0 else []
            ra, pa = self._end_rings(idx[0], k, tops[0], -1, m, t) if pl["aft"] else ([], [])
            rf, pf = self._end_rings(idx[-1], k, tops[-1], 1, m, t) if pl["fore"] else ([], [])
            if pl["sheer"][0]:
                ra = self._sheer_end(idx[0], k, -1, m, t)
            if pl["sheer"][1]:
                rf = self._sheer_end(idx[-1], k, 1, m, t)
            rings = ra[::-1] + body + rf
            # a thick plank's outer corners lie on the transom's plane (`_clear`) over several sections: those are told
            # apart by the rest of the section, and the corners then set 2 mm apart going forward
            apart = np.median if pl["aft"] else np.min
            keep = [0] + [i for i in range(1, len(rings)) if apart(np.abs(rings[i][:, 0] - rings[i - 1][:, 0])) > 2e-3]
            if pl["aft"]:
                for p, q in zip(keep[:-1], keep[1:]):
                    rings[q][:, 0] = np.maximum(rings[q][:, 0], rings[p][:, 0] + 2e-3)
            ra = [r for r in ra if any(r is rings[i] for i in keep)]
            rf = [r for r in rf if any(r is rings[i] for i in keep)]
            before, after = self._tails(pl, m, t)
            rings, m = self._slim([*before, *(rings[i] for i in keep), *after], m)
            whole = rings[len(before):len(rings) - len(after)]
            pl.update(m=m, bpts=bpts + pa + pf, sel=xs[idx], rings=rings)
            lowr = np.array([r[0] for r in rings])
            upr = np.array([r[m - 1] for r in rings])
            pl["outline"] = np.vstack([lowr[:, :2], upr[::-1, :2]])
            pl["x_lo"] = float(min(lowr[:, 0].min(), upr[:, 0].min()))
            pl["x_hi"] = float(max(lowr[:, 0].max(), upr[:, 0].max()))
            pl["lower"] = (x0 if before else pl["x_lo"], pl["x_hi"])           # along which its own two edges run
            pl["upper"] = (pl["x_lo"], x1 if after else pl["x_hi"])
            for sname, sg in ((" starboard", 1), (" port", -1)):
                j = count.get((k, sg), 0) + 1
                nm = f"strake {k + 1} plank {j}{sname}"
                if sg > 0:
                    mesh = M.loft(rings)
                    mesh.rings = whole                       # its scarfs are cut in it: the shape check looks at the wale
                    mesh.ends = (len(ra), len(rf))
                else:
                    mesh = M.mirrored(mesh)
                if mesh.volume() < 1e-6:
                    continue                                 # nothing left of it under the sheer
                if any(M.edges_report(mesh).values()):
                    ship.dropped.append(nm)
                    continue
                if ship.add(Timber(nm, "garboard" if k == 0 else "wale" if t > self.t else "plank", 6, mesh, grain=(1, 0, 0),
                                   group=f"strake {k + 1}")):
                    count[(k, sg)] = j
                    pl.setdefault("names", {})[sg] = nm

    @staticmethod
    def _slim(rings, m):
        """A plank's rings with as few points across it as its curve needs; a wale's two edge points stay."""
        R = np.array(rings)
        si, so = R[:, :m], R[:, R.shape[1] // 2:][:, :m][:, ::-1]
        at = M.spare(np.concatenate([si, so]), M.FAIR)
        parts = [si[:, at], so[:, at][:, ::-1]]
        if R.shape[1] > 2 * m:
            parts = [parts[0], R[:, m:m + 1], parts[1], R[:, -1:]]
        return list(np.concatenate(parts, axis=1)), len(at)

    # ------------------------------------------------------------------------------------------ joints
    def _yranges(self, pl, xs):
        """The plank's height ranges on columns xs, from its outline: (lowest, highest), nan off it."""
        P = pl["outline"]
        Q, x = np.roll(P, -1, axis=0), np.asarray(xs, float)[:, None]
        dx = Q[:, 0] - P[:, 0]
        on = (np.abs(dx) > 1e-12) & ((P[:, 0] - x) * (Q[:, 0] - x) <= 0)
        y = np.where(on, P[:, 1] + (x - P[:, 0]) / np.where(np.abs(dx) > 1e-12, dx, 1.0) * (Q[:, 1] - P[:, 1]), np.nan)
        hit = on.any(1)
        lo, hi = np.full(len(y), np.nan), np.full(len(y), np.nan)
        lo[hit], hi[hit] = np.nanmin(y[hit], 1), np.nanmax(y[hit], 1)
        return lo, hi

    def _yrange(self, pl, x):
        """The plank's height range on column x; None off it."""
        lo, hi = self._yranges(pl, [x])
        return None if np.isnan(lo[0]) else (float(lo[0]), float(hi[0]))

    def _frame_spans(self, side):
        """The frames' timbers on one side: (name, its faces, [(column, the girths it stands between)])."""
        F, out = self.F, []
        for xc, made in F.names.items():
            for (slab, pname, sname), (fn, lo, hi) in made.items():
                if sname and sname != side:
                    continue
                fa, fb = F.faces(xc, slab)
                on = [(round(c.x, 6), *np.interp([v0, v1], c.v, c.s)) for c, v0, v1 in zip(self.L.span(fa, fb), lo, hi)
                      if not c.free and self.base(c.x) is not None]
                out.append((fn, fa, fb, on))
        return out

    def _joints(self, ship):
        L, F, B, T = self.L, self.F, self.B, self.T
        nk = len(self.kinds) - 1
        by = {}
        for pl in self.planks:
            by.setdefault(pl["k"], []).append(pl)
        trans = [(n, t.mesh.bounds[0, 1], t.mesh.bounds[1, 1]) for n, t in ship.timbers.items()
                 if n.startswith("transom plank")]
        beams = [n for n in ship.timbers if " beam " in n]
        yt = T.yb + T.yh
        for sg, side in ((1, " starboard"), (-1, " port")):
            def nm(pl):
                return pl.get("names", {}).get(sg)
            frames = self._frame_spans(side)
            columns = np.array(sorted({x for _, _, _, on in frames for x, _, _ in on}))
            for k, pls in by.items():
                for i, pl in enumerate(pls):
                    a = nm(pl)
                    if not a:
                        continue
                    # the next plank of the strake, butted
                    if pl["next"] and i + 1 < len(pls) and nm(pls[i + 1]):
                        if "over" in pl:
                            ship.join(a, nm(pls[i + 1]), "scarf", note="a flat level scarf, the after length under, bolted through the frames")
                        else:
                            ship.join(a, nm(pls[i + 1]), "butt", note="butted on a frame")
                    # edge to edge with the planks whose lower seam is its upper one
                    up = pl["top"]
                    for u in set(pl["tops"]) | ({up} if up is not None else set()):
                        for q in by.get(u, []):
                            if nm(q) and min(pl["upper"][1], q["lower"][1]) - max(pl["upper"][0], q["lower"][0]) > 0.005:
                                ship.join(a, nm(q), "seam", note="edge to edge, caulked")
                    # where it widens over strakes that ran out, their planks' square ends against it
                    for j in range(k + 1, up if up is not None else nk):
                        for q in by.get(j, []):
                            nib = [q["x0"]] if not (q["prev"] or q["aft"] or q["sheer"][0]) else []
                            nib += [q["x1"]] if not (q["next"] or q["fore"] or q["sheer"][1]) else []
                            if nm(q) and any(abs(xa - xb) < 1e-6 for xa in (pl["x0"], pl["x1"]) for xb in nib):
                                ship.join(a, nm(q), "butt", note="the strake that ran out, nibbed into it")
            for pl in self.planks:
                a = nm(pl)
                if not a:
                    continue
                x0, x1 = pl["x_lo"], pl["x_hi"]
                # the frames it crosses
                on = columns[(columns >= x0) & (columns <= x1)]
                own = {x: (self.s_of(self.base(x), p), self.s_of(self.base(x), q)) for x, p, q in zip(on, *self._yranges(pl, on)) if not np.isnan(p)}
                for fn, fa, fb, spans in frames:
                    if min(x1, fb) - max(x0, fa) >= 0.01 and \
                            any(x in own and min(own[x][1], g1) - max(own[x][0], g0) > 0.01 for x, g0, g1 in spans):
                        ship.join(a, fn, "fay", gap=self.bed, note="nailed to the frame, bedded")
                for hn, (h0, h1) in F.hawse.items():
                    if hn.endswith(side) and min(x1, h1) - max(x0, h0) > 0.01:
                        ship.join(a, hn, "fay", gap=self.bed, note="its hood end nailed through the hawse piece")
                # the backbone: its lower edge in the keel's rabbet, its hood ends against the post and the stem
                bb = set()
                for x_, y_, plane, centre in pl["bpts"]:
                    if centre and not plane:
                        bb.update(B.pieces_at(x_, y_ - 0.1, y_ + 0.1, side=sg))
                for pn in bb:
                    ship.join(a, pn, "rabbet", gap=self.bed, note="its edge in the rabbet / against the backbone")
                if B.carved and pl["k"] == 1:
                    for pn in B.carved.beside(x0, x1, sg):
                        ship.join(a, pn, "seam", gap=self.bed, note="edge to edge with the strake carved in the keel, caulked")
                # aft, its end on the transom's plane: the planks that cover it, the timbers it lies on, over the
                # heights where its own corners lie on that plane
                if pl["aft"] or any(plane for _, _, plane, _ in pl["bpts"]):
                    V = ship.timbers[a].mesh.V
                    on = V[np.abs(V[:, 0] - self.H.x_after(V[:, 1])) < 1e-4, 1]
                    ends = (float(on.min()), float(on.max())) if len(on) else None
                else:
                    ends = None
                if ends:
                    y0, y1 = ends
                    for tn, ta, tb in trans:
                        if tn.split()[-1] in ("starboard", "port") and not tn.endswith(side):
                            continue
                        if min(y1, tb) - max(y0, ta) > 0.005:
                            ship.join(a, tn, "fay", note="its end under the transom's planking")
                    fashion = [(n, max(a, T.foot), b) for n, a, b in T.fashion_spans(side)]
                    hold = [("yugo", T.yb, yt), *fashion,
                            (f"side counter timber{side}", yt, T.top)]
                    for tn, ta, tb in hold:
                        if tn in ship.timbers and min(y1, tb) - max(y0, ta) > 0.005:
                            ship.join(a, tn, "fay", gap=self.bed, note="nailed to the transom's side timber")
                # the beams' ends inside it
                for bn in beams if not self.C["inner"].get("beamSided") else []:
                    if bn.split()[-1] in ("starboard", "port") and not bn.endswith(side):
                        continue                             # the other side's half of a beam cut at a mast
                    bx = ship.timbers[bn].mesh.bounds
                    if min(x1, bx[1, 0]) - max(x0, bx[0, 0]) < 0.01:
                        continue
                    ys = [r for r in (self._yrange(pl, x) for x in np.linspace(max(x0, bx[0, 0]), min(x1, bx[1, 0]), 5))
                          if r]
                    if ys and min(max(r[1] for r in ys), bx[1, 1]) - max(min(r[0] for r in ys), bx[0, 1]) > 0.005:
                        ship.join(a, bn, "fay", gap=self.bed, note="the beam's end against the planking")
        slant = [n for n, _, _ in trans]
        ends = {n: [k for k in ship.joints if n in k and set(k) & set(slant)] for n, t in ship.timbers.items() if t.kind in ("plank", "wale")}
        kept = dict(ship.joints)
        settle(ship, slant)                                  # declared with all at the strakes' heights: only some cross their ends
        for on in ends.values():                             # a strake that touches none of them is a fault to show, not to take off
            if on and not any(k in ship.joints for k in on):
                ship.joints.update({k: kept[k] for k in on})
        settle_between(ship, [n for n, t in ship.timbers.items() if t.kind in ("plank", "wale")],
                       ["sternpost", *(n for n, t in ship.timbers.items() if t.kind == "fashion piece")])
