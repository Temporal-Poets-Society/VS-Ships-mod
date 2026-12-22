"""The stern framed as Red Bay 24M's: whole transoms over the post, the crotch at their foot, the wing transom on the post's dovetail, the
fashion pieces in three lengths, the standing knees, and the rudder hung on irons let in flush."""
import os
from types import SimpleNamespace

import numpy as np
import pytest

from shipwright.timber import check
from shipwright.timber.backbone import Backbone, Transom
from shipwright.timber.data import load
from shipwright.timber.lattice import Lattice
from shipwright.timber.outline import Outline, OutlineHull, construction
from shipwright.timber.parts import Ship
from shipwright.timber.steering import Steering, inset, swing_faults
from shipwright.timber.sternframe import StandingKnees

FOLDER = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "nao-sloped")


@pytest.fixture(scope="module")
def stern():
    """(transom, ship) of the nao's backbone and transom, without her frames."""
    O = Outline(load(FOLDER, "outline"))
    C, _ = construction(load(FOLDER, "construction"), O)
    H = OutlineHull(C, O)
    L = Lattice(H, C, [], [k / 21 for k in range(40)])
    B = Backbone(H, L, C)
    B.plan_columns()
    T = Transom(H, B, C)
    L.add_columns(T.plan())
    L.frozen = True
    S = Ship()
    B.build(S, SimpleNamespace(on_frames=lambda xs: []))
    T.build(S)
    StandingKnees(SimpleNamespace(bed=0.003), T).build(S)
    Steering(H, B, T, C).build(S)
    return T, S


def _fashion(side):
    return [f"fashion piece {k} {side}" for k in (1, 2, 3)]


def _joint(S, a, b):
    return S.joints[tuple(sorted((a, b)))]


def _between(S, names):
    return check.run(S, list(names), h=0.01)


def test_seven_whole_transoms_lie_over_the_post(stern):
    T, S = stern
    beams = [f"transom {k}" for k in range(1, 8)]
    assert [n for n, t in S.timbers.items() if t.kind == "transom" and n.startswith("transom ")] == beams
    for n in beams:
        (_, _, z0), (_, _, z1) = S.timbers[n].mesh.bounds
        assert z0 < -T.B.w2 and np.isclose(z0, -z1)           # one timber, from side to side
        assert S.joints[tuple(sorted((n, "sternpost")))]["kind"] == "notch"
        for side in ("starboard", "port"):
            kinds = [S.joints[tuple(sorted((n, o)))]["kind"] for o in _fashion(side) if tuple(sorted((n, o))) in S.joints]
            assert kinds and set(kinds) == {"butt"}
    planks = [n for n, t in S.timbers.items() if t.kind == "transom plank" and t.mesh.bounds[1, 1] <= T.yb]
    assert planks and all(sum(n in k for k in S.joints) > 2 for n in planks)      # each still nailed to several timbers


def test_the_sterns_timbers_fit_each_other(stern):
    T, S = stern
    own = ["sternpost", "inner post", "yugo", *_fashion("starboard"), *_fashion("port"), *(n for n, _, _ in T.beams),
           "counter timber 1", "counter timber 2", "side counter timber starboard", "side counter timber port", "yugo knee starboard", "yugo knee port"]
    r = _between(S, own)
    assert not r["closure"]["list"] and not r["joints"]["openList"] and not r["undeclared"]["list"]
    assert not [q for q in r["overlaps"]["list"] if q["fail"]]


def test_the_posts_head_is_a_dovetail_in_the_wing_transom(stern):
    T, S = stern
    W, V, Y = T.whole["wing"], S.timbers["sternpost"].mesh.V, S.timbers["yugo"].mesh.bounds[:, 1]
    half = lambda y: np.abs(V[np.isclose(V[:, 1], y), 2])
    assert np.isclose(half(T.yb - W["deeper"]), W["dovetail"]["neck"]).sum() >= 4
    assert np.isclose(V[:, 1].max(), T.yb + W["dovetail"]["high"]) and np.isclose(half(V[:, 1].max()).max(), T.B.w2)
    assert np.allclose(Y, [T.yb - W["deeper"], T.yb + T.yh])


def test_the_crotch_stands_under_the_lowest_transom(stern):
    T, S = stern
    a, b = S.timbers["stern crotch"].mesh.bounds[:, 1]
    assert np.allclose([a, b], [T.crotch.foot, T.crotch.top]) and b <= min(y for n, y, _ in T.beams if n != "stern crotch")
    assert np.isclose(S.timbers["inner post"].mesh.bounds[1, 1], a)


