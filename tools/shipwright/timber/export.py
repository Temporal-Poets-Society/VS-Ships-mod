"""The stage viewer's data: every timber's own mesh, the joints and the joint check's faults.

Files (the host refuses .bin, so the geometry is gzipped, as base64 text):
  timbers.b64.txt  per shape in the order of `shapes` in timbers.json: its vertices as uint16 steps from its box's lower
                   corner, then its faces' indices, uint8 where it has no more than 256 vertices, else uint16 (padded to 4 bytes)
  timbers.json     shapes (vertices, faces, metres a step), when it was made, stages, timbers (name, kind, stage, group, colour, shape, where its
                   lower corner lies, whether mirrored across the ship, volume, closed), joints, faults, levels
Timbers of one shape, at other places or on the ship's other side, share it.

What moves (motions.py), in the same way:
  motions.b64.txt  for each motion: the poses of its stiff timbers, float32 (timber, value, shift and quaternion about its pivot),
                   then for each that bends its points' way from rest at every value, int16 (value, point, xyz; padded to 4 bytes)
                   and at the end each of `stow`'s ways, float32 (anchor, value, xyz)
  timbers.json     stow (stowed.py: for each sail its yard, what is gone, shapes of the bundle and its gaskets with their lower corners, ways, rows
                   [timber, anchor, share, anchor, share for each ring or the whole]), sets (which sails), paints (finish.py)
                   motions (label, values, rest, unit, stages, ground, rigid [timber, pivot], morph [timber, metres a step]), sailing
"""
import base64
import collections
import copy
import gzip
import json
import os
import time

import numpy as np

from . import bom, finish, mesh as M, stowed, yard
from .render import colour

STAGES = {
    1: "The keel",
    2: "Stem, sternpost, deadwood and transom",
    3: "Master and designed frames",
    4: "End frames",
    5: "Keelson, clamps, beams and hanging knees",
    6: "Planking and wales, garboard to sheer",
    7: "Channels for the shrouds",
    8: "Decks",
    9: "Covering boards and open rails",
    10: "Rudder and steering, capstan, pump, scuppers",
    11: "Masts and yards",
    12: "Tops (crow's nests)",
    13: "Shrouds and stays",
    14: "Anchors, cables and bitts",
    15: "Running rigging",
    16: "Sails",
    17: "Guns and swivel guns",
    18: "The hearth",
}

MOVED = 1e-3                                                 # the same for how far a bending timber's points go
STEP = 2e-4                                                  # m: the finest step of a vertex; a timber over 13 m has a wider one


class Shapes:
    """Every different shape once."""

    def __init__(self):
        self.index, self.rows, self.chunks = {}, [], []

    @staticmethod
    def _bytes(V, F, packed=False):
        lo, long = V.min(0), float(np.ptp(V, axis=0).max())
        step = max(STEP, np.ceil(long / 65535 * 1e6) / 1e6)
        Q = np.round((V - lo) / step).astype(np.uint16)
        if packed:
            data = Q.tobytes() + F.astype(np.uint8 if len(V) <= 256 else np.uint16).tobytes()
            return lo, step, data + b"\0" * (-len(data) % 4)
        order = np.lexsort(Q.T)                              # in one order, however it was made
        at = np.empty(len(V), np.int64)
        at[order] = np.arange(len(V))
        F = at[F]
        F = np.take_along_axis(F, (np.argmin(F, axis=1)[:, None] + np.arange(3)) % 3, 1)
        return lo, step, Q[order].tobytes() + F[np.lexsort(F.T[::-1])].tobytes()

    def place(self, m, own=False):
        """(shape, its lower corner on the grid, mirrored): the mesh is the shape there, mirrored in z inside its box if so. `own`: with its
        points in its own order, shared with none."""
        lo, step, data = self._bytes(m.V, m.F)
        if own:
            data = len(self.rows)
        elif data not in self.index:
            o = M.mirrored(m)
            other = self._bytes(o.V, o.F)[2]
            if other in self.index:
                return self.index[other], lo, True
        if data not in self.index:
            self.index[data] = len(self.rows)
            self.rows.append([len(m.V), len(m.F), step])
            self.chunks.append(self._bytes(m.V, m.F, True)[2])
        return self.index[data], lo, False


