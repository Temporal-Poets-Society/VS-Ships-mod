"""A ship built timber by timber from its outline and construction: the stages in order, then placed on the grid.

    python -I tools/shipwright/timber/build.py <ship folder> <out.pkl> [--check <stage>]

The lattice's rows: the strakes' seams at constant girth (`planking.strakes` per unit of v), each strake cut into
`planking.subRows` rows so the planks' faces follow the hull's turn closely, and the frames' heads and heels.
"""
import json
import os
import pickle
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from shipwright.timber import mesh as M                       # noqa: E402
from shipwright.timber import parallel, performance                     # noqa: E402
from shipwright.timber.anchoring import Anchoring               # noqa: E402
from shipwright.timber.anchors import Anchors                  # noqa: E402
from shipwright.timber.backbone import Backbone, Transom       # noqa: E402
from shipwright.timber.beakhead import Beakhead            # noqa: E402
from shipwright.timber.breasthook import BreastHook        # noqa: E402
from shipwright.timber.bulkheads import Bulkheads          # noqa: E402
from shipwright.timber.waterways import Waterways            # noqa: E402
from shipwright.timber.cables import Cables                  # noqa: E402
from shipwright.timber.capstan import Capstan                # noqa: E402
from shipwright.timber.ceiling import BilgeClamps            # noqa: E402
from shipwright.timber.data import load                        # noqa: E402
from shipwright.timber.decks import Decks, Rails            # noqa: E402
from shipwright.timber.fittings import Channels             # noqa: E402
from shipwright.timber.frames import Frames                    # noqa: E402
from shipwright.timber.guns import Guns                        # noqa: E402
from shipwright.timber.hearth import Hearth                    # noqa: E402
from shipwright.timber.hold import Hold                      # noqa: E402
from shipwright.timber.inner import Inner                      # noqa: E402
from shipwright.timber.lattice import Lattice                  # noqa: E402
from shipwright.timber.lookout import Lookout                  # noqa: E402
from shipwright.timber.outline import Outline, OutlineHull, construction   # noqa: E402
from shipwright.timber.parts import Ship                       # noqa: E402
from shipwright.timber.ports import Ports                 # noqa: E402
from shipwright.timber.pump import Pump                        # noqa: E402
from shipwright.timber.rails import TopRails              # noqa: E402
from shipwright.timber.rig import Rig                         # noqa: E402
from shipwright.timber.rigging import Rigging               # noqa: E402
from shipwright.timber.spars import Spars                     # noqa: E402
from shipwright.timber.scuppers import Scuppers               # noqa: E402
from shipwright.timber.stairs import Stairs               # noqa: E402
from shipwright.timber.steering import Steering               # noqa: E402
from shipwright.timber.sternframe import LodgingKnees, StandingKnees        # noqa: E402
from shipwright.timber.well import Well                        # noqa: E402
from shipwright.timber.planks import Planking                  # noqa: E402
from shipwright.timber.versos import Versos                    # noqa: E402


def upper(H, L, B, T, In, C, R, S, Ch):
    """Stages 8 to 18, on the planked hull with its channels."""
    D = Decks(H, L, B, T, In, C)
    D.build(S)
    Lookout(D, C).build(S)
    Hold(In, D, C).build(S)
    BilgeClamps(In, C).build(S)
    Bulkheads(H, D, C, R).build(S)
    (TopRails if H.O.cap else Rails)(H, L, T, C).build(S)
    Stairs(H, C, R).build(S)
    D.covers(S)
    Steering(H, B, T, C).build(S)
    Capstan(In, C).build(S)
    Pump(In, D.side, C).build(S)
    Well(In, C).build(S)
    if R:
        Spars(R, In, B, C).build(S)
        G = Rigging(R, Ch, C["grid"]["offset"])
        G.build(S)
        if R.P.get("running"):
            sailing, run = performance.of(R, G, C["grid"]["offset"])
            run.build(S)
            S.sailing = sailing.report()
            S.moving.append(run.motion)
    cables, anchors = Cables(In, C), Anchors(H, C)
    cables.build(S)
    anchors.build(S)
    Waterways(D, C).build(S)
    Scuppers(H, D.side, C).build(S)
    Anchoring(H, cables, anchors, C).build(S)
    Guns(H, C).build(S)
    Versos(C).build(S)
    Hearth(H, C).build(S)


STEPS = ("frames", "inner", "planks", "upper")               # each carries on from the one before it


