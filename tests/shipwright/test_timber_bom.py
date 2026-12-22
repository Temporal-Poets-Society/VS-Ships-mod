"""The bill of materials: every timber in one step, the first that takes it, and the game's own rates."""
import math
import os
import sys
from collections import Counter

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
from shipwright.timber import bom, mesh as M, yard  # noqa: E402
from shipwright.timber.parts import Ship, Timber  # noqa: E402

R = bom.rules()


def box(name, kind, lo, hi, stage=6, group=None, material="oak"):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    V = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    F = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return Timber(name, kind, stage, M.Mesh(V, F), (1, 0, 0), group, material)


def test_a_strake_goes_on_in_the_step_of_its_height():
    at = {y: bom.step_of(box("strake 3 plank 1 port", "plank", (0, y, 0), (4, y + 0.3, 0.1)), R["steps"]) for y in (1, 5, 8)}
    assert at == {1: "bottom", 5: "side", 8: "upper"}


def test_a_timber_no_step_takes_is_an_error():
    with pytest.raises(LookupError):
        bom.step_of(box("ivory throne", "throne", (0, 0, 0), (1, 1, 1)), R["steps"])


def test_the_middle_frames_come_before_the_others():
    assert [bom.step_of(box("frame 9 floor", "floor", (0, 0, 0), (1, 1, 1), stage), R["steps"]) for stage in (3, 4)] == ["middle", "floors"]


def test_a_block_of_length_is_one_item():
    plank, beam, keel = box("strake 1 plank 1 port", "plank", (0, 0, 0), (7, 0.3, 0.06)), box("main beam 1", "beam", (0, 0, 0), (0.2, 0.2, 5)), box("keel", "keel", (0, 0, 0), (9, 0.3, 0.3))
    q = bom.whole(bom.count([plank, beam, keel], R, Counter()))
    assert q == {"game:plank-wood": 7, "game:supportbeam-wood": 5, "game:debarkedlog-wood-ud": 9}
    assert bom.logs(q, R) == pytest.approx(9 + 5 / 3 + 7 / 12)


def test_the_scale_takes_its_share_of_everything():
    assert bom.whole(Counter(a=9.2, b=0.3), 0.5) == {"a": 5, "b": 1}


def test_two_nails_hold_a_plank_at_every_rib():
    S = Ship()
    S.add(box("strake 1 plank 1 port", "plank", (0, 0, 0), (4, 0.3, 0.1)))
    for k in range(3):
        S.add(box(f"frame {k} floor", "floor", (k, 0, 0.1), (k + 0.2, 0.3, 0.4), 3))
        S.join("strake 1 plank 1 port", f"frame {k} floor", "fay")
    assert bom.nails(S, R) == {"strake 1 plank 1 port": 6}


def test_a_timber_fitted_before_what_holds_it_is_found():
    S = Ship()
    for t in (box("keel", "keel", (0, 0, 0), (9, 1, 1), 1), box("frame 1 floor", "floor", (1, 1, 0), (2, 2, 1), 3), box("frame 1 futtock 2 port", "futtock", (1, 2, 0), (2, 3, 1), 3),
              box("frame 1 futtock 3 port", "futtock", (1, 3, 0), (2, 4, 1), 3), box("strake 9 plank 1 port", "plank", (0, 2.5, 1), (9, 2.9, 1.1))):
        S.add(t)
    S.join("keel", "frame 1 floor", "notch")
    S.join("frame 1 floor", "frame 1 futtock 2 port", "lap")
    S.join("frame 1 futtock 2 port", "strake 9 plank 1 port", "fay")
    assert bom.hanging(S, R["steps"]) == {"bottom": ["strake 9 plank 1 port"], "third": ["frame 1 futtock 3 port"]}


def test_guns_are_not_part_of_her():
    for s in R["steps"]:
        assert (s.get("where") in bom.NOT_HERS) == bool({"guns", "versos"} & set(s.get("groups", ()))), s["code"]


def test_she_is_launched_after_her_hull_and_before_her_masts():
    at = {s["code"]: k for k, s in enumerate(R["steps"])}
    assert at["upper"] < at["caulk sides"] < at["first tar"] < at["second tar"] < at["cradle"] < at["free"] < at["launch"] < at["main mast"] < at["main sail"]
    assert all(("where" not in s) == (k <= at["launch"]) for k, s in enumerate(R["steps"]))


def test_all_that_is_put_up_round_her_comes_down_before_she_floats():
    up, down = ({lot: k for k, s in enumerate(R["steps"]) for lot in s.get(way, ())} for way in ("up", "down"))
    assert up.keys() == down.keys() and all(up[lot] < down[lot] for lot in up)
    assert max(down.values()) == next(k for k, s in enumerate(R["steps"]) if s["code"] == "launch")


def test_a_sail_costs_its_one_face():
    q = bom.whole(bom.count([box("main sail", "sail", (0, 0, 0), (4, 5, 0.001), group="sails")], R, Counter()))
    assert q == {"game:linen-normal-down": math.ceil(20 + 0.009)}


def test_the_yard_measures_the_hull_where_it_stands():
    hull = yard.Shape([box("strake 1 plank 1 port", "plank", (0, 1, -3), (9, 2, 3))])
    assert hull.breadth(4.0, 1.5) == pytest.approx(3) and hull.bottom(4.0, 1.0) == pytest.approx(1)
    assert hull.breadth(4.0, 2.5) == 0 and hull.bottom(4.0, 3.5) is None


def test_a_baulk_is_closed_and_as_thick_as_it_is_called():
    m = yard.baulk([(0, 0, 0), (0, 3, 1)], 0.2, 0.1)
    assert m.volume() == pytest.approx(0.02 * math.sqrt(10)) and not any(M.edges_report(m)[k] for k in ("open",) if k in M.edges_report(m))
