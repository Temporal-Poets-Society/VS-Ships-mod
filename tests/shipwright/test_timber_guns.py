"""Her guns (guns.py), versos (versos.py) and hearth (hearth.py), on a small deck with a plain side and rail."""
import copy
import json
import os

import numpy as np
import pytest

from shipwright.timber import check, holding, motions
from shipwright.timber import mesh as M
from shipwright.timber.guns import Guns, slack_rope
from shipwright.timber.hearth import Hearth
from shipwright.timber.parts import Ship, Timber
from shipwright.timber.versos import Versos

SHIP = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "nao-sloped", "construction.json")
DECK, INSIDE, OUTSIDE = 7.0, 3.75, 4.0


class _Outline:
    raised = ()

    def floor(self, name, x):
        return DECK


class _Hull:
    O = _Outline()


def _data():
    with open(SHIP, encoding="utf-8") as f:
        C = json.load(f)
    C["grid"] = {**C["grid"], "offset": [0, 0, 0]}
    C["guns"]["places"], C["guns"]["moves"] = C["guns"]["places"][1:2], "gun 1 starboard"
    return C


def _side(C):
    """A deck, and to each hand a side with one port and a rail on it."""
    S, x = Ship(), C["guns"]["places"][0]["muzzle"][0]
    box = lambda n, kind, lo, hi, g=(1, 0, 0): S.add(Timber(n, kind, 1, M.box(np.array(lo, float), np.array(hi, float)), g))
    box("deck board", "deck plank", (x - 3, DECK - 0.1, -OUTSIDE), (x + 3, DECK, OUTSIDE))
    half, (sill, top) = C["ports"]["wide"] / 2, C["ports"]["y"]
    for side, sg in (("port", -1), ("starboard", 1)):
        z = sorted((sg * INSIDE, sg * OUTSIDE))
        for tag, a, b in (("aft", x - 3, x - half), ("fore", x + half, x + 3)):
            box(f"frame {tag} {side}", "futtock", (a, DECK, z[0]), (b, 8.4, z[1]), (0, 1, 0))
        box(f"sill {side}", "port frame", (x - half, DECK, z[0]), (x + half, sill, z[1]))
        box(f"lintel {side}", "port frame", (x - half, top, z[0]), (x + half, 8.4, z[1]))
        rail = box(f"cap {side}", "rail", (x - 3, 8.4, z[0]), (x + 3, 8.5, z[1]))
        lid = sorted((sg * (OUTSIDE + 0.06), sg * (OUTSIDE + 0.75)))
        box(f"gun port 1 lid {side}", "port lid", (x - half, top + 0.06, lid[0]), (x + half, top + 0.12, lid[1]))
        for on in (f"frame aft {side}", f"frame fore {side}", f"sill {side}", f"lintel {side}"):
            S.join(rail, on, "fay")
    return S


def _faults(S, new):
    r = check.run(S)
    its = lambda rows: [(o["a"], o["b"]) for o in rows if o["a"] in new or o["b"] in new]
    return its([o for o in r["overlaps"]["list"] if o["fail"]]) + its(r["joints"]["openList"]) + its(r["undeclared"]["list"])


def _build(make, only=None):
    C = _data()
    S = _side(C)
    old = set(S.timbers)
    make(C).build(S)
    new = [n for n in S.timbers if n not in old]
    for n in new:
        m = S.timbers[n].mesh
        assert m.volume() > 0 and not any(M.edges_report(m).values()), n
    return C, S, new


@pytest.fixture(scope="module")
def guns():
    C, S, new = _build(lambda C: Guns(_Hull, C))
    S.place([0, 0, 0])
    return C, S, new


def test_a_gun_stands_clear_and_is_held(guns):
    C, S, new = guns
    assert not _faults(S, set(new))
    off, free = holding.loose(S, stage=17, parts=1)
    assert not [k for k in off if set(k) & set(new)] and not [n for n in free if n in new]


def test_a_gun_recoils_clear_of_all_with_its_ropes_on(guns):
    C, S, new = guns
    m = next(m for m in S.motions if m.name == "gun")
    assert m.values[-1] == C["guns"]["recoil"]
    g, rest = "gun 1 starboard ", S.timbers["gun 1 starboard tube"].mesh.V
    assert {g + "breeching", g + "tackle fore", g + "tackle aft"} <= set(m.morph)
    for run in m.values[1:]:
        at = m.at(S, run)
        assert np.allclose(at[g + "tube"] - rest, [0, 0, -run], atol=1e-6)
        assert not motions.faults(S, m, run)
    assert not any(n.startswith(g + e) for n in [*m.rigid, *m.morph] for e in ("ring", "lid"))


