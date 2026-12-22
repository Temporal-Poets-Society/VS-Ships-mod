"""ingame/: timbers handed to the game: few faces that keep their shape, ropes thinned, voxels one can walk."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from shipwright.timber import gear, mesh as M
from shipwright.timber.ingame import textures
from shipwright.timber.ingame.coat import CAULKED, SEAMS, Coat
from shipwright.timber.ingame.drawn import astray, too_far
from shipwright.timber.ingame.zones import Zones, zones
from shipwright.timber.ingame.facets import Facets, Tolerance
from shipwright.timber.furled import ROPE, rolled
from shipwright.timber.ingame.grain import Grain, off
from shipwright.timber.ingame.quads import Texturer
from shipwright.timber.ingame.ropes import Thin, apart, merged, paths, thin_eye
from shipwright.timber.ingame.solid import Solid
from shipwright.timber.ingame.ways import Ways
from shipwright.timber.parts import Timber


def block(lo, hi, cuts=1):
    """A box, each face cut into cuts x cuts squares of two triangles."""
    V, F = [], []
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        for side, x in ((1, hi[a]), (-1, lo[a])):
            for i in range(cuts):
                for j in range(cuts):
                    P = np.zeros((4, 3))
                    P[:, a] = x
                    P[:, b] = [lo[b] + (hi[b] - lo[b]) * (i + u) / cuts for u in (0, 1, 1, 0)]
                    P[:, c] = [lo[c] + (hi[c] - lo[c]) * (j + u) / cuts for u in (0, 0, 1, 1)]
                    k = len(V) * 4
                    V.append(P if side > 0 else P[::-1])
                    F += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    V, back = np.unique(np.vstack(V).round(9), axis=0, return_inverse=True)
    return M.Mesh(V, back.ravel()[np.array(F)])


def area(P):
    P = np.asarray(P)
    return np.linalg.norm(sum(np.cross(P[k] - P[0], P[k + 1] - P[0]) for k in range(1, len(P) - 1))) / 2


def test_a_cut_up_box_becomes_six_faces_of_its_own_area():
    faces = Facets(block((0, 0, 0), (3, 0.2, 0.1), 5), Tolerance()).faces()
    assert len(faces) == 6 and all(len(polys) == 1 for _, polys in faces)
    assert np.isclose(sum(area(p) for _, polys in faces for p in polys), 2 * (3 * 0.2 + 3 * 0.1 + 0.2 * 0.1), rtol=1e-6)


def test_quads_keep_the_area_and_tile_along_the_grain():
    t = Timber("beam 1", "beam", 4, block((0, 0, 0), (3, 0.25, 0.25)), (1, 0, 0))
    Q = Texturer(t).quads(Facets(t.mesh, Tolerance()).faces())
    assert np.isclose(sum(area(q.P) for q in Q), 4 * 3 * 0.25 + 2 * 0.0625, rtol=1e-6)
    assert all(q.uv.min() > -0.01 and q.uv.max() < 16.01 for q in Q)
    sides = [q for q in Q if abs(q.n[0]) < 0.5]
    assert max(np.ptp(q.P[:, 0]) for q in sides) < 1.5 and len(sides) >= 8


def bar(C, side, wide, thick):
    """A timber along the line C, `side` the way its breadth goes at each point."""
    C, side = np.asarray(C, float), np.asarray(side, float)
    T = np.gradient(C, axis=0)
    up = np.cross(T, side)
    up /= np.linalg.norm(up, axis=1, keepdims=True)
    V = np.stack([C + a * wide / 2 * side + b * thick / 2 * up for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1).reshape(-1, 3)
    F = []
    for k in range(len(C) - 1):
        for j in range(4):
            a, b = 4 * k + j, 4 * k + (j + 1) % 4
            F += [(a, b, b + 4), (a, b + 4, a + 4)]
    e = 4 * (len(C) - 1)
    m = M.Mesh(V, np.array(F + [(0, 2, 1), (0, 3, 2), (e, e + 1, e + 2), (e, e + 2, e + 3)]))
    P = m.V[m.F]
    return m if (P[:, 0] * np.cross(P[:, 1], P[:, 2])).sum() > 0 else M.Mesh(V, m.F[:, ::-1])


def arc(radius, degrees, n=24):
    a = np.radians(np.linspace(0, degrees, n))
    return np.stack([radius * np.sin(a), radius * (1 - np.cos(a)), 0 * a], 1), np.stack([np.sin(a), -np.cos(a), 0 * a], 1)


def drawn(t):
    Q = Texturer(t).quads(Facets(t.mesh, Tolerance(12, 0.012, 0.008)).faces())
    P = t.mesh.V[t.mesh.F]
    whole = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum() / 2
    assert np.isclose(sum(area(q.P) for q in Q), whole, rtol=0.02)                # nothing left out, nothing twice
    return Q


def wrong(t, way):
    """The share of its long faces' area whose fibres are over 15 degrees off `way`, the true run at a place."""
    over = all_ = 0.0
    for q in drawn(t):
        true = way(q.P.mean(0))
        if np.linalg.norm(true - q.n * (q.n @ true)) < 0.8:
            continue
        for a, b, c in ((0, 1, 2), (0, 2, 3)):
            e, f, g, h = q.P[b] - q.P[a], q.P[c] - q.P[a], q.uv[b] - q.uv[a], q.uv[c] - q.uv[a]
            m2, d = np.linalg.norm(np.cross(e, f)) / 2, h[1] * e - g[1] * f
            if m2 > 1e-6:
                all_ += m2
                over += m2 * (abs(d @ true) < np.cos(np.radians(15)) * np.linalg.norm(d))
    return over / all_