def _motions(ship, index):
    """The motions for the viewer: (their list, their bytes)."""
    rows, out = [], []
    for m in ship.motions:
        out.append(np.array([m.rigid[n] for n in m.rigid], np.float32).tobytes())
        bent = []
        for n, Q in m.morph.items():
            D = Q - ship.timbers[n].mesh.V
            step = max(MOVED, np.abs(D).max() / 32767)
            bent.append([index[n], float(f"{step:.6g}")])
            data = np.round(D / bent[-1][1]).clip(-32767, 32767).astype(np.int16).tobytes()
            out.append(data + b"\0" * (-len(data) % 4))
        rows.append({"name": m.name, "label": m.label, "unit": m.unit, "rest": m.rest, "values": [round(v, 4) for v in m.values], "stages": m.stages, "ground": m.ground,
                     "rigid": [[index[n], [round(float(c), 4) for c in m.pivot[n]]] for n in m.rigid], "morph": bent})
    return rows, b"".join(out)


def _things(C):
    """The game's own blocks that stand in her, for the viewer to mark: [name, its lower corner on the grid]."""
    H = C.get("hearth", {})
    y, out = G["levels"][H["deck"]] if (G := C["grid"]) and H else 0, []
    for t in H.get("things", ()):
        x, z = t["at"]
        out.append([t["block"].split(":")[1].split("-")[0], [x - 0.5, y + ("on" in t), z - 0.5]])
    return out


def _stow(ship, index, shapes):
    """Her sails rolled up: (their list, their ways' bytes)."""
    rows, ways = [], []
    for s in stowed.stow(ship):
        ties = M.Mesh(np.vstack([m.V for m in s.ties]), np.vstack([m.F + o for m, o in zip(s.ties, np.cumsum([0] + [len(m.V) for m in s.ties]))]))
        parts = [shapes.place(m, True) for m in (s.bundle, ties)]
        rows.append({"sail": s.name, "yard": index[s.yard], "gone": [index[n] for n in s.gone], "parts": [[k, [round(float(c), 4) for c in lo]] for k, lo, _ in parts],
                     "ways": len(s.ways), "rows": [[index[n], *(round(float(v), 3) for r in q for v in r)] for n, q in s.rows.items()]})
        ways.append(s.ways.astype(np.float32).tobytes())
    return rows, b"".join(ways)


def _pack(data, path):
    with open(path, "w") as f:
        f.write(base64.b64encode(gzip.compress(data, 9, mtime=0)).decode())


def _stages(ship, C):
    """(the ship with what she is built on, {a timber: its stage}, {one of the yard's: the stage that takes it down}, the stages): the steps she
    is built in (bom.py) if her data names the rules, else the builder's own."""
    if "building" not in C:
        of = {n: t.stage for n, t in ship.timbers.items()}
        return ship, of, {}, [{"stage": s, "label": STAGES.get(s, f"Stage {s}")} for s in sorted(set(of.values()))]
    R = bom.rules(C["building"])
    lots, at = yard.works(ship, R["yard"]), {s["code"]: k for k, s in enumerate(R["steps"], 1)}
    of = {n: at[bom.step_of(t, R["steps"])] for n, t in ship.timbers.items()}
    up, down = ({lot: at[s["code"]] for s in R["steps"] for lot in s.get(way, ())} for way in ("up", "down"))
    both = copy.copy(ship)
    both.timbers = {**ship.timbers, **{t.name: t for lot in lots.values() for t in lot}}
    gone = {t.name: down[lot] for lot, q in lots.items() for t in q}
    of.update({t.name: up[lot] for lot, q in lots.items() for t in q})
    return both, of, gone, [{"stage": at[s["code"]], "label": s["name"], "phase": s["phase"], "where": s.get("where", "stocks"), "takes": bom.words(q), "back": bom.words(b), **({"tars": 1} if "sides" in s.get("tar", ()) else {})}
                            for s, _, q, b in bom.bill(ship, R, lots)]


