"""Where one stands, lives and climbs aboard: her decks, rooms, ladders and masts, and the numbers she floats and sails by."""
import numpy as np

from .model import plain
from .moving import SIDES
from .rig import CODES

STEPS = ("fore-mizzen", "lower", "all")                       # the names of her sail steps; the last is all the sail she has
WIND_UNIT = 25.0                                             # m/s in one of the game's units of wind


def sail_set(S, s):
    """One of performance.py's sets of sails in the terms of the game's SailStepDef."""
    return {"noGo": float(s["NoGo"]), "polar": s["Polar"], "fullWind": round(s["FullWind"] / WIND_UNIT, 3), "top": round(s["topSpeed"] / S["game"]["topSpeed"], 3)}


class Hull:
    def __init__(self, model, game):
        self.model, self.game, self.C = model, game, model.C

    def keys(self):
        m, g, C = self.model, self.game, self.C
        o, S = g.outline, m.S.sailing
        flats = C["grid"]["flats"]
        ends = C["grid"]["decks"]
        main, lower, hold = m.level(flats["main"][-1][2]), m.level(flats["lower"][0][2]), g.hold
        quarter, fore = m.level(flats["quarterdeck"][-1][2]), m.level(flats["forecastle"][0][2])
        x0, x1 = float(np.floor(o.lo[0])), float(np.ceil(o.hi[0]))
        wide = float(np.ceil(o.W.max()))
        wall = C["bulkheads"][0]["x"]
        under = 0.25                                         # a deck's planks and the beams' tops belong to no room
        lows = [["hold", hold, x1, lower], ["lowerdeck", lower, x1, main], ["steerage", main, wall, quarter]]
        rooms = [{"code": c, "min": [x0, y, -wide], "max": [x, top - under, wide], "enclosed": True} for c, y, x, top in lows]
        rooms[-1]["max"][1] = m.level(max(f[2] for f in flats["quarterdeck"])) - under
        decks = [{"code": "hold", "y": hold}, {"code": "lower", "y": lower}]
        for code, name in (("main", "main"), ("quarterdeck", "quarterdeck"), ("forecastle", "forecastle")):
            for a, b, y in flats[name]:
                a = ends[name][0] if a is None else a
                b = ends[name][1] if b is None else b
                decks.append({"code": code, "y": m.level(y), **({"x0": a} if a is not None else {}), **({"x1": b} if b is not None else {})})
        for t in g.tops:
            decks.append({"code": "top", "y": t["y"], "x0": t["lo"][0], "x1": t["hi"][0]})
        sail, hull = S["game"], S["hull"]
        return {
            "name": C["code"].split("-")[0].title(), "length": round(o.hi[0] - o.lo[0], 3), "beam": C["principal"]["beam"], "draft": round(float(-o.lo[1]), 3), "waterline": 0.0,
            "keelY": round(float(o.lo[1]), 4), "deckY": main, "hullHalfWidthAtDeck": round(float(max(o.half(x, main) for x in range(-5, 12))), 3),
            "maxSpeed": round(float(sail["topSpeed"]), 2), "acceleration": 0.3, "deceleration": 0.45, "turnRate": 5.0, "rudderSpeed": 45.0, "reverseSpeed": 0.5,
            "hullSamples": o.samples(main), "waterClip": o.water_clip(), "boardPoints": g.board, "ladders": g.ladders, "rooms": rooms, "decks": decks,
            "lights": [], "masts": self._masts(), "frames": self._frames(), "grid": {"origin": [0.0, main, 0.5]}, "motion": {"rollPeriod": hull["rollPeriod"]},
            "sailing": {"maxBrace": float(sail["MaxBrace"]), "noGo": float(sail["NoGo"]), "maxSheet": float(sail["MaxSheet"]), "polar": sail["Polar"]},
            "sailSteps": self._steps(),
            "damage": {"hullToughness": 85.0, "deckToughness": 60.0, "rudderToughness": 60.0, "mastToughness": 400.0, "sailToughness": 25.0,
                       "riggingToughness": 80.0, "rudder": np.round(g.keys["rudderBox"], 4).tolist(), "pumpersPerPump": 2},
            "rigCheck": {"standing": g.standing}, "stairs": [{k: plain(v) for k, v in s.items()} for s in g.ways.stairs],
        }

    def _steps(self):
        """Her sail, set step by step (SH-0051): what each adds, in the order it is set, and how she sails under it (SailStepDef)."""
        S, out, done = self.model.S.sailing, [], []
        for code, s in zip(STEPS, [*S["steps"], None]):
            new = [n for n in (s["sails"] if s else CODES) if n not in done]
            done += new
            step = {"code": code, "adds": [CODES[n] for n in new]}
            if s:
                step.update(sail_set(S, s))
            out.append(step)
        return out

    def _frames(self):
        x = sorted({round(float(t.mesh.V[:, 0].mean()), 2) for t in self.model.timbers.values() if t.kind == "floor"})
        return {"x0": x[0], "space": 2.0, "count": int((x[-1] - x[0]) / 2) + 1}

    def _masts(self):
        out = []
        for name in ("main", "fore", "mizzen"):
            V = self.model.timbers[f"{name} mast"].mesh.V
            foot, head = V[V[:, 1] < V[:, 1].min() + 0.5], V[V[:, 1] > V[:, 1].max() - 0.5]
            top = self.model.timbers.get(f"{name} topmast")
            out.append({"code": name, "x": round(float(foot.mean(0)[0] + head.mean(0)[0]) / 2, 3), "z": 0.0,
                        "radius": round(float(np.ptp(foot[:, 2])) / 2, 3), "y0": round(float(V[:, 1].min()), 3),
                        "y1": round(float((top.mesh.V if top else V)[:, 1].max()), 3)})
        return out


