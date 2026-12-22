"""A rope made fast begins on what holds it, and `holding` sees one that hangs in the air."""
import numpy as np
import pytest
from shipwright.timber import gear as G
from shipwright.timber import mesh as M
from shipwright.timber.fastenings import Cleat, Hitch, Ring, eyebolt
from shipwright.timber.holding import TOUCH, distance, loose
from shipwright.timber.parts import Ship, Timber

UP, R = (0, 1, 0), 0.015


def _spar(r=0.2):
    return M.loft([np.column_stack([r * np.cos(a), np.full(16, y), r * np.sin(a)]) for a in [-np.arange(16) * np.pi / 8] for y in (-1.0, 1.0)])


@pytest.mark.parametrize("pull", [(1, 0, 0), (0.3, -2, 1), (0, 1, 0.01)])
def test_a_hitch_lies_on_its_spar_and_the_rope_begins_in_it(pull):
    turns, start = Hitch("spar", (0, 0, 0), UP, 0.2).take(np.array(pull, float), R)
    assert turns.volume() > 0
    assert distance(turns, _spar())[0] < TOUCH
    assert distance(turns, G.rope([start, start + 0.5 * np.array(pull, float)], R))[0] < TOUCH


def test_a_rope_goes_through_its_eyebolt():
    ring, iron = eyebolt("ring", G.Place((0, 0, 0), (1, 0, 0), UP), R)
    loop, start = ring.take(np.array([1.0, 2.0, 0.5]), R)
    assert isinstance(ring, Ring) and distance(loop, iron)[0] < TOUCH
    assert distance(loop, G.rope([start, start + [0.5, 1.0, 0.25]], R))[0] < TOUCH


def test_a_rope_is_belayed_on_its_cleat():
    at = G.Place((0, 0, 0), (1, 0, 0), UP)
    way, eight = Cleat.belay(at, R)
    assert distance(eight, Cleat.mesh(at))[0] < TOUCH and distance(G.rope(way, R), eight)[0] < TOUCH


def test_holding_finds_what_hangs_in_the_air():
    assert distance(M.box((0, 0, 0), (1, 1, 1)), M.box((0, 1.05, 0), (1, 2, 1)))[0] == pytest.approx(0.05)
    ship = Ship()
    for n, y, stage in (("deck", 0.0, 1), ("post", 1.0, 11), ("block", 2.03, 15)):
        ship.add(Timber(n, "rail", stage, M.box((0, y, 0), (1, y + 1, 1)), grain=UP))
    ship.join("post", "deck", "fay")
    ship.join("block", "post", "lashed", gap=0.004)
    off, free = loose(ship)
    assert list(off) == [("block", "post")] and free == ["block"]
