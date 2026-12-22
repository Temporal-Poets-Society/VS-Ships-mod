"""Stages 3 and 4: the frames, each a pair of slabs side by side with their butts staggered.

A station's aft slab is the floor (across the keel where the bottom is flat, two half floors where the deadwood
rises between them) with its futtocks above; the fore slab begins with the first futtock, its heel against the
backbone's side, so no butt of one slab is beside a butt of the other. Each timber lies between the moulded surface
SI and the frames' inside CS, between the rows of its butts, from one column (a slab's face) to the next. Abaft the
post's rabbet the frames stand on the transom: their heels are cut by its inside plane, or rest on the wing transom.

With `framing.overlap` or `framing.ribs` (Red Bay 24M; `ribs` with her timbers' own sizes, ribs.py) a frame is single,
and double only where one timber passes the next: its timbers follow each other up the side on alternate slabs, each heel
a lap below the head before it, all lengths in metres along the hull from the frame's heel. The first futtock lies on the floor's side away from the master frame. Toward
the ends the floors still cross the backbone, each a natural fork hewn to a V, as long as it rises no steeper than `crotchSlope`.
"""
import numpy as np

from . import mesh as M
from .backbone import _carve
from .parts import Timber
from .ribs import Ribs, tailed


SLABS = {
    "A": [("floor", None, "floorHead"), ("futtock 2", "floorHead", "futt2Head"), ("futtock 4", "futt2Head", "futt4Head"),
          ("top timber A", "futt4Head", None)],
    "B": [("futtock 1", "futt1Heel", "futt1Head"), ("futtock 3", "futt1Head", "futt3Head"),
          ("futtock 5", "futt3Head", "futt5Head"), ("top timber B", "futt5Head", None)],
}


