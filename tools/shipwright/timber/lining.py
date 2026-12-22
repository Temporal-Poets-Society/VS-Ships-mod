"""Lining off: where the planking's seams run on any hull, found the way planks are hung.

A plank bends freely the flat way and twists, but hardly bends edgewise. So a seam is a curve on the hull's surface
with as little sideways (geodesic) curvature as it can have, at a board's width from the seam before it. The first seam
is the wale's line (`sheer.ref`): the straightest batten near that line. From it the strakes are laid one after
another down to the keel, each against the one before, each the least-squares best of

    edge-set: (geodesic curvature / `edgeSet`)^2          how hard the board must be bent edgewise, 1/m
    width:    ((width - target) / tolerance)^2            over the keel the girth left shared by the strakes left, so
                                                          the last seams run along the garboard; beyond the keel's
                                                          ends the board's own width, held loosely, so the strakes run
                                                          on and the stem, the post or the transom cuts them off

No seam is given a height at the stem or the post: where it ends, and how much it sweeps up there, follows from the
hull. The hull is read only as sections (points from the lowest up), so any hull that has sections can be planked.
"""
import numpy as np
from scipy.linalg import solveh_banded

DS = 0.01                  # the sections' sampling along their girth, m


def columns(x0, x1, step=0.15, fine=0.06, near=1.5):
    """Columns from x0 to x1, closer over the last `near` metres forward, where the bow rounds into the stem."""
    return np.unique(np.round(np.r_[np.arange(x0, x1 - near, step), np.arange(x1 - near, x1, fine)], 4))


class Sections:
    """Sections resampled from a line on the side (heights `y0` at the columns `xs`) down, every DS of girth, carried
    on straight past their lowest points so a seam can run out of the hull."""

    def __init__(self, section, xs, y0, depth):
        n = int(depth / DS) + 1
        self.xs, self.Y, self.Z = np.asarray(xs, float), np.zeros((len(xs), n)), np.zeros((len(xs), n))
        self.low = np.zeros(len(xs))                   # the girth from the line down to the section's lowest point
        g = np.arange(n) * DS
        for i, x in enumerate(self.xs):
            P = section(x)
            q = P[::-1, 1:]                            # (y, z) from the top down
            k = int(np.argmax(q[:, 0] <= y0[i]))
            if k == 0:
                q = np.vstack([[y0[i], q[0, 1]], q]) if q[0, 0] < y0[i] else np.vstack([q[-1:], q[-1:] - [1e-6, 0]])
                k = 1
            t = (q[k - 1, 0] - y0[i]) / max(q[k - 1, 0] - q[k, 0], 1e-12)
            q = np.vstack([q[k - 1] + t * (q[k] - q[k - 1]), q[k:]])
            s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
            q, s = q[np.r_[True, np.diff(s) > 1e-9]], s[np.r_[True, np.diff(s) > 1e-9]]
            self.low[i] = s[-1]
            j = max(0, min(int(np.searchsorted(s, s[-1] - 0.10)), len(s) - 2))
            d = (q[-1] - q[j]) / max(s[-1] - s[j], 1e-9) if len(s) > 1 else np.array([-1.0, 0.0])
            over = np.maximum(g - s[-1], 0.0)
            self.Y[i] = np.interp(g, s, q[:, 0]) + over * d[0]
            self.Z[i] = np.interp(g, s, q[:, 1]) + over * d[1]

    def points(self, i, sg):
        """Points (x, y, z) and unit tangents down the section at girths sg on the columns i."""
        u = np.clip(sg / DS, 0.0, self.Y.shape[1] - 2.001)
        k = u.astype(int)
        t = u - k
        y0, y1, z0, z1 = self.Y[i, k], self.Y[i, k + 1], self.Z[i, k], self.Z[i, k + 1]
        P = np.stack([self.xs[i], y0 + t * (y1 - y0), z0 + t * (z1 - z0)], 1)
        P[:, 1:] += ((sg / DS - u) * DS)[:, None] * np.stack([y1 - y0, z1 - z0], 1) / DS
        a, b = np.maximum(k - 4, 0), np.minimum(k + 5, self.Y.shape[1] - 1)      # over 9 cm: no noise from the points
        T = np.stack([np.zeros(len(u)), self.Y[i, b] - self.Y[i, a], self.Z[i, b] - self.Z[i, a]], 1)
        return P, T / np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)


