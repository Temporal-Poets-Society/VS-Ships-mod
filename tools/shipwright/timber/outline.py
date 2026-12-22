"""A hull's outside from a few parameters (outline.json): the keel, a midsection of flat floor, round bilge and
tumblehome, a round stem, a raked post with a transom and counter, and her decks and castles on the grid. It writes the
caravel's midbody-ends form (tools/shipwright/form.py), so the same hull method draws both ships; `scale` multiplies
every length, and the grid then rounds the waterline to x.875 and the decks and castle ends to whole cells.

Which decks she has is her own (`decks`): the main deck, in the open, at `section.deckHeight`; full decks `under` it; and
castles `over` it or each other, an after one from the stern `to` a share of the deck's length, a fore one `from` a share
to the stem, both rounded to a whole cell. Each lies a deck step off the deck it names. A castle's `rail`, and the main
deck's, is how far its side stands over its floor; an after castle's falls by `drop` to its fore end and goes down to the
next one's in a curve `sweep` long; the side rises into a fore castle over `ramp`, and by `sheer.bow.rise` to the stem. With
no fore castle that last rise begins at `sheer.bow.from`. The stem ends at the rail, or `stem.headAbove` over it, there
leaning `horn.back` aft and narrowing to `horn.taper` of its depth.

Or the key points stand on the grid themselves, for order: `grid.top` is the side's top as runs through [x, y] points,
from the stern forward (the stem's head is the last one's height), and `transom.lean.grid` the stern's after face as such
points: the counter's foot and head and the stern's top. Then `rails.top` covers the side's top with a board `cap` thick, its upper
face on that line, and stands rails on the castles' (rails.py); `grid.strakes` gives each castle the line its strakes are laid to,
[x, y, x, y]. Floors and the waterline snap to `grid.snap` (1, or 0.5 for half blocks).

Floors step up towards the ends by half a block: `grid.rise` at the same places on every deck, or a deck's own `steps`
{aft, fore}, x on the grid, one named twice for a whole block there. A deck may lie `lift` higher than a deck step from the
one it names, and a fore castle `end` before the stem. Over a step of one deck the next must have risen already, a block nearer the middle: a walker
climbing a step under a ceiling that rises at the same place meets the part not yet risen with their head.
`sheer.wale.above` lifts the wales' line that far over its deck's floor (0 by default), so wales can be counted from a higher line.
`hold` {floor, inside, least} is the floor of the hold: `floor` over the hull's bottom amidships and, where she narrows, as
many half blocks higher as it takes to keep `least` metres of width between her insides (`inside` in from the outside).

Frame: x to the bow from the master section, y up on the grid (the keel's underside on `grid.underside`), z to
starboard."""
import math

import numpy as np
from scipy.interpolate import PchipInterpolator as _Pchip

from . import form as F


def _offset(st, ya, d0, d1, over):
    """The stem's line st [(y, x)] offset inward (aft and up): d0 at its foot easing to d1 `over` m above ya, from
    where it has risen d0. Rising points (x, y above ya)."""
    P = np.stack([np.asarray(st, float)[:, 1], np.asarray(st, float)[:, 0] - ya], 1)
    d = np.gradient(P, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1)[:, None], 1e-12)
    n_in = np.stack([-d[:, 1], d[:, 0]], 1)
    u = np.clip(P[:, 1] / over, 0, 1)
    R = P + (d0 + (d1 - d0) * u)[:, None] * n_in
    R = R[R[:, 1] >= d0 - 1e-9]
    R = R[np.concatenate([[True], np.diff(R[:, 1]) > 1e-9])]       # rising, no folds
    return np.vstack([[float(np.interp(d0, R[:, 1], R[:, 0])), d0], R[R[:, 1] > d0 + 1e-9]])


