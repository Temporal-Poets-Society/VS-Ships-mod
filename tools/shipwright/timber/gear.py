"""Shapes that a ship's gear is made of, sized by the caller: ropes along a path, turned pieces, pierced plates, hearts, blocks,
links. Every shape is a closed mesh of flat faces. A `Place` says where it stands and which way it looks, so one shape serves
every ship and every side.
"""
import numpy as np

from . import mesh as M


SQUARE = np.array([(1, -1), (1, 1), (-1, 1), (-1, -1)], float)    # an outline's corners, to be scaled
SKIN = 0.001                                                 # between two faces that touch
MORTISE = 2.9                                                # a block's slot along its pin, in the rope's radii


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class Place:
    """A point with three directions: along `u`, then `v` (as near to the one given as may be), then `w` = u x v."""

    def __init__(self, o, u=(1, 0, 0), v=(0, 1, 0)):
        self.o, self.u, v = np.asarray(o, float), unit(u), np.asarray(v, float)
        self.v = unit(v - (v @ self.u) * self.u)
        self.w = np.cross(self.u, self.v)

    def __call__(self, P):
        return self.o + np.asarray(P, float).reshape(-1, 3) @ np.stack([self.u, self.v, self.w])

    def move(self, u=0.0, v=0.0, w=0.0):
        return Place(self.o + u * self.u + v * self.v + w * self.w, self.u, self.v)


def right(m):
    return m if m.volume() > 0 else m.flipped()


def circle(n, r=1.0, phase=0.5):
    """A regular outline whose flats are r from the middle."""
    t = (np.arange(n) + phase) * 2 * np.pi / n
    return r / np.cos(np.pi / n) * np.stack([np.cos(t), np.sin(t)], 1)


def turned(at, stations, n=12, phase=0.5):
    """A turned piece along `u`: (u, radius) from end to end."""
    return right(M.loft([at(np.column_stack([np.full(n, u), circle(n, r, phase)])) for u, r in stations]))


def plate(at, outline, w0, w1, taper=None):
    """A flat piece: its outline (u, v) between w0 and w1; `taper` a second outline at w1."""
    ends = (outline, outline if taper is None else taper)
    return right(M.loft([at(np.column_stack([np.asarray(p, float), np.full(len(p), w)])) for p, w in zip(ends, (w0, w1))]))


def pierced(at, outer, inner, w0, w1):
    """A flat piece with a hole through it: both outlines (u, v) of as many points."""
    ring = lambda p, w: at(np.column_stack([np.asarray(p, float), np.full(len(p), w)]))
    return M.band([ring(inner, w0), ring(inner, w1)], [ring(outer, w0), ring(outer, w1)])


def box(at, u, v, w):
    """A box: its reach (from, to) along each direction."""
    return plate(at, [(u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1])], *w)


