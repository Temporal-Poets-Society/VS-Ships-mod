"""A timber's closed mesh as few flat faces: neighbouring triangles that lie nearly in one plane become one face.

The line between two faces is thinned once, for both, so a timber has no cracks. What comes out are convex polygons with their face's normal.
"""
import numpy as np

from .. import mesh as M


class Tolerance:
    """How far a face may turn (degrees) and stand off (m) from the first triangle's plane, and its edge from the true one (m)."""

    def __init__(self, turn=9.0, off=0.006, edge=0.005):
        self.cos, self.off, self.edge = float(np.cos(np.radians(turn))), off, edge


class Facets:
    def __init__(self, mesh, tol):
        m = M.weld(mesh)
        self.V, self.F, self.tol = m.V, m.F, tol
        P = self.V[self.F]
        n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        self.area = np.linalg.norm(n, axis=1) / 2
        self.n = n / np.maximum(2 * self.area, 1e-15)[:, None]

    def faces(self):
        """[(normal, [convex polygon (k, 3)])]"""
        if not len(self.F):
            return []
        self._neighbours()
        self._grow()
        self._thin()
        out = []
        for r in range(self.count):
            T = np.nonzero(self.region == r)[0]
            n = (self.n[T] * self.area[T][:, None]).sum(0)
            if np.linalg.norm(n) < 1e-9:
                continue
            n /= np.linalg.norm(n)
            polys = self._polygon(T, n) or [self.V[self.F[t]] for t in T if self.area[t] > 1e-8]
            if polys:
                out.append((n, polys))
        return out

    def _neighbours(self):
        F = self.F
        E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        at = {}
        for k, (a, b) in enumerate(E.tolist()):
            at[a, b] = k % len(F)
        self.by_edge = at
        self.next = [[at.get((b, a), -1) for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))] for f in F.tolist()]

    def _grow(self):
        P, n, cos, off = self.V[self.F], self.n, self.tol.cos, self.tol.off
        region = np.full(len(self.F), -1)
        k = 0
        for seed in np.argsort(-self.area, kind="stable").tolist():
            if region[seed] >= 0:
                continue
            fits = (n @ n[seed] >= cos) & (np.abs((P - P[seed, 0]) @ n[seed]).max(1) <= off) | (self.area < 1e-9)
            region[seed], todo = k, [seed]
            while todo:
                for q in self.next[todo.pop()]:
                    if q >= 0 and region[q] < 0 and fits[q]:
                        region[q] = k
                        todo.append(q)
            k += 1
        self.region, self.count = region, k

    def _thin(self):
        """The points that the lines between faces keep."""
        region = self.region
        lines, meets = {}, {}
        for (a, b), t in self.by_edge.items():
            q = self.by_edge.get((b, a), -1)
            s = region[q] if q >= 0 else -1
            if region[t] != s:
                lines.setdefault(a, set()).add(b)
                lines.setdefault(b, set()).add(a)
                for v in (a, b):
                    meets.setdefault(v, set()).update((region[t], s))
        keep = {v for v in lines if len(lines[v]) != 2 or len(meets[v]) != 2}
        seen = set()
        for start in [*keep, *lines]:
            if start not in keep and start in seen:
                continue
            for first in lines[start]:
                if (start, first) in seen:
                    continue
                way, v = [start, first], first
                while v not in keep and v != start:
                    v = next((w for w in lines[v] if w != way[-2]), way[-2])
                    way.append(v)
                seen.update(zip(way[:-1], way[1:]))
                seen.update(zip(way[1:], way[:-1]))
                seen.update(way)
                if way[0] == way[-1] and len(way) > 3:       # a line closed on itself: its two farthest points stay
                    d = np.linalg.norm(self.V[way] - self.V[way[0]], axis=1)
                    k = int(np.argmax(d))
                    for part in (way[:k + 1], way[k:]):
                        keep.update(part[i] for i in M.spare(self.V[part][None], self.tol.edge))
                else:
                    keep.update(way[i] for i in M.spare(self.V[way][None], self.tol.edge))
        self.keep = keep

    def _polygon(self, T, n):
        """A face's convex pieces within its thinned outline; None where the outline does not hold it."""
        inside = set(T.tolist())
        go = {}
        for t in inside:
            f = self.F[t].tolist()
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                if self.by_edge.get((b, a), -1) not in inside:
                    go.setdefault(a, []).append(b)
        loops = []
        while go:
            a = next(iter(go))
            way = [a]
            while True:
                b = go[way[-1]].pop()
                if not go[way[-1]]:
                    del go[way[-1]]
                if b == a:
                    break
                way.append(b)
                if b not in go:
                    return None
            way = [v for v in way if v in self.keep]
            if len(way) > 2:
                loops.append(way)
        if not loops:
            return None
        u, v = M.plane_basis(n)
        at = np.stack([self.V @ u, self.V @ v], 1)
        whole = sum(abs(np.dot(self.n[t], n)) * self.area[t] for t in inside)
        ring = _bridged(loops, at)
        tris = M.earclip(at[ring]) if ring else []
        got = sum(_area2(at[[ring[i] for i in t]]) for t in tris)
        if not tris or abs(got - whole) > 0.04 * whole + 1e-5:
            return None
        return [self.V[p] for p in _convex([[ring[i] for i in t] for t in tris], at)]


def _area2(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(x @ np.roll(y, -1) - y @ np.roll(x, -1))


def _bridged(loops, at):
    """One ring of an outline and its holes, each joined to it by a cut there and back."""
    loops = sorted(loops, key=lambda w: -abs(_area2(at[w])))
    ring = list(loops[0])
    for hole in loops[1:]:
        D = np.linalg.norm(at[ring][:, None] - at[hole][None], axis=2)
        for k in np.argsort(D, axis=None)[:40]:
            i, j = divmod(int(k), len(hole))
            a, b = at[ring[i]], at[hole[j]]
            if not any(_crosses(a, b, at[w[q]], at[w[(q + 1) % len(w)]]) for w in (ring, hole) for q in range(len(w))):
                break
        else:
            return None
        ring = ring[:i + 1] + hole[j:] + hole[:j + 1] + ring[i:]
    return ring


def _crosses(a, b, c, d):
    s = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return s(a, b, c) * s(a, b, d) < -1e-18 and s(c, d, a) * s(c, d, b) < -1e-18


def _convex(polys, at):
    """Triangles joined over their shared edges for as long as they stay convex."""
    polys, k = [list(p) for p in polys], 0
    while k < len(polys):
        p, grown = polys[k], True
        while grown:
            grown = False
            for q in range(k + 1, len(polys)):
                j = _joined(p, polys[q], at)
                if j:
                    p = polys[k] = j
                    polys.pop(q)
                    grown = True
                    break
        k += 1
    return polys


def _joined(p, q, at):
    for i, a in enumerate(p):
        b = p[(i + 1) % len(p)]
        for j, c in enumerate(q):
            if c == b and q[(j + 1) % len(q)] == a:
                ring = p[i + 1:] + p[:i + 1] + [q[(j + 2 + e) % len(q)] for e in range(len(q) - 2)]
                if len(set(ring)) < len(ring):
                    return None
                P = at[ring]
                e = np.roll(P, -1, 0) - P
                f = np.roll(e, -1, 0)
                return ring if (e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0] > -1e-7).all() else None
    return None