class Outline:
    def __init__(self, P):
        self.P = P
        s = self.s = float(P["scale"])
        G = P["grid"]
        self.under = G["underside"]
        k, S = P["keel"], P["section"]
        self.y_b = self.under + k["depth"] * s                    # the hull's bottom (the keel's top)
        # the grid's levels
        snap = G.get("snap", 1)
        self.wl = math.floor((self.under + G["waterlineAbove"] * s - 0.875) / snap + 0.5) * snap + 0.875
        main = round((self.under + S["deckHeight"] * s) / snap) * snap
        D = self.deck_spec = {n: d for n, d in P["decks"].items() if n != "about"}
        level = lambda n: main if n == "main" else level(D[n]["over"]) + G["deckStep"] + D[n].get("lift", 0.0) if "over" in D[n] \
            else level(D[n]["under"]) - G["deckStep"]
        self.decks = {n: level(n) for n in D}
        self.aft = sorted((n for n in D if "to" in D[n]), key=lambda n: D[n]["to"])             # the after castles, from
        self.fore = sorted((n for n in D if "from" in D[n]), key=lambda n: D[n]["from"])        # the stern forward
        self.at_stern, self.at_bow = [*self.aft, "main"][0], ["main", *self.fore][-1]
        r = G.get("rise") or {"step": 0.0, "aft": [], "fore": []}       # half-block steps up towards the ends
        self.steps = {e: sorted((round(x * s) for x in r[e]), reverse=e == "aft") for e in ("aft", "fore")}
        self.step = r["step"]
        self.raised = {n: self.step * len(self.steps["aft" if n in self.aft else "fore"]) for n in r.get("beyond", [])}
        self.decks.update({n: self.decks[n] + up for n, up in self.raised.items()})      # they lie wholly beyond the steps
        self.rails = {n: self.decks[n] + d["rail"] for n, d in D.items() if "rail" in d}
        self.open = P.get("rails", {}).get("open") if P.get("rails", {}).get("open", {}).get("castles") else None
        self.solid = dict(self.rails)                             # where the planked side ends: the rails, or the floors
        if self.open:
            self.solid.update({n: self.decks[n] - self.open["cap"] for n in self.open["castles"]})
        self.cap = P.get("rails", {}).get("top", {}).get("cap", 0.0)          # the board on the side's top
        if "top" in G:
            self.solid.update({self.at_stern: G["top"][0][1] - self.cap})
        self.bow_rail = G["top"][-1][1] if "top" in G else self.rails[self.at_bow] + P["sheer"]["bow"]["rise"]   # at the stem
        self.bow = self.solid[self.at_bow] if self.open and self.at_bow in self.open["castles"] else self.bow_rail
        # the keel and the posts
        mid = -k["masterFromMiddle"] * s
        self.xk0, self.xk1 = mid - k["length"] / 2 * s, mid + k["length"] / 2 * s
        self.rake = 1.0 / math.tan(math.radians(P["post"]["angle"]))
        self.top = max(self.rails.values()) + 1.0
        # the form
        me = {
            "section": self._section(),
            "midbody": [0.0, 0.0],
            "stem": self._stem(),
            "stern": {"postX": self.post_x(self.y_b), "rake": self.rake, "transomFoot": self._y(P["transom"]["foot"]),
                      "counter": None,
                      "transom": self._transom_edge()},
            "fullness": {"p": None},
            "postHalfWidth": P["post"]["halfWidth"] * s,
            "loftTop": self.top + 1.0,
            "stretch": None,
            "endClose": {"angle": 75.0, "points": 6, "base": 0.06 * s, "perTransom": 0.3 * s, "transomRef": 1.5 * s},
        }
        if P["transom"].get("lean"):
            me["stern"]["profile"] = self._after_profile()
        F_ = P["fullness"]
        R = self.hood()
        lines = lambda K: {"low": [self.y_b, K["keel"]], "high": [self._y(K["at"]), K["above"]]}
        T = F_["tumble"]
        me["curves"] = {"bow": lines(F_["bow"]), "run": lines(F_["run"]),
                        "tumble": {"from": T["from"] * s, "to": T["to"] * s, "share": T["share"]},
                        "hood": [[float(y) + self.under for y in R[:, 1]], [float(x) for x in R[:, 0]]],
                        "middle": [[self._y(y), x * s] for y, x in F_["middle"]["fore"]] if F_.get("middle") else None,
                        "hoodHalf": P["stem"]["hoodHalf"] * s,
                        "transomFade": {k: v * s for k, v in P["transom"]["fade"].items()}}
        self.me = me
        self.form = F.MidbodyEnds(me, {"underside": self.y_b})
        self.sheer_spec = self._sheer()

    def _transom_edge(self):
        """The transom's half-width up its face: a smooth monotone curve through `transom.halfWidth` [height, half],
        written densely (the form interpolates it linearly), so the fashion pieces have no knuckle; held above."""
        tr = np.array(self.P["transom"]["halfWidth"], float)
        h = np.array([self._y(a) for a in tr[:, 0]])
        f = _Pchip(h, tr[:, 1] * self.s)
        ys = np.arange(h[0], h[-1], 0.02)
        return {"y": [float(y) for y in ys] + [float(h[-1]), self.top + 1.0],
                "halfWidth": [float(w) for w in f(ys)] + [float(tr[-1, 1] * self.s)] * 2}

    def _y(self, h):
        """A height above the keel's underside at scale 1 on the grid."""
        return self.under + h * self.s

    def post_x(self, y):
        return self.xk0 - self.rake * (np.asarray(y, float) - self.under)

    def knuckles(self):
        """The heights (on the grid) of the stern's two edges, `transom.lean` from and to: the counter's foot on the
        wing transom and its head on the upper transom."""
        L = self.P["transom"]["lean"]
        if "grid" in L:
            return float(L["grid"][0][1]), float(L["grid"][1][1])
        to = L["to"]
        return self._y(L["from"]), float(self.decks[to]) if to in self.decks else self._y(to)

    def lean_points(self):
        """The counter's points (height on the grid, how far abaft the post's line) from `transom.lean` {from, to,
        aft, power, planks}: it leaves the post's line at the wing transom (`from`) without an edge and curves out,
        (share of its height) ^ power, to `aft` at the upper transom (`to`), where the upper stern stands up parallel
        to the post from a hard edge. One flat plank between each two points. Or three points on the grid, `grid` [x, y]: the
        counter's foot and head and the stern's top."""
        L = self.P["transom"]["lean"]
        y0, y1 = self.knuckles()
        u = np.linspace(0.0, 1.0, int(L.get("planks", 1)) + 1)
        ys, share = y0 + (y1 - y0) * u, u ** L.get("power", 1.0)
        if "grid" not in L:
            return ys, L["aft"] * self.s * share
        (x1, _), (x2, y2) = L["grid"][1:]
        return np.append(ys, y2), np.append((self.post_x(y1) - x1) * share, self.post_x(y2) - x2)

    def lean(self, y):
        """How far abaft the post's line the stern's after face is at height y."""
        y = np.asarray(y, float)
        if not self.P["transom"].get("lean"):
            return np.zeros_like(y)
        return np.interp(y, *self.lean_points())

    def hood(self):
        """Where the planking's outside meets the stem, (x, y above the keel's underside): the stem's line offset
        inward by the keel's depth at the forefoot, easing to `stem.rabbetBack` up the stem."""
        kd = self.P["keel"]["depth"] * self.s
        return _offset(self._stem(), self.under, kd, self.P["stem"]["rabbetBack"] * self.s, 4 * kd)

    def stern_x(self, y):
        """The after face: the post and the lower transom on the post's line, the counter and upper stern abaft it."""
        return self.post_x(y) - self.lean(y)

    def _after_profile(self):
        """The after face's outline: straight between its points, so the form draws the edges sharp."""
        return [[float(y), float(self.stern_x(y))] for y in [*self.lean_points()[0], self.top + 2.0]]

    def _section(self):
        """The master section: a flat floor, a quarter ellipse up to the greatest beam, and above it a tumblehome that
        leaves the ellipse with its curvature and eases, exponentially, to a constant lean `tumble`: T(d) = m d -
        m^2/c (1 - exp(-c d / m)), c the ellipse's curvature at the greatest beam. No step in curvature from the floor
        to the rail."""
        S, s = self.P["section"], self.s
        B = S["halfBeam"] * s
        Fh = S["floorShare"] * B
        hb, h0 = S["beamHeight"] * s, self.y_b - self.under
        m = S["tumble"]
        c = (B - Fh) / (hb - h0) ** 2
        hs = np.arange(h0, self.top - self.under + 1.0, 0.01)
        u = np.clip((hb - hs) / (hb - h0), 0.0, 1.0)
        d = np.maximum(hs - hb, 0.0)
        zs = np.where(hs < hb, Fh + (B - Fh) * np.sqrt(1.0 - u * u), B - m * d + m * m / c * (1.0 - np.exp(-c * d / m)))
        return {"y": [self.under + float(h) for h in hs], "halfBreadth": [float(z) for z in zs]}

    def _stem(self):
        """The stem: an arc of `radius` from the keel's fore end up to `upperAngle` (its rake, from the horizontal),
        then its rake changing to `headAngle` at the head (the bow's rail; `headEase` the power of the change), as the
        replicas' stems do; above the head it runs on straight."""
        st, s = self.P["stem"], self.s
        if "rakeLaw" in st:
            return self._stem_law(st)
        R = st["radius"] * s
        phi1 = math.radians(st["upperAngle"])
        phi2 = math.radians(st.get("headAngle", st["upperAngle"]))
        pts = [[self.under + R * (1 - math.cos(p)), self.xk1 + R * math.sin(p)] for p in np.linspace(0.0, phi1, 40)]
        y1, x = pts[-1]
        yh = self.bow_rail
        ys = np.linspace(y1, yh, 40)
        for ya, yb in zip(ys[:-1], ys[1:]):
            u = ((ya + yb) / 2 - y1) / (yh - y1)
            phi = phi1 + (phi2 - phi1) * u ** st.get("headEase", 2.0)   # the rake eases towards the head
            x += (yb - ya) / math.tan(phi)
            pts.append([float(yb), x])
        for y in np.linspace(yh, self.top + 2.0, 6)[1:]:
            pts.append([float(y), x + (y - yh) / math.tan(phi2)])
        return pts

    def _stem_law(self, st):
        """The stem as one smooth curve from the keel's fore end: its rake (degrees from the horizontal) a cubic of
        the length run along it, phi = c1 s + c2 s^2 + c3 s^3 (`rakeLaw`), so its curvature changes evenly with no
        joins between arcs and lines; capped at `rakeMax`, past the upright where its head turns in."""
        c1, c2, c3 = st["rakeLaw"]
        cap = st.get("rakeMax", 110.0)
        yh = self.top + 2.0
        ds = 0.02
        y, x, k = self.under, self.xk1, 0
        pts = [[y, x]]
        while y < yh and k < 20000:
            sm = (k + 0.5) * ds
            phi = math.radians(min(c1 * sm + c2 * sm * sm + c3 * sm ** 3, cap))
            x += ds * math.cos(phi)
            y += ds * math.sin(phi)
            pts.append([y, x])
            k += 1
        return pts[::5] + ([pts[-1]] if (len(pts) - 1) % 5 else [])

    def stem_x(self, y):
        return self.form.x_stem(float(y))

    def _sheer(self):
        """The side's top from the stern forward, as form.sheer's segments, and where each castle ends."""
        D, W, s = self.deck_spec, self.P["sheer"], self.s
        main = self.decks["main"]
        xa, xf = float(self.post_x(main)), self.stem_x(main)
        L = xf - xa
        c = {n: round(xa + D[n]["to" if n in self.aft else "from"] * L) for n in (*self.aft, *self.fore)}
        self.castle_x = {**c, "deckLength": L}
        # the open deck between the castles, or on to where the bow's rise begins
        self.waist = (c[self.aft[-1]] if self.aft else xa, c[self.fore[0]] if self.fore else W["bow"]["from"] * s)
        xs = self.stem_x(self.bow)
        seg = lambda to, top, ease="level", ext=False: {"to": to, "top": top, "ease": ease, "extend": ext}
        # one sweep: the stern's rail falls a little (`drop`) to its castle's end, then in a long curve (steep first, `sweep`
        # long) to the rail below it, and so on down to the waist, and rises (easing in, over `ramp`) into each fore castle
        # and at last to the stem; a castle with open rails has its side level instead
        if "top" in self.P["grid"]:
            top = self.P["grid"]["top"]
            return [seg(*p[:2], *(p[2:] or ["line"])) for p in top]
        t, on = self.solid, self.open["castles"] if self.open else []
        out = [seg(float(self.post_x(self.top)), t[self.at_stern])]
        for n, below in zip(self.aft, [*self.aft[1:], "main"]):
            out.append(seg(c[n], t[n]) if n in on else seg(c[n], t[n] - D[n]["drop"], "line"))
            out.append(seg(c[n] + D[n]["sweep"] * s, t[below], "quadratic-out"))
        for n, below in zip(self.fore, ["main", *self.fore]):
            x = c[n] + (0.25 if n in on else 0.0)
            out += [seg(x - D[n]["ramp"] * s, t[below]), seg(x, t[n], "quadratic-in")]
        if not self.fore:
            out.append(seg(self.waist[1], t["main"]))
        return out + [seg(xs, self.bow, "level" if self.at_bow in on else W["bow"].get("ease", "line"), True)]

    def hold_flats(self):
        """The hold's floor from aft forward, level parts [from, to, level] on the grid: on the lowest level where it is
        `least` wide, else on the highest that leaves two blocks' height under the deck over it, as far as that is `ends` wide."""
        H = self.P["hold"]
        low = min(self.decks, key=self.decks.get)
        base = round((self.y_b + H["floor"]) * 2) / 2
        out = []
        for c in range(math.ceil(float(self.stern_x(self.wl))), math.floor(self.stem_x(self.wl))):
            roof = min(self.floor(low, c + 0.01), self.floor(low, c + 0.99)) - 0.5
            wide = {float(y): 2 * (self.half_breadth(np.array([c, c + 1.0]), np.full(2, y)).min() - H["inside"])
                    for y in np.arange(base, roof - 2.0 + 1e-6, 0.5)}
            y = next((y for y, w in wide.items() if w >= H["least"]), max(wide, default=None))
            if y is None or wide[y] < H.get("ends", H["least"]):
                continue
            if out and out[-1][1:] == [c, y]:
                out[-1][1] = c + 1
            else:
                out.append([c, c + 1, y])
        return out

    def floor(self, name, x):
        """A deck's height on the grid at x, or the hold's floor's."""
        if name == "hold":
            return next(y for a, b, y in self.hold_flats() if a <= x <= b)
        return self.decks[name] + (0.0 if name in self.raised else self.rise(x, name))

    def sheer(self, x):
        """Where the planked side ends."""
        return self.line(x) - self.cap

    def line(self, x):
        """The side's finished top, with the board that covers it."""
        return F.sheer(self.sheer_spec, x)

    def steps_of(self, name):
        """Where a deck steps up, {aft, fore}: its own places, or `grid.rise`'s."""
        own = self.deck_spec[name].get("steps")
        return {e: sorted(own.get(e, []), reverse=e == "aft") for e in ("aft", "fore")} if own else self.steps

    def rise(self, x, name="main"):
        """How far a deck at x lies above its level amidships."""
        st = self.steps_of(name)
        return self.step * (sum(x < a for a in st["aft"]) + sum(x > a for a in st["fore"]))

    def span(self, name):
        """A deck's ends on the grid, (aft, fore); None: the ship's end."""
        c = self.castle_x.get(name)
        return (None, c) if name in self.aft else (c, self.deck_spec[name].get("end"))

    def flats(self, name):
        """A deck's level parts from aft forward, [from, to, level] on the grid; None: to the ship's end."""
        a, b = self.span(name)
        st = self.steps_of(name)
        cuts = [x for x in sorted({*st["aft"], *st["fore"]})
                if (a is None or x > a) and (b is None or x < b)]
        ends = [a] + cuts + [b]
        own = self.decks[name] - self.raised.get(name, 0.0)
        mid = lambda p, q: (q - 0.5 if p is None else p + 0.5) if None in (p, q) else 0.5 * (p + q)
        return [[p, q, own + (self.rise(mid(p, q), name) if (p, q) != (None, None) else 0.0)] for p, q in zip(ends[:-1], ends[1:])]

    def strake_lines(self):
        """The lines the castles' strakes are laid to, as straight runs (x0, y0, x1, y1) from aft forward, by deck: the
        solid side's level and sloping parts, or with open rails `strakes`, which the level side then cuts."""
        names = [*self.aft, "main", *self.fore]
        if "strakes" in self.P["grid"]:
            return {n: tuple(self.P["grid"]["strakes"][n]) for n in names}
        if not self.open:
            out, x0, y0 = [], self.sheer_spec[0]["to"], self.sheer_spec[0]["top"]
            for sg in self.sheer_spec[1:]:
                if sg["ease"] in ("level", "line"):
                    out.append((x0, y0, sg["to"], sg["top"]))
                x0, y0 = sg["to"], sg["top"]
            return dict(zip(names, out))
        c, d, o, w, k = self.castle_x, self.decks, self.open["strakes"], self.rails["main"], 2 * len(self.aft)
        x, out = float(self.stern_x(d[self.at_stern])), {}
        for n in self.aft:
            out[n] = (x, d[n] + o[n][1], c[n], d[n] + o[n][0])
            x = c[n]
        out["main"] = (self.sheer_spec[k]["to"], w, self.sheer_spec[k + 1]["to"], w)
        for n, x in zip(self.fore, [*(c[q] for q in self.fore[1:]), self.stem_x(d[self.at_bow])]):
            out[n] = (c[n], d[n] + o[n][0], x, d[n] + o[n][1])
        return out

    def half_breadth(self, x, y):
        return self.form.half_breadth(x, y)

    # -------------------------------------------------------------------- the surface
    def surface(self, dx=0.06, rows=140):
        """The outside as one mesh: a column of points every dx from the transom to the stem, each from the
        lowest point the hull has there up to the sheer; points where she has no breadth lie on the centreplane
        (the profile)."""
        from . import mesh as M
        x0 = float(self.stern_x(self.top)) - 1.0
        x1 = self.stem_x(self.top) + 0.2
        xs = np.arange(x0, x1, dx)
        top = self.sheer(xs)
        yf = np.arange(self.y_b, top.max() + 0.01, 0.01)
        X, Y = np.meshgrid(xs, yf, indexing="ij")
        HB = self.half_breadth(X, Y)
        HB[Y > top[:, None]] = 0.0
        cols = []
        for i, x in enumerate(xs):
            has = np.nonzero(HB[i] > 1e-6)[0]
            if len(has) == 0:
                cols.append(None)
                continue
            ylo = yf[has[0]] - 0.01 if has[0] > 0 else yf[0]
            ys = np.linspace(ylo, top[i], rows + 1)
            z = self.half_breadth(np.full_like(ys, x), ys)
            cols.append(np.stack([np.full_like(ys, x), ys, z], 1))
        V, Fs = [], []
        n = 0
        for a, b in zip(cols[:-1], cols[1:]):
            if a is None or b is None:
                continue
            for sg in (1, -1):
                A, Bc = a.copy(), b.copy()
                A[:, 2] *= sg
                Bc[:, 2] *= sg
                V += [A, Bc]
                k = rows + 1
                for j in range(rows):
                    q = (n + j, n + k + j, n + k + j + 1, n + j + 1)
                    Fs += [(q[0], q[1], q[2]), (q[0], q[2], q[3])] if sg > 0 else [(q[0], q[2], q[1]), (q[0], q[3], q[2])]
                n += 2 * k
        return M.Mesh(np.vstack(V), np.array(Fs))

    def deck(self, name, thick=0.06):
        """A deck's top as a flat plate inside the hull: from where it starts to where it ends, its edge on her
        inside (planking 0.07 and frames 0.2 in from the outside)."""
        from . import mesh as M
        y = self.decks[name]
        x0 = float(self.post_x(y)) + 0.1
        x1 = self.stem_x(y) - 0.3
        a, b = self.span(name)
        x0, x1 = x0 if a is None else a, x1 if b is None else b
        xs = np.linspace(x0, x1, 120)
        hb = np.maximum(self.half_breadth(xs, np.full_like(xs, y)) - 0.27 * self.s, 0.0)
        ok = hb > 0.05
        xs, hb = xs[ok], hb[ok]
        V, Fs = [], []
        for i, (x, h) in enumerate(zip(xs, hb)):
            V += [(x, y, -h), (x, y, h), (x, y - thick, -h), (x, y - thick, h)]
        for i in range(len(xs) - 1):
            a, b = 4 * i, 4 * i + 4
            Fs += [(a, a + 1, b + 1), (a, b + 1, b), (a + 2, b + 3, a + 3), (a + 2, b + 2, b + 3),
                   (a, b, b + 2), (a, b + 2, a + 2), (a + 1, a + 3, b + 3), (a + 1, b + 3, b + 1)]
        return M.Mesh(np.array(V, float), np.array(Fs))

    def keel(self):
        from . import mesh as M
        h = self.P["keel"]["sided"] / 2 * self.s
        return M.box((self.xk0, self.under, -h), (self.xk1, self.y_b + 0.02, h))

    def summary(self):
        S = self.P["section"]
        return {"scale": self.s, "lengthOnDeck": round(self.castle_x["deckLength"], 2),
                "lengthOverall": round(self.stem_x(self.sheer_spec[-1]["top"]) - float(self.post_x(self.top)), 2),
                "beam": round(2 * S["halfBeam"] * self.s, 2), "keel": round(self.xk1 - self.xk0, 2),
                "waterline": self.wl, "draught": round(self.wl - self.under, 3), "decks": self.decks,
                "rails": self.rails, "castleEnds": self.castle_x}


