"""The outline's key points on the grid, half-block floors and their staggered steps (the long nao)."""
import os

import numpy as np
import pytest

from shipwright.timber.data import load
from shipwright.timber.outline import Outline
from shipwright.timber.rig import Rig
from shipwright.timber.tops import Top

SHIPS = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships")
DECK = 0.5          # a deck with its beams
WALKER = 0.3        # half a player's width


@pytest.fixture(scope="module", params=["nao-sloped"])
def ship(request):
    return request.param


@pytest.fixture(scope="module")
def O(ship):
    return Outline(load(os.path.join(SHIPS, ship), "outline"))


def test_floors_and_waterline_on_half_blocks(O, ship):
    assert O.decks == {"lower": 4.5, "main": 7.0, "quarterdeck": 9.5, "forecastle": 9.5}
    assert O.wl == 4.375


def test_a_walker_passes_every_step(O):
    poop = [("quarterdeck", "poop")] if "poop" in O.decks else []
    for lo, hi in (("lower", "main"), ("main", "quarterdeck"), ("main", "forecastle"), *poop):
        a, b = O.span(hi)
        a = float(O.stern_x(O.decks[lo])) + 1 if a is None else a
        b = float(O.stem_x(O.decks[lo])) - 1 if b is None else b
        for x in np.arange(a + WALKER, b - WALKER, 0.05):
            ceiling = min(O.floor(hi, x + e) for e in (-WALKER, WALKER)) - DECK
            assert ceiling - max(O.floor(lo, x + e) for e in (-WALKER, WALKER)) >= 2.0 - 1e-9, (lo, hi, x)


def test_no_tall_cabin_under_the_sterncastle(O, ship):
    """2.5 blocks of height at most, but for the block behind the helmsman's lookout."""
    look = (load(os.path.join(SHIPS, ship), "construction").get("lookout") or {"x": 99.0})["x"]
    for lo, hi in (("main", "quarterdeck"), *([("quarterdeck", "poop")] if "poop" in O.decks else [])):
        a, b = O.span(hi)
        x = np.arange(float(O.stern_x(7.0)) + 1 if a is None else a, b, 0.05)
        assert max(O.floor(hi, v) - DECK - O.floor(lo, v) for v in x if not look - 1 <= v <= look) <= 2.5, (lo, hi)


def test_flats_agree_with_the_floor(O):
    for n in O.decks:
        for a, b, y in O.flats(n):
            x = 0.0 if a is None and b is None else b - 0.5 if a is None else a + 0.5 if b is None else (a + b) / 2
            assert O.floor(n, x) == y


def test_key_points_stand_on_the_grid(O):
    """The side's top and the stern's corners: whole blocks along her, half blocks up; and the hull is drawn through them."""
    for x, y, *_ in O.P["grid"]["top"]:
        assert x == int(x) and 2 * y == int(2 * y)
        assert abs(float(O.line(np.array([x]))[0]) - y) < 1e-9
    for x, y in O.P["transom"]["lean"]["grid"]:
        assert abs(float(O.stern_x(y)) - x) < 1e-5          # the foot lies on the post, whose angle is rounded


def test_castle_floors_never_stand_over_the_side(O, ship):
    assert [y for *_, y in O.flats("quarterdeck")] == [11.0, 10.5, 9.5]
    assert [y for *_, y in O.flats("forecastle")] == [9.5, 10.0]
    for n, end in (("quarterdeck", -14.6), ("forecastle", 16)):
        for a, b, y in O.flats(n):
            a, b = end if a is None else a, end if b is None else b
            assert O.line(np.linspace(a, b, 60)).min() >= y - 1e-9, (n, a, b)


def test_the_hold_floor_rises_where_she_narrows(O):
    """`hold`: three blocks wide or on its highest level and one wide, two high or more, on whole blocks, lowest amidships."""
    flats = O.hold_flats()
    assert all(q[0] == p[1] and abs(q[2] - p[2]) == 0.5 for p, q in zip(flats, flats[1:]))
    assert min(y for *_, y in flats) == 1.5                  # over the keelson
    for a, b, y in flats:
        wide = 2 * (O.half_breadth(np.linspace(a, b, 20), np.full(20, y)) - O.P["hold"]["inside"])
        room = O.floor("lower", (a + b) / 2) - DECK - y
        assert wide.min() >= (2.99 if room >= 2.5 else 0.99) and room >= 2.0
    assert flats[-1][1] - flats[0][0] == 24


def test_the_side_is_high_enough_for_every_castle_beam(O, ship):
    """A beam and a step's beam need the planked side up to their tops, or the builder stops."""
    C = load(os.path.join(SHIPS, ship), "construction")
    plank = C["scantlings"]["deckPlank"]
    for name in (n for n in O.decks if O.span(n) != (None, None)):
        flats = O.flats(name)
        for a, b, y in flats:
            a, b = -13.6 if a is None else a, 15.9 if b is None else b
            assert O.sheer(np.linspace(a, b, 100)).min() >= y - plank, (name, a, b)


