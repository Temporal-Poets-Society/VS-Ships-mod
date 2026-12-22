"""The main mast's step hewn in the keelson, the pump's hollow beside it, and the holes under the steps that lie across a deck."""
import os
from types import SimpleNamespace

import numpy as np

from shipwright.timber import check
from shipwright.timber import mesh as M
from shipwright.timber.data import load
from shipwright.timber.hold import Hold
from shipwright.timber.keelson import Keelson
from shipwright.timber.outline import Outline, construction
from shipwright.timber.parts import Ship, Timber, step
from shipwright.timber.pump import pump_hollow
from shipwright.timber.well import well_box

FOLDER = os.path.join(os.path.dirname(__file__), "..", "..", "shipyard", "ships", "nao-sloped")
FLOOR = 0.8                                                  # the floors' tops, level


def _made():
    C, rig = construction(load(FOLDER, "construction"), Outline(load(FOLDER, "outline")))[0], load(FOLDER, "rig")
    o = C["grid"]["offset"]
    stations = np.arange(8.15, 26, 0.5)                      # two floors to a block, 0.2 thick
    faces = lambda xc, _: (xc - 0.1, xc + 0.1)
    col = lambda x: SimpleNamespace(rows={"side": 0}, layer=lambda *_: np.array([[x, FLOOR, 0.2]]))
    mast = SimpleNamespace(a=np.array([1.5, rig["masts"]["main"]["step"]["level"], 0]))
    I = SimpleNamespace(bed=0.003, inside_y=lambda x, z: FLOOR, B=SimpleNamespace(w2=0.2), rig=SimpleNamespace(P=rig, spars={"main mast": mast}),
                        L=SimpleNamespace(xs=np.unique(np.r_[8:27:0.25, stations - 0.1, stations + 0.1]), col=col),
                        F=SimpleNamespace(flat=(10.0, 25.0), stations=stations, faces=faces, on_frames=lambda xs: []))
    S = Ship()
    for xc in stations:
        S.add(Timber(f"frame {xc:.2f} floor", "floor", 3, M.box((xc - 0.1, 0.4, -1.6), (xc + 0.1, FLOOR, 1.6)), grain=(0, 0, 1)))
    K = Keelson(I, C)
    K.build(S)
    return C, K, S, o


def test_the_step_lies_on_the_floors_and_between_its_buttresses():
    C, K, S, _ = _made()
    r = check.run(S, h=0.01)
    assert not r["closure"]["list"] and not r["joints"]["openList"]
    assert not [q for q in r["overlaps"]["list"] if q["fail"]]
    assert sum("buttress" in n for n in S.timbers) == 8
    boards = [n for n in S.timbers if n.startswith("limber board")]
    assert boards and all({"keelson", f"foot wale {n.split()[-1]}"} <= {m for k in S.joints if n in k for m in k} for n in boards)
    V = S.timbers["keelson"].mesh.V
    assert np.isclose(V[:, 1].min(), FLOOR - C["mastStep"]["let"][0])          # let down between the floors
    assert np.isclose(V[:, 1].max(), K._level()) and np.isclose(np.ptp(V[:, 2]), C["mastStep"]["wide"])


def test_the_pumps_foot_stands_in_the_keelsons_side():
    C, K, S, o = _made()
    H, V = pump_hollow(C), S.timbers["keelson"].mesh.V
    x, z, h = C["pump"]["x"] - o[0], C["pump"]["z"], C["pump"]["wide"] / 2
    near = V[np.abs(V[:, 0] - x) < h]
    assert len(near) and near[:, 2].min() > z + h and np.isclose(near[:, 2].min(), -H[1][1])
    assert H[1][1] + K.sided[0] / 2 > 0.6 * K.sided[0]       # most of the keelson goes by
    assert pump_hollow({}) == []


def test_the_well_is_a_whole_block_round_the_pump_and_the_floor_is_open_over_the_step():
    C, K, *_ = _made()
    a, b, c, d = well_box(C)
    assert (b - a, d - c) == (1, 1) and a < C["pump"]["x"] < b and c < C["pump"]["z"] < d
    H = Hold.__new__(Hold)
    H.I, H.C, H.P = SimpleNamespace(keel=K), C, C["hold"]
    aft, fore, half = H._pit()
    (a0, a1), over = C["mastStep"]["x"], H._open(aft, fore, half)
    assert aft == K.X(b) and fore > K.X(a1) and half > C["mastStep"]["wide"] / 2
    assert all(abs(z / C["decks"]["board"] % 1 - 0.5) < 1e-9 for z in over[0][2:])      # whole boards go by the well


def test_water_runs_under_a_step():
    out = {}
    step(lambda n, m, g: out.update({n: m}), "block", 0, 2, (0.4, 2.0, 0.3))
    m = out["block"]
    assert not any(M.edges_report(m).values())
    assert np.isclose(m.volume(), 0.4 * (2.0 * 0.3 - 2 * 0.125 * 0.0625))