class Aloft:
    """The tops, the ratlines up to them, and the standing rigging as the lines the sails are pressed against."""

    def __init__(self, model, game):
        game.tops = []
        for mast in ("main", "fore"):
            names = [n for n in model.named(f"{mast} top ") if model.timbers[n].kind in ("nest floor", "nest rim")]
            if names:
                lo, hi = model.box(names)
                floor = model.box([n for n in names if model.timbers[n].kind == "nest floor"])[1][1]
                game.tops.append({"mast": mast, "y": round(float(floor), 4), "lo": lo.tolist(), "hi": hi.tolist()})
        game.standing, sets = [], {}
        for n, t in model.timbers.items():
            if t.kind != "rope" or t.stage != 13 or " shroud " not in n or not n.endswith(("starboard", "port")) or n.count(" ") != 3:
                continue
            V = t.mesh.V
            foot, head = V[V[:, 1] < V[:, 1].min() + 0.1].mean(0), V[V[:, 1] > V[:, 1].max() - 0.3].mean(0)
            game.standing.append(np.round([*foot, *head, 0.04], 3).tolist())
            sets.setdefault((n.split()[0], n.split()[-1]), []).append((foot, head))
        for t in game.tops:
            for side, sg in SIDES:
                ways = [w for w in map(lambda p: self._foot(game, p, sg), self._pairs(sets.get((t["mast"], side), []))) if w]
                if not ways:
                    continue
                foot, head, deck, inside = min(ways, key=lambda w: round(abs(w[0][2]) - w[3], 1))
                at = min(1.0, (abs(foot[2]) - inside - 0.9) / max(abs(foot[2] - head[2]), 1e-6))     # got onto where it is within a step of them
                stand = [foot[0], deck, sg * inside]
                foot = foot + max(at, 0.0) * (head - foot)
                s = min(1.06, (t["y"] - 1.0 - foot[1]) / (head[1] - foot[1]))
                top = foot + s * (head - foot)
                middle = [(t["lo"][0] + t["hi"][0]) / 2, t["y"], sg * (t["hi"][2] - 0.62)]
                game.ladder(f"{t['mast']}-{side}", "ratlines", foot + [0, 0.1, sg * 0.15], top + [0, 0, sg * 0.15], stand, middle)

    @staticmethod
    def _pairs(shrouds):
        S = sorted(shrouds, key=lambda p: -p[0][0])
        return [(np.mean([a[0], b[0]], 0), np.mean([a[1], b[1]], 0)) for a, b in zip(S[:-1], S[1:])]

    @staticmethod
    def _foot(game, pair, sg):
        """Where two shrouds are climbed from: their foot and head, the one deck by them and how far out one stands on it."""
        foot, head = pair
        decks = {max(y for y in game.floors(foot[0] + x) if y < foot[1] + 0.3) for x in (-0.45, 0.45)}
        if len(decks) > 1:
            return None
        deck = decks.pop()
        return foot, head, deck, game.solid.out_to(foot[0], deck, sg, abs(foot[2]) - 0.5)
