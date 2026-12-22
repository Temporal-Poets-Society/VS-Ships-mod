"""Ropes with fewer sides and only the bends that show: a rope's mesh is a row of rings (gear.rope, gear.grommet)."""
import numpy as np

from .. import gear, mesh as M

SIDES = (3, 5, 6, 7, 8, 10, 12)                              # a rope's ring may have any of these


def rings(mesh):
    """How many points its ring has, or None for a mesh that is no row of rings."""
    v, f, best = len(mesh.V), len(mesh.F), None
    for n in SIDES:
        k = v // n
        if v % n == 0 and k > 1 and f in (2 * n * k - 4, 2 * n * k) or v % n == 0 and k > 3 and 0 < 2 * n * k - f <= 4 * k and (2 * n * k - f) % 4 == 0:
            R = mesh.V.reshape(k, n, 3)                      # only its own number of sides gives rings whose points lie equally far out
            d = np.linalg.norm(R - R.mean(1, keepdims=True), axis=2)
            e = float(np.median(np.ptp(d, axis=1) / np.maximum(d.mean(1), 1e-9)))
            if best is None or e < best[0] - 1e-3:
                best = e, n
    return best[1] if best and best[0] < 0.6 else None


def paths(mesh):
    """The ropes of a mesh, each (its first ring, the middle of each of its rings, its radius, whether it is closed); none: it is no rope.
    A timber may hold several: a rope and the turns that make it fast."""
    n = rings(mesh)
    if not n:
        return []
    R = mesh.V.reshape(-1, n, 3)
    P = R.mean(1)
    far = np.linalg.norm(R - P[:, None], axis=2)
    of = np.sort(np.asarray(mesh.F) // n, axis=1)
    joined = set(map(tuple, of[of[:, 0] != of[:, 2]][:, [0, 2]].tolist()))
    cut = [0, *(k + 1 for k in range(len(P) - 1) if (k, k + 1) not in joined), len(P)]
    return [(a, P[a:b], float(np.median(far[a:b])) * np.cos(np.pi / n), b - a > 2 and (a, b - 1) in joined) for a, b in zip(cut, cut[1:]) if b - a > 1]


def apart(mesh):
    """A mesh's loose pieces, each a mesh of its own."""
    own = np.arange(len(mesh.V))
    while True:
        low = own[mesh.F].min(1)
        new = own.copy()
        np.minimum.at(new, mesh.F.ravel(), np.repeat(low, 3))
        if (new == own).all():
            break
        own = new
    out = []
    for k in np.unique(own[mesh.F[:, 0]]):
        at = np.full(len(own), -1)
        keep = np.nonzero(own == k)[0]
        at[keep] = np.arange(len(keep))
        out.append(M.Mesh(mesh.V[keep], at[mesh.F[own[mesh.F[:, 0]] == k]]))
    return out


def thin_eye(mesh, thin=None):
    """An eyebolt with its ring drawn as a thin rope's is; its plate and shank as they are."""
    out = []
    for m in apart(mesh):
        run = paths(m)
        out.append((thin or Thin(0.006)).drawn(*run[0][1:]) if len(run) == 1 and run[0][3] else m)
    return merged(out)


def merged(parts):
    parts = [m for m in parts if m is not None]
    if not parts:
        return None
    at = np.cumsum([0] + [len(m.V) for m in parts])
    return M.Mesh(np.vstack([m.V for m in parts]), np.vstack([m.F + k for m, k in zip(parts, at)]))


class Thin:
    """`tol`: how far a thinned rope may lie from its path (m); ropes thinner than `fine` (radius, m) get three sides, others four."""

    def __init__(self, tol=0.012, fine=0.016):
        self.tol, self.fine = tol, fine

    def __call__(self, mesh):
        return merged([self.drawn(*p[1:]) for p in paths(mesh)]) or mesh

    def drawn(self, P, r, closed=False):
        """A rope of radius r along a path; where it doubles back it is drawn as two."""
        if closed:
            P = np.vstack([P, P[:1]])
        keep = M.spare(P[None], min(self.tol, 1.5 * r), [len(P) // 3, 2 * len(P) // 3] if closed else ())
        P = P[keep]
        P = P[np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-5]]
        if len(P) < 2:
            return None
        d = np.diff(P, axis=0)
        d /= np.linalg.norm(d, axis=1)[:, None]
        back = (np.nonzero((d[:-1] * d[1:]).sum(1) < -0.5)[0] + 1).tolist()
        sides = 3 if r < self.fine else 4
        wide = r * (0.86 if sides == 3 else 0.945)           # flats a little out, so that it looks as thick as the round one
        if closed and len(P) > 3 and not back:
            return gear.grommet(P[:-1], wide, sides)
        return merged([gear.rope(P[a:b + 1], wide, sides) for a, b in zip([0, *back], [*back, len(P) - 1])])
