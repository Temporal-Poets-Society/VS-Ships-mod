"""The lateen caravel's hull as built: her planks' ends on a flat stern, the quarterdeck's boards of one width, two flats of one deck each
with its own waterway, the rudder, tiller and whipstaff clear of the counter and the deck
over them, masts without tops or stays held by shrouds, and gun ports that rise with her floor and go through her flat stern."""
import json
import os
import re
import shutil

import numpy as np
import pytest

from shipwright.timber import build, check
from shipwright.timber.data import load
from shipwright.timber.motions import turn
from shipwright.timber.outline import Outline
from shipwright.timber.rig import Rig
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
    for mast, count in (("main", 4), ("mizzen", 3)):
        shrouds = [n for n in S.timbers if re.match(rf"{mast} shroud \d (starboard|port)$", n)]
        head = S.timbers[f"{mast} mast"].mesh.V[:, 1].max()
        assert len(shrouds) == 2 * count and all(joints[frozenset((n, f"{mast} mast"))] == "lashed" for n in shrouds)
        assert all(0.6 < head - S.timbers[n].mesh.V[:, 1].max() < 3.0 for n in shrouds)
        for n in shrouds:                                    # set up inside the side by a tackle, no channel nor chain
            made = {f"{n} ring", f"{n} cleat", f"{n} tackle block 1", f"{n} tackle block 2"}
            assert made <= set(S.timbers) and frozenset((n, f"{n} tackle block 1 strop")) in joints
            assert joints[frozenset((f"{n} tackle", f"{n} cleat"))] == "lashed"
    assert not [n for n, t in S.timbers.items() if t.kind == "channel" or "ratline" in n or " chain " in n]
    r = check.run(S)
    rig = {n for n, t in S.timbers.items() if t.stage in (11, 13)}
    assert not [u for u in r["undeclared"]["list"] if {u["a"], u["b"]} & rig]
    assert not [j for j in r["joints"]["openList"] if {j["a"], j["b"]} & rig]


def test_two_blocks_stay_clear_under_her_sails_and_her_mizzen_yard_hangs_by_its_middle(her):
    S, C = her
    O, R = Outline(load(FOLDER, "outline")), Rig(Outline(load(FOLDER, "outline")), load(FOLDER, "rig"))
    for name, sail in R.P["sails"].items():
        tack = min((S.timbers[f"{name} yard"].mesh.V), key=lambda p: p[1])
        clew = np.array([sail["clew"]["x"], O.floor(sail["clew"]["over"], sail["clew"]["x"] if name == "main" else -13.0) + sail["clew"]["clear"]])
        for x in np.linspace(clew[0], tack[0], 60):          # the foot, a straight line from corner to corner
            y = np.interp(x, [clew[0], tack[0]], [clew[1], tack[1]])
            deck = "quarterdeck" if x < O.span("quarterdeck")[1] else "main"
            assert y - O.floor(deck, max(x, -13.0)) > 2.0, (name, x)
    V = np.vstack([S.timbers[n].mesh.V for n in ("mizzen yard", "mizzen yard upper")])
    mast = S.timbers["mizzen mast"].mesh.V
    y = 0.5 * (V[:, 1].min() + V[:, 1].max())
    foot, head = mast[mast[:, 1] < mast[:, 1].min() + 0.02].mean(0), mast[mast[:, 1] > mast[:, 1].max() - 0.02].mean(0)
    assert abs(0.5 * (V[:, 0].min() + V[:, 0].max()) - np.interp(y, [foot[1], head[1]], [foot[0], head[0]])) < 0.25


def test_her_side_rises_from_the_foremost_port_to_a_stem_that_curves_back(her):
    S, C = her
    top = Outline(load(FOLDER, "outline")).line
    x = np.linspace(4, 12, 9)
    assert abs(top(3.0) - top(4.0)) < 1e-9 and C["ports"]["cells"][-1] + 1 == 4
    assert (np.diff(top(x), 2) > -1e-6).all() and top(12.0) - top(11.0) > 0.3        # ever steeper, no level tip
    for side in ("starboard", "port"):                       # and the planks reach up under it all along
        P = np.vstack([t.mesh.V for n, t in S.timbers.items() if t.kind == "plank" and n.endswith(side)])
        for a in np.arange(4.5, 12.0, 0.5):
            assert P[abs(P[:, 0] - a) < 0.3, 1].max() > top(a) - 0.25
    V = S.timbers["stem"].mesh.V
    fore = lambda y: V[abs(V[:, 1] - y) < 0.2, 0].max()
    assert V[:, 1].max() > top(12.4) + 2.0 and fore(V[:, 1].max()) < fore(V[:, 1].max() - 2.0) - 0.15


def test_only_her_two_bottom_wales(her):
    S, _ = her
    assert len({t.group for t in S.timbers.values() if t.kind == "wale"}) == 2