# ------------------------------------------------------------------------ the timber hull from the outline
import copy as _copy

from .hull import Hull as _Hull


def construction(C0, O, plank=None):
    """The construction values the timber builder reads, taken from the outline O, in the builder's frame (x from
    the transom's foot region, y up from the keel's underside). Returns (C, XS): XS is the shift from the outline's
    x (on the grid) to the builder's x, so the grid offset is (-XS, underside, 0) and every whole x of the outline
    stays a cell border."""
    C = _copy.deepcopy(C0)
    s, u = O.s, O.under
    XS = math.ceil(-float(O.post_x(O.top))) + 1
    Y = lambda y: float(y) - u
    X = lambda x: float(x) + XS
    t = plank if plank is not None else C["scantlings"]["plank"]
    bb = C["backbone"]
    kd = O.P["keel"]["depth"] * s
    bb["keel"]["top"] = round(kd, 4)
    bb["sided"] = O.P["keel"]["sided"] * s
    bb["keel"]["aft"] = X(O.xk0)
    bb["keel"]["fore"] = X(O.xk1)
    mid = round(X((O.xk0 + O.xk1) / 2))
    bb["keel"]["scarfs"] = [{"x": mid, "length": 1.1 * s, "between": ["keel aft", "keel fore"]},
                            {"x": X(O.xk1), "length": 1.1 * s, "between": ["keel fore", "stem"]}]
    bb["post"]["rake"] = O.rake
    bb["post"]["afterFaceAtWaterline"] = X(O.post_x(O.wl)) - 0.05
    bb["stem"]["head"] = Y(O.bow + (O.open["cap"] if O.open and O.at_bow in O.open["castles"] else 0.0)
                           + O.P["stem"].get("headAbove", 0.0) * s)                        # a head standing over the rail
    if "horn" in O.P["stem"]:                               # that curves back
        bb["stem"]["horn"] = {**O.P["stem"]["horn"], "back": O.P["stem"]["horn"]["back"] * s, "from": Y(O.bow)}
    bb["stem"]["outerAtKeel"] = 0.0                         # the outline's stem line is the stem's outside,
    bb["stem"]["proud"] = 0.0                               # running on from the keel's underside; the hull's
    bb["stem"]["rabbetBack"] = O.P["stem"]["rabbetBack"] * s       # rabbet inside it (Outline.hood)
    if O.P.get("headKnee"):
        K = {k: v * s if k in ("reach", "nose", "tip", "from") else v for k, v in O.P["headKnee"].items() if k != "about"}
        a, b = O.stem_x(O.rails[O.at_bow]), O.waist[1] if not O.fore else O.castle_x[O.at_bow]
        bb["headKnee"] = {"slope": O.P["sheer"]["bow"]["rise"] / max(a - b, 1e-6), **K}    # the rail's own rise
    bb["deadwood"]["stemJoin"] = [X(O.xk1) + 0.55 * s, X(O.xk1) + 0.55 * s + 0.3]
    C["levels"]["waterline"] = Y(O.wl)
    T = C["transom"]
    tr = O.P["transom"]["halfWidth"]
    T["foot"] = Y(O._y(O.P["transom"]["foot"]))
    st = O.me["stern"]["transom"]                          # the outline's smooth edge, every 0.1 m
    T["halfWidth"] = [[Y(y), w] for y, w in list(zip(st["y"], st["halfWidth"]))[:-2:5] if y < st["y"][-2] - 0.05] + \
                     [[Y(st["y"][-2]), st["halfWidth"][-2]], [Y(st["y"][-1]), st["halfWidth"][-1]]]
    T["top"] = Y(O.solid[O.at_stern])
    if O.P["transom"].get("lean"):
        # the stern's edges: the wing transom's top at the first (the lower transom below it, the counter above)
        k0, k1 = O.knuckles()
        ly, la = O.lean_points()
        T["lean"] = {"y": [Y(y) for y in ly], "aft": [float(a) for a in la], "head": Y(k1)}
        T["yugo"]["bottom"] = round(Y(k0) - T["yugo"]["height"], 4)
    else:
        T["yugo"]["bottom"] = round(Y(O.decks["main"]) + 0.45 * s, 2)    # just above the main deck, as Red Bay's
    T["framing"] = {"depth": 0.2, "beamHeight": 0.2, "pitch": 0.4, "fashionSided": 0.18,
                    "about": "Red Bay 24M: transoms 19-20 cm square about 0.4 m apart, fashion pieces 16-22 cm",
                    **C0["transom"].get("framing", {})}     # the ship's own values over these
    C["mould"]["master"] = XS + 0.25                       # frame stations on the grid's quarter cells
    C["mould"]["top"] = Y(O.top) - 0.4
    # the quarters framed to the stern: the last frame aft as far as one standing on the transom's timbers reaches
    # `framing.minLength` below the stern's rail
    least = C["framing"].get("minLength", 1.2)
    C["framing"]["from"] = min(X(O.post_x(O.wl)) - 0.5,
                               X(O.stern_x(O.solid[O.at_stern] - least * s)) + T["framing"]["depth"])
    C["framing"]["to"] = X(O.stem_x(O.top))                 # to the stem: the bow framed up to the head
    C["levels"]["waterline"] = Y(O.wl)
    m = X(0.0)
    L, W = O.P["sheer"]["frameLine"], O.P["sheer"]["wale"]
    ends = {"mid": m, "aftX": X(O.post_x(O.top)) + 0.5, "foreX": X(O.stem_x(O.rails[O.at_bow]))}
    C["sheer"]["ref"].update({**ends, "level": [X(x * s) for x in L["level"]], "y": Y(O.rails["main"]),
                              "riseAft": L["aft"] * s, "riseFore": L["fore"] * s})
    C["sheer"]["wale"] = {**ends, "level": [X(x + d) for x, d in zip(O.waist, W["level"])],
                          "y": Y(O.decks[W["deck"]] + W.get("above", 0.0) * s), "riseAft": W["aft"] * s, "riseFore": W["fore"] * s}
    C["grid"]["offset"] = [-XS, u, 0.0]
    C["grid"]["waterline"] = O.wl
    C["grid"]["levels"] = {"underside": u, **{k: v for k, v in O.decks.items()}}
    C["grid"]["decks"] = {n: list(O.span(n)) for n in O.decks}
    C["grid"]["flats"] = {n: O.flats(n) for n in O.decks}
    C["principal"] = {"source": "outline.json", **O.summary()}
    C["outline"] = {"XS": XS, "plank": t}
    return C, XS


