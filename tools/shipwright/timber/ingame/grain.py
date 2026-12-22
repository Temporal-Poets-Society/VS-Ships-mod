"""The way a timber's wood runs at each place: along its centre line where it is long, else as the model says (a board's, a block's)."""
import zlib

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from .ropes import paths

LONG = 2.2                                                   # times as long as it is broad: its shape shows its run
STRAIGHT = 4.0                                               # degrees: a centre line that bends less is a straight one
FACES = 0.45                                                 # a face whose plane holds less than this of the run shows end grain
SAWN = ("transom plank", "deck plank", "gun bed", "hatch cover", "bulkhead", "nest floor", "port lid", "gate")      # cut from straight boards, whatever their outline
SAME = np.cos(np.radians(25))


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Run:
    """One centre line: points C, the run's direction T and the length s at each; it goes on straight past its ends."""

    def __init__(self, C, T=None):
        self.C = np.atleast_2d(np.asarray(C, float))
        if T is None:
            d = unit(np.diff(self.C, axis=0))
            T = unit(np.vstack([d[:1], d[:-1] + d[1:], d[-1:]]))
        self.T = np.atleast_2d(np.asarray(T, float))
        step = np.linalg.norm(np.diff(self.C, axis=0), axis=1)
        self.s = np.r_[0.0, np.cumsum(step)]
        turn = np.degrees(np.arccos(np.clip((self.T[:-1] * self.T[1:]).sum(1), -1, 1)))
        self.turned = np.r_[0.0, np.cumsum(turn)]            # how far it has bent up to each point, in degrees

    def at(self, P):
        """For points: (length along the run, its direction there, the point of the line they lie square to)."""
        P = np.atleast_2d(P)
        C, T, s = self.C, self.T, self.s
        f = ((P[:, None] - C[None]) * T[None]).sum(2)        # how far past each point of the line
        far = np.full((len(P), len(C) + 1), np.inf)
        with np.errstate(invalid="ignore", divide="ignore"):
            w = np.clip(f[:, :-1] / (f[:, :-1] - f[:, 1:]), 0, 1)
        on = (f[:, :-1] >= 0) & (f[:, 1:] <= 0)
        if len(C) > 1:
            Q = C[None, :-1] + w[..., None] * (C[1:] - C[:-1])[None]
            far[:, 1:-1] = np.where(on, np.linalg.norm(P[:, None] - Q, axis=2), np.inf)
        for col, k, past in ((0, 0, f[:, 0] <= 0), (-1, -1, f[:, -1] >= 0)):
            far[:, col] = np.where(past, np.linalg.norm(P - C[k] - f[:, k:k + 1 or None] * T[k], axis=1), np.inf)
        j, i = far.argmin(1), np.arange(len(P))
        out = [np.empty(len(P)), np.empty((len(P), 3)), np.empty((len(P), 3))]
        for e, past in ((0, j == 0), (-1, j == len(C))):
            out[0][past], out[1][past], out[2][past] = s[e] + f[past, e], T[e], C[e] + f[past, e][:, None] * T[e]
        on = (j > 0) & (j < len(C))
        if on.any():
            k = j[on]
            q = w[i[on], k - 1][:, None]
            out[0][on] = s[k - 1] + q[:, 0] * (s[k] - s[k - 1])
            out[1][on] = unit((1 - q) * T[k - 1] + q * T[k])
            out[2][on] = C[k - 1] + q * (C[k] - C[k - 1])
        return out


class Grain:
    """A timber's run; a rope's mesh may hold several."""

    def __init__(self, t):
        mesh, way = t.mesh, unit(np.asarray(t.grain, float))
        ways = paths(mesh) if t.kind == "rope" else []
        self.runs = [Run(np.vstack([P, P[:1]]) if closed else P) for _, P, _, closed in ways if len(P) > 1]
        if not self.runs:
            self.runs = [board(mesh, way) if t.kind in SAWN else centre(mesh, way, zlib.crc32(np.int64(len(mesh.F)).tobytes()))]

    def near(self, P):
        """The run a face belongs to."""
        if len(self.runs) == 1:
            return self.runs[0]
        c = np.mean(P, 0)
        return min(self.runs, key=lambda r: np.linalg.norm(c - r.at(c)[2][0]))


def _spread(mesh, count, seed):
    """Points all over a mesh, as many to each square metre."""
    P = mesh.V[mesh.F]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    at = np.cumsum(area)
    rng = np.random.default_rng(seed)
    t = np.searchsorted(at, (np.arange(count) + rng.random(count)) / count * at[-1]).clip(0, len(P) - 1)
    a, b = rng.random((2, count))
    a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
    return P[t, 0] + a[:, None] * (P[t, 1] - P[t, 0]) + b[:, None] * (P[t, 2] - P[t, 0])


def _edges(mesh):
    """The timber's own edges (not the lines across one of its faces): their middles, and their directions as long as they are."""
    P = mesh.V[mesh.F]
    n = unit(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]))
    face, sharp = {}, []
    for t, f in enumerate(mesh.F.tolist()):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            q = face.pop((b, a), None)
            if q is None:
                face[a, b] = t
            elif n[t] @ n[q] < 0.94:
                sharp.append((a, b))
    A, B = (mesh.V[[e[k] for e in sharp]].reshape(-1, 3) for k in (0, 1))
    return (A + B) / 2, B - A


def _common(E, way, weight=None):
    """What the edges within 25 degrees of `way` have in common, the longest most; `way` itself where there are none."""
    long = np.linalg.norm(E, axis=1)
    c = unit(E) @ way
    w = np.where(np.abs(c) > SAME, long ** 2 * (1 if weight is None else weight), 0)
    if w.sum() < 1e-4:
        return way
    return unit((unit(E) * (np.sign(c) * w)[:, None]).sum(0))


