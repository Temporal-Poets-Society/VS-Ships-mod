"""Closed triangle meshes for timbers: lofts of rings, plane splits, welding, the closure test.

A timber is closed by construction: a loft joins rings of equal vertex count with quads and caps its two ends; a plane
split caps both halves with one triangulation of the cut. Two timbers that share a face compute its points with the
same functions, and every quad is split along the diagonal through its least corner (by coordinates), so the two
copies of a shared face are the same triangles: touching timbers meet without overlap.
"""
import numpy as np

ROUND = 9  # decimals kept when vertices are welded


class Mesh:
    def __init__(self, V, F):
        self.V = np.asarray(V, float).reshape(-1, 3)
        self.F = np.asarray(F, np.int64).reshape(-1, 3)

    def __getstate__(self):
        return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}         # the check's rays stay out of a file

    def copy(self):
        return Mesh(self.V.copy(), self.F.copy())

    @property
    def bounds(self):
        if getattr(self, "_box", (None,))[0] is not self.V:             # (a mesh's points are replaced, never changed)
            self._box = self.V, np.array([self.V.min(0), self.V.max(0)])
        return self._box[1].copy()

    def volume(self):
        a, b, c = (self.V[self.F[:, k]] for k in range(3))
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)

    def area(self):
        return tri_areas(self.V, self.F).sum()

    def flipped(self):
        return Mesh(self.V, self.F[:, ::-1])

    def transformed(self, fn):
        return Mesh(fn(self.V), self.F)


def tri_areas(V, F):
    a, b, c = (V[F[:, k]] for k in range(3))
    return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)


def weld(m):
    """Merge vertices at the same place; drop triangles that lose a corner."""
    key = np.round(m.V, ROUND)
    uniq, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    order = np.argsort(first)                                # points keep the order they came in, so a part that moves keeps its points
    uniq, inv = uniq[order], np.argsort(order)[inv.reshape(-1)]
    inv = inv.reshape(-1)
    F = inv[m.F]
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    # the first point that rounded to each key keeps its exact coordinates
    first = np.full(len(uniq), -1)
    first[inv[::-1]] = np.arange(len(inv))[::-1]
    return Mesh(m.V[first], F[ok])


def concat(meshes):
    V, F, n = [], [], 0
    for m in meshes:
        V.append(m.V)
        F.append(m.F + n)
        n += len(m.V)
    if not V:
        return Mesh(np.zeros((0, 3)), np.zeros((0, 3), int))
    return Mesh(np.vstack(V), np.vstack(F))


# ----------------------------------------------------------------------------------------------- polygons
def newell(P):
    P = np.asarray(P, float)
    Q = np.roll(P, -1, axis=0)
    n = np.array([np.sum((P[:, 1] - Q[:, 1]) * (P[:, 2] + Q[:, 2])),
                  np.sum((P[:, 2] - Q[:, 2]) * (P[:, 0] + Q[:, 0])),
                  np.sum((P[:, 0] - Q[:, 0]) * (P[:, 1] + Q[:, 1]))])
    return n


def plane_basis(n):
    n = n / np.linalg.norm(n)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(n, a)
    u /= np.linalg.norm(u)
    return u, np.cross(n, u)