def _frames(C, O, H, R):
    """The lattice with all its columns and rows, the backbone and the frames: {part: object}."""
    n, q, top = C["planking"].get("strakes", 21), C["planking"].get("subRows", 4), 40
    seams = [k / n for k in range(top)]
    rows = seams + [(k + j / q) / n for k in range(top) for j in range(1, q)] + list(C["framing"].get("rows", {}).values())
    L = Lattice(H, C, [], rows)
    B = Backbone(H, L, C)
    B.plan_columns()
    T = Transom(H, B, C)
    L.add_columns(T.plan())
    Fr = Frames(H, L, B, T, C)
    Fr.plan_columns()
    if B.carved:
        B.carved.plan(Fr)
    In = Inner(H, L, B, T, Fr, C, R)
    In.plan()
    L.densify(float(H.x_after(H.top)) - 0.07, float(H.stem[:, 0].max()), 0.15)
    Fr.plan_floors()
    Pk = Planking(H, L, B, T, Fr, C, seams)
    Pk.plan_columns()
    L.frozen = True
    if B.carved:
        B.carved.planks = Pk
    S = Ship()
    B.build(S, Fr)
    T.build(S)
    Fr.build(S)
    Fr.build_hawse(S)
    if B.carved:
        B.carved.seat(S)
    return {"C": C, "H": H, "L": L, "B": B, "T": T, "Fr": Fr, "In": In, "Pk": Pk, "S": S}


def build(folder, log=print, keep=None, start="frames"):
    """(ship, construction). `keep`: a folder for her state after each step; `start`: carry on from the state kept before that step,
    with her data read anew. A change to her rig or fittings so needs no new hull; what an earlier step has used is not made again."""
    t0 = time.time()
    parallel.warm()
    C0, O = load(folder, "construction"), Outline(load(folder, "outline"))
    R = Rig(O, load(folder, "rig"), under=Backbone.underside(C0)) if os.path.exists(os.path.join(folder, "rig.json")) else None
    at = STEPS.index(start)
    if at:
        with open(os.path.join(keep, f"{STEPS[at - 1]}.step"), "rb") as f:
            old, q = pickle.load(f)
        q["C"].update({k: v for k, v in C0.items() if old.get(k) != v})
        q["In"].rig = R
    for step in STEPS[at:]:
        if step == "frames":
            C, _ = construction(C0, O)
            q = _frames(C, O, OutlineHull(C, O), R)
        H, L, B, T, In, Pk, C, S = (q[k] for k in ("H", "L", "B", "T", "In", "Pk", "C", "S"))
        if step == "inner":
            In.build(S)
            LodgingKnees(In, T).build(S)
            StandingKnees(In, T).build(S)
            BreastHook(In, C).build(S)
        elif step == "planks":
            Pk.build(S)
            q["Ch"] = Channels(Pk, C)
            q["Ch"].build(S)
            Beakhead(Pk, C).build(S)
            Ports(L, In, C, q["Ch"]).build(S)
        elif step == "upper":
            upper(H, L, B, T, In, C, R, S, q["Ch"])
        log(f"{step} {time.time() - t0:.0f} s")
        if keep and step != STEPS[-1]:
            with open(os.path.join(keep, f"{step}.step"), "wb") as f:
                pickle.dump((C0, q), f)
    bad = [n for n, t in S.timbers.items() if any(M.edges_report(t.mesh).values()) or t.mesh.volume() <= 0]
    log(f"{len(S.timbers)} timbers, {len(bad)} not closed, {len(S.joints)} joints"
        + (f"; LEFT OUT, not closed: {', '.join(S.dropped)}" if S.dropped else ""))
    S.place(C["grid"]["offset"])
    log(f"on the grid, with her motions {time.time() - t0:.0f} s")
    return S, C


if __name__ == "__main__":
    folder, out = sys.argv[1], sys.argv[2]
    S, C = build(folder)
    with open(out, "wb") as f:
        pickle.dump((S, C), f)
    if "--check" in sys.argv:
        from shipwright.timber import check
        st = int(sys.argv[sys.argv.index("--check") + 1])
        r = check.run(S, [n for n, t in S.timbers.items() if t.stage <= st])
        print(json.dumps({k: r[k] for k in ("closure", "overlaps", "undeclared")}, default=str)[:2000])
        if S.helm and st >= 10:
            from shipwright.timber.steering import swing_faults
            a = S.helm["swing"]
            print("helm", json.dumps({d: [(o["a"], o["b"]) for o in swing_faults(S, d)] for d in (-a, -a / 2, a / 2, a)}))
        from shipwright.timber import shape
        names = [n for n, t in S.timbers.items() if t.stage <= st]
        print("shape", json.dumps(shape.summary(shape.run(S, names, C["framing"].get("minLength", 1.2)), S)))
