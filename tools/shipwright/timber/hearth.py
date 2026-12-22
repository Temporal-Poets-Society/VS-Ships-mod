"""Stage 18: the hearth (`hearth` in construction.json), the cooking fire of a Spanish ship, on the main deck under the break of the half deck.

An oak box bound with iron on two skids, lined with brick, a bed of earth in it and the fire on the earth; over it an iron bar on two
uprights, with a pot hook. The pot, the tables, the oven and the water barrel are the game's own blocks (`things` in the data, not built here). No nao's hearth is published in drawing:
shipyard/ships/nao-sloped/HEARTH.md says what is known and what is ours.

A part's own measures go from the middle of its foot: forward, up, to starboard.
"""
import numpy as np

from . import gear as G
from . import mesh as M
from .gear import SKIN, Place
from .parts import CHISEL, Timber, stand
from .running import UP

STAGE = 18
PLAY = 0.002
BOARD = CHISEL                                               # the box's boards


class Hearth:
    def __init__(self, hull, C):
        self.O, self.P, self.o = hull.O, C.get("hearth"), np.asarray(C["grid"]["offset"], float)

    def build(self, ship):
        P = self.P
        if not P:
            return
        self.ship = ship
        self._fire(P["box"], self._box(P["box"]))
        self._hook(P["hook"])

    def _foot(self, at):
        """The place on the deck at (x, z) of the grid, in the builder's frame."""
        x, z = at
        self.deck = self.O.floor(self.P["deck"], x) - self.o[1]
        return Place(np.array([x, self.deck + self.o[1], z]) - self.o, (1, 0, 0), UP)

    def _add(self, name, kind, m, grain, *joints, material="oak"):
        self.ship.add(Timber(f"hearth {name}", kind, STAGE, G.right(m), grain=grain, group="hearth", material=material))
        for on, how, gap, note in joints:
            self.ship.join(f"hearth {name}", f"hearth {on}", how, gap=gap, note=note)

    def _on_deck(self, name, note):
        stand(self.ship, f"hearth {name}", self.deck, "fay", note)

    # ------------------------------------------------------------------------------------------ the fire's box
    def _box(self, B):
        """Skids, bottom and four sides, two iron bands round them, the brick lining and the earth. How high the earth is."""
        at, a, b = self._foot(self.P["at"]), B["size"] / 2, BOARD
        self.at, s, foot = at, B["skids"], B["skids"] + BOARD
        for tag, w in (("inboard", -a + 2 * CHISEL), ("outboard", a - 2 * CHISEL)):
            self._add(f"skid {tag}", "hearth box", G.box(at, (-a, a), (0, s), (w - CHISEL, w + CHISEL)), at.u)
            self._on_deck(f"skid {tag}", "bolted to the deck")
        cuts = np.linspace(-a, a, 4)
        for k, u in enumerate(zip(cuts, cuts[1:]), 1):
            self._add(f"floor {k}", "hearth box", G.box(at, u, (s, foot), (-a, a)), at.w, *[(f"skid {t}", "fay", 0.0, "nailed down on it") for t in ("inboard", "outboard")],
                      *([(f"floor {k - 1}", "butt", 0.0, "edge to edge")] if k > 1 else []))
        for tag, w in (("inboard", (-a, b - a)), ("outboard", (a - b, a))):
            self._add(f"side {tag}", "hearth box", G.box(at, (-a, a), (foot, B["high"]), w), at.u, *[(f"floor {k}", "butt", 0.0, "stands on the bottom") for k in (1, 2, 3)])
        for tag, u in (("fore", (a - b, a)), ("aft", (-a, b - a))):
            self._add(f"side {tag}", "hearth box", G.box(at, u, (foot, B["high"]), (b - a, a - b)), at.w, (f"floor {3 if tag == 'fore' else 1}", "butt", 0.0, "stands on the bottom"),
                      *[(f"side {t}", "butt", 0.0, "nailed at the corner") for t in ("inboard", "outboard")])
        sides = [f"side {t}" for t in ("inboard", "outboard", "fore", "aft")]
        square = lambda e: [(-e, -e), (e, -e), (e, e), (-e, e)]
        for k, v in enumerate(B["bands"], 1):                # (starboard, forward) x up
            flat = Place(at([(0, v, 0)])[0], at.w, at.u)
            self._add(f"band {k}", "iron", G.pierced(flat, square(a + B["iron"]), square(a + SKIN), -CHISEL / 2, CHISEL / 2), at.u, *[(n, "fay", PLAY, "driven on and nailed") for n in sides], material="iron")
        self._lining(at, a - b, foot, B, sides)
        i, earth = a - b - B["brick"], B["earth"]
        self._add("bed", "earth", G.box(at, (-i, i), (foot, earth), (-i, i)), at.u, *[(f"floor {k}", "fay", 0.0, "fills the box") for k in (1, 2, 3)], *[(f"lining {k}", "fay", 0.0, "rammed against the bricks") for k in (1, 2)], material="earth")
        return earth

    def _lining(self, at, i, foot, B, sides):
        """Two courses of brick within the box, the upper a little over its edge, every other joint broken."""
        t, gap = B["brick"], 0.05 * CHISEL
        ups = np.linspace(foot, B["lined"], 3)
        for k in (1, 2):
            bricks = []
            for along in (0, 1):                             # the sides along u and those along w: by turns one laps the corner
                n, half = (3, i) if along == k % 2 else (2, i - t)
                cuts = np.linspace(-half, half, n + 1)
                for c, d in zip(cuts, cuts[1:]):
                    for across in ((-i, t - i), (i - t, i)):
                        u, w = ((c + gap, d - gap), across)[::1 - 2 * along]
                        bricks.append(G.box(at, u, (ups[k - 1], ups[k]), w))
            self._add(f"lining {k}", "brick", M.concat(bricks), at.u,
                      *[(n, "fay", 0.0, "laid in clay against the boards") for n in sides], *([("lining 1", "fay", 0.0, "a course on the first")] if k == 2 else [(f"floor {j}", "fay", 0.0, "on the bottom") for j in (1, 2, 3)]), material="brick")

    def _fire(self, B, earth):
        """Four burning billets crossed on the earth, and the embers between them."""
        at, i, r = self.at, B["size"] / 2 - BOARD - B["brick"] - CHISEL / 2, 0.6 * CHISEL
        self._add("embers", "ember", G.plate(Place(at([(0, earth, 0)])[0], at.w, at.u), 0.5 * i * G.circle(8), 0, 0.3 * CHISEL), at.u, ("bed", "fay", 0.0, "lie on the earth"), material="ember")
        for k, (u, v) in enumerate((("w", -0.8), ("w", 0.8), ("u", -0.45), ("u", 0.45)), 1):
            low = earth + (0 if k < 3 else 2 * r)
            a, b = (-i, i), (v * i - r, v * i + r)
            self._add(f"fire {k}", "charred", G.box(at, *((a, (low, low + 2 * r), b) if u == "w" else (b, (low, low + 2 * r), a))), at.u if u == "w" else at.w,
                      *([("bed", "fay", 0.0, "lies on the earth")] if k < 3 else [(f"fire {j}", "fay", 0.0, "lies across them") for j in (1, 2)]), material="charred")

    # ------------------------------------------------------------------------------------------ over it
    def _hook(self, P):
        """The bar over the fire on its two uprights, and the pot hook: a strap over the bar, a shank and a crook down to `low`."""
        at, a, t = self.at, self.P["box"]["size"] / 2 + self.P["box"]["iron"] + SKIN, 0.25 * CHISEL
        iron = lambda name, m, *joints: self._add(name, "iron", m, at.v, *joints, material="iron")
        bar, low, out = P["bar"], P["low"], a + 2 * t
        for tag, s in (("fore", 1), ("aft", -1)):
            u = sorted((s * a, s * out))
            iron(f"upright {tag}", G.box(at, u, (self.P["box"]["skids"], bar), (-0.4 * CHISEL, 0.4 * CHISEL)),
                 *[(f"band {k}", "fay", PLAY, "nailed through the bands into the box") for k in (1, 2)])
        iron("bar", G.box(at, (-out, out), (bar, bar + 2 * t), (-t, t)), *[(f"upright {s}", "tenon", 0.0, "riveted on its end") for s in ("fore", "aft")])
        thick, e, r = 0.15 * CHISEL, t + PLAY, 0.55 * CHISEL
        eye = Place(at([(0, bar + t, 0)])[0], at.w, at.v)
        sq = lambda q: [(-q, -q), (q, -q), (q, q), (-q, q)]
        crook = [(0, bar - PLAY - 0.5 * thick, 0), (0, low + CHISEL, 0), (-r, low + 0.6 * CHISEL, 0), (-r, low + 0.3 * CHISEL, 0), (0, low, 0), (r, low + 0.3 * CHISEL, 0), (r, low + 0.8 * CHISEL, 0)]
        iron("hook", M.concat([G.pierced(eye, sq(e + thick), sq(e), -0.5 * CHISEL, 0.5 * CHISEL), G.rope(at(crook), thick, 6, at.w)]), ("bar", "hinge", PLAY, "hung over it"))
