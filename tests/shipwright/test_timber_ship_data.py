"""Which decks, masts and sails a ship has is her own data: a plain ship's files with castles and masts taken off or added."""
import copy
import json
import os

import numpy as np
import pytest

from shipwright.timber.outline import Outline, OutlineHull, construction
from shipwright.timber.rig import Rig

PLAIN = os.path.join(os.path.dirname(__file__), "data", "plain-ship")     # floors three blocks apart, castles by their shares of her length


def _json(name):
    with open(os.path.join(PLAIN, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def small():
    """A quarterdeck alone, two masts, no bowsprit, as a caravel: (outline, rig)."""
    P, R = _json("outline"), _json("rig")
    for n in ("forecastle", "poop"):
        del P["decks"][n]
    P["sheer"]["bow"] = {"rise": 1.0, "from": 5.0, "ease": "quadratic-in"}
    P["grid"]["rise"]["beyond"] = []
    del R["masts"]["fore"], R["bowsprit"]
    R["sails"] = {"mizzen": {**R["sails"]["mizzen"], "over": "quarterdeck"}}
    return P, R


def test_a_ship_without_fore_castle_or_poop(small):
    P, R = small
    O = Outline(P)
    assert O.decks == {"main": 4, "quarterdeck": 7} and (O.at_stern, O.at_bow) == ("quarterdeck", "main")
    qd = O.castle_x["quarterdeck"]
    assert O.span("quarterdeck") == (None, qd) and O.span("main") == (None, None)
    waist = O.rails["main"]
    assert O.waist == (qd, 5.0 * O.s)
    y = O.sheer(np.linspace(qd + 1.2 * O.s, 5.0 * O.s, 20))
    assert np.allclose(y, waist)
    assert np.isclose(O.sheer(np.array([O.stem_x(waist + 1.0)]))[0], waist + 1.0)
    assert O.sheer(np.array([float(O.post_x(O.top))]))[0] == O.rails["quarterdeck"]
    assert list(O.strake_lines()) == ["quarterdeck", "main"]
    C, XS = construction(_json("construction"), O)
    assert C["grid"]["decks"] == {"main": [None, None], "quarterdeck": [None, qd]}
    H = OutlineHull(C, O)
    assert np.isclose(float(H.sheer(np.array([XS + 3.0]))[0]) + O.under, waist)


def test_a_ship_has_the_masts_and_sails_she_lists(small):
    P, R = small
    r = Rig(Outline(P), R)
    assert r.masts == ["main", "mizzen"]
    assert set(r.spars) == {"main mast", "main topmast", "mizzen mast", "mizzen yard"}
    assert r.yards == {"mizzen yard": "mizzen mast"} and list(r.sails) == ["mizzen"]
    assert r.openings() == {"main": [{"spar": "main mast", "cell": 2}]}


def test_a_second_fore_castle_and_a_second_lower_deck():
    P = _json("outline")
    P["section"]["deckHeight"] += 5.5
    P["decks"].update({"lower": {"under": "main"}, "orlop": {"under": "lower"},
                       "upper forecastle": {"over": "forecastle", "from": 0.9, "rail": 1.0, "ramp": 0.8}})
    O = Outline(P)
    d = O.decks
    assert d["main"] - d["lower"] == d["lower"] - d["orlop"] == d["upper forecastle"] - d["forecastle"] == 3
    assert O.fore == ["forecastle", "upper forecastle"] and O.aft == ["poop", "quarterdeck"]
    x = np.linspace(O.castle_x["forecastle"], O.stem_x(O.bow), 60)
    assert (np.diff(O.sheer(x)) >= -1e-9).all()                              # rising step by step to the stem
    assert np.isclose(O.sheer(np.array([O.castle_x["upper forecastle"]]))[0], O.rails["upper forecastle"])
    assert list(O.strake_lines()) == ["poop", "quarterdeck", "main", "forecastle", "upper forecastle"]
    assert O.span("orlop") == (None, None)


def test_a_fore_topmast_is_data():
    R = _json("rig")
    R["masts"]["fore"]["topmast"] = copy.deepcopy(R["masts"]["main"]["topmast"])
    R["masts"]["fore"]["topmast"]["truck"] = 2.6
    r = Rig(Outline(_json("outline")), R)
    assert r.spars["fore topmast"].a[1] < r.spars["fore mast"].b[1] < r.spars["fore topmast"].b[1]
