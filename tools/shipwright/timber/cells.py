"""Her floors block by block: which whole blocks a player can build on, and what stands in the others.

    python tools/shipwright/timber/cells.py <ship.pkl> [<plan.png>]

A block of a floor is free when nothing reaches into the space one block high on it, past `EDGE` at its sides; ropes and cloth do not count, but the
anchor cables and the messenger, which lie on the deck, do. The middle row of blocks lies round the centreline.
"""
import collections
import os
import pickle
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np                                             # noqa: E402

EDGE, LOW = 0.125, 0.07                                        # two chisel steps; what lies lower than a carpet is no hindrance
SIDE = ("plank", "wale", "floor", "futtock", "top", "top timber", "frame", "waterway", "knee", "clamp", "ceiling", "port frame", "transom", "stem", "post", "transom plank")
FREE, FULL, HULL, LINE = (166, 212, 160), (226, 138, 72), (190, 196, 204), (90, 96, 104)


def _points(mesh, lo, hi, step=0.06):
    """Points of the mesh's faces inside the box."""
    P = mesh.V[mesh.F]
    P = P[(P.max(1) > lo).all(1) & (P.min(1) < hi).all(1)]
    out = []
    for a, b, c in P:
        n = int(max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / step) + 2
        u, v = (g.ravel() for g in np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n)))
        k = u + v <= 1.0001
        q = a + u[k, None] * (b - a) + v[k, None] * (c - a)
        out.append(q[((q > lo) & (q < hi)).all(1)])
    return np.concatenate(out) if out else np.zeros((0, 3))


def floors(ship, C):
    """{(deck, x, z): (level, what of her side is in the way, what else is)} for every block that has floor under its middle."""
    H = C.get("hearth", {})
    own_blocks = {(H["deck"], int(np.floor(t["at"][0])), int(t["at"][1])): t["block"].split(":")[1] for t in H.get("things", ()) if "on" not in t}
    out, boards, rest = {}, collections.defaultdict(list), []
    for t in ship.timbers.values():
        if t.kind == "deck plank":
            boards[t.group.removesuffix(" deck")].append(t)
        elif t.group != "sails" and (t.kind != "rope" or t.group == "cables"):
            rest.append((t, *t.mesh.bounds))
    for deck, own in sorted(boards.items(), key=lambda q: min(t.mesh.bounds[1, 1] for t in q[1])):
        a, b = np.min([t.mesh.bounds[0] for t in own], 0), np.max([t.mesh.bounds[1] for t in own], 0)
        for x in range(int(np.floor(a[0])), int(np.ceil(b[0]))):
            for z in range(int(np.round(a[2])), int(np.round(b[2])) + 1):
                m = np.array([x + 0.5, 0, z])
                tops = [P[:, 1].max() for t in own if len(P := _points(t.mesh, m - [0.1, 99, 0.1], m + [0.1, 99, 0.1]))]
                if not tops:
                    continue
                y = float(max(tops))
                lo, hi = m + [EDGE - 0.5, y + LOW, EDGE - 0.5], m + [0.5 - EDGE, y + 1, 0.5 - EDGE]
                hit = [t for t, p, q in rest if (p < hi).all() and (q > lo).all() and len(_points(t.mesh, lo, hi))]
                out[deck, x, z] = round(y, 3), sorted({t.kind for t in hit if t.kind in SIDE}), sorted({t.name for t in hit if t.kind not in SIDE} | ({own_blocks[deck, x, z]} if (deck, x, z) in own_blocks else set()))
    return out


def report(cells):
    for deck in dict.fromkeys(k[0] for k in cells):
        own = {k[1:]: v for k, v in cells.items() if k[0] == deck}
        xs = range(min(x for x, _ in own), max(x for x, _ in own) + 1)
        free = sum(not s and not w for _, s, w in own.values())
        print(f"{deck}: {free} of {len(own)} blocks free ('.' free, 'o' something stands there, '/' her side, from aft to fore, starboard at the bottom)")
        for z in range(min(z for _, z in own), max(z for _, z in own) + 1):
            print(f"  {z:3d}  " + "".join(" " if (x, z) not in own else "o" if own[x, z][2] else "/" if own[x, z][1] else "." for x in xs))
        by = collections.defaultdict(set)
        for (x, z), (_, _, what) in own.items():
            for n in what:
                by[" ".join(n.split()[:2])].add((x, z))
        for n, at in sorted(by.items()):
            print(f"       {n}: {sorted(at)}")


def plan(cells, path):
    from PIL import Image, ImageDraw
    s, decks = 34, list(dict.fromkeys(k[0] for k in cells))
    x0, x1 = min(k[1] for k in cells), max(k[1] for k in cells) + 1
    zs = {d: (min(k[2] for k in cells if k[0] == d), max(k[2] for k in cells if k[0] == d)) for d in decks}
    im = Image.new("RGB", ((x1 - x0) * s + 60, sum((b - a + 1) * s + 46 for a, b in zs.values()) + 120), "white")
    d, y = ImageDraw.Draw(im), 10
    for k, (c, t) in enumerate(((FREE, "free to build on"), (FULL, "something stands there"), (HULL, "her side curves in"))):
        q = 30, im.height - 100 + 26 * k
        d.rectangle((*q, q[0] + 18, q[1] + 18), fill=c, outline=LINE)
        d.text((q[0] + 26, q[1]), t, fill=(20, 24, 30), font_size=16)
    for deck in decks:
        a, b = zs[deck]
        own = {k[1:]: v for k, v in cells.items() if k[0] == deck}
        d.text((30, y + 6), f"{deck}: {sum(not q and not w for _, q, w in own.values())} of {len(own)} blocks free", fill=(20, 24, 30), font_size=18)
        y += 32
        for (x, z), (_, side, what) in own.items():
            p = (30 + (x - x0) * s, y + (z - a) * s)
            d.rectangle((*p, p[0] + s, p[1] + s), fill=FULL if what else HULL if side else FREE, outline=LINE)
        y += (b - a + 1) * s + 14
    im.save(path)


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        found = floors(*pickle.load(f))
    report(found)
    if len(sys.argv) > 2:
        plan(found, sys.argv[2])
