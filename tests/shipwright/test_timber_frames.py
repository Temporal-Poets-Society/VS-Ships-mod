"""Frames whose futtocks overlap (framing.overlap, framing.ribs): where they stand on the block grid, how their timbers follow
each other up the side, and what is hewn in them."""
import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

from shipwright.timber import mesh as M
from shipwright.timber.build import _frames
from shipwright.timber.frames import Frames
from shipwright.timber.outline import Outline, OutlineHull, construction

SHIPS = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships")


@pytest.fixture(params=["nao-sloped"])
def made(request):
    d = [json.load(open(os.path.join(SHIPS, request.param, f + ".json"), encoding="utf-8")) for f in ("construction", "outline")]
    C, XS = construction(d[0], Outline(d[1]))
    return Frames(None, None, None, None, C), C, XS


def test_every_rib_stands_inside_one_block(made):
    """Two frames to a block, each with its overlaps inside its own half of it; the pattern is the same in every block
    on each side of the master frame."""
    F, C, XS = made
    for xc in F.stations:
        a, b = (x - XS for x in F.ends(xc))
        half = np.floor(a * 2)
        assert half / 2 + 0.04 < a + 1e-9 and b - 1e-9 < (half + 1) / 2 - 0.04, (a, b)
        assert np.isclose(b - a, F.sA + F.sB)
    for side in (1, -1):
        at = {tuple(np.round([(x - XS) % 1.0 for x in F.ends(xc)], 6)) for xc in F.stations if (xc - F.master) * side > 0.1}
        assert len(at) == 2


def test_the_first_futtock_lies_on_the_side_away_from_the_master(made):
    F, _, _ = made
    for xc in F.stations:
        floor, futt = (np.mean(F.faces(xc, k)) for k in "AB")
        assert (futt > floor) == (xc >= F.master - 1e-6)


