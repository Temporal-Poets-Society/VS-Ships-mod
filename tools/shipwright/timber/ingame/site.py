"""A ship on the slip, as the game builds her: her steps with what each takes, her whole timbers in the order they are set, and the yard round her.

Everything is in the ship's own frame of the game (y from the water's surface), so that she is launched as the ship she becomes. `Site` puts it
together; `tools/shipwright/timber/building.py` writes it.
"""
import base64
import collections
import functools
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .. import bom, yard
from ..mesh import Mesh
from . import textures as T
from .brow import brows
from .coat import CAULKED
from .drawn import FINE, ROUGH, SMALL
from .facets import Facets
from .launch import Launch
from .quads import Texturer
from .ropes import Thin
from .solid import SOFT, Solid, skin

YARD = {"keel block": "timber", "shore": "timber", "ribband": "boards", "pole": "spar", "bearer": "spar", "staging board": "deck", "ground way": "timber", "cradle": "timber"}
SETTING = {"debarkedlog": "wood", "supportbeam": "wood", "plank": "wood", "metalnails": "iron", "ingot-iron": "iron", "rope": "rope", "linen": "cloth", "tarredoakum": "oakum", "tar": "oakum"}
COATED = {"pine tar": "thin coat", "thick tar": "thin coat", "tarred": "thin coat", "pine tar timber": "thin coat timber", "thick tar timber": "thin coat timber"}    # her sides' coats, and how each looks after the first
INSIDE = ("thin coat", "thin coat timber")
OWN = {"rudder", "gate", "bitt", "pump"}                            # a thing of its own in the finished ship, not in her walking grid
OVER = "++0~ships:block/caulk"
NONE = 0xFFFF
MM = 1000.0                                                 # positions are whole millimetres
UV = 1024.0                                                  # and a texture's place 1024ths of a texel


def setting(item):
    """The server's setting that scales an item's amounts."""
    return next((v for k, v in SETTING.items() if k in item), "other")


def work(step):
    """How a step is done: its materials put in, or a job by hand."""
    if "caulk" in step or "tar" in step:
        return "caulk" if "caulk" in step else "tar"
    return {"strike": "strike", "free": "free", "launch": "launch"}.get(step["code"], "fill")


class Timbers:
    """Her timbers and the yard's in the order they are set: by step, by what they are made of, lowest first, out from the middle."""

    def __init__(self, model, raw, R, lots):
        self.model, self.steps = model, R["steps"]
        self.at = {s["code"]: k for k, s in enumerate(self.steps)}
        down = {lot: k for k, s in enumerate(self.steps) for lot in s.get("down", ())}
        none, rows = collections.Counter(), []
        for t in raw.timbers.values():
            if t.kind not in R["loose"]["kinds"]:
                rows.append((self.at[bom.step_of(t, self.steps)], model.timbers[t.name], *self._main(t, R, none), NONE))
        for k, s in enumerate(self.steps):
            for lot in s.get("up", ()):
                for t in lots[lot]:
                    kind = "bearer" if t.name.startswith("bearer") else t.kind       # (it lies over the heads of those on the lift below)
                    moved = t.__class__(**{**t.__dict__, "kind": kind, "mesh": Mesh(t.mesh.V - [0, model.water, 0], t.mesh.F)})
                    rows.append((k, moved, *self._main(t, R, none), down[lot]))
        rows.sort(key=lambda r: (r[0], r[2], round(r[1].mesh.V[:, 1].min() * 2), abs(r[1].mesh.V[:, 0].mean()), r[1].name))
        self.rows = rows

    @staticmethod
    def _main(t, R, none):
        """What a timber is made of, and how much of it."""
        q = {k: v for k, v in bom.count([t], R, none).items() if v > 0}
        return max(q.items(), key=lambda p: p[1])

    def on_slip(self):
        return [r for r in self.rows if self.steps[r[0]].get("where") is None]