def _rings(P, r, n, closed, plane=None):
    """A rope's section at each point of its path, on the plane that halves the bend there. `plane`: the normal of the plane it bends in;
    the rope's flats, r from its middle, are then towards the inside of its bends."""
    d = np.diff(np.vstack([P, P[:1]]) if closed else P, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    a = np.vstack([d[-1:] if closed else d[:1], d[:len(P) - 1]])
    b = d if closed else np.vstack([d, d[-1:]])
    e = np.cross(d[0], [0.0, 1.0, 0.0] if abs(d[0][1]) < 0.9 else [1.0, 0.0, 0.0]) if plane is None else np.cross(plane, a[0])
    e /= np.linalg.norm(e)
    c, out = circle(n, r), []
    for p, a_, b_ in zip(P, a, b):
        e = e - (e @ a_) * a_                                # carried along without a twist
        e /= np.linalg.norm(e)
        ring = c[:, :1] * e + c[:, 1:] * np.cross(a_, e)
        m = a_ + b_
        if m @ m > 1e-9:
            m /= np.linalg.norm(m)
            ring = ring - ((ring @ m) / (a_ @ m))[:, None] * a_
        out.append(p + ring)
        e = e - ((e @ b_) / (1 + a_ @ b_)) * (a_ + b_)
    return out


def rope(path, r, n=6, plane=None):
    """A rope of radius r along a path, mitred at its bends."""
    R = np.array(_rings(np.asarray(path, float), r, n, False, plane))
    k, V = len(R), R.reshape(-1, 3)
    I, J = (g.ravel() for g in np.meshgrid(np.arange(k - 1), np.arange(n), indexing="ij"))
    K = (J + 1) % n
    ends = [(0, a + 1, a) for a in range(1, n - 1)] + [((k - 1) * n, (k - 1) * n + a, (k - 1) * n + a + 1) for a in range(1, n - 1)]
    return right(M.Mesh(V, np.vstack([M.quads(np.stack([I * n + J, I * n + K, (I + 1) * n + K, (I + 1) * n + J], 1), V), ends])))


def grommet(path, r, n=6):
    """A rope's closed turn along a closed path (its first point is not given again)."""
    P = np.asarray(path, float)
    plane = np.cross(P - P.mean(0), np.roll(P, -1, 0) - P.mean(0)).sum(0)
    plane = None if np.linalg.norm(np.cross(plane, P[1] - P[0])) < 1e-9 else plane
    R = np.array(_rings(P, r, n, True, plane))
    # closing a twist, if the path is not flat: the last section turned to the first
    k, i, j = len(P), np.arange(len(P)), np.arange(n)
    I, J = np.meshgrid(i, j, indexing="ij")
    last = np.linalg.norm(_rings(np.vstack([P, P[:1]]), r, n, False, plane)[-1][0] - R[0], axis=1)
    s = int(np.argmin(last))
    at = lambda a, b: ((a % k) * n + (b + np.where(a >= k, s, 0)) % n).ravel()
    Q = np.stack([at(I, J), at(I, J + 1), at(I + 1, J + 1), at(I + 1, J)], 1)
    V = R.reshape(-1, 3)
    return right(M.Mesh(V, M.quads(Q, V)))


def arc(at, r, a0, a1, n):
    """Points on a curve of radius r in the place's u-v plane, degrees from u."""
    t = np.radians(np.linspace(a0, a1, n))
    return at(np.stack([r * np.cos(t), r * np.sin(t), np.zeros(n)], 1))


def around(half, off):
    """A closed line round a square post of `half` breadths (a, b), `off` its faces, its corners cut."""
    a, b, c = half[0] + off, half[1] + off, off * 0.6
    return np.array([(a, -b + c), (a, b - c), (a - c, b), (-a + c, b), (-a, b - c), (-a, -b + c), (-a + c, -b), (a - c, -b)])


# ------------------------------------------------------------------------------------------ whole fittings
def offset(P, d):
    """A closed outline moved d outward, its corners mitred."""
    P = np.asarray(P, float)
    x, y = np.roll(P, -1, 0).T
    e = np.roll(P, -1, 0) - P
    n = np.stack([e[:, 1], -e[:, 0]], 1) / np.linalg.norm(e, axis=1)[:, None] * np.sign(np.sum(P[:, 0] * y - P[:, 1] * x))
    m = n + np.roll(n, 1, 0)
    return P + d * 2 * m / (m * m).sum(1)[:, None]


def _heart(long, wide):
    """A heart's outline (u, v), its base at u = 0, and the bottom of the score round it."""
    h, w = long, wide / 2
    half = [(0.0, w * 0.72), (h * 0.16, w), (h * 0.5, w * 0.96), (h * 0.83, w * 0.6), (h, w * 0.2)]
    out = np.array(half + [(u, -v) for u, v in half[::-1]])
    return out, offset(out, -0.1 * w)


def heart(at, long, wide, thick):
    """A heart (Red Bay 24M's: a stirrup, flat at its base, with one three-cornered eye), u up the rope from its base; its edge
    is scored for the strop. Gives the mesh and the eye's (bottom, top) along u."""
    h, q, t = long, 0.6 * wide / 2, thick / 2
    out, score = _heart(long, wide)
    e0, e1 = h * 0.28, h * 0.72
    half = [(e0, q * 0.9), (e0 + 0.06 * h, q), (e0 + 0.14 * h, q * 0.9), (e1 - 0.06 * h, q * 0.4), (e1, q * 0.14)]
    eye = np.array(half + [(u, -v) for u, v in half[::-1]])
    loop = lambda p, z: at(np.column_stack([p, np.full(len(p), z)]))
    zs = (-t, -t * 0.8, t * 0.8, t)
    return right(M.band([loop(eye, z) for z in zs], [loop(p, z) for p, z in zip((out, score, score, out), zs)])), (e0, e1)


def strop(at, long, wide, r, tail, closed=False):
    """The rope in a heart's score, its two parts brought together `tail` beyond the top; `closed`: an iron strap, its two
    parts one loop there."""
    P = offset(_heart(long, wide)[1], r + SKIN)      # the base's corner, round by the base, to the top's two corners
    c, h = len(P) // 2, long
    ends = [(h + 0.35 * tail, 1.35 * r), (h + tail, 1.12 * r)] if not closed else [(h + tail - 1.2 * r, 3.1 * r), (h + tail, 2.5 * r)]
    path = [(u, -v) for u, v in ends[::-1]] + [tuple(p) for p in P[c:]] + [tuple(p) for p in P[:c]] + ends
    path = at(np.column_stack([path, np.zeros(len(path))]))
    return grommet(path, r) if closed else rope(path, r, 6, at.w)


def link(at, long, wide, r, n=6):
    """An iron link, long along u, in the u-v plane."""
    a, b, c = long / 2 - r, wide / 2 - r, min(long, wide) * 0.18
    P = [(a, -b + c), (a, b - c), (a - c, b), (-a + c, b), (-a, b - c), (-a, -b + c), (-a + c, -b), (a - c, -b)]
    return grommet(at(np.column_stack([P, np.zeros(8)])), r, n)


def groove(R, r):
    """How far from its pin a rope's middle runs on a sheave of radius R."""
    return 1.03 * (R - 0.55 * r) + 1.12 * r


def sheave(axis, R, r):
    """A sheave that fills its mortise, hollowed for its rope."""
    s = MORTISE * r / 2 - 0.0015
    return turned(axis, [(-s, R), (-0.93 * s, R), (-0.6 * r, R - 0.55 * r), (0.6 * r, R - 0.55 * r), (0.93 * s, R), (s, R)], 12)


def block(at, long, wide, thick, rope_r, sheaves=1):
    """A block hung by its upper end: its shell with a mortise for each sheave, the sheaves and their pin. u down the block, v
    across its face, w along the pin. Gives {part: mesh}."""
    h, w, t = long / 2, wide / 2, thick / 2
    shell = np.array([(-h, w * 0.55), (-h * 0.6, w * 0.95), (h * 0.35, w), (h, w * 0.6), (h, -w * 0.6), (h * 0.35, -w), (-h * 0.6, -w * 0.95), (-h, -w * 0.55)])
    s = MORTISE * rope_r
    web = (2 * t - sheaves * s) / (sheaves + 1)
    out, z = {}, -t
    for k in range(sheaves + 1):
        out[f"cheek {k + 1}"] = plate(at, shell * (0.94 if k in (0, sheaves) else 1.0), z, z + web, shell if k == 0 else shell * (0.94 if k == sheaves else 1.0))
        z += web
        if k < sheaves:
            for tag, a, b in (("head", -h, min(-h * 0.55, h * 0.06 - w * 0.8 - 2.6 * rope_r)), ("foot", h * 0.72, h)):
                out[f"{tag} {k + 1}"] = box(at, (a, b), (-w * 0.5, w * 0.5), (z, z + s))
            R, c = w * 0.8, at.move(u=h * 0.06, w=z + s / 2)
            out[f"sheave {k + 1}"] = sheave(Place(c.o, c.w, c.v), R, rope_r)
            z += s
    return out


def shell(at, long, wide, thick, rope_r, sheaves=1):
    """A block as two meshes: its wooden shell (cheeks, ends) and its sheaves."""
    B = block(at, long, wide, thick, rope_r, sheaves)
    return M.concat([m for k, m in B.items() if "sheave" not in k]), M.concat([m for k, m in B.items() if "sheave" in k])


def lashing(at, half, r, turns, n=6):
    """Turns of rope side by side along u round a squarish section of half breadths (v, w)."""
    L = around(half, r)
    return M.concat([grommet(at(np.column_stack([np.full(8, (k - (turns - 1) / 2) * 2.06 * r), L])), r, n) for k in range(turns)])


def cut(m, at, half_u, half_v):
    """A mesh less a square hole along w through it: closed meshes, one to a piece left."""
    from .ports import box_cut
    R = np.stack([at.u, at.v, at.w])
    local = M.Mesh((m.V - at.o) @ R.T, m.F)
    return [M.Mesh(p.V @ R + at.o, p.F) for p in box_cut(local, -half_u, half_u, -half_v, half_v)]
