"""The timber layer's exact cuts (SH-0042): a bend in a timber's height function is found where it is, not at the
nearest sample, and a solid carved between two such functions closes, whatever the slabs' caps' triangulation."""
import numpy as np

from shipwright.timber import mesh as M
from shipwright.timber.backbone import _breaks, _carve


def _ramp(a, b, y0=0.4, y1=4.0):
    """Flat at y0 to a, rising straight to y1 at b, flat on."""
    return lambda x: y0 if x <= a else (y1 if x >= b else y0 + (y1 - y0) * (x - a) / (b - a))


def test_bends_found_exactly_between_samples_and_on_them():
    for a, b in ((6.045, 6.085), (6.0473, 6.0871), (6.0, 6.04)):     # off the samples, and on them
        got = _breaks(_ramp(a, b), 3.774009, 9.0)
        assert len(got) == 2, got
        assert abs(got[0] - a) < 1e-9 and abs(got[1] - b) < 1e-9, (got, a, b)


def test_a_jump_is_one_break():
    got = _breaks(lambda x: 99.0 if x < 11.0 else -99.0, 3.0, 20.0)
    assert len(got) == 1 and abs(got[0] - 11.0) <= 0.005


def _box(x0, x1, y0, y1, z):
    ring = lambda x: np.array([[x, y0, -z], [x, y0, z], [x, y1, z], [x, y1, -z]])
    return M.loft([ring(x) for x in np.linspace(x0, x1, 41)])


def test_split_on_a_solids_own_face_keeps_it_whole():
    m = _box(0.0, 1.0, 0.0, 0.5, 0.2)
    below, above = M.split(m, (0, 1, 0), 0.5)             # its top face lies in the plane
    assert not any(M.edges_report(below).values()) and abs(below.volume() - m.volume()) < 1e-12
    assert len(above.F) == 0
    below, above = M.split(m, (0, 1, 0), 0.0)             # its bottom face
    assert len(below.F) == 0 and abs(above.volume() - m.volume()) < 1e-12


def test_carve_below_a_steep_ramp_follows_it_and_closes():
    a, b = 6.0473, 6.0871
    lo, hi = (lambda x: -99.0), _ramp(a, b, 0.4, 4.0)
    m = _carve(_box(4.0, 8.0, 0.0, 1.0, 0.17), lo, hi, 4.0, 8.0)
    assert m is not None and not any(M.edges_report(m).values())
    # exactly the box below the ramp: 0.4 high to a, then the ramp's triangle up to the box's top, then whole
    xr = a + (1.0 - 0.4) * (b - a) / 3.6
    want = 0.34 * (0.4 * (a - 4.0) + 0.5 * (0.4 + 1.0) * (xr - a) + 1.0 * (8.0 - xr))
    assert abs(m.volume() - want) < 1e-9, (m.volume(), want)
    above = m.V[:, 0] < a - 1e-9
    assert m.V[above, 1].max() <= 0.4 + 1e-12


def test_a_loft_ending_in_a_thin_face_of_many_points_closes():
    """A plank's end 3 mm high with 8 points on each long side, all but in line: the nao's strake 41 at the poop's
    break, which was left out for a hole there."""
    end = np.array([
        (0.239851523967, 0.731421177991, 0.21794685768),
        (0.239851549041, 0.731847347697, 0.217821620609),
        (0.239851574116, 0.732273517402, 0.217696383536),
        (0.23985159919, 0.732699687108, 0.217571146464),
        (0.239851624265, 0.733125856813, 0.217445909392),
        (0.23985164934, 0.733552026519, 0.217320672319),
        (0.239851674414, 0.733978196224, 0.217195435246),
        (0.239851699489, 0.734404365929, 0.217070198173),
        (0.236539654739, 0.753261871677, 0.281276310316),
        (0.236539069664, 0.752835653387, 0.281401532769),
        (0.23653848459, 0.752409435096, 0.281526755217),
        (0.236537899515, 0.751983216803, 0.28165197766),
        (0.236537314441, 0.75155699851, 0.281777200099),
        (0.236536729367, 0.751130780214, 0.281902422532),
        (0.236536144293, 0.750704561918, 0.282027644961),
        (0.23653555922, 0.75027834362, 0.282152867386)])
    m = M.loft([end - (0.2, 0.0, 0.0), end])
    assert not any(M.edges_report(m).values())
    assert m.volume() > 0


def test_a_creased_solid_is_the_same_and_can_be_bent_there():
    m = _box(0, 1, 0, 2, 0.5)
    c = M.creased(M.creased(m, (0, 1, 0), 0.5), (0, 1, 0), 1.0)
    assert not any(M.edges_report(c).values()) and np.isclose(c.volume(), m.volume())
    assert {0.5, 1.0} <= set(np.round(c.V[:, 1], 9))
    c.V[c.V[:, 1] > 1.0, 0] -= 0.3
    assert not any(M.edges_report(c).values()) and np.isclose(c.volume(), m.volume())
