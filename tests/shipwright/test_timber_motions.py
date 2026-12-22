"""What moves (motions.py), how she sails (performance.py) and the viewer's files (export.py)."""
import json
import os

import numpy as np
import pytest

from shipwright.timber import export, finish, gear, stowed
from shipwright.timber import mesh as M
from shipwright.timber import performance
from shipwright.timber.backbone import Backbone
from shipwright.timber.motions import Motion, matrix, quaternion, turn
from shipwright.timber.outline import Outline
from shipwright.timber.parts import Ship, Timber
from shipwright.timber.rig import Rig


def _box(lo, hi):
    return M.box(np.array(lo, float), np.array(hi, float))


def _ship():
    S = Ship()
    for side, z in (("port", -2.0), ("starboard", 2.0)):
        S.add(Timber(f"post {side}", "rail", 1, _box((0, 0, z - 0.1), (0.2, 1, z + 0.1)), (0, 1, 0)))
    S.add(Timber("arm", "spar", 1, _box((0, 2, 0), (3, 2.2, 0.2)), (1, 0, 0)))
    return S


def test_a_stiff_timber_is_kept_as_a_turn_about_its_pivot():
    S = _ship()
    V, p = S.timbers["arm"].mesh.V, np.array([0.0, 2.0, 0.0])
    swing = lambda a: {"arm": (V - p) @ turn((0, 1, 0), a).T + p}
    m = Motion("swing", "Swing", range(0, 361, 60), 0).record(S, swing, {"arm": p})
    assert not m.morph and np.allclose(m.rigid["arm"][:, :3], 0, atol=1e-9)
    for a in (60, 180, 300):
        assert np.allclose(m.at(S, a)["arm"], swing(a)["arm"], atol=1e-6)
    far = m.at(S, 30)["arm"]                                                 # between two values it still keeps its length
    assert np.allclose(np.linalg.norm(far - p, axis=1), np.linalg.norm(V - p, axis=1), atol=1e-6)


def test_a_bending_timber_is_kept_point_by_point():
    S = _ship()
    V = S.timbers["arm"].mesh.V
    bend = lambda a: {"arm": V + np.outer(V[:, 0] ** 2, [0, 0, a])}
    m = Motion("bend", "Bend", (0, 0.1, 0.2), 0).record(S, bend)
    assert not m.rigid and np.allclose(m.at(S, 0.15)["arm"], bend(0.15)["arm"])


def test_a_quaternion_gives_its_turn_back():
    for axis, a in (((0, 1, 0), 180), ((1, 2, 3), 77), ((0, 0, 1), -135), ((1, 0, 0), 0)):
        R = turn(axis, a)
        assert np.allclose(matrix(quaternion(R)), R, atol=1e-9)


def test_timbers_of_one_shape_share_it_on_both_sides():
    wedge = _box((0, 0, 1), (1, 0.2, 1.3))
    wedge.V[wedge.V[:, 2] > 1.2] += [0.3, 0, 0]
    shapes = export.Shapes()
    here, there = shapes.place(wedge), shapes.place(M.Mesh(wedge.V + [5, 1, 0], wedge.F))
    k, lo, other = shapes.place(M.mirrored(wedge))
    assert here[0] == there[0] == k == 0 and len(shapes.rows) == 1
    assert not here[2] and not there[2] and other
    assert np.allclose(lo, M.mirrored(wedge).V.min(0))


def test_the_best_trim_drives_her_forward_and_never_past_the_brace():
    for cut in (None, "lateen"):
        for a in (60, 90, 135, 180):
            brace = performance.best(cut, a, 50.0)[0]
            assert 0 <= brace <= 50.0, (cut, a)
    cl, _ = performance.coefficients("square", 47)
    assert np.isclose(cl, 1.3 * performance.AMONG)


def test_a_lateen_lifts_as_in_the_wind_tunnel():
    """AYRS 111, fig. 23, headings 25 to 40: (lift, drag) of the two lateens tacked to the bow, the steeper yard first."""
    a = np.linspace(0, 28, 200)
    cl, cd = performance.coefficients("lateen", a)
    for (l1, d1), (l2, d2) in (((0.89, 0.23), (1.00, 0.27)), ((1.22, 0.28), (1.26, 0.37)), ((1.48, 0.36), (1.48, 0.50))):
        assert d1 - 0.01 <= np.interp((l1 + l2) / 2, cl, cd) <= d2 + 0.01
    assert 1.5 < cl.max() < 1.64


@pytest.fixture(scope="module")
def nao():
    """Her Sailing from the outline and the rig alone, without her ropes."""
    f = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "nao-sloped")
    q = {n: json.load(open(os.path.join(f, n + ".json"), encoding="utf-8")) for n in ("outline", "rig", "construction")}
    R = Rig(Outline(q["outline"]), q["rig"], under=Backbone.underside(q["construction"]))
    return performance.Sailing(R, {n: 35 if s.get("cut") == "lateen" else 60 for n, s in q["rig"]["sails"].items()}, hull=q["rig"].get("hull"))


def test_she_sails_to_windward_as_measured_ships_do(nao):
    rows = {a: nao.course(8, a) for a in (50, 55, 60, 65, 70, 80)}
    v = [rows[a]["speed"] for a in sorted(rows)]
    assert v == sorted(v) and v[0] > 0                                       # her speed falls off gradually, it does not stop
    best = max(nao.made(rows), key=lambda q: q[1] * np.cos(np.radians(q[0])))
    assert 66 <= best[0] <= 76 and 0.25 <= best[1] / 8 <= 0.35               # Naniwa-maru: 70 degrees at 0.30 of the wind
    u, lw = rows[65]["speed"], np.radians(rows[65]["leeway"])
    side, along = nao.side(u, lw), nao.drag(u) + nao.drift(u, lw)
    assert 2.3 <= side / (along + side * np.tan(lw)) <= 4.2


