"""The keel carved in one with its lowest strakes: the nao's, after Red Bay 24M's (carved.py)."""
import os

import numpy as np
import pytest

from shipwright.timber import check
from shipwright.timber import mesh as M
from shipwright.timber.build import _frames
from shipwright.timber.data import load
from shipwright.timber.outline import Outline, OutlineHull, construction

FOLDER = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "nao-sloped")


@pytest.fixture(scope="module")
def q():
    O = Outline(load(FOLDER, "outline"))
    C, _ = construction(load(FOLDER, "construction"), O)
    return _frames(C, O, OutlineHull(C, O), None)


def _cut(ship, name, x):
    """The points (y, z) of a timber's section at x."""
    V = M.split(ship.timbers[name].mesh, (1, 0, 0), x)[0].V
    return V[np.abs(V[:, 0] - x) < 1e-9, 1:]


def test_amidships_it_is_a_t_with_a_level_top(q):
    K = q["B"].carved.P
    P = _cut(q["S"], "keel fore", 19.0)
    foot = P[P[:, 0] < K["underside"] + 1e-6]
    assert np.isclose(P[:, 0].min(), K["underside"]) and np.isclose(np.ptp(foot[:, 1]), K["body"])
    assert abs(np.ptp(P[:, 1]) - K["breadth"]) < 0.02 and np.isclose(P[:, 0].max(), q["B"].kt, atol=1e-3)


def test_the_wings_underside_falls_in_one_facet_to_the_body(q):
    K, t = q["B"].carved.P, q["C"]["scantlings"]["plank"]
    P = q["B"].ring(q["L"].col(19.0))[0][:, 1:]
    body, wing = K["body"] / 2 + K["lean"], P[(P[:, 1] > 0) & (P[:, 0] < q["B"].kt - 0.5 * t)]
    wing = wing[wing[:, 0] > K["underside"] + 1e-6]
    low, edge = wing[np.argmin(wing[:, 0])], wing[np.argmax(wing[:, 1])]
    assert np.isclose(low[1], body) and np.isclose(q["B"].kt - low[0], K["root"], atol=0.005) and np.isclose(q["B"].kt - edge[0], t, atol=0.005)
    assert np.allclose(np.interp(wing[:, 1], [low[1], edge[1]], [low[0], edge[0]]), wing[:, 0])


def test_the_stem_comes_down_to_the_underside_without_a_corner(q):
    B = q["B"]
    E = B.outer[B.outer[:, 0] < B.carved.rise[1] + 1.0]
    turns = np.diff(np.degrees(np.arctan2(*np.diff(E, axis=0).T[::-1])))
    assert np.isclose(E[:, 1].min(), B.under) and -0.1 < turns.min() and turns.max() < 3
    assert B.carved.rise[0] > B.scarfs[1][0] + B.scarfs[1][1] / 2       # clear of the forefoot's scarf


def test_aft_the_floors_stand_in_the_trough(q):
    B, S = q["B"], q["S"]
    x = B.carved.ends[0] + 0.3
    z, y = B.bed(x).T
    assert np.allclose(z, -z[::-1]) and y[0] - y.min() > 0.1          # its wings turned up on both sides of it
    floor = f"frame {next(xc for xc in q['Fr'].stations if q['Fr'].faces(xc, 'A')[0] < x < q['Fr'].faces(xc, 'A')[1]):.2f} floor"
    assert abs(_cut(S, floor, x)[:, 0].min() - y.min()) < 2e-3
    for x in q["Fr"].faces(float(floor.split()[1]), "A"):
        z, y = B.bed(x).T
        V = S.timbers[floor].mesh.V
        V = V[np.abs(V[:, 0] - x) < 1e-6]
        foot = V[(np.abs(V[:, 2]) < z[-1]) & (V[:, 1] < y[0])]
        on = np.interp(foot[:, 2], z, y)
        hole = np.abs(foot[:, 2]) < z[len(z) // 2] - 1e-6
        assert hole.any() and (~hole).sum() > 4 and np.allclose(foot[~hole, 1], on[~hole], atol=2e-3)     # its sides on the wings


def test_a_treenail_and_a_nail_hold_each_floor_to_each_wing(q):
    B, S, F = q["B"], q["S"], q["Fr"]
    for xc in F.stations:
        name = f"frame {xc:.2f} floor"
        if name not in S.timbers or not B.carved.over(xc):
            continue
        pins = [(log, *p) for k, j in S.joints.items() if name in k for log in set(k) & set(B.carved.LOGS) for p in j.get("pins", ())]
        assert sorted((what, np.sign(p[2])) for _, what, p, _, _ in pins) == [("nail", -1), ("nail", 1), ("treenail", -1), ("treenail", 1)]
        for log, _, p, r, _ in pins:
            a, b = F.faces(xc, "A")
            assert B.carved.holds(log, xc, np.sign(p[2])) and a < p[0] == r[0] < b
            z, y = B.bed(p[0]).T
            way = p + np.linspace(0, 1, 200)[:, None] * (r - p)
            over = way[:, 1] > np.interp(way[:, 2], z, y)
            assert not over[0] and over[-1] and z[len(z) // 2] < abs(way[np.argmax(over), 2]) < z[-1]  # up out of the wing


def test_its_logs_and_the_floors_fit_each_other(q):
    S = q["S"]
    r = check.run(S, ["keel aft", "keel fore", "stem", *(n for n, t in S.timbers.items() if t.kind == "floor")], h=0.01)
    assert not r["closure"]["list"] and not r["joints"]["openList"] and not r["undeclared"]["list"]
    assert not [o for o in r["overlaps"]["list"] if o["fail"]]


def test_each_scarf_has_one_half_of_each_log(q):
    B, S = q["B"], q["S"]
    for (x, _), (aft, fore) in zip(B.scarfs, (("keel aft", "keel fore"), ("keel fore", "stem"))):
        assert _cut(S, aft, x)[:, 1].max() < 1e-9 and _cut(S, fore, x)[:, 1].min() > -1e-9
