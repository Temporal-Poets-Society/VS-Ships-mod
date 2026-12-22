"""The rig as numbers: where each mast, the bowsprit and the yards stand, their size, and whether the sails they carry
balance on the hull.

    python -I tools/shipwright/timber/rig.py <ship folder>        the spars, the sails and the balance

`rig.json` gives proportions, each from a source (SOURCES.md): heights above the waterline and lengths in beams, a
mast's place as a whole cell. A ship has the masts she lists (`main` and any others, each with a `topmast` or none), a
`bowsprit` or none, and the sails she lists, each with its yard and the spar it hangs `on`. From them, the outline's waterline, decks and beam, this works out every spar as an axis
with a radius along it, on the grid (x forward, y up, z to starboard), the sails as plain shapes (none is built: they
are what the spars are sized and placed for), the openings the masts need in the decks, and the balance.

A mast's `rake` is in degrees, forward positive, about the middle of its cell at the deck `pivot`. A sail with `"cut":
"lateen"` has a yard `length` long at `steeve` degrees, its fore end (the tack) `clear` metres above the deck `over`. The
yard crosses its mast at `hang` of its length from the fore end (0.5 if not given). `clew` (x, over, clear) is the sail's
third corner; without it, straight under the peak and level with the tack. `pieces` makes the yard of two spars that lie
side by side over `overlap` of its length: "<sail> yard" on the mast, "<sail> yard upper" lashed to it.
"""
import json
import os
import sys

import numpy as np

SIDES = 16                                                   # a spar is hewn to so many flat sides


def _d(deg):
    return float(np.radians(deg))


class Spar:
    """A timber of `SIDES` sides: its axis from a to b, its radius at shares of its length."""

    def __init__(self, a, b, radii, kind):
        self.a, self.b, self.kind = np.asarray(a, float), np.asarray(b, float), kind
        self.t, self.r = np.array(radii, float).T
        self.length = float(np.linalg.norm(self.b - self.a))
        self.dir = (self.b - self.a) / self.length

    def radius(self, t):
        return float(np.interp(t, self.t, self.r))

    def at_x(self, x):
        t = (x - self.a[0]) / (self.b[0] - self.a[0])
        return self.a + t * (self.b - self.a), self.radius(t)

    def at(self, y):
        """(centre, radius) where the axis passes height y."""
        t = (y - self.a[1]) / (self.b[1] - self.a[1])
        return self.a + t * (self.b - self.a), self.radius(t)


