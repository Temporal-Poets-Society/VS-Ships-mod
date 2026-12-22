"""The parts inside her hull: the knee on keel and sternpost, the breast hook, the bilge clamps and limber boards, what the capstan's
step and the hatches' covers rest on, and the hawse holes' lining."""
import os
from types import SimpleNamespace

import numpy as np
import pytest

from shipwright.timber import check
from shipwright.timber import mesh as M
from shipwright.timber.breasthook import BreastHook
from shipwright.timber.build import _frames
from shipwright.timber.capstan import StepCarlings
from shipwright.timber.ceiling import BilgeClamps
from shipwright.timber.data import load
from shipwright.timber.decks import Decks
from shipwright.timber.hawse import Hawse
from shipwright.timber.openings import holes
from shipwright.timber.outline import Outline, OutlineHull, construction
from shipwright.timber.parts import Ship, Timber, step
from shipwright.timber.ports import Ports

FOLDER = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "nao-sloped")


@pytest.fixture(scope="module")
def C():
    return construction(load(FOLDER, "construction"), Outline(load(FOLDER, "outline")))[0]


@pytest.fixture(scope="module")
def q(C):
    """Her backbone and frames."""
    O = Outline(load(FOLDER, "outline"))
    return _frames(C, O, OutlineHull(C, O), None)


def sound(S, names=None):
    r = check.run(S, names, h=0.01)
    faults = r["closure"]["list"], r["joints"]["openList"], r["undeclared"]["list"], [o for o in r["overlaps"]["list"] if o["fail"]]
    assert not any(faults), faults


def whole(m):
    return not any(M.edges_report(m).values()) and len(M.components(m)) == 1


def joint(S, a, b):
    return S.joints[tuple(sorted((a, b)))]


def box(S, name, kind, lo, hi):
    S.add(Timber(name, kind, 5, M.box(lo, hi), grain=(1, 0, 0)))


def test_one_knee_holds_keel_and_post(q):
    S, B, P = q["S"], q["B"], q["C"]["backbone"]["post"]["knee"]
    K, n = B.knee, "sternpost knee"
    m = S.timbers[n].mesh
    assert whole(m) and "deadwood aft" not in S.timbers
    assert np.isclose(m.bounds[1, 1], B.kt + P["up"], atol=1e-5)
    arm = m.V[(m.V[:, 1] > K.head - 0.3) & (m.V[:, 0] > K.post_end + 0.02)]
    assert np.isclose(np.abs(arm[:, 2]).max(), P["sided"] / 2)
    assert {o: joint(S, n, o)["kind"] for o in ("keel aft", "sternpost", "inner post")} == {"keel aft": "fay", "sternpost": "fay", "inner post": "butt"}
    assert len(joint(S, n, "sternpost")["pins"]) == P["bolts"]["post"] and len(joint(S, n, "keel aft")["pins"]) >= 3
    floors = {x: q["Fr"].faces(x, "A") for x in q["Fr"].stations}
    for _, p, _, _ in joint(S, n, "keel aft")["pins"]:
        assert not any(a - 0.02 < p[0] < b + 0.02 for a, b in floors.values())                  # in a gap between two floors
    sound(S, [n, "keel aft", "sternpost", "inner post", *(k for k, t in S.timbers.items() if t.kind == "floor" and t.mesh.bounds[0, 0] < 10)])


def test_the_last_fork_straddles_the_knee(q):
    S, K = q["S"], q["B"].knee
    V = S.timbers[f"frame {K.astride:.2f} floor"].mesh.V
    legs = V[V[:, 1] < K.head - 0.01]
    assert len(legs) and np.abs(legs[:, 2]).min() >= K.half - 1e-6
    assert (V[:, 2] < -K.half + 1e-6).any() and (V[:, 2] > K.half - 1e-6).any()


