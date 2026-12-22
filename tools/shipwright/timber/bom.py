"""Her bill of materials: every timber of the model, in the order she is built, turned into the game's materials by the rules of
`shipyard/library/building/<rules>.json`. No number is written by hand, so the list follows the model.

    python tools/shipwright/timber/bom.py <ship.pkl> [--rules carvel] [--scale 1] [--json out.json]
"""
import argparse
import collections
import json
import math
import os
import pickle
import sys
from fnmatch import fnmatchcase

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    __package__ = "shipwright.timber"

from . import yard  # noqa: E402

WORDS = [("debarkedlog-conifer", "conifer log", "conifer logs"), ("debarkedlog", "log", "logs"), ("supportbeam-conifer", "conifer support beam", "conifer support beams"), ("supportbeam", "support beam", "support beams"),
         ("plank", "board", "boards"), ("plumb", "plumb and square", "plumb and squares"), ("metalnails", "nails and strips", "nails and strips"), ("ingot-iron", "iron ingot", "iron ingots"), ("rope", "rope", "rope"), ("linen", "linen", "linen"),
         ("oakum", "tarred oakum", "tarred oakum"), ("fat", "fat", "fat"), ("burnedbrick", "brick", "bricks"), ("leather", "leather", "leather"), ("tar", "litre of tar", "litres of tar")]
LIBRARY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shipyard", "library", "building")


NOT_HERS = ("later", "placed")                               # added to her afterwards: a later step, or blocks the player sets on their places