class Rig:
    def __init__(self, O, P, cells=None, under=0.0):
        """`under`: how far her keel's underside lies over the outline's (Backbone.underside)."""
        self.O, self.P, self.low = O, P, O.under + under
        self.B, self.wl = O.summary()["beam"], O.wl
        self.masts = [m for m in P["masts"] if m != "about"]
        self.cells = {m: P["masts"][m]["cell"] for m in self.masts}
        self.cells.update(cells or {})
        self.spars, self.sails, self.yards = {}, {}, {}           # yards: each one's spar, and the spar it hangs on
        self._masts()
        if P.get("bowsprit"):
            self._bowsprit()
        if "boomkin" in P:                                   # out over the stern, for the mizzen's sheet: lies on a chock and on the stern's cap
            q = P["boomkin"]
            (xa, ya), (xb, yb) = [(q[k]["x"], q[k]["under"] + q["thick"] / 2) for k in ("heel", "rest")]
            s = (xb - xa) / (q["tip"] - xa)                  # it lies on the stern where it has begun to taper
            yb -= q["thick"] / 2 * (1 - np.interp(s, [0.5, 1], [1, 0.7]))
            a, u = np.array([xa, ya, 0.0]), np.array([xb - xa, yb - ya, 0.0]) / np.hypot(xb - xa, yb - ya)
            self.spars["boomkin"] = Spar(a, a + u * (xa - q["tip"]) / -u[0], [(0, q["thick"] / 2), (0.5, q["thick"] / 2), (1, 0.35 * q["thick"])], "boomkin")
        for name, q in P["sails"].items():
            (self._lateen if q.get("cut") == "lateen" else self._square)(name, q)

    # ------------------------------------------------------------------------------------------ spars
    def Y(self, beams):
        """A height above the waterline in beams."""
        return self.wl + beams * self.B

    def _masts(self):
        B, P, d0 = self.B, self.P["masts"], self.P["masts"]["main"]["diameter"] * self.B
        self.steps = {}
        for name in self.masts:
            m = P[name]
            r = 0.5 * d0 * m.get("ofMain", 1.0)
            pivot, rake = self.O.floor(m["pivot"], self.cells[name] + 0.5), np.tan(_d(m["rake"]))      # its cell's middle at that deck
            x = lambda y, c=self.cells[name] + 0.5, p=pivot, k=rake: c + k * (y - p)
            y0 = self.step_top(name)
            y1 = self.Y(m["head"])
            radii = [(0, r), (0.35, r), (1, r * self.P["mastTaper"])]
            if "heel" in m["step"]:                          # hewn down from a deck to its step
                heel, deck = m["step"]["heel"]
                radii[:1] = [(0, heel / 2), ((self.O.floor(deck, self.cells[name] + 0.5) - y0) / (y1 - y0), r)]
            self.spars[f"{name} mast"] = Spar((x(y0), y0, 0), (x(y1), y1, 0), radii, "mast")
            self.steps[name] = y0
            if "topmast" in m:
                self._topmast(name, m["topmast"])

    def _topmast(self, name, T):
        """Its heel on a block on the top's trestletrees (tops.py), from there up beside the masthead and `long` beams altogether."""
        low, tops = self.spars[f"{name} mast"], self.P["tops"]
        y0 = tops[name]["floor"] - tops["board"]
        c, rm = low.at(y0)
        rt = T["ofHead"] * low.r[-1]
        x = c[0] + rm + rt + self.P["masthead"]
        lean = low.dir[0] / low.dir[1]                       # parallel to its mast
        y0 += rt * abs(low.dir[0])                           # its heel's edge on the block
        y1 = y0 + T["long"] * self.B * low.dir[1]
        self.spars[f"{name} topmast"] = Spar((x, y0, 0), (x + lean * (y1 - y0), y1, 0), [(0, rt), (0.4, rt), (1, rt * T["taper"])], "mast")

    def step_top(self, name):
        """The height a mast's heel stands at: the top of its step."""
        s = self.P["masts"][name]["step"]
        base = self.O.floor(s["on"], self.cells[name] + 0.5) if s["on"] in self.O.decks else s["level"]
        return base + s["thick"] if s["on"] in self.O.decks else base

    def _bowsprit(self):
        P, O = self.P["bowsprit"], self.O
        r = 0.5 * self.P["masts"]["main"]["diameter"] * self.B * P["ofMain"]
        k = np.tan(_d(P["steeve"]))
        y_rail = O.bow_rail
        x_rail = float(O.stem_x(y_rail))                     # over the stem's head, `clear` above it
        y_at = y_rail + P["clear"] + r / np.cos(_d(P["steeve"]))
        x = lambda y: x_rail - P["rest"] + (y - y_at) / k
        y1 = self.Y(P["tip"])
        q = P["bitts"]                                       # its heel against the cross timber abaft the bitts' posts
        x0 = q["cell"] + 0.5 - q["post"] / 2
        y0 = y_at + (x0 - x(y_at)) * k
        self.spars["bowsprit"] = Spar((x0, y0, 0), (x(y1), y1, 0), [(0, r), (0.35, r), (1, r * P["taper"])], "spar")
        self.bowsprit_rest = (x_rail - P["rest"], y_rail)

    def _square(self, name, q):
        """A yard across the ship before its mast (under the bowsprit for the spritsail's) and the square sail on it:
        `sailShare` of the yard wide, down to `foot`, where it may spread to `footWidth`; its foot cut up in the middle by
        `arch` metres, to clear the top below it."""
        S, p, B = self.spars[q["on"]], self.P["yards"], self.B
        length, w0, drop = q["length"] * B, p["sailShare"] * q["length"] * B, (q["height"] - q["foot"]) * B
        w1 = q["footWidth"] * B if "footWidth" in q else w0
        c, rm = S.at(self.Y(q["height"]))
        r = 0.5 * length * q.get("thick", p["thick"])
        out = np.array([S.dir[1], -S.dir[0], 0.0])           # square to the mast, forward (under a bowsprit)
        c = c + (rm + r + self.P["lashing"]) * out
        h = length / 2
        self.spars[name + " yard"] = Spar((c[0], c[1], -h), (c[0], c[1], h), [(0, r * p["arms"]), (0.5, r), (1, r * p["arms"])], "yard")
        self.yards[name + " yard"] = q["on"]
        self.sails[name] = {"area": 0.5 * (w0 + w1) * drop - 2 / 3 * w1 * q.get("arch", 0.0), "width": (w0, w1), "arch": q.get("arch", 0.0), "x": float(c[0]),
                            "y": float(c[1] - drop / 3 * (w0 + 2 * w1) / (w0 + w1)), "head": float(c[1]), "foot": float(c[1] - drop)}

    def _lateen(self, name, q):
        """A slanting yard beside its mast and the sail on it. The sail's fore corner, the tack, is `clear` over deck `over`;
        the yard crosses the mast at `hang` of its length from its fore end (half without it). `clew`: the after corner, at
        `x` and so far `clear` over a deck; without it under the peak, level with the tack. `pieces`: a yard of two spars,
        as long yards are: the lower one hangs on the mast, the upper is lashed on it, `overlap` of the whole together."""
        S, p, B, share = self.spars[q["on"]], self.P["yards"], self.B, self.P["yards"]["sailShare"]
        a, hang = _d(q["steeve"]), q.get("hang", 0.5)
        L = q["length"] * B
        r = 0.5 * L * q.get("thick", p["thick"])
        height = lambda k: self.O.decks[k["over"]] + k["clear"]
        bare = 0.5 * (1 - share)                              # the yard's share past the sail at each end
        c, rm = S.at(height(q) + (hang - bare) * L * np.sin(a))
        at = p["arms"] + (1 - p["arms"]) * 2 * min(hang, 1 - hang)     # how thick the yard is where it crosses the mast, in its middle's
        c = c + [0, 0, rm + r * (1 if "pieces" in q else at) + self.P["lashing"]]
        u = np.array([-np.cos(a), np.sin(a), 0.0])
        yard, on = lambda t: c + u * L * (t - hang), f"{name} yard"
        self.yards[on] = q["on"]
        if "pieces" in q:
            e = 0.5 * q["pieces"]["overlap"]
            m = 0.5 + e
            self.spars[on] = Spar(yard(0), yard(m), [(0, r * p["arms"]), (hang / m, r), (1, 0.85 * r)], "yard")
            off = (r + 0.85 * r + self.P["lashing"]) * np.array([np.sin(a), np.cos(a), 0.0])     # on its upper side
            self.spars[on + " upper"] = Spar(yard(0.5 - e) + off, yard(1) + off, [(0, 0.85 * r), (2 * e / m, 0.85 * r), (1, 0.85 * r * p["arms"])], "yard")
            self.yards[on + " upper"] = on
        else:
            self.spars[on] = Spar(yard(0), yard(1), [(0, r * p["arms"]), (0.5, r), (1, r * p["arms"])], "yard")
        tack, peak = yard(bare)[:2], yard(1 - bare)[:2]
        clew = np.array([q["clew"]["x"], height(q["clew"])]) if "clew" in q else np.array([peak[0], tack[1]])
        g, (v, w) = (tack + peak + clew) / 3, (peak - tack, clew - tack)
        self.sails[name] = {"area": 0.5 * abs(float(v[0] * w[1] - v[1] * w[0])), "x": float(g[0]), "y": float(g[1]),
                            "head": float(peak[1]), "foot": float(min(tack[1], clew[1])),
                            "corners": [[float(k) for k in P] for P in (tack, peak, clew)]}

    # ------------------------------------------------------------------------------------------ strength
    STRONG = 40e6                                            # Pa: what sound pine bears in bending, before any margin

    def strength(self, gust=12.0):
        """How many times over each upper spar bears the wind on its sail at `gust` m/s at 10 m (the foot of a strong breeze's
        gusts; topsails are taken in above it): a topmast as a beam held at its two caps, its shrouds taking half; a
        yard as two arms from its slings, its lifts taking none."""
        out = {}
        for name, s in self.sails.items():
            y = s["y"] - self.wl
            q = 0.5 * 1.22 * (gust * (y / 10) ** 0.11) ** 2 * 1.3
            F, w = q * s["area"], lambda d: np.pi * d ** 3 / 32
            yard = self.spars[f"{name} yard"]
            out[f"{name} yard"] = self.STRONG * w(2 * yard.r.max()) / (F / 2 * yard.length / 4 * (0.5 if s.get("corners") else 1.0) / 2)
            mast = self.yards[f"{name} yard"]
            if mast.endswith("topmast"):
                t, cap = self.spars[mast], self.spars[mast.replace("topmast", "mast")].b[1]
                out[mast] = self.STRONG * w(2 * t.at(cap)[1]) / (0.5 * F * 0.5 * (yard.a[1] - cap))
        return out

    # ------------------------------------------------------------------------------------------ decks
    def openings(self):
        """By deck: the masts that pass it, and the bowsprit, each with its cell."""
        out = {}
        for name in self.masts:
            S = self.spars[f"{name} mast"]
            for d in self.O.decks:
                y = self.O.floor(d, self.cells[name] + 0.5)
                if y <= self.steps[name] + 1e-6:
                    continue
                x, (lo, hi) = S.at(y)[0][0], self.O.span(d)
                if (lo is None or lo < x) and (hi is None or x < hi):
                    out.setdefault(d, []).append({"spar": f"{name} mast", "cell": self.cells[name]})
        if "bowsprit" in self.spars and "through" in self.P["bowsprit"]:
            out.setdefault(self.P["bowsprit"]["through"], []).append({"spar": "bowsprit", "cell": self.P["bowsprit"]["cell"]})
        return out

    # ------------------------------------------------------------------------------------------ balance
    def lateral(self, n=400):
        """The underwater side profile (keel, stem and post; no rudder): its area and centre's x, and the waterline's
        ends."""
        O = self.O
        ys = np.linspace(self.low, self.wl, n)
        x0, x1 = np.array([float(O.post_x(y)) for y in ys]), np.array([float(O.stem_x(y)) for y in ys])
        w = x1 - x0
        dy = ys[1] - ys[0]
        tr = lambda f: float(np.sum(0.5 * (f[1:] + f[:-1])) * dy)
        return tr(w), tr(w * 0.5 * (x0 + x1)) / tr(w), float(x0[-1]), float(x1[-1])

    def displacement(self, dx=0.1, dy=0.05):
        """The volume under the waterline, m3."""
        _, _, x0, x1 = self.lateral()
        X, Y = np.meshgrid(np.arange(x0, x1, dx), np.arange(self.low + dy / 2, self.wl, dy))
        return float(2 * np.sum(self.O.half_breadth(X.ravel(), Y.ravel())) * dx * dy)

    def balance(self):
        A = sum(s["area"] for s in self.sails.values())
        ce = sum(s["area"] * s["x"] for s in self.sails.values()) / A
        ch = sum(s["area"] * s["y"] for s in self.sails.values()) / A
        al, cl, x0, x1 = self.lateral()
        V = self.displacement()
        return {"sailArea": A, "centreOfEffort": ce, "effortHeight": ch - self.wl, "lateralArea": al, "centreOfLateral": cl,
                "waterline": [x0, x1], "lead": (ce - cl) / (x1 - x0), "displacement": V, "sailToDisplacement": A / V ** (2 / 3)}


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from shipwright.timber.backbone import Backbone
    from shipwright.timber.outline import Outline
    O, P, C = (json.load(open(os.path.join(sys.argv[1], n + ".json"), encoding="utf-8")) for n in ("outline", "rig", "construction"))
    R = Rig(Outline(O), P, under=Backbone.underside(C))
    for n, s in R.spars.items():
        print(f"{n:18s} {s.length:6.2f} m, {200 * s.r.max():.0f} cm thick, from {s.a.round(2)} to {s.b.round(2)}")
    for n, s in R.sails.items():
        print(f"{n:18s} {s['area']:6.1f} m2, centre x {s['x']:.2f}, {s['foot']:.2f} to {s['head']:.2f} high")
    for k, v in R.balance().items():
        print(f"{k:18s} {np.round(v, 3)}")
    for k, v in R.strength().items():
        print(f"{k:18s} bears {v:.1f} times the load of a 12 m/s gust")