def test_the_grain_follows_a_rib_and_a_bent_plank_round_their_bend():
    def way(p):                                              # square to the radius of an arc round (0, 2, 0)
        r = p - [0, 2, 0]
        return np.array([-r[1], r[0], 0]) / np.hypot(r[0], r[1])
    C, radial = arc(2.0, 80)
    across = np.tile([0, 0, 1.0], (len(C), 1))
    for kind, side, wide, thick in (("futtock", radial, 0.25, 0.2), ("plank", across, 0.25, 0.08), ("wale", across, 0.2, 0.15)):
        for grain in ((1, 0, 0), (0.77, 0.64, 0)):           # (the model gives one direction for all of it)
            assert wrong(Timber("t 1", kind, 4, bar(C, side, wide, thick), grain), way) < 0.02, (kind, grain)


def test_the_grain_goes_round_a_knee_s_corner():
    a = np.radians(np.linspace(0, 90, 13))
    C = np.vstack([[[x, 0, 0] for x in np.linspace(-1.2, -0.4, 5)[:-1]], np.stack([-0.4 + 0.4 * np.sin(a), 0.4 - 0.4 * np.cos(a), 0 * a], 1), [[0, y, 0] for y in np.linspace(0.4, 1.2, 5)[1:]]])
    T = np.gradient(C, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    t = Timber("knee 1", "knee", 4, bar(C, np.stack([T[:, 1], -T[:, 0], 0 * a[0] + T[:, 2]], 1), 0.2, 0.15), (1, 0, 0))
    assert wrong(t, lambda p: T[np.linalg.norm(C - p, axis=1).argmin()]) < 0.12


def test_a_slanting_butt_does_not_turn_a_board_s_grain():
    mesh = block((0, 0, 0), (0.4, 0.3, 0.05))                # a short end of plank, cut aslant: the cut is its longest edge
    V = mesh.V + np.stack([np.where(mesh.V[:, 0] > 0.2, 0.9 * mesh.V[:, 1], 0), 0 * mesh.V[:, 0], 0 * mesh.V[:, 0]], 1)
    for way in (np.array([1.0, 0, 0]), np.array([1, 1, 0]) / np.sqrt(2)):         # along the ship, and at 45 degrees as the transom's
        s, c = way[1], way[0]
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        for kind in ("plank", "transom plank"):
            assert wrong(Timber("board 1", kind, 4, M.Mesh(V @ R.T, mesh.F), way), lambda p: way) == 0


def test_a_mast_step_s_grain_runs_its_length_though_the_model_says_across():
    t = Timber("step 1", "step", 4, block((0, 0, 0), (0.25, 0.25, 3)), (1, 0, 0))
    assert wrong(t, lambda p: np.array([0, 0, 1.0])) == 0


def test_the_export_refuses_a_grain_that_runs_the_wrong_way():
    t = Timber("rib 1", "futtock", 4, block((0, 0, 0), (3, 0.5, 0.5)), (1, 0, 0))
    Q, run = Texturer(t).quads(Facets(t.mesh, Tolerance()).faces()), Grain(t)
    for q in Q:
        q.off = off(run, q.P, q.uv, q.n)
    assert not too_far(astray(Q, {"rib 1": "futtock"}))
    for q in Q[:2]:
        q.off = off(run, q.P, q.uv[:, ::-1], q.n)            # two faces across
    assert set(too_far(astray(Q, {"rib 1": "futtock"}))) == {"wood", "futtock"}


def test_a_rope_keeps_its_way_with_fewer_sides():
    x = np.linspace(0, 10, 60)
    P = np.stack([x, 0.02 * (x - 5) ** 2, 0 * x], 1)
    for n in (5, 6, 8):
        m = gear.rope(P, 0.02, n)
        (_, Q, r, closed), = paths(m)
        assert not closed and np.allclose(Q, P, atol=1e-6) and 0.014 < r < 0.0201
        thin = Thin()(m)
        assert len(thin.F) < len(m.F) / 6
        mid = thin.V.reshape(-1, 3, 3).mean(1) if len(thin.V) % 3 == 0 else thin.V.reshape(-1, 4, 3).mean(1)
        assert np.abs(mid[:, 1] - 0.02 * (mid[:, 0] - 5) ** 2).max() < 0.02


def test_a_rope_and_the_turns_that_make_it_fast_are_not_one_rope():
    """Both in one timber, as the model has a sheet: nothing may be drawn from the rope's end to the turns."""
    x = np.linspace(0, 10, 12)
    a = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    run = gear.rope(np.stack([x, 0 * x, 0 * x], 1), 0.02, 6)
    turns = [gear.grommet(np.stack([0 * a + at, 0.1 * np.cos(a), 0.1 * np.sin(a)], 1), 0.02, 6) for at in (0.0, 5.0)]
    got = paths(merged([run, *turns]))
    assert [(len(P), closed) for _, P, _, closed in got] == [(12, False), (16, True), (16, True)]
    assert [first for first, *_ in got] == [0, 12, 28]


def test_an_eyebolt_keeps_its_plate_and_loses_its_ring_s_needless_faces():
    a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
    ring = gear.grommet(np.stack([0 * a, 0.1 * np.cos(a), 0.1 * np.sin(a)], 1), 0.01, 6)
    plate = block((-0.02, 0.1, -0.05), (0.02, 0.12, 0.05))
    eye = merged([plate, ring])
    assert sorted(len(m.F) for m in apart(eye)) == [12, 144]
    thin = thin_eye(eye)
    assert len(thin.F) < 90 and np.allclose(thin.V.max(0), eye.V.max(0), atol=0.01)


def test_a_thinned_rope_is_not_taken_for_another():
    """A drawn rope has 3 or 4 sides; only a model's own rope is thinned."""
    thin = Thin().drawn(np.array([[0, 0, 0], [4, 0, 0], [4, 5, 0.0]]), 0.02)
    assert np.ptp(thin.V, 0).max() < 5.1


def test_a_shut_box_holds_air_that_cannot_be_reached():
    g = Solid.around((0, 0, 0), (4, 3, 4), -0.5)
    for lo, hi in (((0, 0, 0), (4, 0.2, 4)), ((0, 2.8, 0), (4, 3, 4)), ((0, 0, 0), (0.2, 3, 4)), ((3.8, 0, 0), (4, 3, 4)), ((0, 0, 0), (4, 3, 0.2)), ((0, 0, 3.8), (4, 3, 4))):
        g.add(block(lo, hi))
    assert not g.reached()[tuple(g.at([2, 1.5, 2]))]
    g.on &= ~g.box([1.5, 2.5, 1.5], [2.5, 3.25, 2.5])
    assert g.reached()[tuple(g.at([2, 1.5, 2]))]


def test_a_stair_is_shaped_into_steps_one_can_take():
    g = Solid.around((-4, 0, -2), (4, 6, 2), -0.5)
    g.add(block((-4, -0.2, -2), (4, 0, 2)))
    for k in range(10):
        g.add(block((0.2 * k, 0.25 * k, -0.5), (0.2 * k + 0.1, 0.25 * k + 0.05, 0.5)))
    game = SimpleNamespace(solid=g, floors=lambda x: [0.0] if x < 2 else [0.0, 2.5], fixtures=[], tops=[])
    model = SimpleNamespace(C={"stairs": [], "bulkheads": [], "hatches": []})
    w = Ways(model, game)
    w._stair({"code": "s", "foot": [0.0, 0.0, 0.0], "head": [2.0, 2.5, 0.0], "width": 1.0})
    tops = []
    for x in np.arange(0.125, 2.0, 0.25):
        col = [y for y in np.arange(-0.375, 5, 0.25) if g.on[tuple(g.at([x, y, 0.0]))]]
        tops.append(max(col) + 0.125)
        for z in (-0.375, 0.375):
            assert g.on[tuple(g.at([x, tops[-1] - 0.1, z]))] and not g.on[tuple(g.at([x, tops[-1] + 0.1, z]))]
    steps = np.diff([0.0, *tops, 2.5])
    assert steps.min() >= 0 and steps.max() <= 0.5 + 1e-9


DECKS = [{"code": "lower", "y": 0.0}, {"code": "main", "y": 2.5}, {"code": "quarterdeck", "y": 5.0, "x1": -2}, {"code": "forecastle", "y": 5.0, "x0": 6, "x1": 9}]


def coated(*timbers):
    """A coat for timbers of a ship 20 long with a bulkhead at -6, and their quads."""
    ends = [Timber(f"garboard {k}", "garboard", 4, block((x, -2, 0), (x + 1, -1.9, 0.1)), (1, 0, 0)) for k, x in enumerate((-10, 9))]
    coat = Coat(SimpleNamespace(timbers={t.name: t for t in (*ends, *timbers)}, C={"bulkheads": [{"x": -6}]}), {"decks": DECKS})
    return coat, [Texturer(t, coat=coat).quads(Facets(t.mesh, Tolerance()).faces()) for t in timbers]


def test_one_plank_is_tarred_outside_and_bare_or_thinly_coated_inside():
    low, high = (Timber(f"plank {y}", "plank", 4, block((1, y, 4), (3, y + 0.3, 4.1)), (1, 0, 0)) for y in (1.0, 3.5))
    _, Q = coated(low, high)
    for quads, inner in zip(Q, ("thin coat", "boards")):
        assert {q.tex[0] for q in quads if q.n[2] > 0.9} == {"pine tar"} and {q.tex[0] for q in quads if q.n[2] < -0.9} == {inner}


def test_the_lids_the_gate_and_the_helm_ports_lintel_are_tarred_on_the_side_to_the_sea_only():
    made = [Timber("gun port 1 lid port", "port lid", 8, block((2, 2.9, -4.2), (2.8, 3.6, -4.1)), (1, 0, 0)),        # drawn shut, as the exporter hands them over
            Timber("gate board 1 starboard", "gate", 8, block((3.1, 2.7, 3.6), (3.3, 4.1, 3.7)), (0, 1, 0)),
            Timber("helm port lintel", "transom", 5, block((-13.4, 2.7, -0.4), (-13, 2.9, 0.4)), (0, 0, 1))]
    coat, Q = coated(*made)
    for t, quads, (axis, sign), tar in zip(made, Q, ((2, -1), (2, 1), (0, -1)), ("pine tar", "pine tar", "pine tar timber")):
        assert {(q.n[axis] * sign > 0.9, q.tex[0] == tar) for q in quads} == {(True, True), (False, False)}, t.name
        outer = next(q for q in quads if q.n[axis] * sign > 0.9)
        assert Zones(coat).of(t.name, t.kind, outer.P.mean(0), outer.n) == -1                                       # painting a room leaves it


def test_the_knees_under_a_channel_are_tarred_as_thick_as_it_and_other_knees_bare():
    under, inside = (Timber(n, "knee", 12, block((1, 3, 4), (1.1, 3.6, 4.2)), (0, 1, 0)) for n in ("main channel bracket 1 starboard", "main knee 1 starboard"))
    _, Q = coated(under, inside)
    assert {q.tex[0] for q in Q[0]} == {"thick tar timber"} and not any("tar" in q.tex[0] for q in Q[1])


def test_a_rib_through_the_main_deck_is_cut_there_and_coated_below_it_only():
    rib = Timber("frame 1 top timber", "top", 4, block((1, 1, 3.8), (1.2, 4, 4)), (0, 1, 0))
    coat, (Q,) = coated(rib)
    assert np.isclose(sum(area(q.P) for q in Q), 2 * (3 * 0.2 * 2 + 0.04), rtol=1e-6)
    for q in Q:
        low = q.P[:, 1].mean() < 2.44
        assert (q.P[:, 1].max() <= 2.4401 if low else q.P[:, 1].min() >= 2.4399) and q.tex[0] == ("thin coat timber" if low else "timber")
        assert coat.room(q.P.mean(0), q.n) == ("lowerdeck" if low else "waist")


def test_rooms_end_at_decks_and_bulkheads():
    coat, _ = coated()
    at = {(0, -1): "hold", (0, 1): "lowerdeck", (0, 3): "waist", (-8, 3): "steerage", (-4, 3): "halfdeck", (7, 3): "forecastle", (9.5, 3): "forecastle", (-8, 5.5): None, (7, 5.5): None}
    assert {k: coat.room(np.array([*k, 0.0])) for k in at} == at


def test_each_deck_plank_draws_one_seam_on_the_same_side():
    boards = [Timber(f"main deck plank {k}", "deck plank", 4, block((0, 2.4, k * 0.25), (1, 2.5, k * 0.25 + 0.25)), (s, 0, 0)) for k, s in enumerate((1, -1, 1, 1))]
    _, Q = coated(*boards)
    for quads in Q:
        for q in (q for q in quads if q.n[1] > 0.9):
            lo, hi = next(b for b in SEAMS if b[0] - 1e-6 <= q.uv[:, 1].min() and q.uv[:, 1].max() <= b[1] + 1e-6)
            assert q.tex[0] == CAULKED and np.isclose(q.uv[q.P[:, 2].argmin(), 1], lo) and np.isclose(q.uv[q.P[:, 2].argmax(), 1], hi)


def test_a_wale_is_nearly_black_outside_and_coated_inside_as_a_plank_is():
    wale = Timber("wale 1", "wale", 4, block((1, 1.0, 4), (3, 1.3, 4.15)), (1, 0, 0))
    _, (Q,) = coated(wale)
    assert {q.tex[0] for q in Q if q.n[2] > 0.9} == {"tarred"} and {q.tex[0] for q in Q if q.n[2] < -0.9} == {"thin coat"}
    assert all(t.endswith("~ships:block/tar") for t in textures.TEXTURES["tarred"])


def test_the_beakheads_sides_and_the_beam_ends_in_them_are_tarred_and_the_rest_bare():
    z = lambda name, side: Timber(name, "head", 5, block((9, 4, 1) if side > 0 else (9, 4, -1.1), (12, 4.3, 1.1) if side > 0 else (12, 4.3, -1)), (1, 0, 0))
    _, (stb, port, post, rail, beam) = coated(z("beakhead plank 1 starboard", 1), z("beakhead plank 1 port", -1), z("beakhead post", 1), z("beakhead rail 1 port", -1), z("beakhead beam 2 port", -1))
    for Q, out in ((stb, 1), (port, -1)):
        assert {q.tex[0] for q in Q if q.n[2] * out > 0.9} == {"pine tar"} and {q.tex[0] for q in Q if q.n[2] * out < -0.9} == {"boards"}
    assert {q.tex[0] for q in post} == {"pine tar timber"} and {q.tex[0] for q in rail} == {"boards"}
    assert {(q.n[2] < -0.9, q.tex[0]) for q in beam} == {(True, "pine tar"), (False, "boards")}


def test_a_seam_follows_its_board_to_a_slanting_end():
    ends = np.array([[0, 0.0], [3.0, 0.0], [2.2, 0.125], [1.4, 0.25], [0, 0.25]])          # (x, z): cut off along the bow
    n = len(ends)
    V = np.vstack([np.column_stack([ends[:, 0], np.full(n, y), ends[:, 1]]) for y in (2.4, 2.5)])
    F = [(0, k, k + 1) for k in range(1, n - 1)] + [(n, n + k + 1, n + k) for k in range(1, n - 1)]
    F += [f for k in range(n) for f in ((k, n + k, n + (k + 1) % n), (k, n + (k + 1) % n, (k + 1) % n))]
    _, (Q,) = coated(Timber("main deck plank 1", "deck plank", 4, M.Mesh(V, np.array(F)), (1, 0, 0)))
    top = [q for q in Q if q.n[1] > 0.9]
    assert top
    for q in top:
        lo, hi = next(b for b in SEAMS if b[0] - 1e-6 <= q.uv[:, 1].min() and q.uv[:, 1].max() <= b[1] + 1e-6)
        assert np.allclose(q.uv[:, 1], lo + (hi - lo) * q.P[:, 2] / 0.25, atol=1e-6)


def test_every_overlay_is_there():
    here = Path(__file__).resolve().parents[2] / "assets/ships/textures"
    over = {o.split("~ships:")[1] for names in textures.TEXTURES.values() for n in names for o in n.split("++")[1:]}
    assert over and all((here / f"{o}.png").exists() for o in over)


def test_paint_zones_are_rooms_and_never_the_outside():
    coat, _ = coated()
    Z, codes = Zones(coat), [z["code"] for z in zones()]

    def at(name, kind, c, n):
        k = Z.of(name, kind, np.array(c, float), np.array(n, float))
        return codes[k] if k >= 0 else None
    assert at("strake 3 plank 1", "plank", (0, 1, 4), (0, 0, 1)) is None and at("strake 3 plank 1", "plank", (0, 1, 4), (0, 0, -1)) == "lowerdeck-walls"
    assert at("strake 9 plank 1", "plank", (0, 3, 4), (0, 0, -1)) == "waist-bulwarks" and at("frame 1 top timber", "top", (0, 3, 4), (1, 0, 0)) == "waist-frames"
    board = "steerage bulkhead board 1", "bulkhead"                    # one board, a room on either side
    assert at(*board, (-5.97, 3, 1), (1, 0, 0)) == "halfdeck-walls" and at(*board, (-6.03, 3, 1), (-1, 0, 0)) == "steerage-walls"
    assert at("quarterdeck deck 1 board 1", "deck plank", (-8, 4.9, 1), (0, -1, 0)) == "steerage-ceiling" and at("quarterdeck deck 1 board 1", "deck plank", (-8, 5, 1), (0, 1, 0)) is None
    assert at("main beam 3", "beam", (-8, 3, 1), (1, 0, 0)) is None and at("main beam 3", "beam", (0, 2.3, 1), (1, 0, 0)) == "lowerdeck-ceiling"
    assert at("gate board 1", "gate", (0, 3, 4), (0, 0, 1)) is None and at("main channel bracket 1", "knee", (0, 3, 5), (1, 0, 0)) is None
    assert Zones.ranges([-1, 2, 2, 3, -1, 3]) == [1, 3, 2, 3, 4, 3, 5, 6, 3]


def test_a_rolled_sail_lies_under_its_yard_and_is_tied_round_it():
    u, v = np.meshgrid(np.linspace(-6, 6, 25), np.linspace(0, 8, 17))
    canvas = np.stack([0.8 * np.sin(v * np.pi / 8), 9.8 - v, u], -1).reshape(-1, 3)
    a = np.arange(12) * np.pi / 6
    yard = np.array([[0.15 * np.cos(q), 10 + 0.15 * np.sin(q), z] for z in np.linspace(-6.5, 6.5, 14) for q in a])
    bundle, ties = rolled(canvas, canvas[canvas[:, 1] > 9.7], yard, np.array([0, 0, 1.0]), True)
    V = bundle.V
    assert V[:, 1].max() < 9.95 and V[:, 1].min() > 9.1 and np.abs(V[:, 2]).max() < 6.1
    thick = [np.ptp(V[np.abs(V[:, 2] - z) < 0.2][:, 1]) for z in (0, 5.5)]
    assert thick[0] > 1.15 * thick[1]                                        # more of it in the bunt
    P = V[bundle.F] - V.mean(0)
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    assert np.abs(n.sum(0)).max() < 1e-6 and (n * P[:, 0]).sum() > 0         # shut, and it faces outward
    assert len(ties) >= 8
    for t in ties:
        z = t[:, 2].mean()
        at = V[np.abs(V[:, 2] - z) < 0.02]
        assert np.ptp(t[:, 2]) < 1e-6 and t[:, 1].max() > 10.15 and t[:, 1].min() < at[:, 1].min() and t[:, 1].min() > at[:, 1].min() - 3 * ROPE


def test_a_bonnets_lacing_is_even_stitches_over_the_seam():
    from shipwright.timber.ingame.rig import Rig, STITCH
    z = np.linspace(-4, 4, 9); belly = 0.6 * (1 - (z / 4) ** 2)
    row = lambda y, x: np.stack([belly + x, 0 * z + y, z], 1)
    cloth = lambda ys: M.Mesh(np.concatenate([row(y, x) for x in (0.01, -0.01) for y in ys]), np.zeros((1, 3), int))
    middle = np.repeat(row(5.1, 0.03), 2, axis=0)[:-1]                        # the model's line, over each column and between them
    line = SimpleNamespace(mesh=M.Mesh(np.repeat(middle, 4, axis=0), np.zeros((1, 3), int)))
    rig = Rig.__new__(Rig); rig.model = SimpleNamespace(timbers={"main sail": SimpleNamespace(mesh=cloth((7, 6, 5))), "main bonnet": SimpleNamespace(mesh=cloth((5, 4, 3)))})
    ends = rig._stitches(line, "main").V.reshape(-1, 2, 4, 3).mean(2)
    assert np.allclose(ends[:, 0, 1], 5 + STITCH[1], atol=0.01) and np.allclose(ends[:, 1, 1], 5 - STITCH[1], atol=0.01)      # straight over the seam
    gaps = np.linalg.norm(np.diff(ends.mean(1), axis=0), axis=1)
    assert np.ptp(gaps) < 0.01 and abs(gaps.mean() - STITCH[0]) < 0.02
    assert (ends[..., 0] > np.interp(ends[..., 2], z, belly) + 0.01 + STITCH[3] - 0.002).all()                               # on the cloth, not in it
