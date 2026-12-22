"""ingame/site.py: the steps, timbers and yard of a ship on the slip, as the game gets them."""
import json
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from shipwright.timber import bom, mesh as M
from shipwright.timber.ingame import site as S
from shipwright.timber.ingame.brow import brows
from shipwright.timber.ingame.outfit import CODES, Outfit as O
from shipwright.timber.parts import Ship, Timber


def box(name, kind, lo, hi, stage=6, group=None, material="oak"):
    return Timber(name, kind, stage, M.box(lo, hi), (1, 0, 0), group, material)


def a_bay(lot, y, x=(0.0, 2.5), z=3.0):
    return [box(f"staging board {k} {lot}", "staging board", (x[0], y - 0.04, z + 0.3 * k), (x[1], y, z + 0.3 * k + 0.28), group="the yard") for k in range(4)]


def test_every_item_of_the_steps_has_a_setting_that_scales_it():
    items = {i for f in ("log", "beam", "board") for i in [bom.rules()["forms"][f]["item"].format(wood="wood")]}
    items |= {"game:metalnailsandstrips-iron", "game:ingot-iron", "game:rope", "game:linen-normal-down", "ships:tarredoakum", "tar"}
    assert {S.setting(i) for i in items} == {"wood", "iron", "rope", "cloth", "oakum"}


def test_timbers_go_in_by_step_then_lowest_first_and_the_yards_know_when_they_come_down():
    raw = Ship()
    for t in (box("strake 2 plank 1 port", "plank", (0, 1.0, 0), (4, 1.3, 0.1)), box("strake 1 plank 1 port", "plank", (0, 0.2, 0), (4, 0.5, 0.1)), box("keel", "keel", (0, 0, 0), (9, 0.3, 0.3), 1)):
        raw.add(t)
    R = bom.rules()
    lots = {lot: [] for s in R["steps"] for lot in s.get("up", ())}
    lots["keel blocks"] = [box("keel block 1, keel blocks", "keel block", (0, -1, 0), (0.4, 0, 1), group="the yard")]
    rows = S.Timbers(SimpleNamespace(timbers=raw.timbers, water=0.0), raw, R, lots).on_slip()
    assert [r[1].name for r in rows] == ["keel block 1, keel blocks", "keel", "strake 1 plank 1 port", "strake 2 plank 1 port"]
    codes = [s["code"] for s in R["steps"]]
    assert codes[rows[0][4]] == "free" and all(r[4] == S.NONE for r in rows[1:])


def test_a_flight_reaches_from_the_ground_to_every_lift_in_steps_one_can_walk():
    bay = lambda k, x: a_bay(f"staging {k}", 2.0 * k, (x, x + 2.5)) + [box(f"b {k}", "staging board", (x, 2.0 * k - 0.04, -4.2), (x + 2.5, 2.0 * k, -3.0)),
                                                                      box("staging rail", "pole", (x, 2.0 * k + 0.9, 4.3), (x + 2.5, 2.0 * k + 1, 4.4))]
    lots = {f"staging {k}": [t for n in range(5) for t in bay(k, -6.0 + 3 * n)] for k in (1, 2, 3)}
    made = brows(lots, 0.0)
    for side in (1, -1):
        tops = sorted(t.mesh.V[:, 1].max() for _, t in made if t.kind == "staging board" and np.sign(t.mesh.V[:, 2].mean()) == side)
        assert np.isclose(tops[-1], 6.0) and max(np.diff([0.0, *tops])) < 0.3
        treads = [t.mesh.bounds for _, t in made if t.kind == "staging board" and np.sign(t.mesh.V[:, 2].mean()) == side]
        over = lambda a, b: a[0, 0] < b[1, 0] - 0.03 and b[0, 0] < a[1, 0] - 0.03 and b[0, 1] > a[1, 1]
        assert not any(over(a, b) for a in treads for b in treads), "a flight over another's head"
    assert all(sum(t.name == "staging rail" for t in T) == 4 for T in lots.values())                # one bay a lift is left open


def test_a_voxel_belongs_to_the_timber_that_filled_it_first():
    g, ids = S._grid([(3, box("a", "beam", (0, 0, 0), (1, 0.25, 0.25))), (7, box("b", "beam", (0.5, 0, 0), (2, 0.25, 0.25)))], 0.0)
    at = lambda x: ids[tuple(g.at([[x, 0.1, 0.1]])[0])]
    assert (at(0.1), at(0.6), at(1.6), at(3.0) if 3.0 < g.o[0] + g.shape[0] * g.V else S.NONE) == (3, 3, 7, S.NONE)


def test_the_file_holds_what_its_counts_say():
    here = __import__("pathlib").Path(__file__).resolve().parents[2] / "assets/ships/config/shipbuilding"
    for j in here.glob("*.json"):
        d = __import__("json").loads(j.read_text(encoding="utf-8"))
        raw, n = zlib.decompress(j.with_suffix(".bin").read_bytes()), sum(d["timbers"]["quads"])
        assert len(raw) == n * (24 + 16 + 3 + 1 + 2) + 2 * sum(int(np.prod(g["size"])) for g in d["grids"])
        for s in d["steps"]:
            assert all(i["amount"] > 0 for i in s["items"]), s["code"]
        for surface, P in d["patches"].items():
            assert np.isclose(sum(p[3] for p in P), 1, atol=0.01), surface


def test_she_slides_from_the_blocks_to_where_she_floats_without_a_jerk():
    here = Path(__file__).resolve().parents[2] / "assets/ships/config/shipbuilding"
    for j in here.glob("*.json"):
        d = json.loads(j.read_text(encoding="utf-8"))
        for drop, path in enumerate(d["launch"]["paths"]):
            R = np.array(path["rows"])
            assert np.allclose(R[0], 0) and np.allclose(R[-1, 1:], (0, 1))
            assert np.isclose(R[-1, 0], -(d["ground"] - drop - 0.125), atol=0.01)
            assert np.abs(np.diff(R[:, 0])).max() < 0.5 and np.abs(np.diff(R[:, 1], 2)).max() < np.radians(1.5)
            assert all(n > 0 for _, n in path["bed"])


def test_what_is_fitted_afloat_goes_in_its_own_groups_and_a_yard_keeps_its_first_step():
    o = O.__new__(O)
    o.steps = [{"code": c} for c in ("main yard", "topsail yards")]
    o.of = {"main yard": "main yard", "topsail sheet block": "topsail yards", "tie": "topsail yards"}
    for n in CODES:
        o.of[f"{n} sail"] = "topsail yards"
    t = lambda n: SimpleNamespace(name=n)
    out = o.split([("part:yard-main-course", t("main yard")), ("part:yard-main-course", t("topsail sheet block")), ("part:tie", t("tie")), ("", t("main yard"))])
    assert [g for g, _ in out] == ["part:yard-main-course", "part:yard-main-course@topsail yards", "part:tie", ""]
    assert o.groups == {"part:yard-main-course": "main yard", "part:yard-main-course@topsail yards": "topsail yards", "part:tie": "topsail yards"}


def test_the_faces_of_a_group_are_told_apart_by_timber_in_the_order_they_are_fitted():
    o = O.__new__(O)
    o.order, o.share = {"a": 1, "b": 0}, {"a": ("rope", 1.0), "b": ("iron", 0.25)}
    at, q = o.still(["a", "a", "b", "a"])
    assert at == [2, 0, 1, 3] and q == {"items": ["iron", "rope"], "ends": [1, 4], "item": [0, 1], "share": [0.25, 1.0]}