@pytest.mark.parametrize("floor", ["10.25", "10.75"])
def test_the_keelsons_seat_has_no_slot(q, floor):
    """Between the middle and the arms a floor's top rises in facets, with no upright step."""
    Fr, m = q["Fr"], q["S"].timbers[f"frame {floor} floor"].mesh
    x = Fr.faces(float(floor), "A")[0]
    V = m.V[np.abs(m.V[:, 0] - x) < 1e-6]
    low = V[:, 1].min()
    top = V[(V[:, 2] >= 0) & (V[:, 2] < 0.6) & (V[:, 1] > low + 0.2)]
    top = top[np.argsort(top[:, 2])]
    top = top[top[:, 1] > np.maximum.accumulate(top[:, 1]) - 0.05]                              # not the arms' underside
    d = np.diff(top[:, 1:], axis=0)
    assert len(top) > 3 and (d[:, 0] < 2.5 * d[:, 1] + 1e-6).all(), top


def test_the_breast_hook_lies_on_the_ribs_as_they_are(q):
    C, P, S0 = q["C"], q["C"]["breastHook"], q["S"]
    S = Ship()
    for n, t in S0.timbers.items():
        if t.mesh.bounds[1, 0] > 31 and t.kind in ("floor", "futtock", "stem"):
            S.add(t)
    for k, j in S0.joints.items():
        if k[0] in S.timbers and k[1] in S.timbers:
            S.joints[k] = dict(j)
    was = {n: t.mesh.V.copy() for n, t in S.timbers.items()}
    In = q["In"]
    BreastHook(In, C).build(S)
    m = S.timbers["breast hook"].mesh
    assert whole(m) and np.isclose(np.ptp(m.V[:, 1]), P["high"])
    assert np.isclose(m.bounds[1, 1], In.decks[P["under"]][-1]["h"][0] - In.bed)
    assert np.allclose(m.bounds[0, 2], -m.bounds[1, 2], atol=1e-6)
    assert all(np.array_equal(was[n], S.timbers[n].mesh.V) for n in was)
    pins = [p for k, j in S.joints.items() if "breast hook" in k for p in j.get("pins", ())]
    assert sorted(sum(sg * p[1][2] > 0 for p in pins) for sg in (1, -1)) == sorted(P["bolts"]["sides"])
    sound(S, [n for n, t in S.timbers.items() if (t.mesh.bounds[1] > m.bounds[0]).all() and (t.mesh.bounds[0] < m.bounds[1]).all()])


def test_the_bilge_clamps_run_over_the_floors_heads_clear_of_the_bearers(q):
    C, P, S0, F = q["C"], q["C"]["bilgeClamp"], q["S"], q["Fr"]
    S, run = Ship(), (12.0, 27.0)
    for n, t in S0.timbers.items():
        if t.kind in ("floor", "futtock") and t.mesh.bounds[0, 0] > run[0] and t.mesh.bounds[1, 0] < run[1]:
            S.add(t)
    for k, j in S0.joints.items():
        if k[0] in S.timbers and k[1] in S.timbers:
            S.joints[k] = dict(j)
    y = 1.175 - C["grid"]["offset"][1]
    for i, x in enumerate(np.arange(run[0] + 0.5, run[1])):
        box(S, f"hold beam {i + 1}", "bearer", (x - 0.1, y, -1), (x + 0.1, y + 0.2, 1))
    BilgeClamps(q["In"], C).build(S)
    clamps = {n: t.mesh for n, t in S.timbers.items() if n.startswith("bilge clamp")}
    assert len(clamps) == 6 and all(whole(m) for m in clamps.values())
    assert max(m.bounds[1, 1] for m in clamps.values()) <= y - P["clear"] + 1e-6
    for n, m in clamps.items():
        ribs = [(a if b == n else b) for a, b in S.joints if n in (a, b)]
        assert sum("floor" in r for r in ribs) > 4 and sum("futtock" in r for r in ribs) > 4      # on both timbers of the ribs
        assert 2.5 < np.ptp(m.V[:, 0]) < 4
    ends = sorted({round(float(x), 6) for n, m in clamps.items() if "starboard" in n for x in m.bounds[:, 0]})
    on = [F.ends(x) for x in F.stations]
    assert len(ends) == 4 and all(any(a - 1e-5 <= x <= b + 1e-5 for a, b in on) for x in ends)      # each butt on a rib
    sound(S, [*clamps, *{k[k[0] in clamps] for k in S.joints if (k[0] in clamps) != (k[1] in clamps)}])


