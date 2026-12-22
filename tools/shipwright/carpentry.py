"""How large wooden ships were put together, as data a program can ask (shipyard/carpentry, GUIDE.md there).

    python tools/shipwright/carpentry.py part mast-step              what it is, what it must touch, its size on each measured ship
    python tools/shipwright/carpentry.py size rudder --beam 8.8      a measured ship's sizes taken to another beam
    python tools/shipwright/carpentry.py audit nao-sloped <ship.pkl> a timber build against the parts, joints and rules

The audit reads which timber is which part from `builds/<ship>.json`: `parts` gives name patterns, `overrides` the reasons for what a
ship leaves out on purpose, `within` the parts that are cut from another part's timber. It compares what is there and what is joined to what, not shapes or sizes: those need eyes.
"""
import argparse
import json
import os
import pickle
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "shipyard", "carpentry")
NEEDS = ("always", "flat-stern", "some")
JOINT_KINDS = ("scarf", "fay", "notch", "rest", "dovetail", "lap", "mortise", "wedge", "sleeve", "socket", "rabbet")
# what the timber builder may call a joint of ours; a plainer word than these is a finding
BUILDER_KINDS = {
    "scarf": {"scarf"}, "notch": {"notch", "knee"}, "dovetail": {"dovetail", "tenon"}, "mortise": {"tenon", "wedged", "notch"},
    "rabbet": {"fay", "butt", "notch", "rabbet", "seam"}, "lap": {"lap"}, "socket": {"tenon", "wedged"}, "sleeve": {"tenon", "fay", "butt"},
    "wedge": {"wedged", "fay"}, "fay": {"fay", "knee", "lap", "notch", "butt"}, "rest": {"fay", "butt", "notch", "tenon", "knee", "rabbet"}}


def _load(*names):
    with open(os.path.join(ROOT, *names), encoding="utf-8") as f:
        return json.load(f)


class Carpentry:
    """The library: parts by id, joints, rules, the building order and the measured ships."""

    def __init__(self):
        self.sources, self.parts = _load("sources.json"), _load("parts.json")
        self.joints, self.rules, self.order = _load("joints.json"), _load("rules.json"), _load("order.json")
        self.mast_steps = _load("ships", "mast-steps.json")
        self.ships = {n[:-5]: _load("ships", n) for n in sorted(os.listdir(os.path.join(ROOT, "ships"))) if n != "mast-steps.json"}

    def build(self, ship):
        return _load("builds", ship + ".json")

    def touching(self, part):
        """Every joint the part has, as (other part, joint)."""
        return [(j["b"] if j["a"] == part else j["a"], j) for j in self.joints if part in (j["a"], j["b"])]

    def grade(self, sources):
        """The best evidence among sources: A excavated, B written at the time, C a modern reconstruction."""
        return min(self.sources[s.split()[0]]["grade"] for s in sources)

    def faults(self):
        """What is wrong with the library itself, as text; empty when every claim has a source and every name a part."""
        out = []

        def cited(where, d):
            if not d.get("sources"):
                out.append(f"{where}: no source")
            for s in d.get("sources", []):
                if s.split()[0] not in self.sources or len(s.split()) < 2:
                    out.append(f"{where}: source '{s}' is not a known book and page")

        def named(where, part):
            if part not in self.parts:
                out.append(f"{where}: no part '{part}'")

        for n, p in self.parts.items():
            cited(n, p)
            if p["needs"] not in NEEDS:
                out.append(f"{n}: needs '{p['needs']}'")
            if not p["purpose"] or not p["shape"]:
                out.append(f"{n}: purpose or shape is empty")
            if "partOf" in p:
                named(n, p["partOf"])
            if n not in {x for j in self.joints for x in (j["a"], j["b"])} and not p.get("loose") and "partOf" not in p:
                out.append(f"{n}: joined to nothing")
        seen = set()
        for j in self.joints:
            where = f"{j['a']} + {j['b']}"
            cited(where, j)
            named(where, j["a"])
            named(where, j["b"])
            if j["kind"] not in JOINT_KINDS:
                out.append(f"{where}: kind '{j['kind']}'")
            if frozenset((j["a"], j["b"])) in seen:
                out.append(f"{where}: twice")
            seen.add(frozenset((j["a"], j["b"])))
        for r in self.rules:
            cited(r["id"], r)
            if r["scope"] not in ("general", "period", *self.scopes()):
                out.append(f"{r['id']}: scope '{r['scope']}'")
        for o in self.order:
            cited(f"step {o['step']}", o)
            for p in o["parts"]:
                named(f"step {o['step']}", p)
        for n, s in self.ships.items():
            for p, d in s["parts"].items():
                named(n, p)
                cited(f"{n} {p}", d)
        for s in self.mast_steps:
            cited(s["ship"], s)
        return out

    def scopes(self):
        """The names a rule may carry when it was seen on one ship only."""
        return {s["scope"] for s in self.ships.values()}

    def scaled(self, ship, part, beam):
        """A measured ship's sizes of a part in metres for another beam (m). Angles and bare counts stay as they are."""
        s = self.ships[ship]
        k = beam * 100.0 / s["beam"]

        def to(name, v):
            if name.endswith("Degrees") or name == "whelps":
                return v
            return [to(name, x) for x in v] if isinstance(v, list) else round(v * k / 100.0, 3)
        return {n: to(n, v) for n, v in s["parts"][part]["cm"].items()}


