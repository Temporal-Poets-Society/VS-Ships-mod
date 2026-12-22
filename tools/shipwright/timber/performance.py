"""How a ship sails: her sails' forces against her hull's, worked out from her own shape and rig.

    python tools/shipwright/timber/performance.py <ship folder> [out.json]

For a wind and a course it finds the speed, leeway and heel at which all forces balance, every sail trimmed for the most drive its
yard's brace allows (`running.Running.limit`), and the most sail that keeps her under `LEAN`. The numbers and what each rests on:

- Sail coefficients by the angle the wind meets the cloth at. Measured: a square sail's greatest lift 1.3 at 45-48 degrees alone and a
  fifth less among others (Tadano 1991), friction 0.15 to be added (Masuyama 2003), lift to drag 2.8 alone (Palmer 2009). The curve
  between those points is ours. A lateen's lift against its drag up to its greatest lift (1.55; 3.8 times the drag at best): wind tunnel,
  between the two lateens tacked to the bow, their yards 44 and 56 degrees steep (AYRS 111, fig. 23). The angles the cloth then meets
  the wind at, and all past the greatest lift, are ours.
- Friction by ITTC 1957 with a form factor and a fouled skin; waves by a curve of Froude's number, ours (no tank tests of such hulls are open).
- The hull's side force by Kijima's regression for ships that make leeway (1990), and the little that leeway adds to the drag along her (the
  KVLCC2 tests, Yasukawa and Yoshimura 2015). Forces are taken along and across the ship, not along her course: the side force itself has no part
  along her. Not fitted: hulls like hers were measured at a side force 2.5 to 3 times their drag (Palmer), ours comes to 3 to 3.5.
- Wind by the 0.11 power of height over the sea. Windage of hull, spars and ropes by their own areas.
- Rolling adds each sail's own swing to the wind it meets (quasi-steady), averaged over a roll.

`shipyard/TYPES.md` says how it answers to replicas' logs. `game()` puts it in the terms of the game's SailingDef, as a proposal.
"""
import functools
import json
import os
import sys

import numpy as np

AIR, SEA, NU, G = 1.225, 1025.0, 1.19e-6, 9.81
KNOT = 0.5144
SQUARE = {"a": [0, 10, 20, 30, 47, 60, 75, 90, 180], "cl": [0, 0.25, 0.70, 1.05, 1.30, 1.10, 0.60, 0, 0], "cd": [0.15, 0.17, 0.26, 0.42, 0.95, 1.15, 1.25, 1.30, 1.30]}
LATEEN = {"a": [0, 5, 10, 14, 18, 23, 28, 35, 45, 60, 90, 135, 180], "cl": [0, 0.30, 0.63, 0.95, 1.24, 1.48, 1.55, 1.45, 1.30, 0.95, 0, -0.7, 0],
          "cd": [0.15, 0.16, 0.19, 0.25, 0.33, 0.43, 0.56, 0.66, 0.75, 0.95, 1.25, 0.95, 0.15]}
AMONG = 0.8                                                  # a square sail's lift among others
SHADE = 0.35                                                 # of its wind a sail loses right behind another's
WINDS, ANGLES = (4, 6, 8, 10, 12, 15), (45, 50, 55, 60, 65, 70, 75, 80, 90, 100, 110, 120, 135, 150, 165, 180)   # the report's
ROLLS = (0, 5, 10, 15)                                       # degrees each way
LEAN = 14.0                                                  # degrees: sail is taken in past it
DRIFT = 0.04                                                 # leeway's own drag along the hull, as a share of its side area (X'vv)
FULL_WIND = 7.5                                              # m/s: the game's SailingDef.FullWind; a ship reaches tanh(wind / it) of her top speed
STEPS = (("fore", "mizzen"), ("fore", "mizzen", "main"))     # less sail than all of it, as it is set in the game (SH-0051)
LUFF = 3                                                     # degrees closer than she can sail, where in the game her sails have lost all their wind


def coefficients(cut, a):
    q = LATEEN if cut == "lateen" else SQUARE
    return np.interp(a, q["a"], q["cl"]) * (1.0 if cut == "lateen" else AMONG), np.interp(a, q["a"], q["cd"])


