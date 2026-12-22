"""What a ship just launched has not got: which step of her fitting out brings each mast, rope, sail and solid cell, how much higher she floats
without it, and how she sails with only some of her sails.

The steps are the building rules' (`shipyard/library/building`), those done afloat and those added later. The finished ship has all of them, so
nothing of this changes her.
"""
import base64
import collections
import zlib

import numpy as np

from .. import bom, performance
from ..data import load
from ..outline import Outline
from ..rig import Rig as Spars
from ..yard import SKIN, Shape
from .hull import sail_set
from .rig import CODES
from .site import Timbers

DENSITY = {"iron": 7.8, "hemp": 1.1, "brick": 1.9, "earth": 1.6}     # t a cubic metre
WOOD, SPAR, CLOTH = 0.8, 0.55, 0.0009                         # seasoned oak and pine; a square metre of canvas, in t
SEA = 1.025
WHOLE = ("sail:", "roll:", "gaskets:")                       # what hangs of a sail comes with its canvas


class Outfit:
    def __init__(self, model, raw):
        self.model, R = model, bom.rules()
        steps = [s for s in R["steps"] if s.get("where") != "placed"]       # (what is placed is there once set on its place)
        self.steps = [s for s in steps if "where" in s]
        at = {s["code"]: k for k, s in enumerate(R["steps"])}
        first = min(at[s["code"]] for s in self.steps)
        assert [s["code"] for s in self.steps] == [s["code"] for s in steps if at[s["code"]] >= first]
        rows = [r for r in Timbers(model, raw, R, collections.defaultdict(list)).rows if r[0] >= first and R["steps"][r[0]].get("where") != "placed"]
        self.of = {r[1].name: R["steps"][r[0]]["code"] for r in rows}
        self.order = {r[1].name: k for k, r in enumerate(rows)}
        total, done = collections.Counter(), collections.Counter()
        for r in rows:
            total[r[0], r[2]] += r[3]
        self.share = {}                                      # of its item in its step, what has to be there before a timber stands
        for r in rows:
            done[r[0], r[2]] += r[3]
            self.share[r[1].name] = r[2], done[r[0], r[2]] / total[r[0], r[2]]
        self._with("main mast", "plaque")                    # (the game's own, on the mast's after face)
        for t in raw.timbers.values():
            if t.kind in R["loose"]["kinds"]:                # what lies in the hearth
                self._with(max((n for n in self.of if n.split()[0] == t.name.split()[0]), key=self.order.get), t.name)
        self.groups, self.owner = {}, None

    def _with(self, holds, name):
        self.of[name], self.order[name], self.share[name] = self.of[holds], len(self.order), self.share[holds]

    # --- what is drawn

    def split(self, pieces):
        """The pieces regrouped: a moving part with pieces of several steps has those of the later ones in a group of their own."""
        by = collections.defaultdict(list)
        for group, t, *_ in pieces:
            if group:
                by[group].append(self.of.get(t.name))
        rank = {s["code"]: k for k, s in enumerate(self.steps)}
        sails = {code: self.of[f"{n} sail"] for n, code in CODES.items()}
        out, base = [], {g: sails[g.split(":")[1]] if g.startswith(WHOLE) else None if None in of else min(of, key=rank.get) for g, of in by.items()}
        for group, t, *rest in pieces:
            own = self.of.get(t.name)
            if group and own and own != base[group] and not group.startswith(WHOLE):
                group = f"{group}@{own}"
                base[group] = own
            out.append((group, t, *rest))
        self.groups = {g: s for g, s in base.items() if s}
        return out

    def still(self, names):
        """The quads of her fixed timbers, by the timber of each, in the order they are fitted: (that order, for each timber the quads up to its end
        and how much of which item has to be there before it stands)."""
        at = sorted(range(len(names)), key=lambda i: self.order[names[i]])
        runs, items = {"ends": [], "item": [], "share": []}, []
        for k, i in enumerate(at):
            if k and names[at[k - 1]] == names[i]:
                runs["ends"][-1] = k + 1
                continue
            item, share = self.share[names[i]]
            if item not in items:
                items.append(item)
            for key, v in (("ends", k + 1), ("item", items.index(item)), ("share", round(share, 4))):
                runs[key].append(v)
        return at, {"items": items, **runs}

    # --- what is solid

    def fill(self, grid, timbers):
        """Her hard timbers into the grid, the hull first and then step by step; which step fills each cell, pockets and all."""
        by = collections.defaultdict(list)
        for t in timbers:
            by[self.of.get(t.name)].append(t)
        self.owner, before = np.zeros(grid.shape, np.uint8), None
        for k, code in enumerate([None, *(s["code"] for s in self.steps)]):
            for t in by[code]:
                grid.add(t.mesh)
            if by[code]:
                now = grid.on | ~grid.reached()
                if before is not None:
                    self.owner[now & ~before] = k
                before = now
        grid.on = before

    # --- the file

    def keys(self, game):
        self.owner[game.solid.box(*np.array(next(f["box"] for f in game.fixtures if f["code"] == "hearth")).reshape(2, 3)) & (self.owner == 0)] = self._at("hearth")
        self.owner[~game.solid.on] = 0
        light = self.lighter()
        own = collections.defaultdict(lambda: collections.defaultdict(list))
        for g, s in self.groups.items():
            own[s]["groups"].append(g)
        for f in game.fixtures:
            s = self._fixture(f)
            if s:
                own[s]["fixtures"].append(f["code"])
        for l in game.ladders:
            if l["kind"] == "ratlines":
                own[self.of[next(n for n in self.of if n.startswith(f"{l['code'].split('-')[0]} ratline"))]]["ladders"].append(l["code"])
        for m in ("main", "fore", "mizzen"):
            own[self.of[f"{m} mast"]]["masts"].append(m)
            top = max((t for n, t in self.model.timbers.items() if t.kind == "mast" and n.startswith(m)), key=lambda t: t.mesh.V[:, 1].max())
            own[self.of[top.name]]["heads"].append(m)
            own[self.of.get(f"{m} shroud 1 port", self.of[f"{m} mast"])]["rigging"].append(m)
        for n, code in CODES.items():
            own[self.of[f"{n} sail"]]["sails"].append(code)
        return {"steps": [{"code": s["code"], **({"later": True} if s["where"] == "later" else {}), "lift": round(light[s["code"]][0], 4), "trim": round(light[s["code"]][1], 5),
                           **own[s["code"]]} for s in self.steps],
                "cells": base64.b64encode(zlib.compress(self.owner.tobytes(), 9)).decode(), "sails": self._sails(), "hawse": self._hawse()}

    def _hawse(self):
        """Where the hawser leaves her bow."""
        lo, hi = self.model.timbers["outer hawse piece starboard"].mesh.bounds
        return [round(float(v), 3) for v in (hi[0], *(lo + hi)[1:] / 2)]

    def _at(self, code):
        return 1 + next(k for k, s in enumerate(self.steps) if s["code"] == code)

    def _fixture(self, f):
        if f["type"] == "gun":
            return self.groups.get(f"part:{f['code']}-barrel")
        return {"hearth": self.of["hearth bed"], "plaque": self.of["main mast"], "plate": self.of["mizzen mast"]}.get(f["code"])

    # --- what she weighs

    def lighter(self):
        """{a step: (m she floats higher without it, radians her bow comes up)}."""
        hull = Shape([t for t in self.model.timbers.values() if t.kind in SKIN + ("keel", "stem", "post")])
        X = np.arange(hull.lo[0] + 0.25, hull.hi[0], 0.5)
        b = np.array([hull.breadth(x, 0.0) for x in X])
        area, mid = b.sum(), (b * X).sum() / b.sum()         # (of the waterline; 2 sides x 0.5 m is 1)
        turns = (b * (X - mid) ** 2).sum()
        M = collections.defaultdict(lambda: np.zeros(2))
        for n, s in self.of.items():
            if n in self.model.timbers:
                t = self.model.timbers[n]
                m = t.mesh.area() / 2 * CLOTH if t.kind == "sail" else t.mesh.volume() * DENSITY.get(t.material, SPAR if t.kind in ("mast", "spar", "yard") else WOOD)
                M[s] += m, m * (t.mesh.V[:, 0].mean() - mid)
        self.mass = {s: float(m[0]) for s, m in M.items()}
        return {s["code"]: (float(M[s["code"]][0] / SEA / area), float(M[s["code"]][1] / SEA / turns)) for s in self.steps}

    # --- how she sails

    def _sails(self):
        """How she sails with each number of sails on her that is none of her sail steps, in the order they are made."""
        S = self.model.S.sailing
        have, known, out = [], [set(s["sails"]) for s in S["steps"]] + [set(CODES)], []
        ship = None
        for s in self.steps:
            new = [n for n in CODES if self.of[f"{n} sail"] == s["code"]]
            have += new
            if not new or set(have) in known:
                continue
            ship = ship or self._ship()
            performance.STEPS = (tuple(have),)
            out.append({"adds": [CODES[n] for n in have], **sail_set(S, ship.steps()[0])})
        return out

    def _ship(self):
        """Her sails and hull as performance.py weighs them, from her data; her standing ropes as the model has them."""
        C, S = self.model.C, self.model.S
        folder = bom.os.path.join(bom.LIBRARY, "..", "..", "ships", C["code"])
        rig = Spars(Outline(load(folder, "outline")), load(folder, "rig"), under=C["backbone"]["keel"].get("carved", {}).get("underside", 0.0))
        lines = [(bom.run(t), 2 * np.sqrt(t.mesh.volume() / bom.run(t) / np.pi)) for n, t in self.model.timbers.items() if f"{n} upper heart strop" in self.model.timbers]
        return performance.Sailing(rig, {n: q["limit"] for n, q in S.sailing["sails"].items()}, lines, rig.P.get("hull"))
