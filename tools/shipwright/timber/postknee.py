"""The knee in the corner of keel and sternpost (`backbone.post.knee` in construction.json).

Red Bay 24M's (Parks Canada 2007 III-27, 40, 127; Atkinson 93, 99): one grown timber, its leg along the keel, its arm up the post's fore
face. It takes the place of the deadwood aft and of the inner post's foot; the inner post stands on its head. Up to the floors' bed it is
as broad as the rest of the backbone, with the rabbet in it; over that as broad as its own siding. The first floor straddles it.
"""
import numpy as np


class PostKnee:
    NAME = "sternpost knee"
    CUT = 0.01                                               # an end cut upright lies between two columns so far apart
    POINTS = 6                                               # what it adds to each half of the backbone's section

    def __init__(self, backbone, P):
        self.B, self.half = backbone, P["sided"] / 2
        self.heel = round(backbone.D_fore - backbone.k * (backbone.kt + P["up"]), 6)   # on a column: where the post's fore face is at its
        self.head = backbone.y_postfore(self.heel)                                  # head
        self.reach = backbone.D_fore + P["deep"] * np.hypot(1.0, backbone.k)     # its arm's fore face, carried down to the zero
        self.P, self.astride = P, None

    @staticmethod
    def of(backbone, C):
        return PostKnee(backbone, C["backbone"]["post"]["knee"]) if "knee" in C["backbone"]["post"] else None

    def plan(self, frames, stations):
        """Where the floors that cross the backbone leave it room: the first straddles it, the second stands on its leg. Adds the columns."""
        B, (first, second) = self.B, stations[:2]
        self.astride, self.start = first, frames.ends(first)[0] - B.CLEAR
        self.post_end, self.toe = frames.faces(first, "A")[0] - B.CLEAR, frames.faces(second, "A")[0]
        B.L.add_columns([self.post_end, self.post_end + self.CUT, self.heel, self.heel + self.CUT / 2, self.reach - B.k * self.head,
                         self.toe - B.CLEAR, self.toe])

    def columns(self, xs):
        """Which of the columns xs its shape turns on."""
        return [i for i, x in enumerate(xs) if self.astride is not None and self.start - 1e-6 <= x <= self.toe + 1e-6]

    def top(self, x):
        return min(self.head, (self.reach - x) / self.B.k)

    def over(self, st):
        """The half section `st` of the backbone carried up over the floors' bed, its last point: the post, the knee, the inner post."""
        B, x, bed = self.B, st[0, 0], st[-1, 1]
        up = np.tile(st[-1], (self.POINTS, 1))
        if self.astride is not None and self.start - 1e-9 <= x < self.toe - 1e-6:
            whole = x <= self.post_end + 1e-9                # abaft the first floor the posts keep their breadth
            w = B.w2 if whole else self.half
            top = max(self.top(x), bed)
            post = np.clip(B.y_postfore(x), bed, top)
            high = max(top, min(B.y_innerfore(x), B.post_head)) if whole else top
            up[:, 1] = bed, post, post, top, top, high
            up[:, 2] = w, w, self.half if top - post > 1e-6 else w, self.half if top - post > 1e-6 else w, w, w
        return np.vstack([st, up])

    def slot(self, x, y):
        """The underside of the floor that straddles it, at x from its foot at height y: from port to starboard."""
        return [(x, y, -self.half), (x, self.head, -self.half), (x, self.head, self.half), (x, y, self.half)]

    def join(self, ship):
        """Its bolts stand between the floors, through the keel, and square to the post."""
        if self.astride is None:                             # no floors, no knee
            return
        B, n = self.B, self.NAME
        ship.join("keel aft", n, "fay", note="its leg bolted to the keel", pins=self._down(ship))
        ship.join("sternpost", n, "fay", note="its arm bolted to the post", pins=self._back())
        ship.join(n, "inner post", "butt", note="the inner post stands on its head")

    def _down(self, ship):
        Q, V = self.P["bolts"], ship.timbers[self.NAME].mesh.V
        fore, at = float(V[:, 0].max()), []
        step = self.B.C["framing"]["spacing"]
        x = self.toe - self.B.CLEAR - 0.1
        while x < fore - 0.1:
            at.append(x)
            x += step
        return [("iron bolt", (x, self.B.under, 0.0), (x, float(self.B.bed(x)[:, 1].min()), 0.0), Q["thick"]) for x in at]

    def _back(self):
        Q, B, d = self.P["bolts"], self.B, np.array([-1.0, -self.B.k]) / np.hypot(1.0, self.B.k)
        out = []
        for y in np.linspace(self.head - 0.15, B.kt + 0.45, Q["post"]):
            p = np.array([self.reach - B.k * y, y])
            q = p + d * (self.P["deep"] + (B.D_fore - B.D_after) / np.hypot(1.0, B.k))
            out.append(("iron bolt", (*map(float, p), 0.0), (*map(float, q), 0.0), Q["thick"]))
        return out