def test_the_capstans_step_is_notched_over_its_carlings(C):
    K, deck = C["capstan"], C["scantlings"]["deckPlank"]
    L, S = StepCarlings(C), Ship()
    a, b = L.span()
    mid, beams = 0.5 * (a + b), []
    for i, x in enumerate((mid - 1, mid, mid + 1)):
        beams.append((x - 0.125, x + 0.125))
        box(S, f"beam {i + 1}", "beam", (x - 0.125, -0.25, -2), (x + 0.125, 0, 2))
    L.build(S, K["step"], beams, 0.0)
    own = [n for n in S.timbers if "carling" in n]
    assert len(own) == 4
    step(lambda n, m, g: S.add(Timber(n, "capstan", 10, m, grain=g)), "capstan step", mid, deck, K["block"], L.foot())
    L.join(S, "capstan step")
    z = np.array([S.timbers[n].mesh.bounds[:, 2].mean() for n in own])
    assert np.isclose(np.ptp(z), K["carlings"]["apart"])
    assert all(joint(S, n, "capstan step")["kind"] == "notch" for n in own)
    assert np.isclose(S.timbers["capstan step"].mesh.bounds[0, 1], 0)
    for _, x0, x1, z0, z1 in L.holes():                      # the deck is open for the step's ends and no wider
        assert (x0, x1) == (a, b) and np.isclose(max(abs(z0), abs(z1)), K["block"][1] / 2)
    sound(S)


def test_hatch_covers_rest_in_the_coamings_groove(C):
    D, h = Decks.__new__(Decks), {"name": "hatch", "x": (2.0, 4.0), "half": 0.5, "coaming": 0.25, "cover": 2, "groove": 0.0625}
    D.C, D.I = C, SimpleNamespace(hatches={"main": [h]}, decks={"main": [{"x": (None, None), "top": 0.0}]})
    S, (a, b) = Ship(), D._hatch_box(h)
    edge = h["half"] + 0.25
    D._coaming(S, "main", h, edge, -0.07, 0.0)
    for k in [k for k in S.joints if not all(n in S.timbers for n in k)]:
        del S.joints[k]                                      # its framing is not here
    D.covers(S)
    boards = [n for n, t in S.timbers.items() if " board " in n]
    assert boards and all(np.isclose(S.timbers[n].mesh.bounds[1, 1], h["coaming"]) for n in boards)               # flush
    on = {n: [j["kind"] for k, j in S.joints.items() if n in k and "coaming" in "".join(k)] for n in boards}
    assert all(v and set(v) == {"rabbet"} for v in on.values()), on
    assert all(whole(t.mesh) for t in S.timbers.values())
    sound(S)


