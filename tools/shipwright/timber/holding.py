"""Does everything on the ship hold to something? The joint check lets a rope's joint stand off by the space it was declared with; here
the true distance between the two surfaces is measured for every joint of her gear, and what is not within `TOUCH` of anything that
leads back to the hull hangs in the air.
"""
import numpy as np
from scipy.spatial import cKDTree

from .parallel import spread
from .parts import CHISEL

TOUCH = CHISEL / 10                                       # nobody sees less in a game built in steps of CHISEL
STEP = 0.012


def _halved(T, r):
    """The triangles larger than half the largest cut in two over their longest edge."""
    big = r > 0.5 * r.max()
    S = T[big]
    k, i = np.linalg.norm(S - np.roll(S, -1, 1), axis=2).argmax(1), np.arange(len(S))
    a, b, c = S[i, k], S[i, (k + 1) % 3], S[i, (k + 2) % 3]
    m = 0.5 * (a + b)
    return np.concatenate([T[~big], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])


def _to_triangles(P, T):
    """The distance of each point to its triangle."""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    n = np.cross(b - a, c - a)
    nn = np.maximum((n * n).sum(1), 1e-24)
    d = ((P - a) * n).sum(1) / np.sqrt(nn)
    Q, inside = P - ((P - a) * n).sum(1)[:, None] / nn[:, None] * n, np.ones(len(P), bool)
    best = np.full(len(P), np.inf)
    for p, q in ((a, b), (b, c), (c, a)):
        inside &= (np.cross(q - p, Q - p) * n).sum(1) >= 0
        e = q - p
        t = np.clip(((P - p) * e).sum(1) / np.maximum((e * e).sum(1), 1e-24), 0, 1)
        best = np.minimum(best, np.linalg.norm(P - p - t[:, None] * e, axis=1))
    return np.where(inside, np.abs(d), best)


def distance(a, b, reach=0.12, step=STEP):
    """(distance, where) between two meshes' surfaces; inf beyond `reach`. Triangles are halved, and those that cannot hold the nearest
    place are left out, until they are `step` small."""
    A, B = a.V[a.F], b.V[b.F]
    ball = lambda T: (T.mean(1), np.linalg.norm(T - T.mean(1)[:, None], axis=2).max(1))
    while True:
        (p, r), (q, s) = ball(A), ball(B)
        d, k = cKDTree(q).query(p)
        e, _ = cKDTree(p).query(q)
        most, near = min(float(d.min()), reach), p[d.argmin()]
        keep, other = d - r - s.max() <= most, e - s - r.max() <= most
        A, B, r, s, p, q = A[keep], B[other], r[keep], s[other], p[keep], q[other]
        if not len(A) or not len(B):
            return np.inf, None
        if d.min() < 0.4 * TOUCH or max(r.max(), s.max()) < step:
            break
        A, B = (_halved(T, t) if t.max() >= max(r.max(), s.max()) / 2 else T for T, t in ((A, r), (B, s)))
    best = most, near                     # two triangles' middles are never nearer than the surfaces
    for P, T, c in ((A.reshape(-1, 3), B, q), (B.reshape(-1, 3), A, p)):
        k = cKDTree(c).query(P, k=min(8, len(c)))[1].reshape(len(P), -1)
        e = np.min([_to_triangles(P, T[k[:, j]]) for j in range(k.shape[1])], axis=0)
        i = int(e.argmin())
        if e[i] < best[0]:
            best = float(e[i]), P[i]
    return best if best[0] <= reach else (np.inf, None)


class _Pairs:
    def __init__(self, ship, pairs):
        n = {k for p in pairs for k in p}
        self.meshes, self.pairs = {k: type(t.mesh)(t.mesh.V, t.mesh.F) for k, t in ship.timbers.items() if k in n}, pairs

    def part(self, k, of):
        return [distance(self.meshes[a], self.meshes[b]) for a, b in self.pairs[k::of]]


def loose(ship, stage=10, parts=48):
    """({joint: (distance, where)} over TOUCH, the timbers that nothing holds) of what is of `stage` or later."""
    links = {n: set() for n in ship.timbers}
    pairs = [p for p in ship.joints if max(ship.timbers[n].stage for n in p) >= stage]
    found = {}
    for k, rows in enumerate(spread(_Pairs(ship, pairs), "part", [(k, parts) for k in range(parts)])):
        found.update(zip(pairs[k::parts], rows))
    off = {p: q for p, q in found.items() if q[0] > TOUCH}
    for a, b in ship.joints:
        if (a, b) not in off:
            links[a].add(b)
            links[b].add(a)
    todo = [n for n, t in ship.timbers.items() if t.stage < stage]
    held = set(todo)
    while todo:
        for n in links[todo.pop()] - held:
            held.add(n)
            todo.append(n)
    return off, [n for n in ship.timbers if n not in held]