@pytest.mark.parametrize("ship", ["nao-38", "nao-sloped"])
@pytest.mark.parametrize("girth", [6.1, 8.3, 9.9, 11.4, 3.0])
def test_a_frames_timbers_overlap_up_the_side_on_alternate_slabs(ship, girth):
    d = [json.load(open(os.path.join(SHIPS, ship, f + ".json"), encoding="utf-8")) for f in ("construction", "outline")]
    F = Frames(None, None, None, None, construction(d[0], Outline(d[1]))[0])
    q = F.lap
    s = np.linspace(0, girth, 50)
    c = SimpleNamespace(s=s, v=s, centre=True, P=np.stack([0 * s, s, 0 * s], 1))
    F.L = SimpleNamespace(col=lambda x: c)
    out = F._overlapping(F.master, {k: ([c], [(0.2, "backbone")]) for k in "AB"})
    rows = sorted(((0.2 if lo is None else lo, girth if hi is None else hi, k, n) for k in out for n, lo, hi in out[k]))
    assert [r[2] for r in rows] == ["A", "B"] * (len(rows) // 2) + ["A"] * (len(rows) % 2)
    assert rows[0][3] == "floor" and rows[-1][1] == girth and (len(rows) == 1 or rows[-1][3] == "top timber")
    laps = q["laps"] if F.ribs else [q["lap"]] * 9
    for (_, head, _, _), (heel, _, _, _), lap in zip(rows[:-1], rows[1:], laps):
        assert np.isclose(head - heel, lap)
    assert all(hi - lo >= q["topLeast"] - 1e-9 for lo, hi, _, _ in rows)
    assert all(b[0] >= a[1] for a, b in zip(rows[:-2], rows[2:]))          # two on one slab clear of each other
    assert not F.ribs or not any(r[3] == "futtock 4" for r in rows)
    one = F._overlapping(F.master, {"A": ([c], [(0.2, "backbone")])})["A"]         # alone, they butt on each other
    assert all(a[2] == b[1] for a, b in zip(one[:-1], one[1:]))


def test_a_beam_stands_in_the_middle_of_its_block(made):
    _, C, _ = made
    assert C["inner"]["beamSided"] < 0.5


@pytest.fixture(scope="module")
def framed():
    d = [json.load(open(os.path.join(SHIPS, "nao-sloped", f + ".json"), encoding="utf-8")) for f in ("construction", "outline")]
    O = Outline(d[1])
    C = construction(d[0], O)[0]
    return _frames(C, O, OutlineHull(C, O), None)


def section(m, x):
    return m.V[np.abs(m.V[:, 0] - x) < 1e-6]


def test_a_ribs_timbers_are_one_moulding(framed):
    """As deep as the table has it on every timber of the rib, so that what lies on the ribs bears on each."""
    L, D = framed["L"], framed["Fr"].ribs.P["depth"]
    for x in (17.25, 10.25, 25.25):
        c = L.col(x)
        s0, v = np.interp(c.rows["side"], c.v, c.s), lambda g: np.interp(g, c.s, c.v)
        for up, deep in D["foot"][1:]:
            assert np.allclose(np.linalg.norm(c.layer("SI", v(s0 + up)) - c.layer("CS", v(s0 + up))), deep, atol=2e-3)
        for down, deep in D["head"][:2]:
            assert np.allclose(np.linalg.norm(c.layer("SI", v(c.s[-1] - down)) - c.layer("CS", v(c.s[-1] - down))), deep, atol=2e-3)


def test_every_floor_has_its_water_hole(framed):
    F, S, H = framed["Fr"], framed["S"], framed["Fr"].ribs.P["hole"]
    floors = [xc for xc in F.stations if f"frame {xc:.2f} floor" in S.timbers]
    assert len(floors) > 50
    for xc in floors:
        m = S.timbers[f"frame {xc:.2f} floor"].mesh
        assert not any(M.edges_report(m).values())
        if xc == framed["B"].knee.astride:
            continue                                         # the sternpost's knee fills it
        for x in F.faces(xc, "A"):
            V = section(m, x)
            y, n = V[:, 1].min(), 3 if abs(F.ribs.index(xc)) > H["until"][0] else 4
            hole = V[(np.abs(V[:, 2]) <= H["wide"] / 2 + 1e-9) & (V[:, 1] < y + H["high"] + 1e-6)]
            assert np.isclose(np.ptp(hole[:, 1]), H["high"]) and np.isclose(np.ptp(hole[:, 2]), H["wide"])
            assert len(hole) == (n if abs(F.ribs.index(xc)) <= H["until"][1] else 5)


def test_the_midship_ribs_are_dovetailed_and_pinned(framed):
    """Fourteen ribs: the first futtock's tenon fills the mortise in the floor, and two treenails and a nail go through both."""
    F, S, D = framed["Fr"], framed["S"], framed["Fr"].ribs.P["dovetail"]
    pinned = {k: j["pins"] for k, j in S.joints.items() if "pins" in j and "futtock" in k[1]}
    ribs = {k[0].split()[1] for k in pinned}
    assert len(ribs) == 14 and len(pinned) == 28
    for (floor, futtock), pins in pinned.items():
        xc = float(floor.split()[1])
        f, t = S.timbers[floor].mesh, S.timbers[futtock].mesh
        sg, into = -1 if futtock.endswith("port") else 1, xc + np.sign(np.mean(F.faces(xc, "A")) - xc) * D["deep"]
        assert not any(M.edges_report(f).values()) and not any(M.edges_report(t).values())
        a = section(t, into)
        b = section(f, into)
        key = lambda V: {tuple(p) for p in np.round(V, 5)}
        assert len(key(a) & key(b[b[:, 2] * sg > 0])) >= 4               # the dovetail's corners
        z = np.abs(a[:, 2])
        assert D["wide"][1] < np.ptp(z) < D["wide"][0] + 0.15
        assert [p[0] for p in pins] == ["treenail", "treenail", "nail"]
        for _, p, q, d in pins:
            assert np.allclose(sorted((p[0], q[0])), F.ends(xc)) and d < 0.05


def test_the_after_floors_are_tall_forks(framed):
    """From the 15th rib abaft the master: the throat level, as high over the foot as a grown crotch allows, and each higher up than the
    one before it."""
    F, L, S, was = framed["Fr"], framed["L"], framed["S"], 0
    for xc in sorted((x for x in F.stations if F.ribs.fork(F.ribs.index(x)) and f"frame {x:.2f} floor" in S.timbers), reverse=True):
        m, tops = S.timbers[f"frame {xc:.2f} floor"].mesh, []
        for x in F.faces(xc, "A"):
            V = section(m, x)
            tops.append(V[np.abs(V[:, 2]) < 1e-6, 1].max())
        high = tops[0] - section(m, xc)[:, 1].min()
        assert np.isclose(*tops) and tops[0] > was and high >= 0.45
        was = tops[0]


def test_the_bows_last_floors_are_forks_on_the_stem(framed):
    """One closed piece, the same on both sides, standing on the stem's inner face across its whole breadth, its outside on the
    moulded surface; a throat up a steep stem is level."""
    q = framed
    F, L, S = q["Fr"], q["L"], q["S"]
    forks = [xc for xc in F.stations if xc > F.flat[1] and f"frame {xc:.2f} floor" in S.timbers]
    assert forks == [xc for xc in F.stations if F.flat[1] < xc < L.floor_spans[0][1]] and L.floor_spans[0][1] > F.stations[-2]
    stem = S.timbers["stem"].mesh.V
    for xc in forks[-2:]:
        n = f"frame {xc:.2f} floor"
        m, (a, b) = S.timbers[n].mesh, F.faces(xc, "A")
        assert not any(M.edges_report(m).values()) and len(M.components(m)) == 1
        key = lambda V: sorted(map(tuple, np.round(V, 6) + 0.0))
        assert key(m.V) == key(m.V * [1, 1, -1])
        assert S.joints[tuple(sorted((n, "stem")))]["kind"] == "fay"
        for x in (a, b):
            c, V = L.col(x), m.V[np.abs(m.V[:, 0] - x) < 1e-6]
            foot = c.layer("SI", c.rows["side"])[0, 1]
            assert np.isclose(V[:, 1].min(), foot) and np.isclose(np.ptp(V[np.isclose(V[:, 1], foot), 2]), 2 * q["B"].w2)
            assert np.isclose(stem[np.abs(stem[:, 0] - x) < 1e-6, 1].max(), foot)
            out = V[V[:, 2] > np.interp(V[:, 1], c.P[:, 1], c.P[:, 2]) - 1e-3]
            assert np.allclose(out[:, 2], np.interp(out[:, 1], c.P[:, 1], c.P[:, 2]), atol=1e-3) and np.ptp(out[:, 1]) > 1
        throat = [V[np.abs(V[:, 2]) < 1e-6, 1].max() for V in (m.V[np.abs(m.V[:, 0] - x) < 1e-6] for x in (a, b))]
        assert np.isclose(*throat)
