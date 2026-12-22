"""What one walks on and bumps into: the ship's timbers in voxels, as the game's definition keeps them."""
import base64
import zlib

import numpy as np

SOFT = {"rope", "sail", "block", "heart", "iron", "yard", "cleat", "port lid", "hatch cover", "boomkin", "stock"}


def skin(mesh, step=0.08, inside=0.004):
    """Points all over a mesh, no two neighbours more than `step` apart."""
    P = mesh.V[mesh.F]
    e, f = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    n = np.cross(e, f)
    a = np.linalg.norm(n, axis=1)
    ok = a > 1e-12
    n[ok] /= a[ok][:, None]
    long = np.max([np.linalg.norm(q, axis=1) for q in (e, f, e - f)], 0)
    cut = np.clip(np.ceil(long / step).astype(int), 1, 400)
    out = [np.zeros((0, 3))]
    for k in np.unique(cut[ok]):
        s = ok & (cut == k)
        i, j = np.meshgrid(np.arange(k), np.arange(k), indexing="ij")
        m = i + j < k
        u, w = ((q[m] + 1 / 3) / k for q in (i, j))
        Q = P[s, 0][:, None] + u[None, :, None] * e[s][:, None] + w[None, :, None] * f[s][:, None] - inside * n[s][:, None]
        out.append(Q.reshape(-1, 3))
    return np.vstack(out)


class Solid:
    """`origin` and `shape` of the grid in the game's frame; `V` a voxel's edge."""

    V = 0.25

    def __init__(self, origin, shape):
        self.o, self.shape = np.asarray(origin, float), tuple(shape)
        self.on = np.zeros(self.shape, bool)

    @classmethod
    def around(cls, lo, hi, keel):
        """A grid round a box, its heights whole voxels over the keel's block."""
        v = cls.V
        a = np.floor((np.asarray(lo) - 0.5) / 0.5) * 0.5
        a[1] = keel
        n = np.ceil((np.asarray(hi) + 0.5 - a) / v / 4).astype(int) * 4
        return cls(a, n)

    def add(self, mesh):
        """A timber's skin, a hair inside its faces, so that a face on a voxel's border fills the voxel under it."""
        self.fill(skin(mesh))

    def fill(self, Q):
        I = self.at(Q)
        I = I[((I >= 0) & (I < self.shape)).all(1)]
        self.on[I[:, 0], I[:, 1], I[:, 2]] = True

    def hits(self, Q):
        I = self.at(Q)
        ok = ((I >= 0) & (I < self.shape)).all(1)
        out = np.zeros(len(I), bool)
        out[ok] = self.on[tuple(I[ok].T)]
        return out

    def at(self, Q):
        return np.floor((np.asarray(Q) - self.o) / self.V).astype(int)

    def middle(self, I):
        return self.o + (np.asarray(I) + 0.5) * self.V

    def reached(self, under=None, start="all", shut=None):
        """The air that can be reached from outside the grid; `under` a height: only below it, from the sides and the bottom."""
        s = self.on if shut is None else self.on | shut
        if under is not None:
            s = s[:, :int(round((under - self.o[1]) / self.V))]
        out = np.zeros_like(s)
        f = np.zeros_like(s)
        f[[0, -1]] = f[:, :, [0, -1]] = f[:, 0] = True
        if under is None:
            f[:, -1] = True
        f &= ~s
        while f.any():
            out |= f
            g = np.zeros_like(f)
            g[1:] |= f[:-1]
            g[:-1] |= f[1:]
            g[:, 1:] |= f[:, :-1]
            g[:, :-1] |= f[:, 1:]
            g[:, :, 1:] |= f[:, :, :-1]
            g[:, :, :-1] |= f[:, :, 1:]
            f = g & ~s & ~out
        return out

    def stop_pockets(self):
        """Air nobody gets to, between planking and lining or inside a thick timber, made solid."""
        self.on |= ~self.reached()

    def box(self, lo, hi):
        """The voxels whose middles lie in a box, as a mask."""
        m = np.zeros(self.shape, bool)
        a, b = (np.round((np.asarray(q) - self.o) / self.V).astype(int).clip(0, self.shape) for q in (lo, hi))
        m[a[0]:b[0], a[1]:b[1], a[2]:b[2]] = True
        return m

    def out_to(self, x, y, side, half):
        """How far from her middle line someone can stand at x on a floor at y (or on what is stepped over there), toward a side (+1, -1) that is
        `half` away."""
        z = half
        while z > 0 and (self.on & self.box([x - 0.45, y + 0.25, side * z - 0.45], [x + 0.45, y + 2.0, side * z + 0.45])).any():
            z -= 0.05
        return z

    def text(self):
        return base64.b64encode(zlib.compress(np.packbits(self.on.flatten("C"), bitorder="little").tobytes(), 9)).decode()

    def keys(self):
        return {"voxelSize": self.V, "gridOrigin": self.o.tolist(), "gridSize": [int(n) for n in self.shape], "solid": self.text()}