def test_the_hawse_pieces_halves_meet_in_the_hole(C):
    """On a raked side of boards with a wale under the hole, and ribs behind."""
    H = C["cables"]["hawse"]
    y, z = H["y"] - C["grid"]["offset"][1], H["z"]
    S, rake = Ship(), lambda m: M.Mesh(m.V - np.column_stack([1.1 * (m.V[:, 2] - z), 0 * m.V[:, :2]]), m.F)
    side = lambda n, kind, lo, hi: S.add(Timber(n, kind, 5, rake(M.box(lo, hi)), grain=(0, 0, 1)))
    side("plank low", "plank", (33, y - 0.3, 0), (33.1, y + 0.02, 1.2))
    side("plank high", "plank", (33, y + 0.02, 0), (33.1, y + 0.5, 1.2))
    side("wale", "wale", (33, y - 0.7, 0), (33.2, y - 0.3, 1.2))
    side("rib", "top", (32.8, y - 0.7, z - 0.12), (33, y + 0.5, z + 0.12))
    for n in ("plank low", "plank high", "wale"):
        S.join("rib", n, "fay")
    S.join("plank low", "plank high", "butt")
    S.join("plank low", "wale", "butt")
    aft, fore = Hawse(C).build(S, "starboard", 1)
    inner, outer = (S.timbers[f"{k} hawse piece starboard"].mesh for k in ("inner", "outer"))
    assert whole(inner) and whole(outer) and aft < 32.8 and fore > 33.2
    assert joint(S, "inner hawse piece starboard", "outer hawse piece starboard")["kind"] == "butt"
    assert joint(S, "outer hawse piece starboard", "wale")["kind"] == "notch"
    assert outer.bounds[0, 1] < y - 0.3 - 0.6 * H["over"]                        # it goes down over the wale
    for m in (inner, outer):                                 # the way for the cable is open through both
        assert np.hypot(m.V[:, 1] - y, m.V[:, 2] - z).min() > H["bore"] / 2 - 1e-6
    sound(S)


def test_the_castles_seams_stop_where_their_lines_fall_below_the_waists_rail(q):
    P = q["Pk"]
    for x in np.arange(P.x_waist - 4, P.x_waist + 8, 0.25):
        S = P.seams(min(q["L"].xs, key=lambda e: abs(e - x)))
        assert (np.diff(S[np.isfinite(S)]) > 0).all()


def test_the_gates_posts_are_upright_inside_and_a_ports_follow_the_side(C, q):
    P, S, top = Ports(q["L"], q["In"], C), Ship(), lambda x: 8.3
    a = C["gate"]["cell"] + 0.1 - C["grid"]["offset"][0]
    for name, y1 in (("gate", None), ("gun port 9", 7.9)):
        P._port(S, name, "starboard", 1, a, a + 0.8, 7.0, y1, 0.1, a - 0.1, a + 0.9, top)
    inner = lambda n: [S.timbers[n].mesh.V[np.abs(S.timbers[n].mesh.V[:, 1] - y) < 1e-6][:, 2].min() for y in (7.0, 8.296)]
    assert abs(np.subtract(*inner("gate post fore starboard"))) < 1e-6 and np.subtract(*inner("gun port 9 post fore starboard")) > 0.2


def test_a_hole_in_her_side_is_found_and_a_port_is_none():
    def side(*boxes):
        S = Ship()
        for sg, name in ((1, "starboard"), (-1, "port")):
            for i, (x0, x1, y0, y1) in enumerate(boxes):
                z = sorted((3.0 * sg, 3.1 * sg))
                S.add(Timber(f"plank {i} {name}", "plank", 6, M.box((x0, y0, z[0]), (x1, y1, z[1])), (1, 0, 0)))
        return S
    around = (0, 4, 0, 1), (0, 1, 1, 2), (2, 4, 1, 2), (0, 4, 2, 3)
    assert [(n, round(a, 1)) for n, a, _, _ in holes(side(*around))] == [("starboard", 1.0), ("port", 1.0)]
    assert not holes(side(*around, (1, 2, 1, 2)))
    S = side(*around)
    for sg, name in ((1, "starboard"), (-1, "port")):
        z = sorted((2.9 * sg, 3.0 * sg))
        for w, (x0, x1, y0, y1) in (("post aft", (0.9, 1, 1, 3)), ("post fore", (2, 2.1, 1, 3)), ("lintel", (1, 2, 2, 2.1))):
            S.add(Timber(f"gun port 1 {w} {name}", "port frame", 7, M.box((x0, y0, z[0]), (x1, y1, z[1])), (0, 1, 0)))
    assert not holes(S)