class Site:
    def __init__(self, model, raw, coat, ship):
        """`ship`: the game's definition of the finished ship."""
        self.ship, self.model, self.R = ship, model, bom.rules()
        self.lots = yard.works(raw, self.R["yard"])
        self.ground = round(min(t.mesh.V[:, 1].min() for t in self.lots["keel blocks"]) - model.water, 4)
        self.steps = self._steps(raw)
        for lot, t in brows(self.lots, self.ground + model.water):
            self.lots[lot].append(t)
        self.land = self._land()
        self.launch = self._ways()
        self.rows = Timbers(model, raw, self.R, self.lots).on_slip()
        self._draw(coat)
        self._fill()

    def _land(self):
        """The level ground she and her yard stand on, in whole blocks: from the water's edge inland, and to either side."""
        foot = self.ground + self.model.water + 0.5
        B = np.array([t.mesh.bounds for lot, T in self.lots.items() if lot != "ground ways" for t in T if t.mesh.bounds[0, 1] < foot])
        return [int(np.floor(B[:, 0, 0].min())), int(np.ceil(B[:, 1, 0].max())), int(np.ceil(np.abs(B[:, :, 2]).max()))]

    def _ways(self):
        """The ways led down under the water, and how she goes along them."""
        w = self.model.water
        sole = np.array([t.mesh.bounds for t in self.lots["cradle"] if t.mesh.bounds[0, 1] < self.ground + w + 0.4])
        launch = Launch(list(self.model.timbers.values()), self.ground, self.land[0], (sole[:, 0, 0].min(), sole[:, 1, 0].max(), sole[:, 0, 1].min() - w))
        level = self.lots["ground ways"]
        like = level[0].__dict__
        self.lots["ground ways"] = [level[0].__class__(**{**like, "name": f"ground way {k + 1}", "mesh": m}) for k, m in enumerate(launch.ways(level))]
        return launch

    # --- what each step takes

    def _steps(self, raw):
        out = []
        for s, _, takes, back in bom.needs(raw, self.R, self.lots):
            if s.get("where") == "placed":                    # (set aboard by the player as blocks: no step of hers)
                continue
            items = [{"item": i, "amount": round(v, 4), "setting": setting(i)} for i, v in takes.items() if v > 1e-9]
            items += [{"item": i, "amount": n, "setting": "fixed"} for i, n in s.get("with", {}).items()]
            out.append({"code": s["code"], "phase": s["phase"], "name": s["name"], "work": work(s), **({"where": s["where"]} if "where" in s else {}),
                        "items": items, "back": [{"item": i, "amount": round(v, 4), "setting": setting(i)} for i, v in back.items() if v > 1e-9],
                        **({"surface": (s.get("caulk") or s["tar"])[0]} if "caulk" in s or "tar" in s else {})})
        return out

    # --- how it is drawn

    def _draw(self, coat):
        with ProcessPoolExecutor(8) as ex:
            made = list(ex.map(functools.partial(_faces, coat=coat), [r[1] for r in self.rows], chunksize=16))
        self.looks, at, self.quads = [], {}, []
        for k, Q in enumerate(made):
            for q, on, look in Q:
                if (on, look) not in at:
                    at[on, look] = len(self.looks)
                    self.looks.append({**({"on": on} if on else {}), "textures": list(look)})
                self.quads.append((q, k, at[on, look], on))
        self.count = [len(Q) for Q in made]
        self.patches = {s: self._patches(s) for s in ("sides", "decks")}

    def _patches(self, surface):
        """The blocks of a surface that are caulked and tarred one by one: where each is, and its share of the whole."""
        mine = [i for i, q in enumerate(self.quads) if q[3] == surface]
        kinds = self.R["surfaces"][surface]["kinds"]
        C = np.array([self.quads[i][0].P.mean(0) for i in mine])
        size = np.array([_area(self.quads[i][0].P) * (self.rows[self.quads[i][1]][1].kind in kinds) for i in mine])
        cells, of = np.unique(np.floor(C).astype(int), axis=0, return_inverse=True)
        of = of.ravel()
        area = np.bincount(of, size)
        full = np.nonzero(area > 0.05)[0]                    # what is hardly there goes with the block next to it
        D = np.linalg.norm(cells[:, None] - cells[full][None], axis=2)
        to = D.argmin(1)
        of, area = to[of], np.bincount(to, area)
        mid = np.array([np.average(C[of == k], axis=0, weights=size[of == k] + 1e-6) for k in range(len(full))])
        for i, k in zip(mine, of):
            self.quads[i] = (*self.quads[i], int(k))
        return np.column_stack([mid, area / area.sum()])

    # --- what can be walked on and bumped into

    def _fill(self):
        """Two grids of voxels that keep which timber fills each first: hers with its heights on her decks, the yard's on the ground."""
        hers = [(k, r[1]) for k, r in enumerate(self.rows) if r[4] == NONE and r[1].kind not in SOFT]
        works = [(k, r[1]) for k, r in enumerate(self.rows) if r[4] != NONE]
        keel = min(t.mesh.V[:, 1].min() for _, t in hers)
        self.grids = [_grid(hers, np.floor(keel / Solid.V) * Solid.V - Solid.V / 2), _grid(works, self.ground - Solid.V * 4)]
        self._ways_through(*self.grids[0])

    def _ways_through(self, g, ids):
        """Her stairs, doors and hatches shaped for a walker as the finished ship has them (ways.py)."""
        size = self.ship["gridSize"]
        bits = np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(self.ship["solid"])), np.uint8), bitorder="little")
        done = np.zeros(ids.shape, bool)
        at = np.round((g.o - self.ship["gridOrigin"]) / Solid.V).astype(int)
        I = np.argwhere(np.ones(ids.shape, bool))
        J = I + at
        ok = ((J >= 0) & (J < size)).all(1)
        done[tuple(I[ok].T)] = bits[:np.prod(size)].reshape(size)[tuple(J[ok].T)]
        own = np.array([r[1].kind in OWN for r in self.rows] + [True])
        ids[~done & ~own[np.minimum(ids, len(self.rows))]] = NONE
        stairs = [(k, r[1].mesh.V.mean(0)) for k, r in enumerate(self.rows) if r[1].kind == "stair"]
        for s in self.ship["stairs"]:
            lo, hi = (f([s["foot"], s["head"]], 0) + d * np.array([0, 0.5, s["width"] / 2]) for f, d in ((np.min, -1), (np.max, 1)))
            C = np.argwhere(done & (ids == NONE))
            P = g.middle(C)
            for c, p in ((c, p) for c, p in zip(C, P) if (p > lo).all() and (p < hi).all()):
                ids[tuple(c)] = min(stairs, key=lambda t: np.linalg.norm(t[1] - p))[0]

    # --- the files

    def data(self, code):
        rows = self.rows
        lo, hi = (f([f(r[1].mesh.V, 0) for r in rows if r[1].kind != "ground way"], 0) for f in (np.min, np.max))
        item = [next(i for i, q in enumerate(self.steps[r[0]]["items"]) if q["item"] == r[2]) for r in rows]
        return {"code": code, "ground": self.ground, "bounds": np.round([lo, hi], 3).tolist(), "land": self.land, "launch": self.launch.data(),
                "steps": self.steps, "looks": self.looks,
                "timbers": {"step": [r[0] for r in rows], "until": [-1 if r[4] == NONE else r[4] for r in rows], "item": item, "amount": [round(float(r[3]), 4) for r in rows],
                            "kind": [r[1].kind for r in rows], "box": np.round([[*r[1].mesh.V.min(0), *r[1].mesh.V.max(0)] for r in rows], 2).tolist(), "quads": self.count},
                "patches": {s: np.round(P, 4).tolist() for s, P in self.patches.items()},
                "grids": [{"origin": g.o.tolist(), "size": [int(n) for n in g.shape]} for g, _ in self.grids]}

    def blob(self):
        """Her quads and the grids, as plain little-endian numbers one after another: places, texture places, normals, looks, patches; a grid's timbers."""
        Q = self.quads
        arrays = [(np.array([q[0].P for q in Q]) * MM).round().astype("<i2"), (np.array([q[0].uv for q in Q]) * UV).round().astype("<u2"),
                  (np.array([q[0].n for q in Q]) * 127).round().astype("i1"), np.array([q[2] for q in Q], "u1"),
                  np.array([q[4] if len(q) > 4 else NONE for q in Q], "<u2"), *(ids.astype("<u2") for _, ids in self.grids)]
        return zlib.compress(b"".join(a.tobytes() for a in arrays), 9)