def write(ship, report, C, outdir):
    os.makedirs(outdir, exist_ok=True)
    ship, stage_of, gone, stages = _stages(ship, C)
    names = sorted(ship.timbers, key=lambda n: (ship.timbers[n].stage, ship.timbers[n].group, n))
    index = {n: i for i, n in enumerate(names)}
    motions, moves = _motions(ship, index)
    bends = {n for m in ship.motions for n in m.morph}
    shapes, rows, bad = Shapes(), [], {c["timber"] for c in report["closure"]["list"]}
    paints, painted = finish.paints(ship, names, C["grid"]["levels"]["main"])
    for n, p in zip(names, painted):
        t = ship.timbers[n]
        assert len(t.mesh.V) < 65536, n
        k, lo, other = shapes.place(t.mesh, n in bends)
        rows.append({"n": n, "k": t.kind, "s": stage_of[n], "g": t.group, "c": "#%02x%02x%02x" % tuple(round(255 * v) for v in colour(t)), "p": p, "m": k, "o": [round(float(c), 4) for c in lo], **({"x": 1} if other else {}), **({"u": gone[n]} if n in gone else {}),
                     "vol": round(float(t.mesh.volume()), 5), "closed": n not in bad})
    stow, ways = _stow(ship, index, shapes)
    data, moves = b"".join(shapes.chunks), moves + ways
    _pack(data, os.path.join(outdir, "timbers.b64.txt"))
    _pack(moves, os.path.join(outdir, "motions.b64.txt"))

    def pair(a, b):
        return [index[a], index[b]]

    joints = [[index[j["a"]], index[j["b"]], j["kind"], j["ok"]] for j in report["all"]["joints"]]
    faults = []
    for o in report["overlaps"]["list"]:
        faults.append({"type": "overlap", "p": pair(o["a"], o["b"]), "fail": bool(o["fail"]),
                       "text": f"{o['volume'] * 1e6:.1f} cm³, {o['depth'] * 1000:.1f} mm deep", "at": o["where"]})
    for j in report["joints"]["openList"]:
        faults.append({"type": "open joint", "p": pair(j["a"], j["b"]), "fail": True,
                       "text": f"{j['kind']}: " + ("no contact" if j["gap"] is None else f"gap {j['gap'] * 1000:.0f} mm"),
                       "at": j["gapWhere"]})
    for u in report["undeclared"]["list"]:
        faults.append({"type": "undeclared contact", "p": pair(u["a"], u["b"]), "fail": True,
                       "text": f"{u['contactArea'] * 1e4:.0f} cm² touching", "at": u["where"]})
    for c in report["closure"]["list"]:
        faults.append({"type": "not closed", "p": [index[c["timber"]]], "fail": True,
                       "text": f"{c['open']} open, {c['nonManifold']} shared by three faces, {c['flipped']} flipped edges",
                       "at": None})
    for s in stages:
        ts = [r for r in rows if r["s"] == s["stage"]]
        s.update(timbers=len(ts), kinds=collections.Counter(r["k"] for r in ts))
    G = C["grid"]
    meta = {"name": C["name"], "made": time.strftime("%Y-%m-%dT%H:%M"), "shapes": shapes.rows, "stages": stages, "timbers": rows, "joints": joints, "faults": faults,
            "check": {"timbers": report["timbers"], "seconds": report["seconds"],
                      "declared": report["joints"]["declared"], "touching": report["joints"]["touching"],
                      "overTolerance": report["overlaps"]["overTolerance"], "closureFailing": report["closure"]["failing"],
                      "undeclared": report["undeclared"]["pairs"], "toleranceVolume": report["grid"]["toleranceVolume"],
                      "toleranceDepth": report["grid"]["toleranceDepth"]},
            "levels": {"waterline": G["waterline"], **G["levels"]}, "decks": G.get("decks", {}), "flats": G.get("flats", {}),
            "motions": motions, "sailing": ship.sailing, "things": _things(C),
            "paints": paints, "stow": stow, "sets": [[label, only] for label, only in stowed.SETS]}
    with open(os.path.join(outdir, "timbers.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    return len(data), len(moves), len(names)