def sort_timbers(names, build):
    """{timber name: part id} by the first pattern of the build file that fits the whole name; `names` is {name: the builder's kind}.

    A pattern with a "/" is held against "kind/name", for timbers whose names do not say what they are (the strakes)."""
    rows = [(re.compile(p), "/" in p, part) for p, part in build["parts"]]
    out = {}
    for n, kind in names.items():
        part = next((q for r, by_kind, q in rows if r.fullmatch(f"{kind}/{n}" if by_kind else n)), None)
        if part:
            out[n] = part
    return out


def audit(lib, build, names, joints, halves=lambda name: False):
    """Findings of a build: (what, subject, text, reason it is so on purpose or None).

    `names` is {timber: the builder's kind}; `joints` is [(timber a, timber b, kind)]; `halves(name)` says that a timber is cut in two at the middle line."""
    is_part = sort_timbers(names, build)
    within = build.get("within", {})
    have = set(is_part.values()) | {p for p, whole in within.items() if whole in is_part.values()}
    why = build.get("overrides", {})
    flat = build.get("flatStern", False)
    out = []

    def find(what, subject, text):
        out.append((what, subject, text, why.get(f"{what}: {subject}")))

    needed = {n for n, p in lib.parts.items() if p["needs"] == "always" or (p["needs"] == "flat-stern" and flat)}
    for n in sorted(needed - have):
        find("missing", n, lib.parts[n]["purpose"])
    for n in sorted(have):
        whole = lib.parts[n].get("partOf")
        if whole and whole in have and n not in within:
            find("separate", n, f"should be part of {whole}")
    got = {}
    for a, b, kind in joints:
        pa, pb = is_part.get(a), is_part.get(b)
        if pa and pb:
            got.setdefault(frozenset((pa, pb)), set()).add(kind)
    for j in lib.joints:
        a, b = j["a"], j["b"]
        if a not in have or b not in have or j.get("optional"):
            continue
        kinds = got.get(frozenset((within.get(a, a), within.get(b, b))))
        subject = f"{a} + {b}"
        if not kinds:
            find("not joined", subject, f"should be {j['kind']}: {j['shape']}")
        elif not kinds & BUILDER_KINDS[j["kind"]]:
            find("other joint", subject, f"is {', '.join(sorted(kinds))}, should be {j['kind']}: {j['shape']}")
    for n in sorted({is_part[t] for t in is_part if halves(t)} & {"floor-crotch", "transom"}):
        find("in halves", n, lib.parts[n]["shape"])
    return out


def _sided(name):
    """A timber with a side in its name is one of two halves where the part should cross the middle line."""
    return name.endswith((" port", " starboard"))


def _print_part(lib, name):
    p = lib.parts[name]
    print(f"{name} ({', '.join(p['es']) or 'no period name found'}), {p['group']}, evidence {lib.grade(p['sources'])}")
    print(f"  for: {p['purpose']}\n  shape: {p['shape']}\n  source: {', '.join(p['sources'])}")
    if "unsure" in p:
        print(f"  not sure: {p['unsure']}")
    for other, j in lib.touching(name):
        print(f"  {j['kind']:9} {other}: {j['shape']}; held by {j['fastening']} ({', '.join(j['sources'])})")
    for n, s in lib.ships.items():
        if name in s["parts"]:
            print(f"  {n}, cm: {s['parts'][name]['cm']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("part").add_argument("name")
    q = sub.add_parser("size")
    q.add_argument("name")
    q.add_argument("--beam", type=float, required=True)
    q.add_argument("--of", default="red-bay-24m")
    q = sub.add_parser("audit")
    q.add_argument("ship")
    q.add_argument("pickle")
    a = ap.parse_args(argv)
    lib = Carpentry()
    if a.do == "part":
        _print_part(lib, a.name)
    elif a.do == "size":
        print(lib.scaled(a.of, a.name, a.beam))
    else:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # the pickle holds our own classes
        with open(a.pickle, "rb") as f:
            S = pickle.load(f)[0]
        rows = audit(lib, lib.build(a.ship), {n: t.kind for n, t in S.timbers.items()}, [(x, y, "dovetail" if v.get("note", "").startswith("dovetailed") else v["kind"]) for (x, y), v in S.joints.items()], _sided)
        for on_purpose in (False, True):
            these = [r for r in rows if bool(r[3]) == on_purpose]
            print(f"{len(these)} {'on purpose' if on_purpose else 'to look at'}")
            for what, subject, text, why in these:
                print(f"  {what}: {subject}. {why or text}")


if __name__ == "__main__":
    main()