def rules(name="carvel"):
    with open(os.path.join(LIBRARY, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def step_of(t, steps):
    """The first step that takes a timber."""
    for s in steps:
        if "stage" in s and t.stage != s["stage"] or "groups" in s and t.group not in s["groups"] or "kinds" in s and t.kind not in s["kinds"]:
            continue
        if any(fnmatchcase(t.name, p) for p in s.get("not", ())) or not any(fnmatchcase(t.name, p) for p in s["takes"]):
            continue
        under = s.get("under", {})
        if t.mesh.bounds[:, 1].mean() >= under.get(t.kind, under.get("*", math.inf)):
            continue
        return s["code"]
    raise LookupError(f"no step takes {t.name} ({t.kind}, {t.group})")


def hanging(ship, steps):
    """{a step: its timbers that are joined to nothing standing yet}: each should reach the keel through what is already built."""
    at, joined = {s["code"]: k for k, s in enumerate(steps)}, collections.defaultdict(set)
    of = {n: at[step_of(t, steps)] for n, t in ship.timbers.items()}
    for a, b in ship.joints:
        joined[a].add(b)
        joined[b].add(a)
    out, stands = {}, {n for n, t in ship.timbers.items() if t.kind == "keel"}
    for k, s in enumerate(steps):
        new = [m for n in stands for m in joined[n]]
        while new:
            n = new.pop()
            if n not in stands and of[n] <= k:
                stands.add(n)
                new.extend(joined[n])
        out[s["code"]] = [n for n, i in of.items() if i == k and n not in stands]
    return {c: q for c, q in out.items() if q}


def form_of(t, forms):
    return next(f for f in ("log", "beam", "board") if t.kind in forms[f]["kinds"] or "*" in forms[f]["kinds"])


def run(t):
    """A timber's length in blocks, along its longest way."""
    V = t.mesh.V - t.mesh.V.mean(0)
    p = V @ np.linalg.eigh(V.T @ V)[1][:, -1]
    return p.max() - p.min()


def nails(ship, R):
    """{a timber: how many nails are driven through it}, counted on the later of the two."""
    N, out = R["iron"]["nail"], collections.Counter()
    for (a, b), j in ship.joints.items():
        a, b = ship.timbers[a], ship.timbers[b]
        if j["kind"] in N["joints"] and (a.kind in N["planks"] and b.kind in N["on"] or b.kind in N["planks"] and a.kind in N["on"]):
            out[(a if a.kind in N["planks"] else b).name] += N["each"]
    return out


def count(timbers, R, driven):
    """What some timbers take, in parts of the game's items."""
    F, out = R["forms"], collections.Counter()
    for t in timbers:
        v = t.mesh.volume()
        out["game:metalnailsandstrips-iron"] += driven[t.name] * R["iron"]["nail"]["volume"] / R["iron"]["ingot"] * R["iron"]["nailsAnIngot"]
        if t.kind == "sail":
            for item, q in R["a block of"]["sail"].items():
                out[item] += t.mesh.area() / 2 * q
        elif t.material == "iron":
            out["game:ingot-iron"] += v / R["iron"]["ingot"]
        elif t.material in R["other"]:
            item, size = R["other"][t.material]
            out[item] += v / size
        elif t.kind == "rope" or t.material == "hemp":
            out["game:rope"] += v / R["rope"]["coil"]
        else:
            out[F[form_of(t, F)]["item"].format(wood="conifer" if t.kind in F["conifer"] else "wood")] += run(t)
    return out


def blocks_of(ship, S):
    """Square metres of a surface: half its planks' skin, edges and all."""
    return sum(t.mesh.area() / 2 for t in ship.timbers.values() if t.kind in S["kinds"] and ("groups" not in S or t.group in S["groups"]))


def whole(q, scale=1.0):
    return collections.Counter({k: math.ceil(v * scale - 1e-6) for k, v in q.items() if v > 1e-9})


def needs(ship, R, lots):
    """[(a step, how many of her timbers it fits, what it takes, what it gives back)] in order, in parts of items at full size."""
    driven, fitted = nails(ship, R), collections.defaultdict(list)
    for t in ship.timbers.values():
        if t.kind not in R["loose"]["kinds"]:
            fitted[step_of(t, R["steps"])].append(t)
    none, out = collections.Counter(), []
    for s in R["steps"]:
        q = count(fitted[s["code"]], R, driven)
        q.update(count([t for lot in s.get("up", ()) for t in lots[lot]], R, none))
        for use in ("caulk", "tar"):
            for surface in s.get(use, ()):
                for item, rate in R["a block of"][use].items():
                    q[item] += rate * blocks_of(ship, R["surfaces"][surface])
        if "grease" in s:
            greased = sum(run(t) for lot in lots.values() for t in lot if t.kind == s["grease"])
            q.update({item: rate * greased for item, rate in R["a block of"]["grease"].items()})
        out.append((s, len(fitted[s["code"]]), q, count([t for lot in s.get("down", ()) for t in lots[lot]], R, none)))
    return out


def bill(ship, R, lots, scale=1.0):
    """needs() in whole items at a scale."""
    return [(s, n, whole(q, scale) + collections.Counter(s.get("with", {})), whole(back, scale)) for s, n, q, back in needs(ship, R, lots)]

def words(q):
    """Items in words."""
    return ", ".join(f"{v} {many if v > 1 else one}" for k, v in q.items() for one, many in [next((o, m) for c, o, m in WORDS if c in k)])


def logs(q, R):
    """How many logs are felled for these items."""
    F = R["forms"]
    return sum(q[F[f]["item"].format(wood=w)] / n for f, n in F["aLog"].items() for w in ("wood", "conifer"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ship")
    p.add_argument("--rules", default="carvel")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--json")
    a = p.parse_args()
    with open(a.ship, "rb") as f:
        S = pickle.load(f)[0]
    R = rules(a.rules)
    B, total, back, phase = bill(S, R, yard.works(S, R["yard"]), a.scale), collections.Counter(), collections.Counter(), None
    for k, (s, n, q, b) in enumerate(B, 1):
        if s["phase"] != phase:
            phase = s["phase"]
            print(phase)
        print(f"  {k:2} {s['name']} [{n}]: {words(q) or '-'}" + (f"; back: {words(b)}" if b else ""))
        if s.get("where") not in NOT_HERS:
            total.update(q)
            back.update(b)
    print("in all", words(total), f"= {logs(total, R):.0f} logs", "| back", words(back), f"= {logs(back, R):.0f} logs")
    for c, q in hanging(S, R["steps"]).items():
        print(f"hanging after '{c}': {len(q)}", q[:6])
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump([{**{k: s[k] for k in ("phase", "code", "name", "where") if k in s}, "timbers": n, "items": q, "back": b} for s, n, q, b in B], f, indent=1)


if __name__ == "__main__":
    main()
