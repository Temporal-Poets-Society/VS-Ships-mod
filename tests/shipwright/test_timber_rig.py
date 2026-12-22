"""The rig (SH-0042): masts in whole cells, clear decks under the sails, the sails balanced on the hull; and the wales
level with the main deck through the waist."""
import json
import os

import numpy as np
import pytest

from shipwright.timber import check
from shipwright.timber import mesh as M
from shipwright.timber.data import load
from shipwright.timber.outline import Outline, OutlineHull, construction
from shipwright.timber.parts import Ship
from shipwright.timber.rig import Rig, Spar
from shipwright.timber.spars import Spars
from shipwright.timber.steering import turned
from shipwright.timber.tops import Top, Tops

SHIPS = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships")
PLAIN = os.path.join(os.path.dirname(__file__), "data", "plain-ship")     # floors three blocks apart, castles by their shares of her length


def _json(ship, name):
    with open(os.path.join(PLAIN if ship == "plain" else os.path.join(SHIPS, ship), name), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module", params=["plain", "nao-38"])
def ship(request):
    O = Outline(_json(request.param, "outline.json"))
    return O, Rig(O, _json(request.param, "rig.json")), request.param


def test_every_mast_keeps_to_one_whole_cell_at_every_deck(ship):
    O, R, _ = ship
    seen = {m: 0 for m in (*R.masts, "bowsprit")}
    for deck, ops in R.openings().items():
        for o in ops:
            S = R.spars[o["spar"]]
            c, r = S.at(O.decks[deck])
            r /= S.dir[1]                                                # the bowsprit's slanting section
            assert o["cell"] <= c[0] - r and (c[0] + r <= o["cell"] + 1 or o["spar"] == "bowsprit"), (deck, o)
            assert c[2] == 0
            seen[o["spar"].split()[0]] += 1
    # the mizzen stands on the quarterdeck, over the tiller: it passes the poop alone
    assert seen == {"main": len(O.decks) - 3, "fore": len(O.decks) - 2, "mizzen": 1, "bowsprit": 1}


def test_the_sails_clear_the_decks_and_balance(ship):
    O, R, _ = ship
    assert R.sails["main"]["foot"] - O.decks["main"] > 2.5               # room to walk under the main course
    assert R.sails["fore"]["foot"] - O.decks["forecastle"] > 2.5
    assert R.sails["mizzen"]["foot"] - O.decks["poop"] >= 2.0
    assert R.spars["main topmast"].a[1] > R.spars["main yard"].a[1]
    b = R.balance()
    assert 0.10 < b["lead"] < 0.14                                       # the FNV's Santa Maria, reckoned alike: 0.129


def test_no_wale_stands_above_the_main_deck_and_they_run_level_through_the_waist(ship):
    O, _, name = ship
    C, XS = construction(_json(name, "construction.json"), O)
    H = OutlineHull(C, O)
    x = np.linspace(O.castle_x["quarterdeck"], O.castle_x["forecastle"] - 0.5, 20)
    assert np.allclose(H.y_wale(x + XS) + O.under, O.decks["main"])


def test_a_spar_with_a_tenon_is_closed_however_it_leans():
    class _I:
        L = F = None
        bed = 0.003

    class _R:
        P = {"tenon": 0.12}
    s = Spars(_R, _I, None, {"grid": {"offset": [0, 0, 0]}})
    sh = Ship()
    for i, b in enumerate(((0, 10, 0), (0.7, 10, 0), (-0.7, 10, 0), (9, 8, 0))):
        s._spar(sh, f"spar {i}", Spar((0, 0, 0), b, [(0, 0.3), (1, 0.2)], "mast"), (0.3, 0.2, 0.12))
        m = sh.timbers[f"spar {i}"].mesh
        assert not any(M.edges_report(m).values()) and m.volume() > 0
        assert np.isclose(m.bounds[0, 1], -0.12)


def test_the_bowsprits_heel_is_held_under_the_forecastle_clear_of_the_foremast(ship):
    O, R, _ = ship
    S, b = R.spars["bowsprit"], R.P["bowsprit"]["bitts"]
    floor, over = O.decks[b["on"]], O.decks["forecastle"] - 0.29                  # boards and beam
    assert floor + 1.5 < S.a[1] and S.a[1] + S.r[0] / S.dir[0] < over
    c, r = R.spars["fore mast"].at(S.a[1])
    assert S.a[0] - b["cross"] > c[0] + r + 0.05


def test_the_tiller_swings_by_the_helm_port_under_the_quarterdeck(ship):
    O, R, name = ship
    C, XS = construction(_json(name, "construction.json"), O)
    P, Q = C["rudder"], C["rudder"]["tiller"]
    T = C["transom"]
    low = T["yugo"]["bottom"] + T["yugo"]["height"] + Q["over"] + O.under
    main, qd = O.decks["main"], O.decks["quarterdeck"]
    assert main + 0.5 < low and low + Q["deep"] < qd - 0.29
    assert all(R.steps[m] >= qd for m in ("mizzen",))                    # no mast in its way
    # 30 degrees each way (Red Bay 24M: 30 to 31), its end inside the frames
    end = float(O.post_x(low)) + Q["length"]
    side = (Q["length"] + T["plank"] + P["post"] + P["gap"]) * np.sin(np.radians(30))
    assert float(O.half_breadth(np.array([end]), np.array([low]))[0]) - 0.3 > side


def test_a_rope_band_is_closed():
    a = np.arange(8) * np.pi / 4
    loop = lambda x, r: np.stack([np.full(8, x), r * np.cos(a), r * np.sin(a)], 1)
    m = M.band([loop(x, 1.0) for x in (0, 1, 2)], [loop(x, 1.2) for x in (0, 1, 2)])
    assert not any(M.edges_report(m).values())
    assert np.isclose(m.volume(), 2 * 0.44 * 2 * np.sqrt(2))


def test_the_tops_stand_on_a_grid_level_under_the_masthead_and_over_the_yard(ship):
    O, R, _ = ship
    for name in ("main", "fore"):
        T = Top(R, name)
        assert T.floor == int(T.floor)
        assert T.floor + 0.5 < T.mast.b[1]
        y = R.spars[f"{name} yard"]
        assert y.a[1] + y.r.max() < T.low - T.P["shoulder"]
        assert T.x - T.x0 - T.mast.at(T.floor)[1] >= T.P["climb"] - 0.02 and 2 * T.half > 0.58      # a player is 0.6 wide
    assert R.sails["main topsail"]["foot"] > Top(R, "main").floor + R.P["tops"]["high"]


def test_every_joint_of_a_top_meets():
    folder = os.path.join(SHIPS, "nao-sloped")
    R = Rig(Outline(load(folder, "outline")), load(folder, "rig"))
    S = Ship()
    sp = Spars.__new__(Spars)
    sp.o, sp.bed, sp.tenon = np.zeros(3), 0.005, R.P["tenon"]
    sp.R = R
    for n in ("main mast", "fore mast"):
        sp._spar(S, n, R.spars[n])
    sp._topmast(S, "main")
    Tops(R, np.zeros(3), 0.005).build(S)
    r = check.run(S, h=0.01)
    assert not r["closure"]["list"] and not r["joints"]["openList"] and not r["undeclared"]["list"]
    assert not [o for o in r["overlaps"]["list"] if o["fail"]]


def test_the_tillers_end_sinks_as_it_swings_on_a_leaning_axis():
    k = np.tan(np.radians(20))
    helm = {"at": [0, 0, 0], "axis": np.array([-k, 1, 0]) / np.hypot(k, 1)}
    tip = np.array([[4.0, 5.0, 0.0]])
    a, b = turned(tip, helm, 30)[0], turned(tip, helm, -30)[0]
    assert np.isclose(a[1], b[1]) and np.isclose(a[2], -b[2])
    assert 0.1 < 5.0 - a[1] < 0.3
    assert np.isclose(np.linalg.norm(a), np.linalg.norm(tip))
