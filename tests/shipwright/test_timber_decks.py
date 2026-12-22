"""The decks of a plain ship and the great nao (SH-0042): flat on whole or half blocks, three blocks apart."""
import json
import os

import numpy as np
import pytest

from shipwright.timber.outline import Outline

SHIPS = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships")
PLAIN = os.path.join(os.path.dirname(__file__), "data", "plain-ship")     # floors three blocks apart, castles by their shares of her length


@pytest.fixture(scope="module", params=["plain", "nao-38"])
def nao(request):
    with open(os.path.join(PLAIN if request.param == "plain" else os.path.join(SHIPS, request.param), "outline.json"), encoding="utf-8") as f:
        return Outline(json.load(f))


def _level(flats, x):
    return next((y for a, b, y in flats if (a is None or x > a) and (b is None or x < b)), None)


def test_decks_step_by_half_blocks_on_cell_borders(nao):
    for name in nao.decks:
        flats = nao.flats(name)
        for (_, b, y0), (a, _, y1) in zip(flats[:-1], flats[1:]):
            assert a == b == round(a) and abs(y1 - y0) == 0.5
        assert all(y * 2 == round(y * 2) for _, _, y in flats)


def test_a_deck_is_three_blocks_over_the_one_below_everywhere(nao):
    main, pairs = nao.flats("main"), 0
    qd = nao.flats("quarterdeck")
    under = [(nao.flats("lower"), main)] if "lower" in nao.decks else []
    for x in np.arange(-11.5, 14.0):
        for lower, upper in (*under, (main, qd), (main, nao.flats("forecastle")), (qd, nao.flats("poop"))):
            y0, y1 = _level(lower, x), _level(upper, x)
            if y0 is not None and y1 is not None:
                assert y1 - y0 == 3.0
                pairs += 1
    assert pairs > 15


def test_the_solid_side_stands_over_every_floor_with_no_steps(nao):
    stern, bow = (float(f(nao.decks[d])) for f, d in ((nao.stern_x, "poop"), (nao.stem_x, "forecastle")))
    x = np.arange(stern, bow, 0.05)
    y = np.array([float(nao.sheer(v)) for v in x])
    for name in ("quarterdeck", "poop", "forecastle"):
        for v in np.arange(np.ceil(stern) + 0.5, bow):
            f = _level(nao.flats(name), v)
            if f is not None and not (name == "quarterdeck" and v < nao.castle_x["poop"]) and 0.75 < abs(v - nao.castle_x["forecastle"]):
                assert float(nao.sheer(v)) - f > 0.8, (name, v)
    aft = x < nao.castle_x["quarterdeck"] + 1.0
    assert np.all(np.diff(y[aft]) <= 1e-9)                                  # falling all the way to the waist
    assert np.abs(np.diff(y)).max() < 0.25                              # a slab's step is 0.5


def test_she_keeps_her_full_section_from_the_master_to_the_forecastle(nao):
    top, end = nao.P["fullness"]["middle"]["fore"][-1]
    x = np.linspace(0.0, end * nao.s, 30)
    for y in np.linspace(0.0, 1.0, 3) + nao.under + top * nao.s:
        h = nao.half_breadth(x, np.full_like(x, y))
        assert np.ptp(h) < 0.05


def test_the_great_nao_has_one_more_full_deck_and_keeps_the_castles_heights():
    a, b = (Outline(json.load(open(os.path.join(n, "outline.json"), encoding="utf-8"))) for n in (PLAIN, os.path.join(SHIPS, "nao-38")))
    assert b.decks["lower"] == a.decks["main"]
    assert all(b.decks[k] == y + 3 for k, y in a.decks.items())