def edge_curvature(P, T):
    """A curve's geodesic curvature (1/m, at its inner points) on a surface that holds the directions T, with its
    tangents and the steps' mean length there."""
    a, b = P[1:-1] - P[:-2], P[2:] - P[1:-1]
    la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    k = 2.0 * (b / lb[:, None] - a / la[:, None]) / (la + lb)[:, None]
    t = P[2:] - P[:-2]
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    n = np.cross(t, T[1:-1])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return np.einsum("ij,ij->i", k, np.cross(n, t)), t, 0.5 * (la + lb)


def _solve(fun, u0, tol=1e-7):
    """The u that makes the sum of fun(u)^2 least (Levenberg-Marquardt). Its rows: the curvature's n - 2, about the columns
    1 to n - 2, then n rows a term; none reaches further than two columns from its own."""
    u, f, n, damp = np.array(u0, float), fun(u0), len(u0), 1e-4
    at = np.r_[np.arange(1, n - 1), np.tile(np.arange(n), (len(f) - n + 2) // n)]
    col = at[:, None] + np.arange(-2, 3)                                                 # the columns each row may reach
    ok, group, h = (col >= 0) & (col < n), np.arange(n) % 5, 1e-6
    for _ in range(40):
        D = np.stack([(fun(u + h * (group == g)) - f) / h for g in range(5)], 1)            # columns five apart at once
        J = np.where(ok, np.take_along_axis(D, col % 5, 1), 0.0)
        A, b = np.zeros((5, n)), np.zeros(n)
        for p in range(5):
            np.add.at(b, col[ok[:, p], p], (J[:, p] * f)[ok[:, p]])
            for q in range(p, 5):
                w = ok[:, p] & ok[:, q]
                np.add.at(A[q - p], col[w, p], (J[:, p] * J[:, q])[w])
        while True:
            B = A.copy()
            B[0] = B[0] * (1.0 + damp) + 1e-12
            du = -solveh_banded(B, b, lower=True)
            new = fun(u + du)
            if new @ new <= f @ f or damp > 1e8:
                break
            damp *= 10.0
        done = np.abs(du).max() < tol or f @ f - new @ new < tol * (f @ f)
        if new @ new <= f @ f:
            u, f, damp = u + du, new, damp * 0.1
        if done:
            break
    return u


def wale(section, xs, y_ref, edge_set, tol):
    """The first seam: heights on the columns xs, the straightest batten within about `tol` m of the line y_ref."""
    xs = np.asarray(xs, float)
    secs = [section(x) for x in xs]

    def pts(y):
        z = np.array([np.interp(v, P[:, 1], P[:, 2]) for v, P in zip(y, secs)])
        h = 0.05
        dz = np.array([np.interp(v + h, P[:, 1], P[:, 2]) - np.interp(v - h, P[:, 1], P[:, 2]) for v, P in zip(y, secs)])
        T = np.stack([0 * z, np.full(len(z), 2 * h), dz], 1)
        return np.stack([xs, y, z], 1), T / np.linalg.norm(T, axis=1, keepdims=True)

    def fun(y):
        kg, _, dl = edge_curvature(*pts(y))
        w = np.sqrt(np.r_[dl[:1], dl, dl[-1:]])
        return np.r_[kg / edge_set * np.sqrt(dl), (y - y_ref) / tol * w]
    return _solve(fun, np.asarray(y_ref, float).copy())


def line_off(S, keel, n, width, edge_set, tol=(0.04, 0.10), least=0.6, most=1.25, garboard=None):
    """The seams below the first one: n strakes from it to the garboard's lower edge. `keel`: (aft, fore) ends of the
    keel. `garboard`: where its upper edge is wanted (the girth from each section's lowest point) and how many strakes above
    it make room for that; else it has a share like the rest. Returns (girths below the first seam, one row a seam, nan where
    the seam has left the hull; a report)."""
    xs = S.xs
    N = len(xs)
    i = np.arange(N)
    # the girth left is shared out over the keel; past its ends that hold is let go over a metre
    def held(aft, fore):
        u = np.clip(1.0 - np.maximum(aft - xs, xs - fore), 0.0, 1.0)
        return u * u * (3 - 2 * u)
    share_over, share_tol, given = held(keel[0], keel[1] - 1.0), tol[0], 0.0
    mid = 0.5 * (keel[0] + keel[1])
    m = int(np.argmin(np.abs(xs - mid)))
    out = np.nonzero(S.low <= 0.02)[0]                 # under the counter the line may lie below the stern's edge
    prev, live = np.zeros(N), (i > max(out[out < m], default=-1)) & (i < min(out[out > m], default=N))
    G, report = [np.where(live, 0.0, np.nan)], []
    for k in range(1, n):
        left = n - k + 1                               # strakes
        if garboard and n - k <= garboard[1]:          # held closer, and on over the forefoot, as the garboard is
            left, given, share_over, share_tol = n - k, garboard[0], held(keel[0], keel[1] + 0.5), 0.5 * tol[0]
        over, share = share_over, np.clip((S.low - given - prev) / left, least * width, most * width)
        target = width + over * (share - width)
        sig = tol[1] + over * (share_tol - tol[1])
        d = None
        for _ in range(3):                             # again without the columns where it turns out to have left
            j = i[live]
            if len(j) < 8:
                break
            Pp, Tp = S.points(j, prev[j])
            tp = np.gradient(Pp, axis=0)
            tp /= np.linalg.norm(tp, axis=1, keepdims=True)
            sn0 = np.linalg.norm(np.cross(tp, Tp), axis=1)

            def fun(d, full=False):
                P, T = S.points(j, prev[j] + d)
                kg, t, dl = edge_curvature(P, T)
                t = np.vstack([t[:1], t, t[-1:]])
                wd = d * 0.5 * (sn0 + np.linalg.norm(np.cross(t, T), axis=1))     # the width square to the seams
                if full:
                    return kg, wd, dl
                w = np.sqrt(np.r_[dl[:1], dl, dl[-1:]])
                out = np.maximum(least * width - wd, 0.0) + np.maximum(wd - most * width, 0.0)
                return np.r_[kg / edge_set * np.sqrt(dl), (wd - target[j]) / sig[j] * w, out / 0.01 * w]
            d = _solve(fun, target[j] / np.maximum(sn0, 0.25))
            inside = np.zeros(N, bool)
            inside[j] = prev[j] + d < S.low[j] - 1e-3
            if not inside.any():
                d = None
                break
            m = int(i[inside][np.argmin(np.abs(xs[inside] - mid))])      # one run about the middle
            a = b = m
            while a > 0 and inside[a - 1]:
                a -= 1
            while b < N - 1 and inside[b + 1]:
                b += 1
            if a == j[0] and b == j[-1]:
                break
            live = (i >= a) & (i <= b)
        if d is None or len(j) < 8:
            G += [np.full(N, np.nan)] * (n - k)
            break
        kg, wd, _ = fun(d, True)
        new = np.full(N, np.nan)
        new[j] = prev[j] + d
        live = (i >= j[0]) & (i <= j[-1]) & (np.nan_to_num(new, nan=1e9) < S.low - 1e-3)
        report.append(dict(seam=k, x=(float(xs[j[0]]), float(xs[j[-1]])), width=(float(wd.min()), float(wd.max())),
                           edgeSet=float(np.abs(kg).max())))
        out = new.copy()                               # the last columns' section ends on the stem: carried on there
        for e, st in ((j[0] + 3, -1), (j[-1] - 3, 1)):  # straight, from three columns in to two past the end
            sl = (new[e] - new[e - 3 * st]) / (xs[e] - xs[e - 3 * st])
            for c in range(e + st, e + 6 * st, st):
                if 0 <= c < N:
                    out[c] = new[e] + sl * (xs[c] - xs[e])
        G.append(out)
        prev = new
    return np.array(G), report