@pytest.fixture(scope="module")
def ported(tmp_path_factory):
    """She with a fourth port a side, over a step of her floor, and two through her stern: what the builder can do and she has not."""
    d = tmp_path_factory.mktemp("ported") / "caravel-lateen"
    shutil.copytree(FOLDER, d)
    C = json.loads((d / "construction.json").read_text(encoding="utf-8"))
    C["ports"]["cells"].append(6)
    C["ports"]["stern"] = {"x": -12.2, "z": 1.0, "y": [0.25, 1.0], "wide": 0.625}
    T = C["transom"]
    T["counterTimbers"], T["framing"]["sternTimberSided"] = [0.6125, 1.3875], 0.15
    T["whole"]["standing"].update(moulded=0.13, throat=0.05, tip=0.1, across=0.37)
    (d / "construction.json").write_text(json.dumps(C), encoding="utf-8")
    return build.build(str(d), log=lambda *_: None)


def test_she_has_six_ports_in_her_waist(her):
    S, C = her
    assert C["ports"]["cells"] == [-3, 0, 3] and sum(t.kind == "port lid" for t in S.timbers.values()) == 6
    assert not [n for n in S.timbers if n.startswith("stern port")]


def test_ports_stand_as_high_over_a_stepped_floor(ported):
    S, C = ported
    P = C["ports"]
    floor = {6: 4.5}                                         # her main deck steps up at 6
    for i, c in enumerate(P["cells"], 1):
        for side in ("starboard", "port"):
            sill, lintel = (S.timbers[f"gun port {i} {w} {side}"].mesh.bounds for w in ("sill", "lintel"))
            y = floor.get(c, 4.0)
            assert abs(sill[1, 1] - y - P["y"][0]) < 0.005 and abs(lintel[0, 1] - y - P["y"][1]) < 0.005
            assert f"gun port {i} lid {side}" in S.timbers
            for n, t in S.timbers.items():                   # nothing of the side is left in the opening
                b = t.mesh.bounds
                if t.kind in ("top", "futtock") and b[0, 0] > c + 0.1 and b[1, 0] < c + 0.9 and (b[0, 2] > 0) == (side == "starboard"):
                    assert b[1, 1] < sill[1, 1]


def test_two_ports_go_through_a_flat_stern_between_the_counter_timbers(ported):
    S, C = ported
    Q = C["ports"]["stern"]
    joints = {frozenset(k) for k in S.joints}
    for side, sg in (("starboard", 1), ("port", -1)):
        sill, lintel = S.timbers[f"stern port sill {side}"].mesh.bounds, S.timbers[f"stern port lintel {side}"].mesh.bounds
        posts = [n for n in S.timbers if n.startswith("counter timber") and frozenset((n, f"stern port sill {side}")) in joints]
        assert len(posts) == 2 and all(frozenset((n, f"stern port lintel {side}")) in joints for n in posts)
        y = 0.5 * (sill[1, 1] + lintel[0, 1])
        for n, t in S.timbers.items():
            if t.kind != "transom plank":
                continue
            T = t.mesh.V[t.mesh.F]
            a, b, c = (T[:, i][:, 1:] - [y, sg * Q["z"]] for i in range(3))
            s = [p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0] for p, q in ((a, b), (b, c), (c, a))]
            assert not ((s[0] > 1e-9) & (s[1] > 1e-9) & (s[2] > 1e-9)).any(), n              # open right through
    names = {n for n, t in S.timbers.items() if t.kind in ("port frame", "port lid", "transom plank", "stair")}
    r = check.run(S)
    assert not [u for u in r["undeclared"]["list"] if {u["a"], u["b"]} & names]
    assert not [o for o in r["overlaps"]["list"] if o["fail"] and {o["a"], o["b"]} & {n for n in names if "port " in n and "over port" not in n}]


def _yards_swing(S, side):
    """{main shroud: the least swing in degrees, the peak out to `side` (1 starboard), at which her yard touches it}."""
    def ends(n):
        V = S.timbers[n].mesh.V
        return V[V[:, 1] < V[:, 1].min() + 0.02].mean(0), V[V[:, 1] > V[:, 1].max() - 0.3].mean(0)
    (foot, head), hit = ends("main mast"), {}
    up = (head - foot) / np.linalg.norm(head - foot)
    T = np.vstack([S.timbers[n].mesh.V[S.timbers[n].mesh.F] for n in ("main yard", "main yard upper")]) - foot
    V = np.vstack([T[:, i] + k * (T[:, (i + 1) % 3] - T[:, i]) for i in range(3) for k in np.linspace(0, 1, 40)])        # along its edges
    shrouds = {n: ends(n) for n in S.timbers if re.match(r"main shroud \d (starboard|port)$", n)}
    for deg in range(0, 60, 2):
        P = foot + V @ turn(up, side * deg).T
        for n, (a, b) in shrouds.items():
            e = b - a
            k = np.clip((P - a) @ e / (e @ e), 0, 1)
            if np.linalg.norm(P - a - k[:, None] * e, axis=1).min() < 0.1:
                hit.setdefault(n, deg)
    return hit


def test_her_main_yard_swings_out_once_the_lee_shrouds_are_let_go(her):
    S, _ = her
    port, starboard = _yards_swing(S, -1), _yards_swing(S, 1)
    assert min(port.values()) >= 30                          # it hangs on the mast's starboard side: clear with all set up
    aft = {f"main shroud {i} starboard" for i in (2, 3, 4)}
    assert min(d for n, d in starboard.items() if n not in aft) >= 30
    assert min(starboard[n] for n in aft) > 0                # and clear of them all as she lies