class Frames:
    RING = 40
    FACET = 1.4                                          # a fork's throat is rounded out to so many times its breadth where it is level

    SEAT = 2.0                                           # the facets beside a flat throat reach out to so many times the backbone's breadth

    def __init__(self, hull, lat, bb, transom, C):
        self.H, self.L, self.B, self.T, self.C = hull, lat, bb, transom, C
        F = C["framing"]
        sc = C["scantlings"]["frame"]
        self.sA, self.sB = sc["sidedFloor"], sc["sidedFutt"]
        self.rows = F.get("rows", {})
        self.bed = 0.004                                 # a heel on the transom's timbers stands this clear of their
                                                         # face (the same plane, cut into triangles differently)
        self.spacing = F["spacing"]
        D = C["designed"]
        m = C["mould"]["master"]
        self.ribs = Ribs.of(C)
        self.lap, self.master = F.get("ribs") or F.get("overlap"), m
        self.flat = None                                 # the run of floors with a flat top, for the keelson
        self.designed = (m - D["aft"] * D["spacing"] - 1e-6, m + D["fore"] * D["spacing"] + 1e-6)
        self.stations = []
        k_lo = int(np.floor((F["from"] - m) / self.spacing))
        k_hi = int(np.floor((F["to"] - m) / self.spacing))
        for k in range(k_lo, k_hi + 1):
            xc = m + k * self.spacing
            self.stations.append(xc)

    def faces(self, xc, slab):
        """The after and the fore face of a station's slab: A abaft the station and B before it, or where the futtocks
        overlap and the station is abaft the master, the other way round."""
        s = self.sA if slab == "A" else self.sB
        return (xc - s, xc) if (slab == "A") != bool(self.lap and xc < self.master - 1e-6) else (xc, xc + s)

    def ends(self, xc):
        """A station's after and fore face."""
        (a, b), (c, d) = self.faces(xc, "A"), self.faces(xc, "B")
        return min(a, c), max(b, d)

    def on_frames(self, xs):
        """Which of the columns xs lie in a frame."""
        E = np.array([self.faces(xc, s) for xc in self.stations for s in "AB"])
        return [i for i, x in enumerate(xs) if ((x > E[:, 0] - 1e-6) & (x < E[:, 1] + 1e-6)).any()]

    def plan_columns(self):
        xs = []
        for xc in self.stations:
            for slab in "AB":
                a, b = self.faces(xc, slab)
                xs += [a, b] + ([0.5 * (a + b)] if self.lap else [])
        self.L.add_columns(xs)

    def landing(self, xc, v):
        """Where planks butt on a frame at row v: the station, or where the futtocks overlap the middle of the timber
        that reaches furthest past v."""
        if not self.lap:
            return xc
        best = (0.0, xc)
        for (slab, _, _), (_, lo, hi) in self.names.get(xc, {}).items():
            a, b = self.faces(xc, slab)
            best = max(best, (min(v - min(lo), max(hi) - v), 0.5 * (a + b)))
        return best[1]

    def plan_floors(self):
        """Which stations' floors cross the keel: where at every column of the station the floor's inside, at the
        backbone's side, does not pass the centreline (the bottom is flat enough for its throat). The deadwood rises
        between the half floors everywhere else. Called once the columns are set; it resets the lattice's columns."""
        L = self.L
        spans = []
        for xc in self.stations:
            a, b = self.ends(xc)
            cols = L.span(a, b)
            if b > self.C["backbone"]["keel"]["fore"] - 1e-9:
                continue                                 # forward of the keel the half frames stand on the forefoot
            if cols and all(c.centre and float(c.layer("CSraw", c.rows["side"])[0, 2]) >= 0.0 for c in cols):
                spans.append((a, b))
        # one run of floors about the master, and the spaces between them: the deadwood begins where they end
        m = self.C["mould"]["master"]
        run = []
        for a, b in sorted(spans, key=lambda s_: abs((s_[0] + s_[1]) / 2 - m)):
            if not run or any(abs(a - b2) < self.spacing or abs(b - a2) < self.spacing for a2, b2 in run):
                run.append((a, b))
        self.floor_stations = sorted(run)
        L.floor_spans = [(min(a for a, _ in run), max(b for _, b in run))] if run else []
        self.flat = L.floor_spans[0] if run else None
        if run and self.lap:
            self._plan_crotches()
        elif run:                                          # the deadwoods end in the space beyond the end floors
            B = self.B
            a0, b0 = L.floor_spans[0]
            B.dw_aft, B.dw_fore = a0 - 2 * B.ramp, b0 + 2 * B.ramp
            L.add_columns([B.dw_aft, B.dw_aft + B.ramp, B.dw_fore - B.ramp, B.dw_fore])
        L.cols = {}

    def _plan_crotches(self):
        """The floors beyond the flat ones, hewn to a V: as far as the backbone's side rises no steeper than
        `crotchSlope`. The deadwood aft begins between two of them, where it is thick enough under them."""
        L, B, F = self.L, self.B, self.C["framing"]
        a0, b0 = self.flat
        side = lambda x: float(L.col(x).layer("SI", L.col(x).rows["side"])[0, 1])
        ends = []
        for d, xs in ((-1, [x for x in self.stations[::-1] if x < a0]), (1, [x for x in self.stations if x > b0])):
            end = a0 if d < 0 else b0
            for xc in xs:
                a, b = self.ends(xc)
                cols = L.span(a, b)
                if not all(not c.free and c.centre and self._crossing(c) is not None for c in cols) \
                        or abs(side(b) - side(a)) / (b - a) > F["crotchSlope"]:
                    break
                end = a if d < 0 else b
            ends.append(end)
        self.floor_stations = [tuple(self.ends(x)) for x in self.stations if ends[0] - 1e-6 < x < ends[1] + 1e-6]
        L.floor_spans = [tuple(ends)]
        thick = [a for a, _ in self.floor_stations if a < a0 and side(a) - B.kt >= F["deadwoodLeast"]]
        B.dw_aft = (max(thick) if thick else ends[0]) - 2 * B.ramp
        B.dw_fore = ends[1] + 2 * B.ramp
        L.add_columns([B.dw_aft, B.dw_aft + B.ramp, B.dw_fore - B.ramp, B.dw_fore, ends[0] - B.CLEAR, ends[1] + B.CLEAR])
        if B.knee:
            B.knee.plan(self, [x for x in self.stations if ends[0] - 1e-6 < x < ends[1] + 1e-6])

    @staticmethod
    def _crossing(c):
        """The row where the frames' inside leaves the centreline on a column; None if it never does."""
        v = c.v[c.v >= c.rows["side"]]
        if len(v) < 2:
            return None
        z = c.layer("CSraw", v)[:, 2]
        k = np.nonzero(z < 0)[0]
        if len(k) == 0:
            return float(v[0])
        k = int(k[-1])
        return None if k + 1 >= len(v) else float(v[k] - z[k] * (v[k + 1] - v[k]) / (z[k + 1] - z[k]))

    # ---------------------------------------------------------------------------------- heels
    def heel(self, col):
        """The lowest row a frame stands on, on a column: the backbone's side, or the transom's inside plane (or the
        wing transom's top where it reaches the column)."""
        T = self.T
        if col.centre:
            y1 = self.B.y_after(col.x - T.depth)         # the transom's timbers' forward face, near the post
            if y1 < T.fp_y0 or y1 <= float(col.layer("SI", col.rows["side"])[0, 1]):
                return col.rows["side"], "backbone"
            v = col.v_at_height(y1 + self.bed)
            return (None, "transom") if v is None else (max(v, col.rows["side"]), "transom")
        y1 = self.B.y_after(col.x - T.depth)             # the transom timbers' forward face
        y2 = self.B.y_after(col.x - T.ys)                # the wing transom's forward face
        yt = T.yb + T.yh
        if y2 < T.yb:
            y, on = y1, "transom"
        elif y2 <= yt:
            y, on = y2, "yugo"                           # against the wing transom's forward face
        elif y1 < yt:
            y, on = yt, "yugo"                           # on its top
        else:
            y, on = y1, "transom"
        v = col.v_at_height(y + (self.bed if on == "transom" else 0.0))
        if v is None:
            return None, on
        return max(v, col.rows["bottom"]), on

    def _marks(self, lo, hi, at):
        """Rows `at` that a timber from lo to hi must be drawn on: (they, how many rows from each to the next, their places)."""
        e = [lo, *at, hi]
        n = [max(3, round(self.RING * (b - a) / (hi - lo))) for a, b in zip(e, e[1:])]
        return at, n, list(np.cumsum([k - 1 for k in n[:-1]]))

    def _ring(self, col, lo, hi, marks=None, foot=None, under=None):
        """`foot`: (the row up to which a heel is hewn thin, its thickness at the end as a part of the whole); `under`: the row its
        outside starts at, where that is not lo."""
        L = self.L

        def rows(a):                                     # evenly in girth, the same count on every column: the ends and
            if not marks:                                # the edges run straight from column to column
                return np.linspace(a, hi, self.RING)
            e = [a, *marks[0], hi]
            return np.r_[a, np.concatenate([np.linspace(p, q, n)[1:] for p, q, n in zip(e, e[1:], marks[1])])]
        r = rows(lo)
        si = col.layer("SI", r if under is None else rows(under))
        cs = col.layer("CS", r[::-1])
        if foot:
            cs = si[::-1] + (cs - si[::-1]) * np.interp(r[::-1], [lo, foot[0]], [foot[1], 1.0])[:, None]
        if under is None and col.centre and abs(lo - col.rows["side"]) < 1e-12:
            si[0, 2] = L.w2
        if hi >= col.rows["top"] - 1e-9:                 # its head, cut level where the side flares
            cs[:, 1] = np.minimum(cs[:, 1], max(si[-1, 1], cs[-1, 1]))
        return np.vstack([si, cs])

    def _floor_ring(self, col, lo, hi, marks=None):
        R = self._ring(col, lo, hi, marks, under=self._corner(col))
        n = len(R) // 2
        si, cs = R[:n], R[n:]
        if self._hewn(col.x):
            cs = self.inside(col, hi, n)[::-1]
        elif self._pinched(col.x):
            cs = self._seat(col, hi, n)[::-1]
        p_cs = cs[::-1].copy()
        p_cs[:, 2] *= -1
        p_si = si[::-1].copy()
        p_si[:, 2] *= -1
        return np.vstack([si, cs, p_cs, p_si])

    def _corner(self, col):
        """The row a floor's foot starts at in the trough of a carved keel: from there its sides lie on the wings. None on a level bed."""
        bed = self.B.bed(col.x)
        return float(np.interp(bed[len(bed) // 2, 0], col.P[:, 2], col.v)) if len(bed) > 2 else None

    def _hewn(self, x):
        """Whether a floor at x is a fork, hewn to a V, and not flat on top."""
        return bool(self.lap) and not self.flat[0] - 1e-9 <= x <= self.flat[1] + 1e-9

    def _pinched(self, x):
        """Whether the arms of a rib's floor flat on top rise from within the backbone's breadth: the last ones before the forks, whose
        inside, kept out at the backbone's side, would stand up there in a step."""
        for a, b in (self.faces(xc, "A") for xc in self.stations if self.ribs):
            if a - 1e-6 <= x <= b + 1e-6:
                return any(np.ptp(c.layer("CS", c.v[c.v >= c.rows["side"]])[:self._within(c), 1]) > 2e-3 for c in self.L.span(a, b))
        return False

    @staticmethod
    def _within(c):
        """How many rows up from the backbone's side the frames' inside lies within its breadth."""
        z = c.layer("CSraw", c.v[c.v >= c.rows["side"]])[:, 2]
        return int(np.argmax(z > c.L.w2)) + 1

    def _seat(self, col, hi, n):
        """The inside of such a floor: level over the backbone's breadth, where the keelson lies, then a facet up to its arm."""
        v = np.linspace(col.rows["side"], hi, 200)
        out = float(np.interp(self.SEAT * self.L.w2, col.layer("CSraw", v)[:, 2], v))
        return col.layer("CS", np.r_[col.rows["side"], np.linspace(out, hi, n - 1)])

    def inside(self, col, hi=None, n=None):
        """The inside of a floor hewn to a V on a column, from the centreline up to row hi (its head)."""
        if hi is None:
            g = float(np.interp(col.rows["side"], col.v, col.s)) + \
                (self.ribs.floor(self.ribs.index(col.x)) if self.ribs else self.lap["floor"])
            hi = float(np.interp(g, col.s, col.v))
        v0, (y, fork), n = self._crossing(col), self._throat(col.x), n or self.RING
        v, z = np.linspace(v0, hi, n), None
        if y is not None:                                # level from the centreline out to where its inside rises past y
            q = np.linspace(v0, hi, 200)
            p = np.maximum.accumulate(col.layer("CSraw", q), axis=0)
            v0 = float(np.interp(y, p[:, 1], q))
            v = np.r_[v0, np.linspace(v0, hi, n - 1)]
            if fork:                                     # and a facet on each side from there up to its arm
                z = float(np.interp(y, p[:, 1], p[:, 2]))
                v = np.r_[v0, v0, np.linspace(float(np.interp(self.FACET * z, p[:, 2], q)), hi, n - 2)]
        cs = col.layer("CSraw", v)
        cs[:, 2] = np.maximum(cs[:, 2], 0.0)
        cs[0, 2] = 0.0
        if y is not None:
            cs[0, 1] = y
        if fork:
            cs[1, 1:] = y, 0.5 * z
        return cs

    def _throat(self, x):
        """(the height a hewn floor's throat at x is level at, whether it is a tall fork's); None where it rises with the backbone.
        Abaft the floors are tall forks (ribs.py). Up the stem (`framing.levelThroats`) a throat that rose with it would be a slanting
        strip with no grain whole from face to face: there it is as high all through as its upper face needs."""
        for xc in self.stations if self.ribs or self.C["framing"].get("levelThroats") else ():
            a, b = self.faces(xc, "A")
            if not a - 1e-6 <= x <= b + 1e-6:
                continue
            cols = self.L.span(a, b)
            own = [float(c.layer("CSraw", self._crossing(c))[0, 1]) for c in cols]
            foot = [float(self.B.bed(c.x)[:, 1].min()) for c in cols]
            high = self.ribs and self.ribs.fork(self.ribs.index(xc))
            if high:
                c = self.L.col(xc)
                p = np.maximum.accumulate(c.layer("CSraw", np.linspace(self._crossing(c), c.rows["top"], 400)), axis=0)
                wide = float(np.interp(self.ribs.P["fork"]["wide"] / 2, p[:, 2], p[:, 1]))
                bearer = self._bearer(xc)
                y = max(*own, min(float(self.B.bed(xc)[:, 1].min()) + high, wide, bearer))
                return y, float(np.interp(self.FACET * np.interp(y, p[:, 1], p[:, 2]), p[:, 2], p[:, 1])) < bearer
            if self.C["framing"].get("levelThroats") and max(foot) > min(own):
                return max(own), False
        return None, False

    def _bearer(self, xc):
        """The underside of the hold floor's bearer (hold.py) over this floor: no fork stands higher."""
        H, o = self.C.get("hold") or {}, self.C["grid"]["offset"]
        a, b = (x + o[0] for x in self.faces(xc, "A"))
        mid = np.floor(0.5 * (a + b)) + 0.5
        if "bearer" in H and abs(0.5 * (a + b) - mid) < 0.5 * (b - a + self.C["inner"]["beamSided"]):
            for p, q, y in self.L.hull.O.hold_flats():
                if p <= mid <= q:
                    return y - o[1] - H["thick"] - H["bearer"] - self.bed
        return np.inf

    def build(self, ship):
        L, B, T = self.L, self.B, self.T
        self.names = {}
        self.hawse_from = None
        self.hawse = {}
        least = self.C["framing"].get("minLength", 1.2)
        for si_, xc in enumerate(self.stations):
            if self.hawse_from is not None:
                break
            if xc > self.C["backbone"]["keel"]["fore"] and self._whole(xc) < least:
                self.hawse_from = self.ends(xc)[0]            # too short for a frame: the hawse pieces from here
                break
            stage = 3 if self.designed[0] <= xc <= self.designed[1] else 4
            tag = f"{xc:.2f}"
            made, seqs, stand = {}, {}, {}
            for slab in SLABS:
                cols = L.span(*self.faces(xc, slab))         # every column between the slab's faces
                if any(c.free for c in cols):
                    continue
                heels = [self.heel(c) for c in cols]
                if not any(h is None for h, _ in heels):
                    stand[slab] = (cols, heels)
            rows = self._overlapping(xc, stand) if self.lap else \
                {k: [(p, self.rows.get(a), self.rows.get(b)) for p, a, b in pieces] for k, pieces in SLABS.items()}
            for slab, (cols, heels) in stand.items():
                spans, fair, hewing = [], self._fair(cols), self._hewing(xc, rows)
                for pname, rlo, rhi in rows[slab]:
                    lo = [h if rlo is None else max(rlo, h) for h, _ in heels]
                    hi = [c.rows["top"] if rhi is None else min(rhi, c.rows["top"]) for c in cols]
                    lo = [min(a, c.rows["top"]) for a, c in zip(lo, cols)]
                    if max(b - a for a, b in zip(lo, hi)) < 1e-6:
                        continue
                    hi = [max(a, b) for a, b in zip(lo, hi)]
                    spans.append([pname, lo, hi])
                if not self.lap:
                    spans = self._even(cols, spans)
                seqs[slab] = [p for p, _, _ in spans]
                for pname, lo, hi in spans:
                    floor_across = (pname == "floor" and all(c.centre for c in cols)
                                    and all(c.rows["deadwood"] - c.rows["side"] < 1e-9 for c in cols))
                    sides = [("", 1)] if floor_across else [(" starboard", 1), (" port", -1)]
                    # only the columns where it has height: a piece that runs out inside the slab ends square
                    live = [b - a > 1e-6 for a, b in zip(lo, hi)]
                    runs, cur = [], []
                    for i, ok in enumerate(live):
                        if ok:
                            cur.append(i)
                        elif cur:
                            runs.append(cur)
                            cur = []
                    if cur:
                        runs.append(cur)
                    run = max(runs, key=len) if runs else []
                    if len(run) < 2:
                        continue
                    # a heel on the transom (the frame's lowest piece, or a higher one where the transom's timbers
                    # stand above the rows below it, as over the counter): the timber taken down to the backbone and
                    # cut on the transom's forward face, so its end is that face and not a step on each column
                    on_tr = any(heels[i][1] == "transom" and lo[i] <= heels[i][0] + 1e-9 for i in run)
                    lo_r = [lo[i] for i in run]
                    if on_tr:
                        lo_r = [min(a, c.rows["side"] if c.centre else a) for a, c in zip(lo_r, [cols[i] for i in run])]
                    for sname, sg in sides:
                        if pname in hewing and (floor_across or pname != "floor"):
                            m = self._hewn_timber(xc, slab, pname, [cols[i] for i in run], lo_r, [hi[i] for i in run],
                                                  [k for k, i in enumerate(run) if i in fair or i in (run[0], run[-1])], sg, hewing)
                        else:
                            rings = []
                            for i, a in zip(run, lo_r):
                                c, b = cols[i], hi[i]
                                if i not in fair and i not in (run[0], run[-1]):
                                    continue
                                R = self._floor_ring(c, a, b) if floor_across else self._ring(c, a, b)
                                if sg < 0:
                                    R = R.copy()
                                    R[:, 2] *= -1
                                rings.append(R)
                            m = _loft_closed(M.slim(rings, 4 if floor_across else 2, along=False))
                        if m is None:
                            ship.dropped.append(f"frame {tag} {pname}{sname}")
                        elif on_tr:
                            m = self._cut_transom(m)
                        if m is None or len(m.F) == 0 or m.volume() < 1e-7:
                            continue
                        kind = pname.split()[0]
                        if pname == "floor":
                            kind = "floor" if floor_across else "half floor"
                        nm = f"frame {tag} {pname}{sname}"
                        t = Timber(nm, kind, stage, m, grain=_chord(m.V), group=f"frame {tag}")
                        if ship.add(t):
                            made[(slab, pname, sname)] = (nm, lo, hi)
                            self._join_heel(ship, nm, pname, [cols[i] for i in run], [heels[i] for i in run],
                                            [lo[i] for i in run], floor_across)
            # butts within a slab (each piece on the next), and the slabs side by side
            for slab, seq in seqs.items():
                for sname in (" starboard", " port"):
                    got = [made.get((slab, p, sname)) or made.get((slab, p, "")) for p in seq]
                    for a, b in zip(got[:-1], got[1:]):
                        if a and b and max(a[2]) >= min(b[1]) - 1e-6:
                            ship.join(a[0], b[0], "butt")
            for (sa, pa, na), (nma, loa, hia) in made.items():
                if sa != "A":
                    continue
                for (sb, pb, nb), (nmb, lob, hib) in made.items():
                    if sb != "B":
                        continue
                    if na and nb and na != nb:
                        continue
                    if min(max(hia), max(hib)) > max(min(loa), min(lob)) + 1e-6:
                        if (pa, pb) == ("floor", "futtock 1") and self.ribs and self.ribs.joined(self.ribs.index(xc)):
                            ship.join(nma, nmb, "lap", note="dovetailed, two treenails and a nail through both",
                                      pins=self._pins(xc, lob[0], hia[0], -1 if nb == " port" else 1))
                            continue
                        ship.join(nma, nmb, "lap", note="the slabs bolted side by side")
            self.names[xc] = made

    def _hewing(self, xc, rows):
        """What is hewn in a rib's floor and first futtock (ribs.py): {the timber: the rows it is drawn on for that}, and under
        `foot` and `tail` the first futtock's thin heel and the dovetail between the two."""
        c, at = self.L.col(xc), {n: (lo, hi) for r in rows.values() for n, lo, hi in r}
        if not self.ribs or not c.centre or "floor" not in at:
            return {}
        if "futtock 1" not in at:
            return {"floor": []}
        girth, row = (lambda v: float(np.interp(v, c.v, c.s))), (lambda g: float(np.interp(g, c.s, c.v)))
        heel, head, F = girth(at["futtock 1"][0]), girth(at["floor"][1]), self.ribs.P["foot"]
        foot = row(heel + F["long"])
        tail = [row(g) for g in self.ribs.tail(heel, head)] if self.ribs.joined(self.ribs.index(xc)) else []
        return {"floor": tail, "futtock 1": [foot, *tail], "foot": (foot, F["thick"] / float(c.depth(at["futtock 1"][0]))), "tail": tail}

    def _hewn_timber(self, xc, slab, pname, cols, lo, hi, fair, sg, hewing):
        """A floor with its water hole, or a first futtock with its thin heel, and the half of the dovetail that is in it."""
        floor, K, tail, V = pname == "floor", self.ribs.index(xc), hewing.get("tail"), hewing[pname]
        k0 = next(k for k, c in enumerate(cols) if abs(c.x - xc) < 1e-9)
        marks = self._marks(lo[k0], hi[k0], V) if V else None

        def ring(c, a, b):
            return self._floor_ring(c, a, b, marks) if floor else self._ring(c, a, b, marks, hewing["foot"]) * [1, 1, sg]
        rings = [ring(cols[k], lo[k], hi[k]) for k in fair]
        if tail:                                         # the place its tenon reaches to in the floor
            a, b = self.faces(xc, slab)
            d = np.sign(a + b - 2 * xc) * (1 if floor else -1) * self.ribs.P["dovetail"]["deep"]
            rings.append(ring(self.L.col(xc + d), lo[k0], hi[k0]))
        first, parts = rings[0], 4 if floor else 2
        rings = M.slim(rings, parts, along=False, points=marks[2] if marks else ())
        plain, hewn = rings, 0
        if floor:
            rings = [np.vstack([r, self._underside(xc, *r[0, :2])]) for r in rings]
            hewn = 2 if self._hewn(cols[0].x) and self._throat(cols[0].x)[1] else 0
        else:
            hewn = 1
        if tail:
            n = len(plain[0]) // parts                   # its edges among the points kept
            e = [int(np.argmin(np.linalg.norm(plain[0][:n] - first[i], axis=1))) for i in marks[2][-4:]]
            runs = [(e[0], e[3], 2 * n - 1 - e[2], 2 * n - 1 - e[1])]
            if floor:
                runs.append(tuple(4 * n - 1 - i for i in runs[0][::-1]))
            *rings, end = rings
            if abs(rings[0][0, 0] - xc) < 1e-9:
                rings = rings[::-1]                      # the joint's face last
            m = tailed([r for r in rings[:-1] if not floor or abs(r[0, 0] - xc) > abs(end[0, 0] - xc) + 1e-6] + rings[-1:], end, runs, not floor)
            plain = plain[:-1]
            if any(M.edges_report(m).values()):
                return None
        else:
            m = _loft_closed(rings)
        if m is not None:
            m.rings, m.hewn = plain, hewn
        return m

    def _underside(self, xc, x, y):
        """The line of a rib's floor over the backbone at x, from port to starboard between its foot's corners at height y: level on it,
        but for the water hole, or astride the sternpost's knee."""
        if self.B.knee and xc == self.B.knee.astride:
            return self.B.knee.slot(x, y)
        return [(x, *p) for p in self.ribs.hole(self.ribs.index(xc), y)]

    def _pins(self, xc, heel, head, sg):
        """The treenails and the nail through a floor and its first futtock, along the ship."""
        c, D = self.L.col(xc), self.ribs.P["dovetail"]
        a, b = (float(np.interp(v, c.v, c.s)) for v in (heel, head))
        ends = self.ends(xc)
        at = [("treenail", 0.5 * (a + b) - D["apart"] / 2), ("treenail", 0.5 * (a + b) + D["apart"] / 2), ("nail", a + 0.4 * self.ribs.P["foot"]["long"])]
        out = []
        for what, g in at:
            v = float(np.interp(g, c.s, c.v))
            t = 0.5 if what == "treenail" else 0.2       # the nail in the futtock's thin heel
            p = (1 - t) * c.layer("SI", v)[0] + t * c.layer("CS", v)[0]
            out.append((what, (ends[0], p[1], sg * p[2]), (ends[1], p[1], sg * p[2]), D["thick"][what]))
        return out

    def _wing_pins(self, xc, log):
        """The treenail and the nail through a floor and each wing of a carved keel that this log of it has there."""
        c, keel, (a, b), out = self.L.col(xc), self.B.carved, self.faces(xc, "A"), []
        z = 0.5 * (max(keel.bed(c)[0, 0], keel.body(xc)) + keel.bed(c)[-1, 0])
        s, v = (float(np.interp(z, c.P[:, 2], q)) for q in (c.s, c.v))
        skin, si, cs = c.out(s, self.L.plank), c.layer("SI", v)[0], c.layer("CS", v)[0]
        for (what, thick), along, into in zip(self.ribs.P["keel"].items(), (0.3, 0.7), (1.0, 0.5)):
            x, p = a + along * (b - a), si + into * (cs - si)
            out += [(what, (x, skin[1], sg * skin[2]), (x, p[1], sg * p[2]), thick) for sg in (-1, 1) if keel.holds(log, xc, sg)]
        return out

    @staticmethod
    def _fair(cols):
        """Which of a slab's columns its timbers are drawn on, the same for all, so that they butt on one face."""
        lo, hi = max(c.rows["side"] for c in cols), min(c.rows["top"] for c in cols)
        v = np.linspace(lo, max(lo, hi), 12)
        return M.spare([np.array(p) for k in ("SI", "CS") for p in zip(*(c.layer(k, v) for c in cols))], M.FAIR)

    def _overlapping(self, xc, stand):
        """A frame's timbers by slab, as (name, heel, head) rows; None for the frame's own heel and head. With only one
        slab standing they butt on each other there."""
        q, c = self.lap, self.L.col(xc)
        out = {k: [] for k in stand}
        if not out:
            return out
        order = [k for k in "AB" if k in stand]
        if self.ribs:
            g = float(np.interp(next(h for k, (h, _) in zip(*stand[order[0]]) if k is c), c.v, c.s))
            T = self.ribs.timbers(self.ribs.index(xc), c, g, c.centre, len(order) == 2)
            for i, (name, a, b) in enumerate(T):
                out[order[i % len(order)]].append((name, float(np.interp(a, c.s, c.v)) if i else None,
                                                   float(np.interp(b, c.s, c.v)) if i + 1 < len(T) else None))
            return out
        lap = q["lap"] if len(order) == 2 else 0.0
        g1 = float(c.s[-1])
        a = float(np.interp(next(h for k, (h, _) in zip(*stand[order[0]]) if k is c), c.v, c.s))
        row = lambda g: float(np.interp(g, c.s, c.v))
        kinds = iter((["floor"] if c.centre else []) + [f"futtock {i}" for i in range(1, 9)])
        lo, i = None, 0
        while True:
            name = next(kinds)
            b = a + q["floor" if name == "floor" else "length"]
            last = g1 - b < q["topLeast"] - lap
            out[order[i % len(order)]].append(("top timber" if last and i else name, lo, None if last else row(b)))
            if last:
                return out
            a, i = b - lap, i + 1
            lo = row(a)

    def _cut_transom(self, m):
        """The part of a timber forward of the transom timbers' forward face (bedded): above the height where that
        face is at x, y > y_after(x - depth) + bed. The face is flat between the stern's edges, so a timber across
        an edge is cut in slabs, each by its own plane, and joined again (backbone._carve)."""
        T = self.T
        x0, x1 = (float(v) for v in m.bounds[:, 0])
        out = _carve(m, lambda x: self.B.y_after(x - T.depth) + self.bed, lambda x: 1e3, x0, x1)
        return m if out is None or len(out.F) == 0 else out

    def _join_side(self, ship, nm, cols):
        """A timber that lies against the backbone's side above its heel, over more than an edge of it."""
        B, V, on = self.B, ship.timbers[nm].mesh.V, {}
        for c in cols:
            y = V[(np.abs(V[:, 0] - c.x) < 1e-6) & (np.abs(V[:, 2]) <= B.w2 + 5e-4), 1]
            for p in B.pieces_at(c.x, float(y.min()), float(y.max()), least=0.005) if len(y) else ():
                on[p] = on.get(p, 0) + float(y.max() - y.min())
        for p, n in on.items():
            if n > 0.03:
                ship.join(nm, p, "fay", note="against the backbone's side")

    def _whole(self, xc):
        """The longest a frame at this station could be, heel to head, on any of its columns."""
        out = 0.0
        for c in self.L.span(*self.ends(xc)):
            if c.free:
                continue
            h, _ = self.heel(c)
            if h is not None:
                out = max(out, self._length([c], [h], [c.rows["top"]]))
        return out

    def build_hawse(self, ship):
        """Forward of the last frame the bow is filled by a hawse piece each side: one timber from that frame's
        station to the stem, its heel on the stem's side, its head at the sheer, its outside the planking's inside
        (the planks' hood ends are fastened through it into the stem)."""
        if self.hawse_from is None:
            return
        cols = [c for c in self.L.span(self.hawse_from, float(self.L.xs[-1])) if not c.free]
        heels = [self.heel(c)[0] for c in cols]
        keep = [(c, h) for c, h in zip(cols, heels) if h is not None and c.rows["top"] - h > 1e-6]
        if len(keep) < 2:
            return
        for sname, sg in ((" starboard", 1), (" port", -1)):
            rings = []
            for c, h in keep:
                R = self._ring(c, h, c.rows["top"])
                if sg < 0:
                    R = R.copy()
                    R[:, 2] *= -1
                rings.append(R)
            m = _loft_closed(M.slim(rings))
            nm = f"hawse piece{sname}"
            if m is None:
                ship.dropped.append(nm)
                continue
            if ship.add(Timber(nm, "top", 4, m, grain=(0, 1, 0), group="bow")):
                ship.join(nm, "stem", "fay", gap=0.0, note="its heel against the stem's side")
                self.hawse[nm] = (keep[0][0].x, keep[-1][0].x)

    def _length(self, cols, lo, hi):
        """A piece's length: its longest run along the moulded surface over the slab's columns."""
        out = 0.0
        for c, a, b in zip(cols, lo, hi):
            if b - a < 1e-9:
                continue
            p = c.layer("SI", self.L.rows(c, a, b))
            out = max(out, float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()))
        return out

    def _even(self, cols, spans):
        """No piece shorter than `framing.minLength`: a short one is let into the piece below it (the butt moves
        to the short piece's head), or the lowest into the one above; the joined piece keeps the lower one's name."""
        least = self.C["framing"].get("minLength", 1.2)
        spans = [list(p) for p in spans]
        while len(spans) > 1:
            ln = [self._length(cols, lo, hi) for _, lo, hi in spans]
            k = int(np.argmin(ln))
            if ln[k] >= least:
                break
            j = k - 1 if k > 0 else 1
            a, b = (j, k) if j < k else (k, j)
            spans[a] = [spans[a][0], spans[a][1], spans[b][2]]
            del spans[b]
        return spans

    def _join_heel(self, ship, nm, pname, cols, heels, lo, across):
        """Joints where a timber stands on its heel: on each column whose lowest row is the heel."""
        B, T = self.B, self.T
        if self.lap and not across:
            self._join_side(ship, nm, cols)
        under = {}                                       # what a floor crosses, by how many of its columns
        for c, (h, on), v in zip(cols, heels, lo):
            if h is None or (abs(v - h) > 1e-9 and not (on == "backbone" and pname == "futtock 1" and not self.lap)):
                continue
            if on == "backbone":
                y_si = float(B.bed(c.x)[:, 1].min() if across else c.layer("SI", c.rows["side"])[0, 1])
                y_top = float(c.layer("CSraw", c.rows["deadwood"])[0, 1])
                y_cs = float(c.layer("CS", c.rows["side"])[0, 1])
                for p in B.pieces_at(c.x, y_si - (0.01 if across else 0), max(y_top, y_cs, y_si + 0.01),
                                       least=0.004 if across else 1e-6):
                    beside = c.rows["deadwood"] - v          # how far up the backbone's side the futtock lies on it
                    if abs(v - h) > 1e-9 and not (beside > (0.005 if p == "stem" else 1e-9 if p.startswith("deadwood") else 1e9)):
                        continue                         # a futtock beside the deadwood or the stem, above its heel
                    under[p] = under.get(p, 0) + 1
                    if across and self.lap and p == "stem" and under[p] < 2:
                        continue                         # only the edge of its scarf
                    if across and self.ribs and B.carved and B.carved.over(c.x):
                        ship.join(nm, p, "notch", note="its foot in the trough, a treenail and a nail into each wing",
                                  pins=self._wing_pins(float(nm.split()[1]), p))
                        continue
                    if across and B.knee and float(nm.split()[1]) == round(B.knee.astride, 2):
                        ship.join(nm, p, "notch", note="the fork straddles the knee, bolted")
                        continue
                    kind, note = ("fay", "the heel against the backbone's side") if not across else \
                        ("fay", "the fork stands on it, bolted") if self._hewn(c.x) else ("notch", "the floor let down over the backbone")
                    ship.join(nm, p, kind, note=note)
            elif on == "yugo":
                ship.join(nm, "yugo", "butt", gap=self.bed, note="the heel on the wing transom")
            else:
                port = nm.endswith(" port")
                hit = set()
                for t in np.linspace(0.05, 0.95, 7):
                    q = (1 - t) * c.layer("SI", v)[0] + t * c.layer("CS", v)[0]
                    n_ = T.at(float(q[1]), float(q[2]))
                    if n_ and port:
                        n_ = n_.replace("starboard", "port")
                    if n_:
                        hit.add(n_)
                for tn in hit:
                    ship.join(nm, tn, "butt", gap=self.bed, note="the heel on the transom's timbers, bedded")


def _loft_closed(rings):
    """A loft of the rings; where a ring near an end has nearly no area (a timber running out to an edge at the
    stem's head), it is dropped so the mesh closes."""
    m = M.loft(rings)
    if not any(M.edges_report(m).values()):
        return m
    R = list(rings)
    while len(R) > 2 and np.linalg.norm(M.newell(R[-1])) < 1e-5:
        R = R[:-1]
    while len(R) > 2 and np.linalg.norm(M.newell(R[0])) < 1e-5:
        R = R[1:]
    m = M.loft(R)
    return None if any(M.edges_report(m).values()) else m    # a sliver at the stem's head: left out


def _chord(V):
    c = V - V.mean(0)
    w, U = np.linalg.eigh(c.T @ c)
    return U[:, -1]