def test_the_games_curve_starts_at_the_closest_course_she_makes_good(nao):
    G = nao.game({10: {a: nao.course(10, a) for a in performance.ANGLES}})
    for wind in (4, 15):                                                     # the game's law of wind and speed, held against her own
        own = max(v for _, v in nao.made({a: nao.course(wind, a) for a in (110, 120, 135)}))
        assert abs(G["topSpeed"] * np.tanh(wind / performance.FULL_WIND) / own - 1) < 0.12
    at, share = np.array(G["Polar"]).T
    assert (np.diff(at) > 0).all() and at[-1] == 180 and share.max() == 1 and share[at <= G["NoGo"]].max() == 0
    assert 55 < G["NoGo"] < 72 and share[2] < 0.6


def test_less_sail_is_slower_and_points_less_high(nao):
    steps = nao.steps()
    assert [s["sails"] for s in steps] == [["fore", "mizzen"], ["fore", "mizzen", "main"]]
    full = {w: nao.course(w, 90, 0.0, tuple(nao.R.sails))["speed"] for w in (4, 10)}
    for w in full:
        assert 0.4 * full[w] < steps[0]["beam"][w] < steps[1]["beam"][w] < full[w]
    assert 85 > steps[0]["NoGo"] + performance.LUFF > steps[1]["NoGo"] + performance.LUFF          # she still works to windward under both
    for s in steps:
        for w, own in s["beam"].items():                                     # the game's law, held against her own speed across the wind
            assert abs(s["topSpeed"] * np.interp(90, *np.array(s["Polar"]).T) * np.tanh(w / s["FullWind"]) / own - 1) < 0.1


def test_a_rolled_sail_takes_its_sheet_up_and_leaves_its_belay():
    S = Ship()
    along = np.linspace(-5, 5, 11)
    S.add(Timber("main yard", "yard", 11, gear.rope(np.stack([0 * along, 0 * along + 10, along], 1), 0.15, 12), (0, 0, 1)))
    y, z = np.meshgrid(np.linspace(9.7, 2, 12), np.linspace(-4.5, 4.5, 14), indexing="ij")
    cloth = np.stack([0.2 + 0 * y.ravel(), y.ravel(), z.ravel()], 1)
    S.add(Timber("main sail", "sail", 16, M.Mesh(cloth, np.array([[0, 1, 14]])), (0, 1, 0)))
    S.add(Timber("main sheet port", "rope", 15, gear.rope(np.linspace([0.2, 2, -4.5], [-6, 0, -3], 9), 0.03), (1, 0, 0)))
    P = {n: t.mesh.V for n, t in S.timbers.items()}
    share = np.linspace(1, 0, 9).repeat(stowed.N)[:, None]
    swing = lambda a: {n: V @ turn((0, 1, 0), a).T if n != "main sheet port" else V + share * (V @ turn((0, 1, 0), a).T - V) for n, V in P.items()}
    S.motions.append(Motion("wind", "Wind", range(0, 61, 15), 0).record(S, swing))
    S.sailing = {"sails": {"main": {"cut": "square"}}}
    (s,) = stowed.stow(S)
    assert s.gone == ["main sail"] and s.ties
    for a in (0, 30, 60):
        up, set_ = s.at(a), S.motions[0].at(S, a)["main sheet port"]
        rope = up["main sheet port"]
        assert np.allclose(rope[-stowed.N:], set_[-stowed.N:], atol=1e-6)                     # belayed where it was
        assert np.linalg.norm(rope[:stowed.N].mean(0) - up["main bundle"], axis=1).min() < 0.4      # its other end at the bundle
        assert up["main bundle"][:, 1].min() > 8.5


def test_a_planks_paint_is_tar_outside_and_thin_inside_below_the_main_deck():
    box = _box((0, 0, 0), (1, 0.2, 0.1))
    of = lambda kind, name="x", **more: finish.paint(Timber(name, kind, 6, box, (1, 0, 0), **more), 7.0)
    assert of("plank") == {"c": finish.OAK, "out": finish.PINE, "low": finish.THIN}
    assert of("wale")["out"] == finish.BLACK and of("keel")["all"] and "out" not in of("futtock")
    assert of("head", "beakhead plank 1 port") == {"c": finish.OAK, "out": finish.PINE} and "out" not in of("head", "beakhead rail 1 port")
    assert of("head", "beakhead beam 1 port")["to"] == (0, 0, 1) and "to" not in of("head", "beakhead plank 1 port")
    for t, to in ((of("port lid"), (0, 1, 0)), (of("gate", "gate board 1 port"), (1, 0, 0)), (of("transom", "helm port lintel"), (-1, 0, 0))):
        assert t == {"c": finish.OAK, "out": finish.PINE, "to": to}
    assert of("gate", "gate step 1 port")["all"]
    assert of("knee", "main channel bracket 1 port") == {"c": finish.TIMBER, "out": finish.THICK, "all": 1}
    assert of("rail") == {"c": finish.TIMBER} and of("plank", material="iron") == {"c": finish.OF["iron"]}