def board(mesh, grain):
    """Straight, as the model says, and along the edges near that."""
    return Run([mesh.V.mean(0)], [_common(_edges(mesh)[1], grain)])


def centre(mesh, grain, seed=0):
    S = _spread(mesh, 1200, seed)
    mid = S.mean(0)
    M, E = _edges(mesh)
    U = np.linalg.eigh(np.cov((S - mid).T))[1]
    size = np.ptp((mesh.V - mid) @ U, axis=0)
    full = _volume(mesh) / max(size.prod(), 1e-12)           # how much of its box it fills: a bar or a block nearly all
    if size[2] > 4 * size[1] or size[2] > LONG * size[1] and full > 0.45:
        s, degree = (S - mid) @ U[:, 2], 6 if size[2] > 4 * size[1] else 2
        broad = min(size[1], _broad(mesh, size[2]))
    elif full > 0.55:
        return board(mesh, grain)
    else:
        s, degree = _over(S, U[:, 2]), 3
        broad = _broad(mesh, np.ptp(s))
        if np.ptp(s) < np.hypot(LONG, 1) * broad:            # (from corner to corner)
            return board(mesh, grain)
    r = _line(S, s, broad, degree)
    if r.T.mean(0) @ grain < 0:
        r = Run(r.C[::-1], -r.T[::-1])
    chord = unit(r.T.mean(0))
    if np.degrees(np.arccos(np.clip((r.T @ chord).min(), -1, 1))) < STRAIGHT:
        return board(mesh, grain) if degree == 3 else Run([mid], [_common(E, chord)])
    if len(E):                                               # its edges know its run better than its middle does
        at, half = r.at(M)[0], np.linalg.norm(E, axis=1) / 2
        T = [_common(E, t, np.exp(-0.5 * (np.maximum(np.abs(at - s) - half, 0) / (0.5 * broad)) ** 2)) for s, t in zip(r.s, r.T)]
        r = Run(r.C, unit(np.array([T[0], *(T[k - 1] + 2 * T[k] + T[k + 1] for k in range(1, len(T) - 1)), T[-1]])))
    return r


def _volume(mesh):
    P = mesh.V[mesh.F] - mesh.V.mean(0)
    return abs((P[:, 0] * np.cross(P[:, 1], P[:, 2])).sum()) / 6


def _broad(mesh, long):
    """The breadth of a bar as long as this with the mesh's surface and volume."""
    P = mesh.V[mesh.F]
    area = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum() / 2
    p, q = area / (2 * long), _volume(mesh) / long
    return (p + np.sqrt(max(p * p - 4 * q, 0))) / 2


def _over(S, axis):
    """How far each point lies over the wood from one end."""
    d, q = cKDTree(S).query(S, 9)
    G = csr_matrix((d[:, 1:].ravel() + 1e-9, (np.repeat(np.arange(len(S)), 8), q[:, 1:].ravel())), (len(S), len(S)))
    a = int(np.argmin(S @ axis))
    for _ in range(2):
        s = dijkstra(G, directed=False, indices=a)
        s = np.where(np.isfinite(s), s, 0)
        a = int(np.argmax(s))
    return s


def _line(S, s, broad, most):
    """The curve through the middle of a long cloud of points: the simplest one that keeps to it."""
    best = None
    for degree in range(1, most + 1):
        own = s
        for _ in range(3):
            lo, hi = own.min(), own.max()
            x = 2 * (own - lo) / (hi - lo) - 1
            fit = np.polynomial.legendre.legfit(x, S, degree)
            g = np.linspace(-1, 1, 2 if degree == 1 else 33)
            r = Run(np.polynomial.legendre.legval(g, fit).T, unit(np.polynomial.legendre.legval(g, np.polynomial.legendre.legder(fit)).T))
            own, _, Q = r.at(S)
        ends = np.degrees(np.arccos(np.clip(r.T[0] @ r.T[-1], -1, 1)))
        if best is not None and (r.turned[-1] > 200 or r.turned[-1] - ends > 60):
            break                                            # it winds about: the simpler one before it is nearer
        of = np.digitize(own, np.linspace(own.min(), own.max(), 13)[1:-1])
        away = [np.linalg.norm((S - Q)[of == k].mean(0)) for k in range(1, 11) if (of == k).sum() > 12]
        miss = max(away, default=0.0)
        if best is None or miss < 0.8 * best[0]:
            best = miss, r
        if miss < 0.12 * broad:
            break
    return best[1]


def off(grain, P, uv, n):
    """Degrees between the drawn fibres (the texture's u) and the run on each of a quad's two triangles: [(degrees, m2)]; end grain is left out."""
    out = []
    for a, b, c in ((0, 1, 2), (0, 2, 3)):
        e, f = P[b] - P[a], P[c] - P[a]
        (eu, ev), (fu, fv) = uv[b] - uv[a], uv[c] - uv[a]
        area = np.linalg.norm(np.cross(e, f)) / 2
        if area < 1e-7:
            continue
        mid = (P[a] + P[b] + P[c]) / 3
        T = grain.near(mid[None]).at(mid)[1][0]
        T = T - n * (n @ T)
        if np.linalg.norm(T) < FACES:
            continue
        d = fv * e - ev * f                                  # where v stays the same, only u grows
        size = np.linalg.norm(d)
        cos = abs(d @ T) / max(size * np.linalg.norm(T), 1e-12) if size > 1e-12 else 0.0
        out.append((float(np.degrees(np.arccos(min(1.0, cos)))), float(area)))
    return out