def _cross2(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def earclip(P2, flat=False):
    """Triangles (index triples, counter-clockwise) of a simple polygon given counter-clockwise in 2D. A point lying
    in line with its neighbours is passed over; with `flat` it gets its triangle of no area, so that every edge of
    the polygon is some triangle's edge."""
    idx = list(range(len(P2)))
    out = []
    guard = 0
    while len(idx) > 3 and guard < 10 * len(P2) ** 2 + 100:
        guard += 1
        n = len(idx)
        best = None
        for k in range(n):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
            a, b, c = P2[i0], P2[i1], P2[i2]
            cr = _cross2(a, b, c)
            if cr <= 1e-14:
                if abs(cr) <= 1e-14 and best is None:
                    best = ("flat", k)
                continue
            inside = False
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                p = P2[j]
                if (_cross2(a, b, p) >= -1e-14 and _cross2(b, c, p) >= -1e-14 and _cross2(c, a, p) >= -1e-14):
                    if not (np.allclose(p, a) or np.allclose(p, b) or np.allclose(p, c)):
                        inside = True
                        break
            if not inside:
                best = ("ear", k)
                break
        if best is None:
            break
        kind, k = best
        i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
        if kind == "ear" or flat:
            out.append((i0, i1, i2))
        idx.pop(k)
    if len(idx) == 3 and (flat or _cross2(P2[idx[0]], P2[idx[1]], P2[idx[2]]) > 1e-14):
        out.append(tuple(idx))
    return out


def cap(P, normal=None, flat=False):
    """Triangles of a planar-ish 3D polygon, oriented to `normal` (default: the polygon's own winding); `flat` as in
    earclip."""
    P = np.asarray(P, float)
    keep = [0]
    for i in range(1, len(P)):
        if np.linalg.norm(P[i] - P[keep[-1]]) > 1e-10:
            keep.append(i)
    if len(keep) > 1 and np.linalg.norm(P[keep[-1]] - P[keep[0]]) <= 1e-10:
        keep.pop()
    if len(keep) < 3:
        return []
    Q = P[keep]
    n = newell(Q)
    if np.linalg.norm(n) < 1e-14:
        return []
    u, v = plane_basis(n)
    P2 = np.stack([Q @ u, Q @ v], 1)  # counter-clockwise seen along n by construction
    tris = earclip(P2, flat)
    tris = [(keep[a], keep[b], keep[c]) for a, b, c in tris]
    if normal is not None and np.dot(n, normal) < 0:
        tris = [(a, c, b) for a, b, c in tris]
    return tris


# ----------------------------------------------------------------------------------------------- lofts
def quads(Q, V):
    """Two triangles of every quad a-b-c-d (rows of indices into V), each split through its least corner: (2n, 3)."""
    Q = np.asarray(Q, np.int64).reshape(-1, 4)
    order = np.unique(np.round(V, 7), axis=0, return_inverse=True)[1].reshape(-1)        # by coordinates
    even = np.argmin(order[Q], axis=1) % 2 == 0
    T = np.where(even[:, None], Q[:, [0, 1, 2, 0, 2, 3]], Q[:, [0, 1, 3, 1, 2, 3]])
    return T.reshape(-1, 3)


def spare(curves, tol, keep=()):
    """The points that curves of equally many points need: indices, the ends and `keep` among them, so that no point left
    out lies more than `tol` from the straight line between the ones kept, on any of the curves (curve, point, 3). Curves
    thinned together keep the same points, so a loft through them stays one."""
    P = np.asarray(curves, float)
    n = P.shape[1]
    fixed = sorted({0, n - 1, *keep})
    out, todo = set(fixed), list(zip(fixed[:-1], fixed[1:]))
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        A, d, q = P[:, a, None], P[:, b, None] - P[:, a, None], P[:, a + 1:b]
        t = np.clip(((q - A) * d).sum(2) / np.maximum((d * d).sum(2), 1e-18), 0.0, 1.0)
        off = np.linalg.norm(q - A - t[..., None] * d, axis=2).max(0)
        k = int(np.argmax(off))
        if off[k] > tol:
            out.add(a + 1 + k)
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return sorted(out)


FAIR = 1e-3                     # m: how far a timber's drawn face may lie from the hull's true curve


def slim(rings, parts=2, tol=FAIR, keep=(), along=True, points=()):
    """A loft's rings with only the points, and `along` it only the rings, that its curves need (`spare`). Each ring is
    `parts` runs of equally many points, every second one running back; `keep`: rings that stay, `points`: points of a run
    that do."""
    R = np.array(rings, float)
    n, K, _ = R.shape
    m = K // parts
    S = R.reshape(n, parts, m, 3).copy()
    S[:, 1::2] = S[:, 1::2, ::-1]
    at = spare(S.reshape(n * parts, m, 3), tol, points) if m > 2 else range(m)
    S = S[:, :, at]
    S[:, 1::2] = S[:, 1::2, ::-1]
    S = S.reshape(n, -1, 3)
    return list(S[spare(S.transpose(1, 0, 2), tol, keep)] if along and n > 2 else S)


def loft(rings, caps=True):
    """A closed mesh through rings of equal length (each a closed polygon, in order along the timber)."""
    R = [np.asarray(r, float) for r in rings]
    K = len(R[0])
    assert all(len(r) == K for r in R), [len(r) for r in R]
    # a timber may run out to an edge (a ring of no area), but only once: two such rings at an end would join by
    # faces of no area, edges shared by three faces
    flat = [np.linalg.norm(newell(r)) < 1e-10 for r in R]
    while len(R) > 2 and flat[0] and flat[1]:
        R, flat = R[1:], flat[1:]
    while len(R) > 2 and flat[-1] and flat[-2]:
        R, flat = R[:-1], flat[:-1]
    V = np.vstack(R)
    k = np.arange(K)
    Q = np.stack([k, (k + 1) % K, (k + 1) % K + K, k + K], 1)
    F = [quads((np.arange(len(R) - 1)[:, None, None] * K + Q).reshape(-1, 4), V)]
    if caps:
        t = R[-1].mean(0) - R[0].mean(0)
        # the caps turn the way the rings wind, so they agree with the sides (all are flipped together below)
        nr = sum(newell(r) for r in R)
        if np.dot(nr, t) < 0:
            t = -t
        F += [np.array(c, np.int64).reshape(-1, 3) + o
              for c, o in ((cap(R[-1], t, True), (len(R) - 1) * K), (cap(R[0], -t, True), 0))]    # the sides have every edge of it
    m = weld(Mesh(V, np.vstack(F)))
    if m.volume() < 0:
        m = m.flipped()
    m.rings = R                                         # kept for the shape check (shape.py)
    return m


def band(inner, outer):
    """A closed ring (a rope's turns round two timbers): its inner and outer loops on planes side by side, every loop of
    as many points."""
    A, B = [[np.asarray(r, float) for r in R] for R in (inner, outer)]
    n, K = len(A), len(A[0])
    V, k = np.vstack(A + B), np.arange(K)
    k1, i = (k + 1) % K, np.arange(n - 1)[:, None, None] * K
    Q = [i + np.stack([k, k + K, k1 + K, k1], 1), i + n * K + np.stack([k, k1, k1 + K, k + K], 1)]
    for e, turn in ((0, 1), (n - 1, -1)):                    # the two edges, inner loop to outer
        a, b = e * K, (e + n) * K
        Q.append(np.stack([a + k, a + k1, b + k1, b + k], 1)[:, ::turn])
    m = Mesh(V, quads(np.vstack([q.reshape(-1, 4) for q in Q]), V))
    return m if m.volume() > 0 else m.flipped()


def wreath_quads(n, K):
    """The faces (a, a's next, the next loop's two) of a closed ring through n loops of K points, the last loop joined to the first."""
    i, k = (g.ravel() for g in np.meshgrid(np.arange(n), np.arange(K), indexing="ij"))
    j, l = (i + 1) % n, (k + 1) % K
    return [tuple(int(v) for v in q) for q in np.stack([i * K + k, i * K + l, j * K + l, j * K + k], 1)]


def wreath(loops):
    """A closed ring through loops of as many points each, in order round its section."""
    V = np.vstack(loops)
    return weld(Mesh(V, quads(wreath_quads(len(loops), len(loops[0])), V)))


def mirrored(m):
    """The mesh on the ship's other side."""
    out = Mesh(m.V * [1.0, 1.0, -1.0], m.F[:, ::-1])
    if hasattr(m, "rings"):
        out.rings = [r * [1.0, 1.0, -1.0] for r in m.rings]
    if hasattr(m, "ends"):
        out.ends = m.ends
    return out


def box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    r0 = [(lo[0], lo[1], lo[2]), (lo[0], hi[1], lo[2]), (lo[0], hi[1], hi[2]), (lo[0], lo[1], hi[2])]
    r1 = [(hi[0], y, z) for _, y, z in r0]
    return loft([r0, r1])


# ----------------------------------------------------------------------------------------------- closure
def edges_report(m):
    """Open edges (used once) and bad edges (used more than twice, or twice the same way)."""
    E = np.concatenate([m.F[:, [0, 1]], m.F[:, [1, 2]], m.F[:, [2, 0]]])
    key = np.sort(E, 1)
    uk, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    open_e = int((cnt == 1).sum())
    multi = int((cnt > 2).sum())
    # same direction twice
    fwd = (E[:, 0] < E[:, 1]).astype(int)
    s = np.zeros(len(uk))
    np.add.at(s, inv, fwd)
    twin_same = int(((cnt == 2) & ((s == 0) | (s == 2))).sum())
    return {"open": open_e, "nonManifold": multi, "flipped": twin_same}


def split_tjunctions(m, tol=1e-9):
    """Split edges at vertices lying inside them (so faces meeting a finer neighbour pair their edges)."""
    V, F = m.V, [tuple(f) for f in m.F]
    changed = True
    rounds = 0
    while changed and rounds < 8:
        rounds += 1
        changed = False
        E = {}
        for fi, f in enumerate(F):
            for k in range(3):
                a, b = f[k], f[(k + 1) % 3]
                E.setdefault((min(a, b), max(a, b)), []).append(fi)
        open_edges = [e for e, fs in E.items() if len(fs) == 1]
        if not open_edges:
            break
        ov = np.unique(np.array(open_edges).reshape(-1))
        P = V[ov]
        new_F = list(F)
        dead = set()
        for (a, b) in open_edges:
            fi = E[(a, b)][0]
            if fi in dead:
                continue
            pa, pb = V[a], V[b]
            d = pb - pa
            L2 = d @ d
            if L2 < 1e-20:
                continue
            t = (P - pa) @ d / L2
            perp = np.linalg.norm(P - pa - t[:, None] * d, axis=1)
            inside = (t > 1e-7) & (t < 1 - 1e-7) & (perp < tol * 10 + 1e-7)
            if not inside.any():
                continue
            pts = sorted(zip(t[inside], ov[inside]))
            f = F[fi]
            # rotate f so that the edge runs f[0] -> f[1] in its own direction
            for r in range(3):
                g = f[r:] + f[:r]
                if {g[0], g[1]} == {a, b}:
                    break
            u, w, c = g
            chain = [u] + [p for _, p in (pts if u == a else pts[::-1])] + [w]
            dead.add(fi)
            new_F[fi] = None
            for i in range(len(chain) - 1):
                new_F.append((chain[i], chain[i + 1], c))
            changed = True
        F = [f for f in new_F if f is not None]
    return Mesh(V, np.array(F, np.int64).reshape(-1, 3))


# ----------------------------------------------------------------------------------------------- plane split
def split(m, n, d, eps=1e-9, merge=1e-6):
    """Split a closed mesh by the plane n.p = d into (below, above), closed by one shared cap. A vertex within eps of
    the plane is on it; a cut point within `merge` of another point on the plane is that point (two points closer
    than the weld keeps apart would leave the cap's loop an edge too short to triangulate). The vertices are not
    snapped by `merge`: seen from a steep plane a vertex a little off it is close, and two pieces cut by different
    planes through one line would then end differently on it."""
    n = np.asarray(n, float)
    n = n / np.linalg.norm(n)
    V = m.V.copy()
    s = V @ n - d
    s[np.abs(s) < eps] = 0.0
    newV = list(V)
    cache = {}
    grid = {}                                            # the points on the plane, in cells `merge` wide

    def cell(p):
        return tuple(int(c) for c in np.floor(p / merge))

    def on_plane(k, p):
        grid.setdefault(cell(p), []).append(k)

    def near(p):
        c = cell(p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for k in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if np.linalg.norm(newV[k] - p) <= merge:
                            return k
        return None

    for k in np.nonzero(s == 0.0)[0]:
        on_plane(int(k), V[k])

    def mid(a, b):
        key = (min(a, b), max(a, b))
        if key not in cache:
            t = s[a] / (s[a] - s[b])
            p = V[a] + t * (V[b] - V[a])
            p = p - (p @ n - d) * n
            k = near(p)
            if k is None:
                k = len(newV)
                newV.append(p)
                on_plane(k, p)
            cache[key] = k
        return cache[key]

    # whole faces go to their side; one lying in the plane is the solid's own face there: the top of the part below where
    # it faces along n, the bottom of the part above where it faces against it (one of no area is dropped)
    S = s[m.F]
    no, up = (S == 0).all(1), (S >= 0).all(1)
    dn = np.zeros(len(S))
    dn[no] = np.cross(V[m.F[no, 1]] - V[m.F[no, 0]], V[m.F[no, 2]] - V[m.F[no, 0]]) @ n
    up = np.where(no, dn < 0, up)
    down = np.where(no, dn > 0, (S <= 0).all(1) & ~up)
    below, above = [[(i, tuple(m.F[i])) for i in np.nonzero(w)[0]] for w in (down, up)]
    for i in np.nonzero(~(no | up | down))[0]:
        f = m.F[i]
        # one or two vertices on each side, maybe one on the plane
        poly_b, poly_a = [], []
        for k in range(3):
            a, b = f[k], f[(k + 1) % 3]
            sa, sb = s[a], s[b]
            if sa <= 0:
                poly_b.append(a)
            if sa >= 0:
                poly_a.append(a)
            if (sa < 0 < sb) or (sb < 0 < sa):
                p = mid(a, b)
                poly_b.append(p)
                poly_a.append(p)
        for poly, out in ((poly_b, below), (poly_a, above)):
            out += [(i, (poly[0], poly[q], poly[q + 1])) for q in range(1, len(poly) - 1)]
    below, above = [[f for _, f in sorted(w, key=lambda e: e[0])] for w in (below, above)]
    NV = np.array(newV)
    mb0 = weld(Mesh(NV, np.array(below, np.int64).reshape(-1, 3)))
    # the cap: the cut's loops triangulated; a sliver the triangulation passed over leaves a small loop of its own,
    # capped in a further pass (a loop of three corners by its own triangle, of no area or not)
    mb, caps = mb0, []
    for _ in range(4):
        loops = boundary_loops(mb)
        new = []
        for L in loops:
            P = mb.V[L]
            tris = cap(P, n) if len(L) > 3 else [(0, 1, 2)]
            if tris:
                new.append(P[np.array(tris).reshape(-1)].reshape(-1, 3, 3))
        if not new:
            break
        caps += new
        mb = weld(concat([mb0, tris_mesh(np.concatenate(caps))]))
    capT = np.concatenate(caps) if caps else np.zeros((0, 3, 3))
    ma = weld(concat([Mesh(NV, np.array(above, np.int64).reshape(-1, 3)), tris_mesh(capT[:, ::-1])]))
    return mb, ma


def creased(m, n, d, eps=1e-9):
    """The same closed mesh with corners where its edges cross the plane n . p = d: what lies past it can then be bent."""
    V, s = list(m.V), m.V @ np.asarray(n, float) - d
    new, F = {}, []

    def at(a, b):
        k = (min(a, b), max(a, b))
        if k not in new:
            a, b = k
            new[k] = len(V)
            V.append(V[a] + (V[b] - V[a]) * s[a] / (s[a] - s[b]))
        return new[k]
    for f in m.F:
        ring = []
        for a, b in zip(f, np.roll(f, -1)):
            ring.append(int(a))
            if s[a] * s[b] < 0 and min(abs(s[a]), abs(s[b])) > eps:
                ring.append(at(a, b))
        cuts = [i for i, a in enumerate(ring) if a >= len(m.V)]
        k = cuts[0] if cuts else 0                           # a fan from a cut's corner: no triangle runs along an edge
        ring = ring[k:] + ring[:k]
        F += [(ring[0], ring[i], ring[i + 1]) for i in range(1, len(ring) - 1)]
    return Mesh(np.array(V), np.array(F))


def tris_mesh(T):
    T = np.asarray(T, float).reshape(-1, 3, 3)
    return Mesh(T.reshape(-1, 3), np.arange(len(T) * 3).reshape(-1, 3))


def boundary_loops(m):
    """Closed loops of the open edges, each in the direction the faces' boundary runs."""
    E = np.concatenate([m.F[:, [0, 1]], m.F[:, [1, 2]], m.F[:, [2, 0]]])
    key = np.sort(E, 1)
    uk, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    once = cnt[inv] == 1
    nxt = {}
    for a, b in E[once]:
        nxt.setdefault(int(a), []).append(int(b))
    loops, seen = [], set()
    for a0 in list(nxt):
        if a0 in seen:
            continue
        L, a = [], a0
        while a not in seen and a in nxt:
            seen.add(a)
            L.append(a)
            a = nxt[a][0]
        if len(L) >= 3:
            loops.append(L[::-1])  # the cap's winding: opposite to the faces' boundary
    return loops


def components(m):
    """Connected parts of a mesh (by shared vertices)."""
    parent = np.arange(len(m.V))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for f in m.F:
        r = [find(i) for i in f]
        for x in r[1:]:
            parent[find(x)] = find(r[0])
    roots = np.array([find(i) for i in range(len(m.V))])
    out = []
    for r in np.unique(roots[m.F[:, 0]]):
        F = m.F[roots[m.F[:, 0]] == r]
        used = np.unique(F)
        remap = -np.ones(len(m.V), int)
        remap[used] = np.arange(len(used))
        out.append(Mesh(m.V[used], remap[F]))
    return out