def test_the_shrouds_clear_the_side_and_the_rails(O, ship):
    """From their channels' outer edge up to the mast (rigging.py), over the covering board and past the castles' handrail."""
    folder = os.path.join(SHIPS, ship)
    C, R = load(folder, "construction"), Rig(O, load(folder, "rig"))
    half = lambda x, y: O.half_breadth(np.atleast_1d(x), np.atleast_1d(y))
    for ch in C["channels"]:
        top = Top(R, ch["name"]).low - R.P["tops"]["shoulder"] - 0.36
        c, r = R.spars[f"{ch['name']} mast"].at(top)
        assert len(ch["chains"]) == {"main": 8, "fore": 5}[ch["name"]]           # her shrouds and the topmast's backstay
        for x in ch["chains"]:
            assert min(abs(x - k) for k in ch["knees"]) > 0.15          # its chain passes between the knees
            a = np.array([x, ch["y"] + ch["thick"], half(x, ch["y"])[0] + ch["width"]])
            d = (c - a) * [1, 0, 1]
            P = a + np.linspace(0, 1, 400)[:, None] * (c - r * d / np.linalg.norm(d) - a)
            line = O.line(P[:, 0])
            side = P[:, 1] < line + 0.03
            assert (P[side, 2] > half(P[side, 0], np.minimum(P[side, 1], line[side])) + 0.03).all(), x
            rail = ~side & (P[:, 1] < line + 0.98) & ((P[:, 0] < -2) | (P[:, 0] > 11))
            assert (P[rail, 2] > half(P[rail, 0], line[rail]) - 0.01).all(), x


def test_every_stair_comes_up_at_an_opening(ship):
    """One stair to a castle, one block wide in one row of blocks, and the rail over it open there (`acrossRails`)."""
    C = load(os.path.join(SHIPS, ship), "construction")
    up = [s for s in C["stairs"] if s["to"] not in ("main", "lower", s["from"])]
    gaps = {(a["on"], a["x"]): a["gaps"] for a in C["acrossRails"]}
    assert len(up) == len({(s["to"], s["x"]) for s in up}) == len(gaps)
    for s in up:
        z = s.get("z", 0)
        assert z == int(z) and gaps[s["to"], s["x"]] == [[z - 0.5, z + 0.5]]


def test_the_helmsman_sees_out(O, ship):
    """Standing close abaft the pole, through the lookout, along the deck before it to the fore mast and up."""
    C = load(os.path.join(SHIPS, ship), "construction")
    L, W = C["lookout"], C["whipstaff"]
    x = W["x"] - 1.0
    eye = O.floor("main", x) + 1.7
    sill, head = O.floor(L["deck"], L["x"] + 0.5) + L["sill"], O.floor(L["deck"], L["x"] - 0.5) - 0.29
    assert head - sill > 0.6
    assert sill < eye < head                                 # level through it
    assert (head - eye) / (L["x"] - x) > 0.15                # nine degrees up at the least
    assert W["top"] < eye                                    # over the pole


def test_the_sloped_top_breaks_where_red_bays_does(O, ship):
    """Vol. III's inboard profile at her width: 10.4 high over the break 7 blocks before her stern top, 11.7 there."""
    for x, y in ((-9, 10.55), (-12, 11.15), (-15, 11.7)):
        assert abs(float(O.line(np.array([x]))[0]) - y) < 0.25, x


def test_her_cross_sections_are_red_bays(O):
    """Half breadths of the published sections B and D (4.67 m abaft and 7.82 before C, itself 0.65 abaft the master) at
    heights over the keel, at her own size; the added middle lies before the master."""
    k = 5.0 / O.s
    for x, pts in ((-5.32, ((0.9, 1.11), (1.5, 1.88), (2.5, 2.68), (3.7, 3.17))),
                   (7.17 + k, ((0.9, 0.59), (1.5, 1.14), (2.5, 1.93), (3.7, 2.48)))):
        for h, half in pts:
            got = float(O.half_breadth(np.array([x * O.s]), np.array([O.under + h * O.s]))[0]) / O.s
            assert abs(got - half) < 0.12, (x, h, got, half)


def test_the_wales_line_lifts_by_above(ship):
    """`sheer.wale.above` raises the wales' line over its deck by that much; without it the line is on the deck's floor."""
    import copy
    from shipwright.timber.outline import construction
    P = load(os.path.join(SHIPS, ship), "outline")
    C0 = load(os.path.join(SHIPS, ship), "construction")
    base = construction(C0, Outline(P))[0]["sheer"]["wale"]["y"]
    Q = copy.deepcopy(P)
    Q["sheer"]["wale"]["above"] = 1.5
    lifted = construction(C0, Outline(Q))[0]["sheer"]["wale"]["y"]
    assert "above" not in P["sheer"]["wale"]
    assert lifted == pytest.approx(base + 1.5 * P["scale"])


def test_a_side_rising_ever_steeper_to_the_stem_is_not_cut_under_its_top():
    from types import SimpleNamespace
    from shipwright.timber import mesh as M
    from shipwright.timber.rails import TopRails
    side = SimpleNamespace(kind="plank", mesh=M.box((8.0, 5.0, 0.0), (12.5, 6.0, 0.1)))
    TopRails._trim(None, SimpleNamespace(timbers={"side": side}), [(11.0, 7.0), (12.5, 8.0)], np.array([[8.0, 6.0], [11.0, 7.0], [12.5, 8.0]]))
    assert np.isclose(side.mesh.volume(), 4.5 * 0.1)


def test_the_bows_cut_spares_planks_aft_of_the_last_run():
    """A level last run cuts the planks reaching past its start at its height, and leaves the higher side aft whole."""
    from types import SimpleNamespace
    from shipwright.timber import mesh as M
    from shipwright.timber.rails import TopRails
    aft = SimpleNamespace(kind="plank", mesh=M.box((-10.0, 7.0, 0.0), (-6.0, 8.5, 0.1)))
    bow = SimpleNamespace(kind="plank", mesh=M.box((11.0, 6.0, 0.0), (13.5, 7.5, 0.1)))
    TopRails._trim(None, SimpleNamespace(timbers={"aft": aft, "bow": bow}), [(12.0, 7.0), (13.0, 7.0)], np.array([[11.0, 6.5], [12.0, 7.0], [13.0, 7.0]]))
    assert aft.mesh.V[:, 1].max() == 8.5
    assert abs(bow.mesh.V[:, 1].max() - 7.0) < 1e-9
