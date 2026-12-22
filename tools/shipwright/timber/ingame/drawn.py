"""The mesh the game draws: every piece as few textured quads, what no one can see left out, sorted into groups."""
import functools
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import textures as T
from .facets import Facets, Tolerance
from .grain import off
from .quads import Texturer
from .ropes import Thin, thin_eye
from .seen import Seen, eyes
from .zones import Zones

FINE, ROUGH = Tolerance(12, 0.012, 0.008), Tolerance(32, 0.03, 0.02)
ASTRAY = 15.0                                                # degrees
SHOT = {"plank", "garboard"}                                # what a shot holes: cut open where a hull panel is
KEPT = ("part:gun", "part:verso", "roll:", "gaskets:")       # they move too far for what is seen of them where they stand, or are not there yet
SMALL = {"heart", "block", "cleat", "iron", "bitt"}          # little things need no more than their shape


def _quads(piece, coat=None):
    group, t, mesh, turned = piece
    own = mesh.F is t.mesh.F                                   # else it was made for the game, and is thin already
    if turned is not None:
        t = t.__class__(**{**t.__dict__, "grain": turned @ t.grain, "mesh": mesh})
    m = Thin()(mesh) if own and t.kind == "rope" else thin_eye(mesh) if own and t.kind == "iron" and t.group == "guns" else mesh
    way = Texturer(t, coat=coat)
    Q = way.quads(Facets(m, ROUGH if t.kind in SMALL else FINE).faces())
    if way.grain:
        for q in Q:
            q.off = off(way.grain, q.P, q.uv, q.n)
    return Q


def astray(quads, kinds):
    """By kind, the m2 whose fibres are drawn more than ASTRAY off the timber's run, and the m2 in all."""
    out = {}
    for q in quads:
        for angle, area in q.off:
            a = out.setdefault(kinds.get(q.timber), [0.0, 0.0])
            a[0] += area * (angle > ASTRAY)
            a[1] += area
    return out


def too_far(found):
    """What is over the limit: {kind: share}; "wood" is everything but the ropes."""
    wood = np.sum([a for k, a in found.items() if k != "rope"] or [[0, 1]], 0)
    share = {"wood": (*wood, 0.01), **{k: (*a, 0.15 if k == "rope" else 0.05) for k, a in found.items() if a[0] > 0.5}}
    return {k: a / b for k, (a, b, most) in share.items() if a > most * b}


class Drawn:
    def __init__(self, game, air, coat, outfit, quick=False):
        self.coat, self.outfit, self.zones = coat, outfit, Zones(coat)
        with ProcessPoolExecutor(8) as ex:
            made = list(ex.map(functools.partial(_quads, coat=coat), game.pieces, chunksize=16))
        body, self.groups, self.count = [], {}, {}
        self.kinds = {n: t.kind for n, t in game.model.timbers.items()}
        self.thick = float(game.model.C["scantlings"]["plank"])
        for (group, *_), Q in zip(game.pieces, made):
            if group is None:
                body += Q
            else:
                self.groups.setdefault(group, []).extend(Q)
        for group, q in game.quads:
            body.append(q) if group is None else self.groups.setdefault(group, []).append(q)
        self.count["made"] = len(body) + sum(map(len, self.groups.values()))
        look = eyes(game.solid, hull=6.0)[::12 if quick else 4]
        moving = [(g, q) for g, Q in self.groups.items() if not g.startswith(KEPT) for q in Q]
        self.groups = {g: Q for g, Q in self.groups.items() if g.startswith(KEPT)}
        for (g, q), s in zip(moving, Seen(body + [q for _, q in moving]).look(look).mask()[len(body):]):
            if s:
                self.groups.setdefault(g, []).append(q)
        fits = [self._fits(q) for q in body]                              # what moves or is not there yet may uncover what is behind it
        hull = [q for q, s in zip(body, fits) if not s]
        seen = iter(Seen(hull).look(look).mask())
        for q, step, s in zip(body, fits, Seen(body).look(look).mask()):
            if s if step else next(seen):
                inside = self._inside(q, game.solid, air)
                self.groups.setdefault(f"outfit:{step}" + ":in" * inside if step else "interior" if inside else "exterior", []).append(q)
        self.count["drawn"] = sum(map(len, self.groups.values()))
        self.astray = astray([q for Q in self.groups.values() for q in Q], self.kinds)

    def _zone(self, q):
        return self.zones.of(q.timber, self.kinds[q.timber], q.P.mean(0), q.n) if q.timber in self.kinds else -1

    def _fits(self, q):
        """The step of her fitting out that brings a face, or None: the hull's own. What is painted with a room stays the room's."""
        return self.outfit.of.get(q.timber) if self._zone(q) < 0 else None

    def _skin(self, q):
        """0 the planking's outside, 1 its inside, 2 anything else."""
        kind = self.kinds.get(q.timber)
        return self.coat.side(kind, q.P.mean(0), q.n) if kind in SHOT else 2

    @staticmethod
    def _inside(q, solid, air):
        c = q.P.mean(0)
        for off in (0.15, 0.3):
            i = solid.at(c + off * q.n)
            if (i < 0).any() or (i >= solid.shape).any():
                return False
            if not solid.on[tuple(i)]:
                return not air[tuple(i)]
        return False

    def file(self):
        names, at, groups, skin, paint, ends = [], {}, {}, ({}, {}), {}, {}
        for g in sorted(self.groups, key=lambda g: (g not in ("exterior", "interior"), g)):
            rows, Q = groups.setdefault(g, []), self.groups[g]
            if g.startswith("outfit:"):
                order, ends[g] = self.outfit.still([q.timber for q in Q])
                Q = [Q[k] for k in order]
            zone = [-1 if g.startswith("sail:") else self._zone(q) for q in Q]
            if g in ("exterior", "interior"):
                of = [self._skin(q) for q in Q]
                order = np.lexsort((zone, of))
                Q, zone = [Q[k] for k in order], [zone[k] for k in order]
                n = [of.count(0), of.count(1)]
                skin[0][g], skin[1][g] = [0, n[0]], [n[0], n[0] + n[1]]
            if max(zone, default=-1) >= 0:
                paint[g] = Zones.ranges(zone)
            for q in Q:
                mat, k = q.tex
                tex = T.TEXTURES[mat][k]
                if tex not in at:
                    at[tex] = len(names)
                    names.append(tex)
                row = [at[tex]]
                for p, uv in zip(q.P.tolist(), q.uv.tolist()):
                    row += [round(v, 4) for v in p] + [round(v, 2) for v in uv] + [round(float(v), 3) for v in q.n]
                rows.append(row)
        return {"textures": names, "groups": groups, "hullOut": skin[0], "hullIn": skin[1], "hullThickness": self.thick, "paintQuads": paint, "outfitQuads": ends}
