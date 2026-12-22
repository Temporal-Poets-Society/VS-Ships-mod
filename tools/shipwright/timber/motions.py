"""What moves on a ship: for each motion (the wind, the helm, the anchor, the pump) its timbers at a row of values, for the viewer
and for checking them where they go.

A timber that keeps its shape is kept as a turn about a pivot (its middle, unless it is given) and the pivot's shift from where it
stands at rest; one that bends (a rope, a sail) as all its points. Between two values both are taken in proportion.
"""
import numpy as np


def turn(axis, degrees):
    """The turn about an axis, right-handed."""
    a, (x, y, z) = np.radians(degrees), np.asarray(axis, float) / np.linalg.norm(axis)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


class Motion:
    def __init__(self, name, label, values, rest, unit=""):
        self.name, self.label, self.values, self.rest, self.unit = name, label, [float(v) for v in values], float(rest), unit
        self.stages, self.ground = (), None                  # named values; the sea's bottom, if it is seen
        self.rigid, self.morph, self.pivot = {}, {}, {}      # timber: (n, 7) shift and quaternion; (n, points, 3); (3,)

    def record(self, ship, frames, about={}):
        """`frames`: for each value the moved timbers' points on the grid, {name: V}; `about`: pivots, {name: point}."""
        rows = [frames(v) for v in self.values]
        for n in rows[0]:
            if n not in ship.timbers:
                continue
            P, Q = ship.timbers[n].mesh.V, np.array([r[n] for r in rows])
            assert Q.shape[1:] == P.shape, f"{n}: its shape changes with {self.name}"
            if np.abs(Q - P).max() < 1e-4:
                continue
            poses = [fit(P, q) for q in Q]
            if max(e for _, _, e in poses) < 1e-3:
                p = self.pivot[n] = np.asarray(about.get(n, 0.5 * (P.min(0) + P.max(0))), float)
                self.rigid[n] = np.array([[*(R @ p + t - p), *quaternion(R)] for R, t, _ in poses])
                for a, b in zip(self.rigid[n], self.rigid[n][1:]):                  # the shorter way round
                    if a[3:] @ b[3:] < 0:
                        b[3:] *= -1
            else:
                self.morph[n] = Q
        return self

    def at(self, ship, value):
        """{timber: its points} at a value."""
        k = int(np.clip(np.searchsorted(self.values, value) - 1, 0, len(self.values) - 2))
        f = np.clip((value - self.values[k]) / (self.values[k + 1] - self.values[k]), 0, 1)
        out = {n: (1 - f) * Q[k] + f * Q[k + 1] for n, Q in self.morph.items()}
        for n, q in self.rigid.items():
            q = (1 - f) * q[k] + f * q[k + 1]
            p = self.pivot[n]
            out[n] = (ship.timbers[n].mesh.V - p) @ matrix(q[3:]).T + p + q[:3]
        return out


def fit(P, Q):
    """The turn and shift that carry P to Q best, and how far off it leaves them."""
    p, q = P.mean(0), Q.mean(0)
    U, _, W = np.linalg.svd((P - p).T @ (Q - q))
    R = W.T @ np.diag([1, 1, np.sign(np.linalg.det(W.T @ U.T))]) @ U.T
    t = q - R @ p
    return R, t, float(np.abs(P @ R.T + t - Q).max())


def quaternion(R):
    w = np.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    if w > 1e-3:
        return np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1], 4 * w * w]) / (4 * w)
    e, v = np.linalg.eigh((R + R.T) / 2)
    return np.array([*v[:, int(np.argmax(e))], 0.0])


def matrix(q):
    x, y, z, w = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def faults(ship, motion, value, kinds=None, h=0.02):
    """What a motion's timbers run into at a value: the joint check on them and on all that is near, less what they touch at rest."""
    from . import check
    moved = motion.at(ship, value)
    keep = {n: ship.timbers[n].mesh for n in moved}
    lo, hi = np.min([v.min(0) for v in moved.values()], 0) - 0.1, np.max([v.max(0) for v in moved.values()], 0) + 0.1
    about = [n for n, t in ship.timbers.items() if (t.mesh.V.max(0) > lo).all() and (t.mesh.V.min(0) < hi).all()]
    try:
        for n, V in moved.items():
            m = keep[n]
            ship.timbers[n].mesh = type(m)(V, m.F)
        r = check.run(ship, about, h=h)
    finally:
        for n, m in keep.items():
            ship.timbers[n].mesh = m
    return [o for o in r["overlaps"]["list"] if o["fail"] and (o["a"] in moved or o["b"] in moved)]


def headroom(ship, motion):
    """{sail: (the least height between it and the deck right below it at any of the motion's values, that value)}, where it hangs over one."""
    decks = np.array([t.mesh.bounds for t in ship.timbers.values() if t.kind == "deck plank"])
    out = {}
    for n, t in ship.timbers.items():
        if t.kind != "sail":
            continue
        for v in motion.values:
            V, F = motion.at(ship, v).get(n, t.mesh.V), t.mesh.F
            P = np.vstack([V, *(0.5 * (V[F[:, i]] + V[F[:, i - 1]]) for i in range(3))])
            for lo, hi in decks:
                over = (P[:, 0] > lo[0]) & (P[:, 0] < hi[0]) & (P[:, 2] > lo[2]) & (P[:, 2] < hi[2]) & (P[:, 1] > hi[1])
                if over.any():
                    out[n] = min(out.get(n, (np.inf, v)), (float(P[over, 1].min() - hi[1]), v))
    return out
