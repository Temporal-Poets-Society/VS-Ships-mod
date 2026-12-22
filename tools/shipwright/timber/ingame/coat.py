"""What each face of a timber is coated with, and the room it looks into.

Pine tar outside, the beakhead's sides, the port lids and the gate too, thicker on the channels where it gathered and the wales nearly black with it, a thin coat inside up to the main deck, bare oak
above (agreed 19 December 2026). Told by the side a face looks to: one plank is tarred outside and bare or thinly coated inside. Timbers that run through a deck or a
bulkhead are cut there, within its thickness, so that each room has its own faces.
"""
import numpy as np

from . import textures as T

SKIN = {"plank", "garboard", "wale", "transom plank", "hawse piece", "fashion piece"}     # one side to the sea, one to a room
TARRED = {"keel", "stem", "post"}
ALSO = ("rudder", "sternpost knee", "beakhead timber", "beakhead post")      # tarred all round, by name
HEAD, THROUGH = "beakhead plank", "beakhead beam"            # tarred outside (the author, 20 December 2026), and the end in them of a beam through them; the rest, its rails, floor and catheads bare
THICK = {"channel", "postario"}
RIBS = {"floor", "half floor", "futtock", "top", "keelson", "step", "clamp", "ceiling", "transom", "wing transom", "stern timber", "breast hook", "limber"}
BARE = {"planks": "boards", "tarred": "boards"}             # a hull plank's own wood where nothing is on it
DECK = 0.06                                                  # m under a deck's top: inside its boards
WALL = 0.02
OPEN = "waist"
CAULKED = "caulked deck"
SEAMS = ((0.0, 5.0), (5.5, 10.5), (11.0, 15.5))             # texels across caulk.png with a seam at their lower end only


class Coat:
    def __init__(self, model, data):
        self.kinds = {n: t.kind for n, t in model.timbers.items()}
        V = np.hstack([t.mesh.V[:, 0] for t in model.timbers.values() if t.kind in ("plank", "garboard")])
        self.ends = V.min(), V.max()
        self.floors = {}                                     # deck -> [(from x, to x, height)]
        for d in data["decks"]:
            if d["code"] != "top":
                self.floors.setdefault(d["code"], []).append((d.get("x0", -np.inf), d.get("x1", np.inf), d["y"]))
        self.wall = float(model.C["bulkheads"][0]["x"])
        self.quarter, self.fore = max(b for _, b, _ in self.floors["quarterdeck"]), min(a for a, _, _ in self.floors["forecastle"])

    def level(self, deck, x):
        """The deck's height at x, or None where it does not reach."""
        return next((y for a, b, y in self.floors[deck] if a <= x < b), None)

    def side(self, kind, c, n):
        """Of the hull's skin: 0 its outside, 1 its inside, 2 an edge; 2 for anything else."""
        if kind not in SKIN or abs(n[1]) > 0.9 and c[1] > self.level("lower", c[0]) - 1:      # (up there her sides stand: a strake's edge)
            return 2
        along = (c[0] - np.mean(self.ends)) / (0.5 * np.ptp(self.ends))      # -1 her stern .. 1 her bow, where the planking turns across her
        out = n[2] * np.sign(c[2]) - 0.5 * n[1] + n[0] * along ** 3
        return 0 if out > 0.3 else 1 if out < -0.3 else 2

    @staticmethod
    def seaward(name, kind, c, n):
        """Whether this is the outer face of a lid or a gate, which are drawn shut, or of the helm port's lintel (tarred: the author, 20 December 2026)."""
        return name == "helm port lintel" and n[0] < -0.7 or kind in ("gate", "port lid") and n[2] * np.sign(c[2]) > 0.7

    def of(self, t, mat, c, n):
        """The material a face of timber `t` is drawn with, its own being `mat`."""
        kind, low = t.kind, c[1] < self.level("main", c[0]) - DECK
        if kind in TARRED or t.name in ALSO or t.name.startswith("gate step"):
            return "pine tar timber"
        if self.seaward(t.name, kind, c, n):
            return "pine tar" if mat in T.BOARDS else "pine tar timber"
        if kind in SKIN:
            boards = mat in BARE
            if self.side(kind, c, n) == 1:
                return ("thin coat" if boards else "thin coat timber") if low else BARE.get(mat, mat)
            return ("tarred" if kind == "wale" else "pine tar") if boards else "pine tar timber"
        if t.name.startswith(HEAD):
            return mat if n[2] * np.sign(c[2]) < -0.3 else "pine tar"
        if t.name.startswith(THROUGH) and n[2] * np.sign(c[2]) > 0.7:
            return "pine tar"
        if kind in THICK or "channel bracket" in t.name:     # the knees that hold a channel up are part of it
            return "thick tar timber"
        if kind in RIBS and low:
            return "thin coat timber"
        if kind == "deck plank" and n[1] > 0.7 and not t.name.startswith("beakhead") and c[1] > self.level("lower", c[0]) - DECK:
            return CAULKED
        return mat

    @staticmethod
    def seam(P, v, grain):
        """The same place across a deck plank's board, so turned that every plank has one seam, on the same side: two side by side draw one line."""
        k = min(int(v.mean() / 16 * len(SEAMS)), len(SEAMS) - 1)
        lo, hi = SEAMS[k]
        f = (v * len(SEAMS) / 16 - k).clip(0, 1)
        across = 2 if abs(grain[0]) >= abs(grain[2]) else 0  # not by the face's own shape: a piece at a slanting end is longer than it is wide
        by = ((P[:, across] - P[:, across].mean()) * (f - f.mean())).sum()
        return lo + (hi - lo) * (f if by >= 0 else 1 - f)

    def room(self, c, n=None):
        """The room a place is in, or that a face there looks into; None in the open air above the castles and outside."""
        x, y = (c + 0.1 * n if n is not None else c)[:2]
        main = self.level("main", x) - DECK
        if y < self.level("lower", x) - DECK:
            return "hold"
        if y < main:
            return "lowerdeck"
        for deck, name in (("quarterdeck", "steerage" if x < self.wall else "halfdeck"), ("forecastle", "forecastle")):
            over = self.level(deck, x)
            if over is not None:
                return name if y < over - DECK else None
        if x >= self.fore:                                   # the forecastle's deck ends short of her bow
            return "forecastle" if y < self.floors["forecastle"][-1][2] - DECK else None
        return OPEN

    def cuts(self, kind, lo, hi):
        """The planes a timber between lo and hi is cut at: [(axis, place)]."""
        if kind not in SKIN and kind not in RIBS:
            return []
        x0, x1 = lo[0], hi[0]
        ys = {y - DECK for f in self.floors.values() for a, b, y in f if a < x1 and b > x0 and lo[1] + 0.01 < y - DECK < hi[1] - 0.01}
        xs = {x for x in (self.wall - WALL, self.quarter - WALL, self.fore + WALL) if x0 + 0.01 < x < x1 - 0.01}
        if len({self.level("main", x) for x in (x0, x1)}) > 1:
            xs |= {a for a, _, _ in self.floors["main"] if x0 + 0.01 < a < x1 - 0.01}
        return [(1, y) for y in sorted(ys)] + [(0, x) for x in sorted(xs)]
