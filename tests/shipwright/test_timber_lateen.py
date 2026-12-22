"""The lateen caravel's hull as built: her planks' ends on a flat stern, the quarterdeck's boards of one width, two flats of one deck each
with its own waterway, the rudder, tiller and whipstaff clear of the counter and the deck
over them, and masts without tops or stays held by shrouds."""
import os
import re

import pytest

from shipwright.timber import build, check
from shipwright.timber.steering import swing_faults

FOLDER = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "caravel-lateen")


@pytest.fixture(scope="module")
def her():
    """(ship, construction)."""
    return build.build(FOLDER, log=lambda *_: None)


def _heights(mesh, x):
    P, ys = mesh.V[mesh.F], []
    for i in range(3):
        a, b = P[:, i], P[:, (i + 1) % 3]
        k = (a[:, 0] - x) * (b[:, 0] - x) < 0
        ys += list(a[k, 1] + (x - a[k, 0]) / (b[k, 0] - a[k, 0]) * (b[k, 1] - a[k, 1]))
    return (min(ys), max(ys)) if ys else None


def test_every_plank_that_reaches_the_stern_lies_on_its_planks(her):
    S, _ = her
    stern = [n for n, t in S.timbers.items() if t.kind == "transom plank"]
    ends = {n for k in S.joints for n in k if S.timbers[n].kind in ("plank", "wale") and set(k) & set(stern)}
    aft = [n for n, t in S.timbers.items() if t.kind in ("plank", "wale") and re.match(r"strake (2[2-9]) plank 1 ", n) and t.mesh.V[:, 0].min() < -13.0]
    assert len(aft) >= 14 and set(aft) <= ends
    faults = {(j["a"], j["b"]) for j in check.run(S, sorted({*aft, *stern}))["joints"]["openList"]}
    assert not [p for p in faults if set(p) & set(aft)]


def test_the_quarterdecks_boards_keep_their_width(her):
    S, _ = her
    for x in (-5.3, -7.2, -9.2, -11.2, -12.5):
        h = [_heights(S.timbers[n].mesh, x) for n in S.timbers if re.match(r"strake (26|27|28) plank \d+ starboard$", n)]
        w = [b - a for a, b in filter(None, h)]
        assert len(w) == 3 and 0.2 < min(w) and max(w) < 0.32


def test_each_flat_of_a_deck_has_its_own_waterway(her):
    S, _ = her
    names = [n for n, t in S.timbers.items() if t.kind == "waterway"]
    assert names
    assert not [j for j in check.run(S, None)["joints"]["openList"] if j["a"] in names or j["b"] in names]


def test_her_helm_goes_over_clear(her):
    S, C = her
    assert {"rudder", "tiller", "whipstaff", "whipstaff rowle"} <= set(S.timbers)
    assert not swing_faults(S, C["rudder"]["swing"]) and not swing_faults(S, -C["rudder"]["swing"])
    floor = 7.0
    assert S.timbers["whipstaff"].mesh.V[:, 1].max() > floor + 1.5
    assert S.timbers["tiller"].mesh.V[:, 1].max() < floor - 0.5                        # under the deck's beams


def test_no_rail_post_stands_abaft_its_rail(her):
    S, _ = her
    post = min(t.mesh.V[:, 0].min() for n, t in S.timbers.items() if "rail post" in n)
    rail = min(t.mesh.V[:, 0].min() for n, t in S.timbers.items() if "quarterdeck handrail" in n)
    assert post >= rail - 1e-6


def test_her_topless_masts_stand_in_their_steps_held_by_shrouds(her):
    S, _ = her
    assert {"main mast", "mizzen mast", "main yard", "main yard upper", "mizzen yard", "mizzen yard upper"} <= set(S.timbers)
    joints = {frozenset(k): j["kind"] for k, j in S.joints.items()}
    assert joints[frozenset(("main mast", "keelson"))] == joints[frozenset(("mizzen mast", "mizzen mast step"))] == "tenon"
    for mast, count in (("main", 5), ("mizzen", 3)):
        shrouds = [n for n in S.timbers if re.match(rf"{mast} shroud \d (starboard|port)$", n)]
        head = S.timbers[f"{mast} mast"].mesh.V[:, 1].max()
        assert len(shrouds) == 2 * count and all(joints[frozenset((n, f"{mast} mast"))] == "lashed" for n in shrouds)
        assert all(1.0 < head - S.timbers[n].mesh.V[:, 1].max() < 3.0 for n in shrouds)
    r = check.run(S)
    rig = {n for n, t in S.timbers.items() if t.stage in (11, 13)}
    assert not [u for u in r["undeclared"]["list"] if {u["a"], u["b"]} & rig]
    assert not [j for j in r["joints"]["openList"] if {j["a"], j["b"]} & rig]


def test_only_her_two_bottom_wales(her):
    S, _ = her
    assert len({t.group for t in S.timbers.values() if t.kind == "wale"}) == 2