def test_each_fashion_piece_is_three_lengths(stern):
    T, S = stern
    for side in ("starboard", "port"):
        a, b, c = (S.timbers[n].mesh for n in _fashion(side))
        low, mid, top = _fashion(side)
        assert _joint(S, low, mid)["kind"] == "butt" and _joint(S, mid, top)["kind"] == "scarf"
        (y0, y1), slant = T.fashion.scarf, T.whole["fashion"]["butt"]["slant"]
        assert np.isclose(a.bounds[1, 1] - b.bounds[0, 1], slant) and np.allclose([c.bounds[0, 1], b.bounds[1, 1]], [y0, y1])
        assert 2.4 * T.depth < y1 - y0 < 3 * T.depth
        for y in (T.fashion.butt, y0, y1):                    # every joint ends in a gap between the transoms
            assert all(y < p or y > q for n, p, q in T.beams if n != "stern crotch")


def test_the_fashion_pieces_feet_lap_on_the_post(stern):
    T, S = stern
    for name in (_fashion("starboard")[0], _fashion("port")[0]):
        j, V = _joint(S, name, "sternpost"), S.timbers[name].mesh.V
        assert j["kind"] == "lap" and len(j["pins"]) == 2
        foot = V[V[:, 1] < T.fp_y0 - 1e-6]
        assert np.isclose(V[:, 1].min(), T.fp_y0 - T.whole["fashion"]["lap"]) and np.isclose(np.abs(foot[:, 2]).min(), T.B.w2)


def test_the_wing_transom_is_tenoned_into_the_fashion_pieces_and_takes_the_counter_timbers(stern):
    T, S = stern
    Q, F = T.whole["fashion"]["tenon"], T.whole["wing"]["feet"]
    V, yt = S.timbers["yugo"].mesh.V, T.yb + T.yh
    under = V[(V[:, 1] < T.yb - 1e-6) & (np.abs(V[:, 2]) > T.whole["wing"]["half"][1])]
    assert np.isclose(under[:, 1].min(), T.yb - Q["long"]) and (under[:, 2] > 0).any() and (under[:, 2] < 0).any()
    for side in ("starboard", "port"):
        j = _joint(S, _fashion(side)[2], "yugo")
        assert j["kind"] == "tenon" and [p[0] for p in j["pins"]] == ["treenail", "nail"]
    for n in ("counter timber 1", "counter timber 2"):
        assert _joint(S, n, "yugo")["kind"] == "notch" and np.isclose(S.timbers[n].mesh.bounds[0, 1], yt - F["deep"])


def test_two_standing_knees_tie_the_wing_transom_to_the_side(stern):
    T, S = stern
    K = T.whole["standing"]
    for side in ("starboard", "port"):
        nm = f"yugo knee {side}"
        (_, y0, _), (_, y1, _) = S.timbers[nm].mesh.bounds
        assert np.allclose([y0, y1], [T.yb + T.yh, T.yb + T.yh + K["up"]])
        assert _joint(S, nm, "yugo")["kind"] == _joint(S, nm, f"side counter timber {side}")["kind"] == "knee"
        assert np.abs(S.timbers[nm].mesh.V[:, 2]).min() > T.port_w / 2 + T.st_sided     # inboard of it the tiller swings


def test_the_rudder_irons_lie_flush_and_the_rudder_turns(stern):
    T, S = stern
    P, o, u = T.C["rudder"], np.asarray(S.helm["at"]), np.asarray(S.helm["axis"])
    irons = [f"{n} {i}" for i in range(1, P["irons"] + 1) for n in ("gudgeon", "pintle")]
    r = _between(S, ["rudder", "rudder post", *irons])
    assert not r["closure"]["list"] and not r["joints"]["openList"] and not [q for q in r["overlaps"]["list"] if q["fail"]]
    aft = lambda n, V: ((V - o) @ np.array([u[1], -u[0], 0])).min()
    for n in irons:
        on = "rudder" if n.startswith("pintle") else "rudder post"
        j, V, W = _joint(S, n, on), S.timbers[n].mesh.V, S.timbers[on].mesh.V
        assert j["kind"] == "notch" and len(j["pins"]) == 2 and np.abs(V[:, 2]).max() <= np.abs(W[:, 2]).max() + 1e-9
        if on == "rudder":                                    # the strap goes round its after edge, and is not proud of it
            s = (V - o) @ u
            near = W[((W - o) @ u > s.min() - 1.5) & ((W - o) @ u < s.max() + 1.5)]
            assert aft(n, near) - 1e-6 <= aft(n, V) < aft(n, near) + 0.2 and V[:, 0].min() < W[:, 0].max()
    for d in (-P["swing"], P["swing"]):
        assert not swing_faults(S, d, h=0.01)


def test_inset_moves_every_edge_inward():
    assert np.allclose(inset([(0, 0), (2, 0), (2, 1), (0, 1)], 0.25), [(0.25, 0.25), (1.75, 0.25), (1.75, 0.75), (0.25, 0.75)])