_best = {}


def best(cut, wind, limit):
    """The trim that drives most in a wind `wind` degrees off the bow: (a yard's brace from square, or a lateen's swing from the middle
    line; the angle the wind meets the cloth at)."""
    key = (cut, round(wind), round(limit, 1))
    if key not in _best:
        b, w = np.arange(0.0, limit + 0.5, 1.0), np.radians(key[1])
        a = key[1] - (b if cut == "lateen" else 90.0 - b)
        cl, cd = coefficients(cut, np.clip(a, 0, 180))
        drive = np.where(a > 0, cl * np.sin(w) - cd * np.cos(w), 1e-3 * b - 1.0)   # aback: hard round
        k = int(np.argmax(drive))
        _best[key] = float(b[k]), float(a[k])
    return _best[key]


def trim(cuts, wind, limits):
    """The yards' trim for a wind (degrees off the bow, from starboard positive)."""
    brace, fill, sg = {}, {}, 1 if wind >= 0 else -1
    for n, cut in cuts.items():
        b, a = best(cut, abs(wind), limits[n])
        lateen = cut == "lateen"
        brace[n] = sg * b if lateen else -sg * b
        f = float(np.clip(min(a, 180 - a) / 25.0, -0.6, 1.0))
        fill[n] = -sg * max(f, 0.1) if lateen else f
    return {"brace": brace, "fill": fill}


def rest(cuts):
    return {"wind": 180.0, "brace": {n: 0.0 for n in cuts}, "fill": {n: 0.7 if c == "lateen" else 1.0 for n, c in cuts.items()}}


