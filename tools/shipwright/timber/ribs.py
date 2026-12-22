"""The ribs' timbers as Red Bay 24M's (Parks Canada 2007 III pp. 53-98), for a ship with `framing.ribs`: how deep they are, how they
follow each other up the side, and what is hewn in them. Sizes may change along the ship: a table of [ribs from the master, size].

    depth     one inside for all the timbers of a rib, so that what lies on them bears on each: by the girth from the keel's
              side up (`foot`) and from the head down (`head`), whichever is less, but for the seat of the keelson (`seat`)
    timbers   floor, first and second futtock of their own lengths, each past the one before by its `lap`; the rest to the rail is a
              third futtock and a top timber, or one timber where it is short
    fork      how high a floor's fork stands abaft: a natural fork, so no wider inside than `fork.wide`
    dovetail  the midship ribs' floor and first futtock, put together on land: a tenon on the one, a mortise in the other
"""
import numpy as np

from . import mesh as M


def sized(table, k):
    """A size at the k-th rib from the master."""
    return float(np.interp(abs(k), *zip(*table))) if isinstance(table, list) else table


class Ribs:
    def __init__(self, C):
        self.P = C["framing"]["ribs"]
        self.master, self.spacing = C["mould"]["master"], C["framing"]["spacing"]

    @staticmethod
    def of(C):
        return Ribs(C) if "ribs" in C["framing"] else None

    def index(self, xc):
        """Which rib it is, counted from the master."""
        return round((xc - self.master) / self.spacing)

    def depth(self, up, down):
        D = self.P["depth"]
        side = np.minimum(np.interp(up, *zip(*D["foot"])), np.interp(down, *zip(*D["head"])))
        return np.maximum(side, np.interp(up, *zip(*D["seat"])))

    def floor(self, k):
        """From the keel's side to a floor's head, along the hull."""
        return sized(self.P["floor"], k)

    def timbers(self, k, c, g, floor, lapped=True):
        """[(name, heel, head)] as girths on column c, from girth g up; end to end where they do not stand side by side."""
        P, top, out = self.P, float(c.s[-1]), []
        laps = iter([q if lapped else 0.0 for q in P["laps"][0 if floor else 1:]])
        s = np.linspace(g, top, 400)
        at = np.stack([np.interp(s, c.s, c.P[:, i]) for i in (1, 2)], 1)
        if floor:
            b, lap = g + self.floor(k), next(laps)
            if top - b < P["topLeast"] - lap:
                return [("floor", g, top)]
            out.append(("floor", g, b))
            g = b - lap
        for i, chord in enumerate(P["futtocks"], 1):
            far = np.linalg.norm(at - [np.interp(g, s, at[:, j]) for j in (0, 1)], axis=1) * (s > g) > sized(chord, k)
            if not far.any():
                return [*out, ("top timber" if out else "futtock 1", g, top)]
            lap = next(laps)
            out.append((f"futtock {i}", g, min(float(s[np.argmax(far)]), top - P["topLeast"] + lap)))
            g = out[-1][2] - lap
        under, lap = lap, next(laps)
        b = max(0.5 * (g + top + lap), g + under + lap + 0.05)               # the top timber's heel clear of the second futtock's head
        if top - b >= P["topLeast"] - lap:
            out.append((f"futtock {len(P['futtocks']) + 1}", g, b))
            g = b - lap
        return [*out, ("top timber", g, top)]

    def fork(self, k):
        """The height of a floor's fork over its foot; None where it is the hull's own."""
        F = self.P["fork"]
        return sized(F["high"], k) if k <= -F["high"][0][0] else None

    def hole(self, k, y):
        """The water hole in a floor's underside over the keel's middle, at height y: its corners (y, z) from port to starboard."""
        H = self.P["hole"]
        w, h, (square, triangle) = H["wide"] / 2, H["high"], H["until"]
        P = [(0, -w), (h, -w), (h, w), (0, w)] if abs(k) <= square else [(0, -w), (h, 0), (0, w)] if abs(k) <= triangle else \
            [(0, -w), (0.7 * h, -0.7 * w), (h, 0), (0.7 * h, 0.7 * w), (0, w)]
        return [(y + a, z) for a, z in P]

    def joined(self, k):
        """Whether the k-th rib's floor and first futtock are dovetailed."""
        aft, fore = self.P["dovetail"]["ribs"]
        return -aft <= k <= fore

    def tail(self, a, b):
        """The dovetail's edges as girths, in the middle of a lap from a to b: its outboard ones and its inboard ones between them."""
        m, (out, inn) = 0.5 * (a + b), self.P["dovetail"]["wide"]
        return [m - out / 2, m - inn / 2, m + inn / 2, m + out / 2]


def tailed(rings, end, runs, boss):
    """A loft whose last ring carries a dovetail: a mortise down to the ring `end`, or a tenon (`boss`) out to it. `runs`: for each
    dovetail the ring's points (a0, a1) along its one edge and (b0, b1) along its other, in the ring's order."""
    R = [*rings, end] if boss else [*rings[:-1], end, rings[-1]]
    n, K = len(R), len(end)
    V, k = np.vstack(R), np.arange(K)
    in_tail = np.zeros(K, bool)                              # the ring's edges that bound a dovetail
    for a0, a1, b0, b1 in runs:
        in_tail[a0:a1] = in_tail[b0:b1] = True
    face, far = (n - 2, n - 1) if boss else (n - 1, n - 2)   # the joint's face, and how far the dovetail reaches
    side = lambda i, on: np.stack([k, (k + 1) % K, (k + 1) % K + K, k + K], 1)[on] + i * K
    Q = [side(i, k >= 0) for i in range(n - 2)] + [side(n - 2, in_tail if boss else ~in_tail)]
    caps = [(0, k[::-1])]
    rest, at = [], 0
    for a0, a1, b0, b1 in sorted(runs):
        caps += [(far, np.r_[a0:a1 + 1, b0:b1 + 1]), (face, np.r_[a1:b0 + 1])]
        rest, at = [*rest, *range(at, a0 + 1)], b1
        for p, q in ((b0, a1), (a0, b1)):                    # its two flanks
            p, q = (q, p) if boss else (p, q)
            Q.append(np.array([[p + (n - 2) * K, q + (n - 2) * K, q + (n - 1) * K, p + (n - 1) * K]]))
    caps.append((face, np.r_[rest, at:K]))
    F = [M.quads(np.vstack(Q), V)] + [idx[np.array(M.cap(R[i][idx], None, True), np.int64).reshape(-1, 3)] + i * K for i, idx in caps]
    used, F = np.unique(np.vstack(F), return_inverse=True)
    m = M.weld(M.Mesh(V[used], F.reshape(-1, 3)))
    return m if m.volume() > 0 else m.flipped()
