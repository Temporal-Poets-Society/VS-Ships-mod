"""Stage 5: the keelson (keelson.py), and each flat deck's clamps, beams and hanging knees.

A deck's beams stand in the spaces between the frames, one in every whole cell's middle, their ends reaching the planking's inside,
their bottoms on the clamps; with `inner.beamSided` a beam is as wide as that says and ends at the frames' inside. A mast passes a deck in a whole cell's middle, where a beam lies: that beam is cut, and two partners, the
timbers the mast is wedged in, lie side by side between the beams before and abaft it, the cut beam's ends against
them. A hanging knee under each end, its upright arm notched over the clamp (the Victoria's curvatones).
The clamp is the frames' inside (CS) between two heights, carried inboard level, so a beam sits on a flat top.
Heights are grid levels: a deck's top on a whole level, its planks, beams and clamp below it.
"""
import numpy as np

from . import mesh as M
from .cables import bitt_holes
from .capstan import StepCarlings
from .keelson import Keelson
from .parts import Timber
from .pump import pump_holes
from .rig import SIDES


class Inner:
    BEAR = 0.05                                              # a deck board's bearing on a mast's partner
    CARLING, HEADER = 0.2, 0.2                               # widths of an opening's framing
    STEP_DEEP = 0.8                                          # a step's beam is one timber up to this

    def __init__(self, hull, lat, bb, transom, frames, C, rig=None):
        self.H, self.L, self.B, self.T, self.F, self.C = hull, lat, bb, transom, frames, C
        I = C.get("inner", {})
        self.rig, self.openings = rig, rig.openings() if rig else {}
        if C.get("capstan"):
            K, r = C["capstan"], C["capstan"]["spindle"] / 2 + I.get("wedge", 0.004)
            self.openings.setdefault(K["deck"], []).append({"spar": "capstan", "cell": K["cell"], "half": (r, r)})
        self.cuts = [cut for f in (pump_holes, bitt_holes) for cut in f(C)] + StepCarlings(C).holes()              # (deck or None for all, x from, to, z from, to)
        sc = C["scantlings"]
        self.keel = Keelson(self, C)
        self.plank = sc["deckPlank"]
        self.bm = sc["beam"]["moulded"]
        self.wide = I.get("beamSided")
        self.ct, self.ch = I.get("clampThick", 0.12), I.get("clampHeight", 0.25)
        self.ta, self.lh, self.lv, self.toe = I.get("kneeThick", 0.16), I.get("kneeArm", 0.9), I.get("kneeDrop", 0.7), 0.1
        self.r = I.get("kneeThroat", 0.3)
        self.least = I.get("beamLeast", self.lh + 0.3)   # a beam's least half length, between its clamps
        self.knee_least = I.get("kneeLeast", 0.0)          # a beam's half length from which it has knees
        self.ks_knee = sc["knee"]["sided"]
        # 3 mm between the clamp and the frames, and the knee and the clamp: the faces are the same curve, cut into
        # triangles differently, so laid on each other they would cross by a millimetre or two
        self.bed = 0.003
        self.n = 13                                      # heights sampled on the clamp's face
        under = C["grid"]["offset"][1]
        lv = C["grid"]["levels"]
        self.decks = {}
        spans = C["grid"]["decks"]
        XS = -C["grid"]["offset"][0]
        self.hatches = {}
        for h in C.get("hatches", []):
            self.hatches.setdefault(h["deck"], []).append({**h, "x": [x + XS for x in h["x"]], "half": h["wide"] / 2})
        self.step = I.get("stepSided", 0.12)
        self.wedge, self.side_wood = I.get("wedge", 0.004), I.get("partnerSide", 0.22)
        shift = lambda x: None if x is None else x + XS
        for name in spans:
            flats = C["grid"].get("flats", {}).get(name) or [[*spans[name], lv[name]]]
            self.decks[name] = [{"top": y - under, "h": self._heights(y - under), "x": (shift(a), shift(b))}
                                for a, b, y in flats]

    def _heights(self, top):
        """A flat's clamp's underside, its beams' undersides and tops, from the deck's top."""
        h2 = top - self.plank
        return h2 - self.bm - self.ch, h2 - self.bm, h2

    def steps(self, name):
        """Where a deck steps: (the edge, +1 or -1: the side it is higher on, the lower flat, the higher one)."""
        fl = self.decks[name]
        return [(p["x"][1], 1 if q["top"] > p["top"] else -1, *sorted((p, q), key=lambda f: f["top"]))
                for p, q in zip(fl[:-1], fl[1:])]

    # ------------------------------------------------------------------------------------------ planning
    def plan(self):
        """Nothing to add to the lattice: the clamps' faces are sampled at nine heights, close enough to the frames'
        insides (rows of their own) to stay within the check's tolerance. Rows at the clamps' heights would
        interleave differently with the strakes' rows from column to column and twist the frames' faces. Columns at the
        steps' faces."""
        xs = [x for n in self.decks for xe, d, _, _ in self.steps(n) for x in (xe, xe + d * self.step)]
        if self.wide:
            I, XS = self.C["inner"], -self.C["grid"]["offset"][0]
            mid = [xc + self.F.spacing / 2 for xc in self.F.stations if self._in_cell(xc)]
            mid += [self.decks[n][-1]["x"][1] for n in I.get("breakBeams", []) if n in self.decks]
            mid += [x + XS for v in I.get("borderBeams", {}).values() for x in v]
            xs += [x + s * self.wide / 2 for x in mid for s in (-1, 1)]
        self.L.add_columns(xs)

    def _in_cell(self, xc):
        """The space before a station is a whole cell's middle."""
        return (round(xc + self.F.spacing / 2, 6) % 1.0) == 0.5

    def _beam_at(self, x):
        """A beam's faces, its middle at x."""
        F = self.F
        a, b = (0.5 * self.wide,) * 2 if self.wide else (0.5 * F.spacing - F.sB, 0.5 * F.spacing - F.sA)
        return x - a, x + b

    # ------------------------------------------------------------------------------------------ helpers
    def _cs(self, col, h):
        v = col.v_at_height(h, "CS")
        return None if v is None else col.layer("CS", v)[0]

    def _si(self, col, h):
        v = col.v_at_height(h, "SI")
        return None if v is None else col.layer("SI", v)[0]

    def inside_y(self, x, z, layer="CS"):
        """How high the frames' inside, or another layer, lies z out from the middle in her bottom."""
        c = self.L.col(x)
        P = c.layer(layer, np.unique(self.L.rows(c, c.rows["bottom"], c.rows["top"])))
        k = int(np.argmax(P[:, 2] > z))
        a, b = P[max(k - 1, 0)], P[k]
        return float(a[1] + (b[1] - a[1]) * (z - a[2]) / (b[2] - a[2])) if k else float(a[1])

    def _aft_limit(self, y):
        return float(self.H.x_after(y)) + self.T.depth + 0.02     # forward of the transom's timbers

    @staticmethod
    def _mirror(R):
        P = R[::-1].copy()
        P[:, 2] *= -1
        return P

    # ------------------------------------------------------------------------------------------ a deck
    def deck(self, ship, name):
        """A deck flat by flat, and at each step a beam on the lower flat's clamps, as deep as the step and a beam: the
        lower flat's boards end against it, the higher one's lie on it."""
        steps, clamps, n = self.steps(name), {}, 0
        self._later = []                                     # openings' framing lies between the beams, the steps' too
        for i, fl in enumerate(self.decks[name]):
            # a step's beam stands on the lower clamps and in the way of the higher ones
            ends = list(fl["x"])
            for xe, d, lo_, hi_ in steps:
                if xe in ends and not (fl is hi_ and self._lookout(name, xe)):
                    ends[ends.index(xe)] = xe + d * self.step
            n, clamps[id(fl)] = self._flat(ship, name, fl, ends, f" {i + 1}" if steps else "", n)
        for i, (xe, d, lo_, hi_) in enumerate(steps, 1):
            nm = f"{name} step beam {i}"
            x0, x1 = sorted((xe, xe + d * self.step))
            a, b = lo_["h"][1], hi_["h"][2]
            if self._lookout(name, xe):                      # open between two beams, each deck on its own (lookout.py)
                for pn, p, q, fl in ((nm, a, lo_["top"] + self.C["lookout"]["sill"], lo_), (f"{nm} part 2", hi_["h"][1], b, hi_)):
                    made = self._beam(ship, pn, x0, x1, p, q, name)
                    assert made, f"{name}: no beam at its step at {xe + self.C['grid']['offset'][0]:g}: the planked side ends under its top"
                    for cn in clamps[id(fl)].values():
                        ship.join(pn, cn, "fay", note="the step's beam on the deck's clamp")
                continue
            k = max(1, int(np.ceil((b - a) / self.STEP_DEEP)))        # a high step: timbers one on another
            parts = []
            for j, (p, q) in enumerate(zip(np.linspace(a, b, k + 1)[:-1], np.linspace(a, b, k + 1)[1:])):
                pn = nm if j == 0 else f"{nm} part {j + 1}"
                if self._beam(ship, pn, x0, x1, p, q, name):
                    if parts:
                        ship.join(pn, parts[-1], "fay", note="one on the other, bolted down")
                    parts.append(pn)
            assert parts, f"{name}: no beam at its step at {xe + self.C['grid']['offset'][0]:g}: the planked side ends under its top"
            if parts:
                for sg, cn in clamps[id(lo_)].items():
                    ship.join(parts[0], cn, "fay", note="the step's beam on the lower deck's clamp")
                for sg, cn in clamps[id(hi_)].items():
                    for pn in parts if k == 1 else parts[-1:]:
                        ship.join(pn, cn, "butt", note="the higher deck's clamp ends against it")
        for make, args in self._later:
            make(*args)

    def _lookout(self, name, xe):
        """Is a deck's step at xe the one the helmsman sees out by (`lookout`)?"""
        P = self.C.get("lookout")
        return bool(P) and P["deck"] == name and abs(P["x"] - xe - self.C["grid"]["offset"][0]) < 1e-6

    def _step_beams(self, name):
        return [tuple(sorted((xe, xe + d * self.step))) for xe, d, _, _ in self.steps(name)]

    def hole(self, o, y):
        """A mast's opening at a height, or the bowsprit's: (centre, half its length, half its width), the spar's own
        level section and room for the wedges; or what the opening says itself, `half` its length and width."""
        if "half" in o:
            return (o["x"] if "x" in o else o["cell"] + 0.5 - self.C["grid"]["offset"][0]), *o["half"]
        S = self.rig.spars[o["spar"]]
        c, r = S.at(y + self.C["grid"]["offset"][1])
        return float(c[0] - self.C["grid"]["offset"][0]), r / S.dir[1] + self.wedge, r + self.wedge

    def _partner_half(self, r):
        """A partner's width from the middle: the wood beside the opening, and out under the first whole deck board,
        as the boards in the mast's way end at the opening."""
        P = self.C.get("decks") or {}
        half, bw = r + self.side_wood, P.get("board")
        if not bw:
            return half
        edge = (np.ceil((r + P["clear"]) / bw - 0.5 - 1e-6) + 0.5) * bw
        return max(half, edge + self.BEAR)

    def _partners(self, ship, name, o, beams, h1, h2, half):
        """A spar's two partners between the beams next to its cell."""
        xc = o["cell"] + 0.5 - self.C["grid"]["offset"][0]
        whole = [b for b in [*beams, *self._step_beams(name)] if abs(0.5 * (b[0] + b[1]) - xc) >= 0.3]
        x0, x1 = max((b[1] for b in whole if b[1] < xc), default=-1e9), min((b[0] for b in whole if b[0] > xc), default=1e9)
        assert 1.0 < x1 - x0 < 2.0, f"{name}: no beam on one side of the {o['spar']}"
        a = np.linspace(np.pi, 0, SIDES // 2 + 1)            # the spar's own sides
        for side, sg in (("starboard", 1), ("port", -1)):
            rings = []
            for y in (h1, h2):
                cx, l, w = self.hole(o, y)
                P = [(x0, 0.0), *zip(cx + l * np.cos(a), np.maximum(w * np.sin(a), 0.0)), (x1, 0.0), (x1, half), (x0, half)]
                rings.append(np.array([[x, y, sg * z] for x, z in (P[::-1] if sg > 0 else P)]))
            nm = f"{name} {o['spar']} partner {side}"
            m = M.loft(rings)
            ship.add(Timber(nm, "partner", 5, m if m.volume() > 0 else M.loft([r[::-1] for r in rings]), grain=(1, 0, 0),
                            group=f"{name} deck"))
            for n, t in list(ship.timbers.items()):
                b = t.mesh.bounds
                if t.kind == "beam" and n.startswith((f"{name} beam ", f"{name} step beam ")) and b[1, 0] > x0 - 0.01 and b[0, 0] < x1 + 0.01 \
                        and b[0, 1] < h2 and b[1, 1] > h1 and sg * b[0 if sg < 0 else 1, 2] > 0:
                    cut = abs(0.5 * (b[0, 0] + b[1, 0]) - xc) < 0.3
                    ship.join(nm, n, "butt", note="the cut beam's end against it" if cut else "its end let in to the beam")
        ship.join(f"{name} {o['spar']} partner starboard", f"{name} {o['spar']} partner port", "fay",
                  note="the two partners side by side")

    def _hatch(self, ship, name, h, beams, h1, h2):
        """The framing of an opening in a deck: the beams in its way are cut, a carling on each side between the next
        whole beams (or a step's beam) carries their ends, and a header across at each end carries the boards'."""
        (a, b), w = h["x"], h["half"]
        whole = [q for q in beams if not (q[1] > a - self.HEADER and q[0] < b + self.HEADER)]
        whole += self._step_beams(name)
        x0, x1 = max(q[1] for q in whole if q[1] <= a), min(q[0] for q in whole if q[0] >= b)
        nm = f"{name} {h['name']}"
        box = lambda p, q, z0, z1: M.box((p, h1, z0), (q, h2, z1))
        for side, sg in (("starboard", 1), ("port", -1)):
            cn = f"{nm} carling {side}"
            ship.add(Timber(cn, "partner", 5, box(x0, x1, *sorted((sg * w, sg * (w + self.CARLING)))), grain=(1, 0, 0), group=f"{name} deck"))
            for n, t in list(ship.timbers.items()):
                p = t.mesh.bounds
                if t.kind == "beam" and n.startswith((f"{name} beam ", f"{name} step beam ")) and p[0, 1] < h2 and p[1, 1] > h1 \
                        and p[1, 0] > x0 - 0.01 and p[0, 0] < x1 + 0.01 and sg * p[0 if sg < 0 else 1, 2] > 0:
                    ship.join(cn, n, "butt", note="the cut beam's end against it" if p[0, 0] > x0 and p[1, 0] < x1 else "its end let in to the beam")
        for end, p, q in (("aft", a - self.HEADER, a), ("fore", b, b + self.HEADER)):
            ship.add(Timber(f"{nm} {end} header", "partner", 5, box(p, q, -w, w), grain=(0, 0, 1), group=f"{name} deck"))
            for side in ("starboard", "port"):
                ship.join(f"{nm} {end} header", f"{nm} carling {side}", "butt", note="housed in the carling")

    def _beam(self, ship, nm, x0, x1, h1, h2, name, cut=None):
        """A beam between two heights, its ends against the planking's inside; cut: its two parts, each ending so far
        from the middle."""
        L, ends = self.L, []
        for c in L.span(x0, x1):
            v1, v2 = c.v_at_height(h1, "SI"), c.v_at_height(h2, "SI")
            if v1 is None or v2 is None:
                return None
            if self.wide:
                st = self._clamp_face(c, h1, h2)
                st[:, 2] -= self.bed
            else:
                st = c.layer("SI", L.rows(c, v1, v2))
                st[0, 1], st[-1, 1] = h1, h2
            ends.append(st)
        n = min(len(st) for st in ends)                      # (a beam between the frames has each column's own rows)
        if n == max(len(st) for st in ends):
            at = M.spare(ends, M.FAIR)
            ends = [st[at] for st in ends]
            ends = [ends[i] for i in M.spare(np.transpose(ends, (1, 0, 2)), M.FAIR)]
        # starboard up, port down
        rings = [np.vstack([st, _flip(st)[::-1]] if cut is None else [st, [[st[0, 0], h2, cut], [st[0, 0], h1, cut]]]) for st in ends]
        if cut is not None:
            for side, sg in (("starboard", 1), ("port", -1)):
                ship.add(Timber(f"{nm} {side}", "beam", 5, M.loft(rings if sg > 0 else [self._mirror(r) for r in rings]),
                                grain=(0, 0, 1), group=f"{name} deck"))
            return True
        return ship.add(Timber(nm, "beam", 5, M.loft(rings), grain=(0, 0, 1), group=f"{name} deck"))

    def _flat(self, ship, name, fl, ends, tag, n0):
        """One level part of a deck: its beams (numbered on from n0), clamps and knees."""
        L, F = self.L, self.F
        h0, h1, h2 = fl["h"]
        xa_, xb_ = ends
        lo = max(self._aft_limit(h0), xa_ if xa_ is not None else -1e9)
        hi = xb_ if xb_ is not None else float(self.H.xg[-1]) - 0.02
        # the beams: in each whole cell's middle, between the frames
        beams = []
        for xc in F.stations:
            x0, x1 = self._beam_at(xc + F.spacing / 2)
            if not self._in_cell(xc) or x0 < lo or x1 > hi:
                continue
            cols = [L.col(x0), L.col(x1)]
            if any(c.free for c in cols) or any(x0 - 1e-6 <= x <= x1 + 1e-6 and x < self.C["mould"]["master"] and yt > h1 for x, _, _, yt in self.B.envelope):
                continue                                     # (no beam through the deadwood and the inner post)
            ok = True
            for c in cols:
                p1, p2, q = self._si(c, h1), self._si(c, h2), self._cs(c, h0)
                assert p1 is None or p2 is not None or q is None or q[2] - self.ct < self.least, \
                    f"{name}: no beam at {xc + F.spacing / 2 + self.C['grid']['offset'][0]:g}: the planked side ends under its top"
                if p1 is None or p2 is None or q is None or q[2] - self.ct < self.least:
                    ok = False
            if ok:
                beams.append((x0, x1))
        if not beams:
            return n0, {}
        if name in self.C["inner"].get("breakBeams", []) and fl is self.decks[name][-1]:    # one more under the deck's fore edge, on its cell's border
            half = 0.5 * (self.wide or F.sA + F.sB)
            beams.append((hi - half, hi + half))
            hi = beams[-1][1]
        for x in self.C["inner"].get("borderBeams", {}).get(name, []):      # one on a border between two cells
            xc = x - self.C["grid"]["offset"][0]
            if xa_ is not None and xc < xa_ or xb_ is not None and xc > xb_:
                continue
            beams.append(self._beam_at(xc))
        here = lambda x: lo - 1.0 < x < hi + 1.0 and (fl["x"][0] is None or x > fl["x"][0]) and (fl["x"][1] is None or x < fl["x"][1])
        ops = [o for o in self.openings.get(name, []) if here(o["cell"] + 0.5 - self.C["grid"]["offset"][0])]
        hatches = [h for h in self.hatches.get(name, []) if here(0.5 * sum(h["x"]))]
        halves = [self._partner_half(max(self.hole(o, h)[2] for h in (h1, h2))) for o in ops]
        cuts = {}
        for o, w in zip(ops, halves):
            xc = o["cell"] + 0.5 - self.C["grid"]["offset"][0]
            cuts.update({b: w for b in beams if abs(0.5 * (b[0] + b[1]) - xc) < 0.3})
        for h in hatches:
            cuts.update({b: h["half"] + self.CARLING for b in beams if b[1] > h["x"][0] - self.HEADER and b[0] < h["x"][1] + self.HEADER})
        # the clamps: from the aftmost beam's space to the foremost's, on the frames' inside
        xs = L.xs[(L.xs >= max(lo, min(beams)[0] - F.spacing)) & (L.xs <= min(hi, max(beams)[1] + F.spacing))]
        hs = np.linspace(h0, h1, self.n)
        xs = [x for x in xs if not L.col(x).free and all(self._cs(L.col(x), h) is not None for h in hs)
              and self._si(L.col(x), h2) is not None and self._cs(L.col(x), h0)[2] - self.ct > self.B.w2 + 0.3]
        xs = _run(xs, L.xs)                              # one unbroken run of columns
        clamps = {}
        for sname, sg in ((" starboard", 1), (" port", -1)):
            rings = []
            for x in xs:
                c = L.col(x)
                out = self._clamp_face(c, h0, h1)
                out[:, 2] -= self.bed
                inn = out.copy()
                inn[:, 2] -= self.ct
                R = np.vstack([out, inn[::-1]])
                rings.append(R if sg > 0 else self._mirror(R))
            nm = f"{name} clamp{tag}{sname}"
            if rings and ship.add(Timber(nm, "clamp", 5, M.loft(M.slim(rings)), grain=(1, 0, 0), group=f"{name} deck")):
                clamps[sg] = nm
                for tn in self._frame_pieces(xs[0], xs[-1], h0, h1, "CS", sname):
                    ship.join(nm, tn, "fay", gap=self.bed, note="the clamp bolted to the frame's inside, bedded")
        # the beams and their knees
        for i, (x0, x1) in enumerate(beams, n0 + 1):
            bn = f"{name} beam {i}"
            cut = cuts.get((x0, x1))
            if not self._beam(ship, bn, x0, x1, h1, h2, name, cut):
                continue
            part = lambda side: bn + side if cut is not None else bn
            for sg, cn in clamps.items():
                ship.join(part(" starboard" if sg > 0 else " port"), cn, "fay", note="the beam's end on the clamp")
            for side in (" starboard", " port"):
                # a frame timber's head stands higher at the frame's inside than at its outside, or lower: both count
                if self.wide:
                    for tn in self._frame_pieces(x0, x1, h1, h2, "CS", side):
                        ship.join(part(side), tn, "butt", gap=self.bed, note="the beam's end against the frame")
                    continue
                for tn in sorted({t for k in ("SI", "CS") for t in self._frame_pieces(x0, x1, h1, h2, k, side, faces=True)}):
                    ship.join(part(side), tn, "lap", note="the beam's end between the frames")
            for sname, sg in ((" starboard", 1), (" port", -1)):
                kn = f"{name} knee {i}{sname}"
                ks = (x1 - x0 - self.ks_knee) / 2           # narrower than the space: clear of the frames
                if abs(self._si(L.col(x0), h1)[2]) < self.knee_least:
                    continue                                     # too short a beam for a knee at each end
                if x0 + ks < max(self._aft_limit(h) for h in np.linspace(h0 - self.lv, h1, 5)):
                    continue                                     # no room before the stern's side timbers
                rings = [self._knee(L.col(x), h0, h1, sg) for x in (x0 + ks, x1 - ks)]
                if any(r_ is None for r_ in rings):
                    continue
                m = M.loft(rings)
                if ship.add(Timber(kn, "knee", 5, m, grain=_principal(m.V), group=f"{name} deck")):
                    ship.join(kn, part(sname), "knee", note="the knee's arm under the beam")
                    if sg in clamps:
                        ship.join(kn, clamps[sg], "knee", gap=self.bed, note="its upright arm notched over the clamp")
                    if self.wide:
                        for tn in self._frame_pieces(x0 + ks, x1 - ks, h0 - self.lv, h0, "CS", sname, least=0.025):
                            ship.join(kn, tn, "knee", gap=self.bed, note="its upright arm bolted to the frame")
        for o, w in zip(ops, halves):
            self._later.append((self._partners, (ship, name, o, beams, h1, h2, w)))
        for h in hatches:
            self._later.append((self._hatch, (ship, name, h, beams, h1, h2)))
        step = StepCarlings(self.C)
        if step.P and step.K["step"] == name and here(step.span()[0]):
            self._later.append((step.build, (ship, name, beams, h2)))
        return n0 + len(beams), clamps

    def _clamp_face(self, c, h0, h1):
        """The frames' inside between two heights, as the frames' own faces have it: the inside (CS) through the
        lattice's rows on the column, straight between them, sampled at `n` heights."""
        R = np.unique(self.L.rows(c, c.rows["bottom"], c.rows["top"]))
        P = c.layer("CS", R)
        out = []
        for h in np.linspace(h0, h1, self.n):
            k = np.nonzero((P[:-1, 1] <= h) & (P[1:, 1] >= h) & (P[1:, 1] > P[:-1, 1]))[0]
            k = int(k[-1]) if len(k) else min(int(np.argmin(np.abs(P[:, 1] - h))), len(P) - 2)
            t = (h - P[k, 1]) / max(P[k + 1, 1] - P[k, 1], 1e-12)
            t = max(t, 0.0) if k == len(P) - 2 else np.clip(t, 0, 1)      # on in its line over the frames' heads, under the covering board
            q = P[k] + t * (P[k + 1] - P[k])
            q[1] = h
            out.append(q)
        return np.array(out)

    def _frame_pieces(self, xa, xb, ya, yb, layer, side, faces=False, least=0.01):
        """The frames' timbers on one side whose face on `layer` covers heights ya to yb on some column between xa
        and xb (with faces: only the slabs whose faces are xa or xb)."""
        F, L = self.F, self.L
        out = set()
        for xc, made in F.names.items():
            for (slab, pname, sname), (nm, lo, hi) in made.items():
                if not nm.endswith(side) and sname:
                    continue
                a, b = F.faces(xc, slab)
                if faces:
                    if not (abs(b - xa) < 1e-6 or abs(a - xb) < 1e-6):
                        continue
                elif min(b, xb) - max(a, xa) < least:
                    continue
                for c, v0, v1 in zip(L.span(a, b), lo, hi):
                    va, vb = c.v_at_height(ya, layer), c.v_at_height(yb, layer)
                    if va is None or vb is None:
                        continue
                    if min(v1, vb) - max(v0, va) > (1e-3 if faces else 4e-3):
                        out.add(nm)
                        break
        return sorted(out)

    def _knee(self, col, h0, h1, sg):
        """A hanging knee's section (starboard, mirrored for port): its outside down the frames' inside below
        the clamp, notched over the clamp, along the beam's underside inboard; a round throat."""
        ct, ta, r = self.ct, self.ta, self.r
        yb = h0 - self.lv
        if self.wide:                                    # against the frames, bedded
            wall = [(p[2] - self.bed, p[1]) for p in self._clamp_face(col, yb, h0)]
        else:
            wall = [(p[2], p[1]) for p in (self._cs(col, y) for y in np.linspace(yb, h0, 5))]
        face = [(p[2] - ct - 2 * self.bed, p[1]) for p in self._clamp_face(col, h0, h1)]
        zi1 = face[-1][0]
        z_min = self.C["backbone"]["sided"] / 2.0 + 0.02         # its toe clear of the stem's side in the bow
        if zi1 - z_min < self.lh / 2 or min(z for z, _ in wall) < z_min + ta + self.ct:
            return None                                  # no room for a knee here
        z_toe = max(zi1 - self.lh, z_min)
        # the inner face: the clamp's face carried down, `ta` inboard
        zin = lambda y: self._cs(col, min(max(y, yb), h1))[2] - ct - 2 * self.bed - ta
        yt = h1 - ta                                     # the arm's underside
        pts = list(wall) + face + [(z_toe, h1), (z_toe, h1 - self.toe)]
        zc, yc = zin(yt - r) - r, yt - r                 # the throat's centre
        for a in np.linspace(np.pi / 2, 0, 7):
            pts.append((zc + r * np.cos(a), yc + r * np.sin(a)))
        for y in np.linspace(yt - r, yb, 5)[1:]:
            pts.append((zin(y), y))
        P = np.array([[col.x, y, z * sg] for z, y in pts])
        if sg < 0:
            P = P[::-1].copy()
        return P

    def build(self, ship):
        self.keel.build(ship)
        for name in self.decks:
            self.deck(ship, name)


def _v(col, h, layer):
    if col.free:
        return col.rows.get("bottom", 0.0)
    v = col.v_at_height(h, layer)
    return col.rows["bottom"] if v is None else v


def _flip(P):
    Q = P.copy()
    Q[:, 2] *= -1
    return Q


def _principal(V):
    """A grown knee's grain follows its bend: its longest axis stands for it."""
    c = V - V.mean(0)
    w, U = np.linalg.eigh(c.T @ c)
    return U[:, -1]


def _run(xs, all_xs):
    """The longest run of consecutive lattice columns among xs."""
    if not xs:
        return xs
    idx = np.searchsorted(all_xs, xs)
    runs, cur = [], [xs[0]]
    for a, b, x in zip(idx[:-1], idx[1:], xs[1:]):
        if b == a + 1:
            cur.append(x)
        else:
            runs.append(cur)
            cur = [x]
    runs.append(cur)
    return max(runs, key=len)