def _area(P):
    return 0.5 * float(np.linalg.norm(np.cross(P[2] - P[0], P[3] - P[1])))


def _grid(timbers, bottom):
    lo, hi = np.min([t.mesh.V.min(0) for _, t in timbers], 0), np.max([t.mesh.V.max(0) for _, t in timbers], 0)
    g = Solid.around(lo, hi, bottom)
    ids = np.full(g.shape, NONE, np.uint16)
    for k, t in timbers:                                     # in the order they are set
        I = np.unique(g.at(skin(t.mesh)), axis=0)
        I = I[((I >= 0) & (I < g.shape)).all(1)].T
        ids[tuple(I)] = np.minimum(ids[tuple(I)], k)
    return g, ids


def _faces(t, coat):
    """A timber's quads: [(quad, the surface it is coated with, its looks from bare to done)]."""
    mesh = Thin()(t.mesh) if t.kind == "rope" else t.mesh
    own = YARD.get(t.kind) if t.group == "the yard" else None
    way = Texturer(t, coat=None if own else coat)
    mat = own or way.mat
    mat = {"tarred": "boards"}.get(mat, mat)
    if own:
        way.tex = mat, way.seed % len(T.TEXTURES[mat])
    name = lambda m: T.TEXTURES[m][way.seed % len(T.TEXTURES[m])]
    out = []
    for q in way.quads(Facets(mesh, ROUGH if t.kind in SMALL else FINE).faces()):
        done, bare = q.tex[0], name(mat)
        if done in COATED:
            out.append((q, "sides", (bare, bare + OVER if mat in ("planks", "boards") else bare, name(COATED[done]), name(done))))
        elif done == CAULKED:
            out.append((q, "decks", (bare, name(done))))
        elif done in INSIDE:
            out.append((q, "inside", (bare, name(done))))
        else:
            out.append((q, None, (name(done),)))
    return out
