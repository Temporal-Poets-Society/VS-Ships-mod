"""Flat faces as the game's textured quads: 16 texels a block, the grain along the timber, cut where a texture ends."""
import zlib

import numpy as np

from . import textures as T
from .coat import CAULKED
from .grain import FACES, Grain, Run

TILE = 16.0                                                  # texels over one texture, which is one block
STRETCH = 1.2                                                # a texture may be drawn this much longer than it is
BEND = 20.0                                                  # degrees the wood may turn within one piece of a face
STRAIGHT = {"deck plank"}                                    # sawn straight whatever its ends are cut to: its seam stays on its edge
BROAD = 0.1                                                  # m: a face this wide is drawn as one board of its texture


class Quad:
    __slots__ = ("P", "uv", "n", "tex", "timber", "off")

    def __init__(self, P, uv, n, tex, timber):
        self.P, self.uv, self.n, self.tex, self.timber = P, uv, n, tex, timber
        self.off = []                                        # grain.off of it


class Texturer:
    def __init__(self, t, name=None, coat=None):
        """`coat` (coat.Coat) tells what each face is coated with; without it all of the timber is drawn with its own wood."""
        self.t, self.mat, self.coat = t, T.material(t), coat
        self.seed = zlib.crc32((name or t.name).encode())
        self.tex = (self.mat, self.seed % len(T.TEXTURES[self.mat]))
        self.grain = Grain(t) if self.mat not in T.PLAIN and t.kind not in STRAIGHT else None

    def quads(self, faces):
        out = []
        if self.coat:
            faces = self._parted(faces)
        for n, polys in faces:
            lay = self._lay(n, polys)
            polys = [(p, *lay(p)) for p in polys]
            a, b = (np.concatenate([p[i] for p in polys]) for i in (1, 2))
            (ua, la), (va, lb) = (a.min(), np.ptp(a)), (b.min(), np.ptp(b))
            board = T.BOARDS.get(self.mat)
            if board and BROAD < lb < 0.6:
                hi = TILE / board                            # its own board, from seam to seam
                whole = [b for b in range(board) if b != self.tex[1] - 1]        # (textures 2 to 4 have a butt painted on board 1 to 3)
                v0, sv, rows = hi * whole[(self.seed >> 4) % len(whole)], hi / lb, 1
            else:
                rows = max(1, int(np.ceil(lb / STRETCH)))
                v0, sv = (0.0 if rows > 1 else (TILE - min(TILE, lb * TILE)) * ((self.seed >> 6) % 7) / 7), min(TILE, lb * TILE / rows) * rows / max(lb, 1e-9)
            cols = max(1, int(np.ceil(la / STRETCH)))
            if cols == 1:
                step, su, u0 = la, min(TILE, la * TILE) / max(la, 1e-9), (TILE - min(TILE, la * TILE)) * ((self.seed >> 9) % 11) / 11
            else:                                            # begun at another place on each timber, so that the stains do not line up
                step, su, u0 = STRETCH, TILE / STRETCH, 0.0
                ua -= (cols * step - la) * ((self.seed >> 9) % 11) / 10
            turned = self.seed >> 13 & 1                     # and every other timber's texture end for end
            for p in polys:
                for i, strip in _cut(p, 1, ua, step, cols, lay):
                    for j, tile in _cut(strip, 2, va, lb / rows, rows, lay):
                        for P, s, w in lay.bends(tile):
                            u = u0 + (s - ua - i * step) * su
                            uv = np.stack([TILE - u if turned else u, v0 + (w - va - j * lb / rows) * sv], 1)
                            out += self._four(P, uv.clip(0, TILE), n)
        return out

    def _parted(self, faces):
        """The faces cut where the timber goes from one room into the next."""
        planes = self.coat.cuts(self.t.kind, self.t.mesh.V.min(0), self.t.mesh.V.max(0))
        for n, polys in faces:
            for axis, at in planes:
                parts = []
                for p in polys:
                    d = p[:, axis] - at
                    parts += [p] if d.min() > -1e-6 or d.max() < 1e-6 else [_clip(p, d, d)[0], _clip(p, d, -d)[0]]
                polys = parts
            yield n, polys

    def _lay(self, n, polys):
        run = self.grain.near(np.vstack(polys)) if self.grain else Run([[0, 0, 0]], [self.t.grain])
        mid = run.at(np.vstack(polys).mean(0))[1][0]
        if np.linalg.norm(mid - n * (n @ mid)) < FACES:      # end grain
            mid = np.cross(n, [0, 1.0, 0] if abs(n[1]) < 0.9 else [1.0, 0, 0])
            run = Run([[0, 0, 0]], [mid / np.linalg.norm(mid)])
        elif self.t.kind == "rope":                          # drawn as straight lengths already
            run = Run([[0, 0, 0]], [mid])
        return Lay(run, n, mid)

    def _four(self, p, uv, n):
        """A convex polygon as quads; a left-over triangle's last corner is there twice."""
        out, k, tex = [], len(p), self.tex
        if self.coat:
            mat = self.coat.of(self.t, self.mat, p.mean(0), n)
            tex = mat, self.seed % len(T.TEXTURES[mat])
            if mat == CAULKED:
                uv = np.stack([uv[:, 0], self.coat.seam(p, uv[:, 1], self.t.grain)], 1)
        a = 1
        while a < k - 1:
            idx = [0, a, a + 1, min(a + 2, k - 1)]
            q = p[idx]
            if np.linalg.norm(np.cross(q[2] - q[0], q[3] - q[1])) > 2e-6:
                out.append(Quad(q, uv[idx], n, tex, self.t.name))
            a += 2
        return out


