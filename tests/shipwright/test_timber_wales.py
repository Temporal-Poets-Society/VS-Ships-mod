"""The wales (SH-0042): which strakes they are, their section, a plank's with a step where it stands proud, the scarfs of their lengths
and the channels' posts let in over them."""
from types import SimpleNamespace

import numpy as np
import pytest

from shipwright.timber.fittings import Channels
from shipwright.timber.planks import Planking


class _Side:
    """A flat upright side: the point at girth s, d out."""
    free = centre = False
    s = np.array([0.0, 5.0])
    N = np.array([[1.0, 0.0], [1.0, 0.0]])

    def out(self, s, d):
        s = np.asarray(s, float)
        return np.stack([np.full(s.shape, 3.0), s, np.full(s.shape, 2.0 + d)], -1)


def _planking():
    p = object.__new__(Planking)
    p._laid = [None] * 10                                  # ten strakes below the wale's line
    p.n_bulwark, p.x_waist, p.t, p.tw, p.tc, p.bed, p.cross = 4, 20.0, 0.07, 0.17, 0.12, 0.003, 12.0
    p.wales = {"hull": [0, 3], "aft": [4], "fore": []}
    return p


def test_wales_are_counted_from_the_wales_line():
    p = _planking()
    assert [k for k in range(20) if p.thick(k, 5.0) == p.tw] == [6, 9]
    assert [k for k in range(20) if p.thick(k, 5.0) == p.tc] == [18]        # the castle's, lighter
    assert [k for k in range(20) if p.thick(k, 30.0) == p.tw] == [6, 9]     # none on the fore castle


def test_a_wale_lies_like_a_plank_and_steps_out_beyond_it():
    p, b = _planking(), dict(c=_Side(), x=3.0)
    plank, wale = (p._ring(b, 1.0, 1.3, 6, t) for t in (p.t, p.tw))
    assert len(plank) == 12 and len(wale) == 14
    assert np.allclose(wale[:6], plank[:6])                                 # the same inside
    assert np.allclose(wale[6], plank[6]) and np.allclose(wale[-1], plank[-1])   # a plank's outer corners
    assert np.allclose(wale[7:13, 2], 2.17) and np.allclose(plank[6:, 2], 2.07)


def _laid(wale=6):
    """A flat side of strakes 0.3 wide, strake `wale` a wale."""
    p = _planking()
    p.xs = [round(0.1 * i, 6) for i in range(200)]
    p.base = lambda x: dict(c=SimpleNamespace(centre=False, s=_Side.s, N=_Side.N, P=np.array([[0.0, 0.0, 2.0], [0.0, 5.0, 2.0]]),
                                              out=lambda s, d: _Side().out(s, d) * [0, 1, 1] + [x, 0, 0]), x=x, yb=0.0, plane=False)
    p.band = lambda x, k, top: (0.3 * k, 0.3 * (k + 1))
    p.strake_at = lambda x, y: (int(y // 0.3), *p.band(x, int(y // 0.3), None))
    p.thick = lambda k, x: p.tw if k == wale else p.t
    p.C = {"grid": {"offset": [0.0, 0.0, 0.0]}, "channels": [{"knees": [10.4], "uprights": {"wide": 0.12}}]}
    p.wales = {"hull": [0, 3], "scarf": {"long": 2.5, "nib": 0.15, "clear": 0.1}}
    p.kinds, p.runs = [None] * 20, {}                     # no strake above runs out under the sheer
    return p


def test_a_wales_lengths_lie_over_each_other_clear_of_the_posts():
    p = _laid()
    a, b = dict(k=6, x0=2.0, x1=10.0, top=None), dict(k=6, x0=10.0, x1=18.0, top=None)
    p._scarf([a, b])
    q = a["over"]
    assert q is b["under"] and (a["x1"], b["x0"]) == (q.x1, q.x0) and abs(q.x1 - q.x0 - 0.75) < 0.11
    assert q.x1 < 10.4 - 0.06 - 0.1 + 0.05                                  # on the nearest column that clears the post
    p.fair = set(p.xs)
    (none, low), (high, _) = p._tails(a, 6, p.tw), p._tails(b, 6, p.tw)
    assert not none and len(low) == len(high) and all(np.allclose(r[5], s[0]) for r, s in zip(low, high))      # one common face
    heights = [r[5, 1] - r[0, 1] for r in low]
    assert np.allclose([heights[0], heights[-1]], [0.85 * 0.3, 0.15 * 0.3]) and np.allclose(np.diff(heights, 2), 0)



def test_a_wales_scarf_under_a_higher_side_stays_in_its_strake():
    """The top strake of the waist reaches to the sheer; where its scarf lies under a higher side, a strake above it has begun
    (running out under the sheer at the break), and the scarf stops under it as the wale's body does (the caravel's quarterdeck)."""
    p = _laid()
    p.runs = {7: [(0, 199, "aft", "sheer")]}               # strake 7 laid above it all along, running out under the sheer
    p.band = lambda x, k, top: (0.3 * k, 0.3 * (12 if top is None else top))      # up to the sheer at 3.6, or to seam `top`
    a, b = dict(k=6, x0=2.0, x1=10.0, top=None), dict(k=6, x0=10.0, x1=18.0, top=None)
    p._scarf([a, b])
    q = a["over"]
    assert abs(q.x1 - q.x0 - 0.75) < 0.11                  # as long as its own strake's width asks, not the sheer's
    p.fair = set(p.xs)
    (_, low), (high, _) = p._tails(a, 6, p.tw), p._tails(b, 6, p.tw)
    assert max(r[:, 1].max() for r in low + high) <= 2.1 + 1e-6


def test_a_plank_is_not_scarfed():
    p = _laid()
    a, b = dict(k=5, x0=2.0, x1=10.0, top=None), dict(k=5, x0=10.0, x1=18.0, top=None)
    p._scarf([a, b])
    assert "over" not in a and a["x1"] == b["x0"] == 10.0


@pytest.mark.parametrize("over, foot", [(0, 2.1), (1, 1.2)])
def test_a_post_is_let_in_over_the_wale_it_crosses(over, foot):
    p = _laid()
    p.thick = lambda k, x: p.tw if k in (3, 6) else p.t
    ch = Channels(p, p.C)
    strakes = ch._passed(5.0, 2.8, over)
    assert strakes == list(range(9, 2 if over else 5, -1))
    back = ch._notched(5.0, 2.8, strakes)
    assert np.isclose(back[0, 1], 2.8) and np.allclose(back[-2:, 1], foot + p.bed)      # its foot on the last wale's upper edge
    proud = back[:-1][back[:-1, 0] > 2.0 + p.t + 2 * p.bed]
    if over:
        assert np.allclose([proud[:, 1].min(), proud[:, 1].max()], [1.8 - p.bed, 2.1 + p.bed]) and np.allclose(proud[:, 0], 2.0 + p.tw + p.bed)
    else:
        assert not len(proud)
