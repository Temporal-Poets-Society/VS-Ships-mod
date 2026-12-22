"""One ship from her data to checked timbers and the viewer's files, in one command.

    python tools/shipwright/timber/make.py <ship folder> <out folder> [--from <step>] [--same <old ship.pkl>] [--kept]

Writes ship.pkl (the timbers, for look.py) and viewer/<ship>/ (timbers.json, timbers.b64.txt), and prints the joint
check's totals, its faults by the later of their two stages, the shape check's and what the turned rudder runs into.
`--same` says which timbers differ from an earlier build: run it on every ship when shared code changes, as all ships are
built by the same code and only their data differ. `--from` carries on from a step of the last build there (build.STEPS): `upper`
after a change to her decks, rig or fittings. `--kept` checks and exports the ship.pkl already there.
"""
import argparse
import collections
import os
import pickle
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np                                             # noqa: E402

from shipwright.timber import check, export, holding, motions, openings, shape             # noqa: E402
from shipwright.timber.build import STEPS, build                      # noqa: E402
from shipwright.timber.steering import swing_faults            # noqa: E402



def differences(a, b, tol=1e-6):
    """(only in a, only in b, in both with another mesh)."""
    A, B = a.timbers, b.timbers
    other = [n for n in A if n in B and (A[n].mesh.V.shape != B[n].mesh.V.shape or A[n].mesh.F.shape != B[n].mesh.F.shape
             or np.abs(A[n].mesh.V - B[n].mesh.V).max() > tol or (A[n].mesh.F != B[n].mesh.F).any())]
    return [n for n in A if n not in B], [n for n in B if n not in A], other


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ship")
    p.add_argument("out")
    p.add_argument("--from", dest="start", choices=STEPS, default=STEPS[0])
    p.add_argument("--same")
    p.add_argument("--kept", action="store_true")
    p.add_argument("--held", action="store_true", help="also measure that everything touches what holds it (holding.py)")
    a = p.parse_args()
    name, path = os.path.basename(os.path.normpath(a.ship)), os.path.join(a.out, "ship.pkl")
    os.makedirs(a.out, exist_ok=True)
    old = pickle.load(open(a.same, "rb"))[0] if a.same else None
    S, C = pickle.load(open(path, "rb")) if a.kept else build(a.ship, keep=a.out, start=a.start)
    with open(path, "wb") as f:
        pickle.dump((S, C), f)
    if old:
        for what, names in zip(("gone", "new", "changed"), differences(old, S)):
            print(f"{what}: {len(names)} {names[:12]}")
    r = check.run(S)
    print(f"{name}: {len(S.timbers)} timbers, {r['closure']['failing']} not closed, {len(S.dropped)} left out, "
          f"{r['overlaps']['overTolerance']} pairs over tolerance, {r['joints']['open']} open joints, {r['undeclared']['pairs']} undeclared")
    by = collections.Counter()
    for what, rows in (("overlap", [o for o in r["overlaps"]["list"] if o["fail"]]), ("open", r["joints"]["openList"]),
                       ("undeclared", r["undeclared"]["list"])):
        for o in rows:
            by[max(S.timbers[o["a"]].stage, S.timbers[o["b"]].stage), what] += 1
    print("faults by stage:", ", ".join(f"{s} {w} {n}" for (s, w), n in sorted(by.items())) or "none")
    print("shape:", len(shape.run(S)), "timbers with a fault")
    print("holes in her sides:", openings.holes(S) or "none")
    if a.held:
        off, free = holding.loose(S)
        print(f"held: {len(off)} joints apart {[(*k, round(d, 4)) for k, (d, _) in sorted(off.items(), key=lambda q: -q[1][0])[:8]]}, held by nothing: {free[:12] or None}")
    if S.helm:
        for d in (-S.helm["swing"], S.helm["swing"]):
            print(f"helm at {d}:", [(o["a"], o["b"]) for o in swing_faults(S, d)] or "clear")
    for m in S.motions:
        if m.name == "wind":
            print("least height under the sails, at which wind:", ", ".join(f"{n} {h:.2f} at {v:.0f}" for n, (h, v) in sorted(motions.headroom(S, m).items(), key=lambda q: q[1])[:6]))
    print("viewer files, bytes of shapes and of motions before packing, timbers:", export.write(S, r, C, os.path.join(a.out, "viewer", name)))


if __name__ == "__main__":
    main()