class Lay:
    """A face's points over the run of the wood on it: how far along, and how far across."""

    def __init__(self, run, n, mid):
        self.run, self.n, self.stretch = run, n, 1 / np.linalg.norm(mid - n * (n @ mid))

    def __call__(self, P):
        s, T, C = self.run.at(P)
        w = np.cross(self.n, T)
        return s * self.stretch, ((P - C) * w).sum(1) / np.maximum(np.linalg.norm(w, axis=1), 1e-9)

    def bends(self, piece):
        """Cut again where the run has turned so far that straight lines would not follow it."""
        run = self.run
        if len(run.s) < 2 or run.turned[-1] < BEND:
            return [piece]
        way = np.interp(piece[1] / self.stretch, run.s, run.turned)
        lo, hi = np.floor(way.min() / BEND) * BEND, way.max()
        if hi - way.min() < BEND:
            return [piece]
        count = int(np.ceil((hi - lo) / BEND))
        return [q for _, q in _cut((piece[0], piece[1], piece[2], way), 3, lo, BEND, count, self)]


def _cut(piece, by, start, step, count, lay):
    """A convex piece (points, along, across, ...) cut at every step of one of its measures: [(which, piece)]."""
    if count == 1:
        return [(0, piece)]
    out, d = [], piece[by] - start
    for i in range(count):
        lo, hi = i * step, (i + 1) * step
        if d.max() <= lo + 1e-7 or d.min() >= hi - 1e-7:
            continue
        P, m = piece[0], d
        if m.min() < lo - 1e-7:
            P, m = _clip(P, m, m - lo)
        if len(P) and m.max() > hi + 1e-7:
            P, m = _clip(P, m, hi - m)
        if len(P) > 2:
            s, w = lay(P)
            own = [s, w]
            if by < 3:
                own[by - 1] = np.where((np.abs(m - lo) < 1e-6) | (np.abs(m - hi) < 1e-6), m + start, own[by - 1])
            out.append((i, (P, *own)))
    return out


def _clip(p, m, d):
    """The part of a convex polygon where d >= 0, and its measure m there."""
    out, own, k = [], [], len(p)
    for i in range(k):
        j = (i + 1) % k
        if d[i] >= -1e-9:                                    # (a corner on the line itself is on both sides)
            out.append(p[i])
            own.append(m[i])
        if (d[i] > 1e-9 and d[j] < -1e-9) or (d[i] < -1e-9 and d[j] > 1e-9):
            q = d[i] / (d[i] - d[j])
            out.append(p[i] + q * (p[j] - p[i]))
            own.append(m[i] + q * (m[j] - m[i]))
    return np.array(out).reshape(-1, 3), np.array(own)