class OutlineHull(_Hull):
    """The frames' outside (the planking's inside) from the outline: its half-breadth less the plank, on the same
    waterline field the builder reads. The stem and post are the outline's; the rising line is the keel's top
    (the outline's bottom), meeting the post's rabbet and the stem."""

    def __init__(self, C, O):
        self.O = O
        self.XS = C["outline"]["XS"]
        self.t = C["outline"]["plank"]
        super().__init__(C)

    def ox(self, x):
        return np.asarray(x, float) - self.XS

    def oy(self, y):
        return np.asarray(y, float) + self.O.under

    def stem_curve(self, n=200):
        """The stem's rabbet: the outline's line where the planking meets the stem (Outline.hood), in this frame."""
        st = np.array(self.O.me["stem"], float)            # the stem's outside, (y, x) on the grid
        P = np.stack([st[:, 1] + self.XS, st[:, 0] - self.O.under], 1)
        self.stem_outer = P[P[:, 1] <= self.top + 0.5]
        R = self.O.hood()
        return np.stack([R[:, 0] + self.XS, R[:, 1]], 1)

    def sheer(self, x):
        return self.O.sheer(self.ox(x)) - self.O.under

    def outside(self, x, y):
        """The planking's outside at one place, read off the waterline field where it has it."""
        if self.levels[0] <= y < self.levels[-1] and self.xg[0] <= x < self.xg[-1]:
            z = self.z_at(x, y)
            if z > 1e-9:
                return z + self.t
        return float(self.O.half_breadth(self.ox(x), self.oy(y)))

    def edge_breadth(self, x, y):
        z = self.O.half_breadth(self.ox(np.full(len(y), x)), self.oy(y))
        return np.where(z > 1e-9, np.maximum(z - self.t, 0.0), np.nan)

    def _build(self):
        C = self.C
        self.jy_aft = self.jy_fore = self.ykt
        self.stem = self.stem_curve()
        xa = float(self.x_rabbet(self.ykt))
        xf = float(np.interp(self.ykt, self.stem[:, 1], self.stem[:, 0]))
        self.rx = np.array([xa, xf])
        self.rising = _Pchip(self.rx, [self.ykt, self.ykt])
        self.stations = []
        lv = [np.arange(self.ykt, self.ykt + 0.6, 0.005), np.arange(self.ykt + 0.6, 4.0, 0.012),
              np.arange(4.0, self.top + 1e-9, 0.03)]
        self.levels = np.unique(np.concatenate(lv))
        self.levels[0] = self.ykt + 1e-4
        x0, x1 = float(self.x_after(self.top)) - 0.3, float(max(self.stem[:, 0].max(), self.stem_outer[:, 0].max())) + 0.3
        self.xg = np.arange(x0, x1, 0.02)
        X, Yy = np.meshgrid(self.ox(self.xg), self.oy(self.levels))
        hb = self.O.half_breadth(X, Yy)
        Z = np.where(hb > 1e-9, np.maximum(hb - self.t, 0.0), np.nan)
        # aft of the post's rabbet (below the transom) and forward of the stem's: no hull
        Z[:, :][Yy - self.O.under < 0] = np.nan
        xr = self.x_rabbet(self.levels)[:, None]
        under_tr = (self.levels < self.foot)[:, None]
        Z[(self.xg[None, :] < xr) & under_tr] = np.nan
        xs = np.interp(self.levels, self.stem[:, 1], self.stem[:, 0])[:, None]
        Z[self.xg[None, :] > xs] = np.nan
        self.Z = Z
        self.ends = np.zeros((len(self.levels), 2))