def test_slack_rope_keeps_its_length_and_lies_on_the_deck():
    a, size = np.array([0, 0.5, 0.0]), lambda P: np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
    for far in (1.2, 1.5, 1.9):
        P = slack_rope(a, [0, 0.12, far], 2.0, 0.02, np.array([0.04, 0, 0]))
        assert len(P) == 49 and np.allclose(P[[0, -1]], [a, [0, 0.12, far]], atol=1e-9)
        assert abs(size(P) - 2.0) < 0.01 and P[:, 1].min() > 0.02 - 1e-9


def test_a_gun_points_through_its_port_as_far_as_it_is_said_to():
    C = _data()
    G, P = C["guns"], C["ports"]
    r, axle = G["hoop"][1], np.array([0, DECK + G["wheel"][0]])
    for q in G["places"]:
        x, y, z = q["muzzle"]
        wall = np.array([z - OUTSIDE, z - INSIDE])                                         # how far behind the muzzle the side is
        for lift in np.radians(G["elevation"]):
            c, s = np.cos(lift), np.sin(lift)
            up = axle[1] + (y - axle[1]) * c + (G["axle"] - wall) * s                        # the axis' height there, tilted about the axle
            assert (up - r / c > P["y"][0]).all() and (up + r / c < P["y"][1]).all()
        for turn in np.radians(q["train"]):
            assert (np.abs((G["pivot"] - wall) * np.tan(turn)) + r / np.cos(turn) < P["wide"] / 2).all()


def test_versos_stand_on_the_rail():
    def make(C):
        C["versos"]["x"] = [C["guns"]["places"][0]["muzzle"][0] + d for d in (-1.2, 1.2)]
        return Versos(C)
    C, S, new = _build(make)
    assert len(new) == 4 * 5 and not _faults(S, set(new))
    muzzle = S.timbers["verso 1 barrel starboard"].mesh.bounds[1, 2] - S.timbers["verso 1 fork starboard"].mesh.bounds.mean(0)[2]
    assert np.isclose(muzzle, C["versos"]["barrel"] - C["versos"]["back"], atol=1e-6)


def test_the_hearth_stands_on_the_deck():
    def make(C):
        d = C["guns"]["places"][0]["muzzle"][0] + 3.0
        C["hearth"]["at"][0] += d
        return Hearth(_Hull, C)
    C, S, new = _build(make)
    assert not _faults(S, set(new))
    assert not holding.loose(S, stage=18, parts=1)[1]


def test_what_lies_on_a_floor_keeps_to_one_block():
    C = _data()
    coil, rope, mess = C["cables"]["coil"], C["cables"]["rope"], C["anchoring"]["messenger"]["coil"]
    assert coil["radius"] + rope / 2 <= 0.5
    assert all(x % 1 == 0.5 and z % 1 == 0 for x, z in (coil["at"], mess, C["hearth"]["at"]))


def test_a_ship_without_them_is_left_as_she_is():
    C = copy.deepcopy(_data())
    for k in ("guns", "versos", "hearth"):
        C.pop(k)
    S = _side({**C, "guns": _data()["guns"]})
    n = len(S.timbers)
    Guns(_Hull, C).build(S), Versos(C).build(S), Hearth(_Hull, C).build(S)
    assert len(S.timbers) == n and not S.moving


def test_the_games_numbers_agree_with_what_is_built():
    with open(SHIP, encoding="utf-8") as f:
        C = json.load(f)
    G, H = C["guns"], C["hearth"]
    assert len(G["places"]) == len(C["ports"]["cells"]) and all(q["muzzle"][0] == c + 0.5 for q, c in zip(G["places"], sorted(C["ports"]["cells"])))
    for q in G["places"]:
        a, b = q["clear"][:3], q["clear"][3:]
        assert a[0] <= q["muzzle"][0] <= b[0] and a[2] < q["muzzle"][2] - G["bed"]["x"][1] - G["recoil"]
    assert [H["fire"][0], H["fire"][2]] == [H["pot"][0], H["pot"][2]] == H["at"] and H["fire"][1] < H["pot"][1]
    row = {tuple(H["at"]), *(tuple(t["at"]) for t in H["things"])}
    assert len(row) == 4 and all(x % 1 == 0.5 and z % 1 == 0 for x, z in row)          # each in the middle of its own block