class Sailing:
    def __init__(self, rig, limits, ropes=(), hull=None):
        """`limits` each yard's brace; `ropes` (length, thickness); `hull` {kg, form, rough, wave}."""
        self.R, self.limits = rig, limits
        self.h = {"kg": 3.2, "form": 0.25, "rough": 0.0009, "wave": 0.0045, **(hull or {})}
        O, self.wl = rig.O, rig.wl
        self.Al, self.xl, x0, x1 = rig.lateral()
        self.L, self.B = x1 - x0, rig.B
        dx, dy = 0.1, 0.05
        X, Y = np.meshgrid(np.arange(x0, x1, dx), np.arange(rig.low + dy / 2, self.wl, dy))
        Z = np.maximum(O.half_breadth(X.ravel(), Y.ravel()).reshape(X.shape), 0.0)
        self.V = 2 * Z.sum() * dx * dy
        kb = float((Z * (Y - rig.low)).sum() / Z.sum())
        zw = np.maximum(O.half_breadth(X[0], np.full(X.shape[1], self.wl - 1e-3)), 0.0)
        self.gm = kb + float((2 / 3 * zw ** 3).sum() * dx) / self.V - self.h["kg"]
        girth = np.hypot(np.diff(Z, axis=0), dy).sum(0) + Z[0]
        self.S = 2 * girth.sum() * dx + 0.0
        self.draught = self.wl - rig.low
        self.low = 0.45 * self.draught                       # the side force's middle, under the waterline
        cb = self.V / (self.L * self.B * self.draught)
        self.hold = np.pi * self.draught / self.L + 1.4 * cb * self.B / self.L, 2.5 * self.draught * (1 - cb) / self.B + 0.5   # Kijima's Y'b and Y'bb
        # what the wind finds besides the sails: (area seen from ahead, from the side, height)
        xs = np.arange(x0, x1 + 2, 0.25)
        free = np.maximum(O.line(xs) - self.wl, 0.0)
        side = float(free.sum() * 0.25)
        spars = [(2 * float(np.mean(s.r)) * s.length, 0.5 * (s.a[1] + s.b[1]) - self.wl, abs(s.dir[2])) for s in rig.spars.values()]
        line = sum(a * b for a, b in ropes)
        self.windage = [(1.1 * self.B * float(free.mean()), 1.1 * side, 0.5 * float(free.mean()))]
        self.windage += [(1.1 * a, 1.1 * a * (1 - z), h) for a, h, z in spars] + [(1.1 * line, 1.1 * line, 10.0)]

    # ------------------------------------------------------------------------------------------ forces
    def air(self, tws, twa, u, v, heel, sails, swing=0.0):
        """Drive, side force (to leeward) and heeling moment about the waterline, from sails and windage; `swing` the roll's rate, rad/s."""
        a, out = np.radians(twa), np.zeros(3)
        running = max(0.0, (abs(twa) - 135.0) / 45.0)

        def wind(h):
            w = tws * (max(h, 1.0) / 10.0) ** 0.11
            return w * np.cos(a) + u, (w * np.sin(a) - v - swing * h) * np.cos(heel)        # from ahead, from the weather side
        for k, n in enumerate(sails):
            s, cut = self.R.sails[n], self.R.P["sails"][n].get("cut")
            h = s["y"] - self.wl
            wx, wy = wind(h)
            q = 0.5 * AIR * (wx * wx + wy * wy) * s["area"]
            steady = np.degrees(np.arctan2(abs(wy + swing * h * np.cos(heel)), wx))            # she is trimmed for the wind between rolls
            if running and any(self.R.sails[m]["x"] < s["x"] - 3 and self.R.sails[m]["foot"] < s["head"] and self.R.sails[m]["head"] > s["foot"] for m in sails):
                q *= 1 - running * SHADE
            aw = np.degrees(np.arctan2(abs(wy), wx))
            b, _ = best(cut, steady, self.limits[n])
            inc = aw - (b if cut == "lateen" else 90.0 - b)
            cl, cd = coefficients(cut, inc) if inc > 0 else (0.0, 0.3)
            t = np.radians(aw)
            X, Y = q * (cl * np.sin(t) - cd * np.cos(t)), q * (cl * np.cos(t) + cd * np.sin(t)) * np.sign(wy)
            out += [X, Y * np.cos(heel), Y * h]
        for ax, ay, h in self.windage:
            wx, wy = wind(h)
            q = 0.5 * AIR * np.hypot(wx, wy)
            out += [-q * wx * ax, q * wy * ay, q * wy * ay * h]
        return out

    def drag(self, u, seas=0.0):
        """The hull's resistance going straight, N."""
        u = max(u, 0.05)
        cf = 0.075 / (np.log10(u * self.L / NU) - 2) ** 2
        fn = u / np.sqrt(G * self.L)
        return 0.5 * SEA * self.S * u * u * ((1 + self.h["form"]) * cf + self.h["rough"] + self.h["wave"] * (fn / 0.25) ** 4) * (1 + seas)

    def side(self, u, lw):
        """The hull's side force, N, at `u` along the ship and a leeway in radians."""
        v = u * np.tan(lw)
        return 0.5 * SEA * self.Al * v * (self.hold[0] * np.hypot(u, v) + self.hold[1] * abs(v))

    def leeway(self, side, u):
        """The angle at which the hull holds a side force, radians."""
        lo, hi = 0.0, 1.4
        for _ in range(30):
            m = 0.5 * (lo + hi)
            lo, hi = (m, hi) if self.side(max(u, 0.2), m) < abs(side) else (lo, m)
        return lo if side >= 0 else -lo

    def drift(self, u, lw):
        """What leeway adds to the drag along her, N."""
        return 0.5 * SEA * self.Al * DRIFT * (u * np.tan(lw)) ** 2

    # ------------------------------------------------------------------------------------------ a course
    def solve(self, tws, twa, sails, roll=0.0):
        """Speed m/s, leeway and heel in degrees, under these sails; `roll`: its amplitude in degrees."""
        seas = float(np.clip(tws / 10.0, 0, 1)) * np.interp(abs(twa), [45, 70, 110, 180], [0.6, 0.35, 0.15, 0.05])
        T = self.period()
        swings = np.radians(roll) * 2 * np.pi / T * np.sin(np.arange(12) * np.pi / 6) if roll else np.zeros(1)

        def state(u):
            lw = hl = 0.0
            for _ in range(25):
                X, Y, M = np.mean([self.air(tws, twa, u * np.cos(lw), u * np.sin(lw), hl, sails, s) for s in swings], 0)
                new = self.leeway(Y, u), float(np.clip((M + Y * self.low) / (self.V * SEA * G * max(self.gm, 0.05)), -0.6, 0.6))
                done = abs(new[0] - lw) + abs(new[1] - hl) < 1e-4
                lw, hl = 0.5 * (lw + new[0]), 0.5 * (hl + new[1])
                if done:
                    break
            return X - self.drag(u, seas) - self.drift(u, lw), lw, hl
        # she gathers way with the wind free and then comes up to her course, so it is the greatest speed that balances
        lo = next((u for u in np.arange(7.0, 0.1, -0.2) if state(u)[0] > 0), None)
        if lo is None:
            return 0.0, 90.0, float(np.degrees(state(0.3)[2]))
        hi = lo + 0.2
        for _ in range(12):
            m = 0.5 * (lo + hi)
            lo, hi = (m, hi) if state(m)[0] > 0 else (lo, m)
        _, lw, hl = state(lo)
        return lo, float(np.degrees(lw)), float(np.degrees(hl))

    def sets(self):
        """Less and less sail, as it is taken in: topsails and spritsail first, the mizzen, then the main alone."""
        n = list(self.R.sails)
        low = [s for s in n if "topsail" not in s]
        return [n, [s for s in n if s != "spritsail" and "topsail" not in s or s == "main topsail"], [s for s in low if s != "spritsail"], [s for s in low if s in ("main", "fore")], ["fore"] if "fore" in n else ["main"]]

    def course(self, tws, twa, roll=0.0, only=None):
        """The fastest she goes under any set of sails that keeps her under LEAN, or under the sails `only`."""
        rows = []
        for k, s in enumerate([only] if only else self.sets()):
            u, lw, hl = self.solve(tws, twa, s, roll)
            rows.append({"speed": u, "leeway": lw, "heel": hl, "set": k})
            if hl <= LEAN and (k == 0 or rows[k - 1]["heel"] <= LEAN):
                break
        ok = [r for r in rows if r["heel"] <= LEAN] or rows[-1:]
        return max(ok, key=lambda r: r["speed"])

    def period(self):
        return 2 * np.pi * np.sqrt((0.40 * self.B) ** 2 / (G * max(self.gm, 0.05)))

    def courses(self, rows):
        """{(wind m/s, angle, roll): its course}."""
        from shipwright.timber.parallel import spread
        return dict(zip(rows, spread(self, "course", rows)))

    def made(self, rows):
        """Her speed by the course she makes good, leeway counted: [(degrees off the wind, m/s)], from the closest she can hold."""
        q = [(a + r["leeway"], r["speed"] / np.cos(np.radians(r["leeway"]))) for a, r in sorted(rows.items()) if r["speed"] > 0]
        return q[int(np.argmin([a for a, _ in q])):]

    def game(self, polar):
        """In the terms of the game's SailingDef (src/Ship/Sailing.cs), in a fresh breeze. The game's ships go where they point, so it is by
        the course made good."""
        fresh = 10
        a, v = np.array(self.made(polar[fresh])).T
        go, top = round(a[0]), v.max()
        at = [go, *(k for k in (*range(5 * (go // 5) + 5, 90, 5), *range(90, 181, 15)) if k > go)]
        return {"NoGo": go - LUFF, "Polar": [[0, 0], [go - LUFF, 0]] + [[k, round(float(np.interp(k, a, v)) / top, 2)] for k in at],
                "MaxBrace": round(min([v for k, v in self.limits.items() if self.R.P["sails"][k].get("cut") != "lateen"], default=0)),
                "MaxSheet": round(max([v for k, v in self.limits.items() if self.R.P["sails"][k].get("cut") == "lateen"], default=0)), "topSpeed": round(float(top / np.tanh(fresh / FULL_WIND)), 2)}

    def steps(self):
        """Each of STEPS in the game's terms, with the FullWind its speeds across the wind grow by; what the game sets last is all of it: game()."""
        have = [s for s in STEPS if all(n in self.R.sails for n in s) and len(s) < len(self.R.sails)]
        q = self.courses([(w, a, 0, s) for s in have for w in WINDS for a in (ANGLES if w == 10 else (90,))])
        out = []
        for s in have:
            g, v = self.game({10: {a: q[10, a, 0, s] for a in ANGLES}}), np.array([q[w, 90, 0, s]["speed"] for w in WINDS])
            full = min(np.arange(5.0, 30.0, 0.5), key=lambda f: float(np.sum((np.tanh(np.array(WINDS) / f) * v[3] / np.tanh(10 / f) - v) ** 2)))
            out.append({"sails": list(s), **g, "FullWind": float(full), "topSpeed": round(g["topSpeed"] * float(np.tanh(10 / FULL_WIND) / np.tanh(10 / full)), 2),
                        "beam": {w: round(float(u), 2) for w, u in zip(WINDS, v)}, "heel": round(max(q[w, 90, 0, s]["heel"] for w in WINDS), 1)})
        return out

    def report(self):
        q = self.courses([(w, a, 0) for w in WINDS for a in ANGLES] + [(8, a, r) for r in ROLLS if r for a in (75, 110, 180)])
        P = {w: {a: q[w, a, 0] for a in ANGLES} for w in WINDS}
        R, total = self.R.balance(), sum(s["area"] for s in self.R.sails.values())
        rows = {}
        for n, s in self.R.sails.items():
            cut = self.R.P["sails"][n].get("cut") or "square"
            t = {a: best(cut if cut == "lateen" else None, a, self.limits[n]) for a in (45, 60, 90, 120, 150, 180)}
            rows[n] = {"area": round(s["area"], 1), "share": round(s["area"] / total, 3), "height": round(s["y"] - self.wl, 2), "cut": cut, "limit": round(self.limits[n], 1),
                       "trim": {a: [round(v, 1) for v in q] for a, q in t.items()}}
        rolls = {r: [round(q[8, a, r]["speed"] / KNOT, 2) for a in (75, 110, 180)] for r in ROLLS}
        return {"hull": {"waterline": round(self.L, 2), "beam": round(self.B, 2), "draught": round(self.draught, 2), "displacement": round(self.V * SEA / 1000), "block": round(self.V / (self.L * self.B * self.draught), 3),
                         "wetted": round(self.S), "lateral": round(self.Al, 1), "gm": round(self.gm, 2), "rollPeriod": round(self.period(), 1), "hullSpeedKn": round(0.4 * np.sqrt(G * self.L) / KNOT, 1),
                         "dragKn": {k: round(self.drag(k * KNOT) / 1000, 1) for k in (2, 4, 6, 8, 10)}},
                "sails": rows, "sailArea": round(total, 1), "sailToDisplacement": round(R["sailToDisplacement"], 2), "lead": round(R["lead"], 3), "strength": {k: round(v, 1) for k, v in self.R.strength().items()},
                "polar": {w: {a: {"kn": round(r["speed"] / KNOT, 2), "leeway": round(r["leeway"], 1), "heel": round(r["heel"], 1), "set": r["set"]} for a, r in q.items()} for w, q in P.items()},
                "sets": self.sets(), "rolling": {"wind": 8, "angles": [75, 110, 180], "kn": rolls}, "game": self.game(P), "steps": self.steps()}


def of(rig, rigging, offset):
    """The ship's Sailing, with her yards' limits as her rigging leaves them."""
    from shipwright.timber.running import Running
    cuts = {n: q.get("cut") for n, q in rig.P["sails"].items()}
    run = Running(rig, rigging, rig.O, offset, functools.partial(trim, cuts))
    return Sailing(rig, {n: run.limit(n) for n in cuts}, [(q.length, 2 * r) for q, r in rigging.ropes.values()], rig.P.get("hull")), run


if __name__ == "__main__":
    import pickle
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    S, _ = pickle.load(open(sys.argv[1], "rb"))              # a built ship: her rigging's lines set the braces' limits
    r = S.sailing
    print(json.dumps({k: v for k, v in r.items() if k != "polar"}, indent=1))
    for w, q in r["polar"].items():
        print(f"{w:>3} m/s  " + "  ".join(f"{a}:{v['kn']:.1f}kn/{v['leeway']:.0f}/{v['heel']:.0f}/{v['set']}" for a, v in q.items()))
