"""The way up the scaffold: on each side flights of cleated boards outside its rail, one to a lift, each in the bay abaft the last, so
that none lies over another's head. Where a flight comes up the rail is left out, to step in on the boards.

The yard's own list has no flights, so they cost nothing.
"""
import numpy as np

from .. import mesh as M
from ..parts import Timber
from ..yard import baulk

WIDE, STEP = 0.9, 0.25                                       # m: a flight's breadth; a tread's rise
OUT = 0.15                                                   # m between the scaffold's boards and a flight


def brows(lots, ground):
    """[(lot, timber)]; the rails in their way are taken out of `lots`."""
    out = []
    for side in (1, -1):
        bays = _bays(lots, side)
        tall = max(map(len, bays.values()))
        order = sorted(bays, reverse=True)                   # from the bow aft
        # the last flight comes up at the foremost bay aft of her middle that has every lift
        last = next((i for i, x in enumerate(order) if len(bays[x]) == tall and x < 0 and i >= tall - 1), len(order) - 1)
        below = ground
        for k, lot in enumerate(sorted(bays[order[last]])):
            lo, hi = bays[order[max(0, last - tall + 1 + k)]][lot]
            edge = side * (max(abs(lo[2]), abs(hi[2])) + OUT)
            out += [(lot, t) for t in _flight(lot, hi[0], lo[0], below, hi[1], edge, side)]
            lots[lot] = [t for t in lots[lot] if not _rail(t, lo, hi, side)]
            below = hi[1]
    return out


def _bays(lots, side):
    """{a bay's end: {lot: (its boards' corners)}} along one side."""
    bays = {}
    for lot, T in lots.items():
        for t in T if lot.startswith("staging") else ():
            lo, hi = t.mesh.bounds
            if t.kind == "staging board" and np.sign(lo[2] + hi[2]) == side and hi[0] - lo[0] > hi[2] - lo[2]:
                a, b = bays.setdefault(round(lo[0], 2), {}).get(lot, (lo, hi))
                bays[round(lo[0], 2)][lot] = np.minimum(a, lo), np.maximum(b, hi)
    return bays


def _rail(t, lo, hi, side):
    a, b = t.mesh.bounds
    return t.name.startswith("staging rail") and np.sign(a[2] + b[2]) == side and lo[0] < (a[0] + b[0]) / 2 < hi[0]


def _flight(lot, a, b, low, high, z, side):
    """Treads from `low` at a up to `high` at b, on two stringers."""
    n = int(np.ceil((high - low) / STEP - 1e-6))
    X = np.linspace(a, b, n + 1)
    Z = sorted((z, z + side * WIDE))
    for i in range(n):
        y = low + (high - low) * (i + 1) / n
        x0, x1 = sorted((X[i], X[i + 1]))
        yield _board(lot, (x0, y - 0.04, Z[0]), (x1 + 0.02, y, Z[1]), (0, 0, 1))
    for at in (Z[0] + 0.08, Z[1] - 0.08):
        P, Q = np.array([X[0], low + 0.02, at]), np.array([X[-1], high - 0.14, at])
        yield Timber(f"brow stringer {lot} {at:.2f}", "bearer", 0, _beam(P, Q), (Q - P) / np.linalg.norm(Q - P), "the yard", "pine")


def _board(lot, lo, hi, grain):
    return Timber(f"brow tread {lot} {lo[0]:.2f} {lo[2]:.2f}", "staging board", 0, M.box(lo, hi), grain, "the yard", "pine")


def _beam(p, q):
    return baulk([p, q], 0.06, 0.14, True)
