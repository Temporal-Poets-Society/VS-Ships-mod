"""The planking's seams (SH-0042): laid one against another as boards that hardly bend edgewise, on any hull."""
import json
import os

import numpy as np

from shipwright.timber import lining
from shipwright.timber.outline import Outline, OutlineHull, construction

NAO = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "nao-sloped")


def _spindle(x, length=20.0, beam=3.0, depth=3.0):
    """A hull that is no ship of ours: round sections whose size follows an ellipse along her."""
    k = np.sqrt(max(1.0 - (2 * x / length) ** 2, 0.0))
    a = np.linspace(0.0, np.pi / 2, 200)
    return np.stack([np.full(200, x), depth * (1 - k * np.cos(a)), beam * k * np.sin(a)], 1)


def _lay(section, xs, y_ref, keel, n, width, edge_set):
    y = lining.wale(section, xs, y_ref, 0.5 * edge_set, 0.3)
    S = lining.Sections(section, xs, y, 1.3 * np.pi)
    return S, *lining.line_off(S, keel, n, width, edge_set)


def test_a_cylinder_is_planked_in_straight_even_strakes():
    xs = np.linspace(-6, 6, 81)
    w = 0.5 * np.pi * 3 / 15
    mid = lambda x: _spindle(0.0) * [0, 1, 1] + [x, 0, 0]
    S, G, rep = _lay(mid, xs, np.full(81, 2.99), (-5.0, 5.0), 15, w, 0.02)
    assert len(rep) == 14
    for k, g in enumerate(G):
        assert np.nanmax(np.abs(g - k * w)) < 0.02
    assert max(r["edgeSet"] for r in rep) < 1e-3


def test_a_spindle_s_strakes_end_where_the_hull_does_and_bend_little_edgewise():
    xs = np.linspace(-9.4, 9.4, 126)
    S, G, rep = _lay(_spindle, xs, np.full(126, 2.95), (-5.0, 5.0), 15, 0.314, 0.02)
    ends = [r["x"][1] for r in rep]
    assert all(b <= a + 0.16 for a, b in zip(ends, ends[1:]))            # each ends no further out than the last
    assert min(r["width"][0] for r in rep) > 0.15 and max(r["width"][1] for r in rep) < 0.40
    assert max(r["edgeSet"] for r in rep) < 0.1                          # no edge bent to less than 10 m
    for a, b in zip(G, G[1:]):                                           # seams never cross
        ok = np.isfinite(a) & np.isfinite(b)
        assert (b[ok] > a[ok]).all()


def test_the_nao_s_strakes_are_boards_that_can_be_bent_on():
    with open(os.path.join(NAO, "construction.json"), encoding="utf-8") as f:
        C0 = json.load(f)
    with open(os.path.join(NAO, "outline.json"), encoding="utf-8") as f:
        O = Outline(json.load(f))
    C, _ = construction(C0, O)
    H = OutlineHull(C, O)
    y = lambda x: float(H.y_ref(x))
    xs = lining.columns(float(H.x_after(y(3.0))) + 0.05, float(np.interp(y(29.6), H.stem[:, 1], H.stem[:, 0])) - 0.05)
    kb = C["backbone"]["keel"]
    S, G, rep = _lay(H.section, xs, np.array([y(x) for x in xs]), (kb["aft"], kb["fore"]), 24, 0.3, 0.02)
    assert len(rep) == 23
    assert max(r["edgeSet"] for r in rep) < 1 / 12.0                     # edgewise no tighter than a 12 m radius
    assert np.median([r["edgeSet"] for r in rep]) < 1 / 25.0
    assert min(r["width"][0] for r in rep) > 0.10 and max(r["width"][1] for r in rep) < 0.42
