"""The keel carved in one with its lowest strakes (`backbone.keel.carved` in construction.json).

Red Bay 24M's (Parks Canada 2007 III-25 to 38): amidships a T across, a narrow body under a broad flat top whose two wings are the
lowest strakes, flush with the planking at their edges and thicker toward the body. Toward both ends the wings turn up with the
planking, a plank thick there, and a trough is left between them, in which the floors stand. Beyond them the log is a plain
rectangle, as wide as the posts, with sawn garboards in a groove, butted to the carved ones. Its scarfs are upright: half of each
timber runs on beside the other's half.
"""
import numpy as np

from . import mesh as M


class CarvedKeel:
    LOGS = "keel aft", "keel fore", "stem"                   # end to end, a scarf between each two

    def __init__(self, backbone, P):
        self.B, self.P = backbone, P
        self.under = P["underside"]
        self.ends = np.inf, -np.inf                          # none before they are planned
        self.planks = None                                   # Planking, which lays the seam the wings end at

    def plan(self, frames):
        """Where the wings and their level part end along her, about the master: the wings between two frames, so that each
        floor stands wholly on the one shape or the other. Adds the columns."""
        H, P, m = self.B.H, self.P, self.B.C["mould"]["master"]
        long = H.rx[1] - H.rx[0]
        E = sorted(frames.ends(xc) for xc in frames.stations)
        gaps = np.array([0.5 * (b + c) for (_, b), (c, _) in zip(E[:-1], E[1:])])
        a = gaps[gaps >= m - P["long"] * long / 2][0]
        self.ends = [float(round(x, 6)) for x in (a, gaps[np.argmin(np.abs(gaps - a - P["long"] * long))])]
        self.level = m - P["flat"] * long / 2, m + P["flat"] * long / 2
        self.B.L.add_columns([*self.ends, *self.level, self.ends[0] + P["flare"], self.ends[1] - P["flare"], *self.rise])

    def forefoot(self, outer):
        """The stem's outside, which would meet the raised underside in a corner, brought down to it in a fair curve, tangent at
        both ends: from `forefoot` metres ahead of the corner to as far behind where its two tangents cross."""
        x, u = outer.T[0] - np.interp(self.under, outer[:, 1], outer[:, 0]) - self.P["forefoot"], self.under
        k = int(np.argmax(x >= 0))
        b, slope = outer[k], (outer[k + 1, 1] - outer[k - 1, 1]) / (outer[k + 1, 0] - outer[k - 1, 0])
        c = np.array([b[0] - (b[1] - u) / slope, u])
        a = c - [np.linalg.norm(b - c), 0.0]
        self.rise = float(a[0]), float(b[0])
        t = np.linspace(0, 1, 30)[:, None]
        return np.vstack([[outer[0, 0], u], (1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * b, outer[k + 1:]])

    def over(self, x, inside=False):
        """Whether the wings are there at x; `inside`: and do not end there."""
        (a, b), e = self.ends, -1e-6 if inside else 1e-6
        return a - e < x < b + e

    def strake(self, x):
        """The lowest strake's breadth from the rabbet out: the wing's, and beyond the wings what the sawn garboard keeps of it
        until it has run out on the rabbet."""
        (a, b), w = self.ends, self.P["breadth"] / 2 - self.B.H.c
        return float(np.interp(x, [a - self.P["garboard"], a, b, b + self.P["garboard"]], [0.0, w, w, 0.0]))

    # ------------------------------------------------------------------------------------------ its shape
    def body(self, x):
        """Half the body's breadth: the posts' at the wings' ends."""
        (a, b), f, w = self.ends, self.P["flare"], self.P["body"] / 2
        return float(np.interp(x, [a, a + f, b - f, b], [self.B.w2, w, w, self.B.w2]))

    def _levelness(self, x):
        """1 over the level part, falling to 0 at the wings' ends."""
        return float(np.interp(x, [self.ends[0], *self.level, self.ends[1]], [0.0, 1.0, 1.0, 0.0]))

    def _girths(self, col):
        """Where on a column's section the trough's bottom and the wing end."""
        t = self.P["trough"] / 2
        out = self.planks.garboard_edge(col.x) - self.B.L.BED
        return min(float(np.interp(t + self._levelness(col.x) * (self.B.w2 - t), col.P[:, 2], col.s)), out), out

    def section(self, col, n):
        """Half the log's section: its foot, the body's corner under the wing, n points out along that and n back in over it, and
        the trough's corner. The wing's edge is a plank thick, its inside bedded as the planks' are. Over the level part its
        underside falls in one facet from there to `root` thick at the body, whose side leans in under it; toward the ends that
        fades into the hull's own outside."""
        L, foot, skin, k = self.B.L, self.body(col.x), self.B.skin, self._levelness(col.x)
        w = foot + k * self.P["lean"]
        trough, out = self._girths(col)
        s = np.linspace(0.0, out, 100)
        root = float(np.interp(w, skin(col, s, L.plank)[:, 2], s))
        below, above = skin(col, np.linspace(root, out, n), L.plank), skin(col, np.linspace(out, trough, n), L.BED)
        facet = below[0, 1] - (self.P["root"] - L.plank), below[-1, 1]
        below[:, 1] += k * (np.interp(below[:, 2], below[[0, -1], 2], facet) - below[:, 1])
        below[0, 2], above[-1] = w, col.out(trough, 0.0) + [0, 0, L.BED]     # a little wider than the floors' feet
        return np.vstack([[col.x, self.under, foot], below[:1], below, above, above[-1:]])

    def bed(self, col, n=8):
        """(z, y) to starboard: from the trough's corner along the hull's moulded surface to the wing's edge."""
        return col.out(np.linspace(*self._girths(col), n), 0.0)[:, [2, 1]]

    # ------------------------------------------------------------------------------------------ its timbers
    def span(self, name, side):
        """A log's ends on one side of the middle (the sign of z): in a scarf the after one has the port half."""
        i, at = self.LOGS.index(name), [c - side * q / 2 for c, q in self.B.scarfs]
        return ([-np.inf] + at)[i], (at + [np.inf])[i]

    def holds(self, name, x, side=0):
        """Whether a timber is there at x on a side (0: on any)."""
        return name not in self.LOGS or any(a <= x <= b for a, b in (self.span(name, s) for s in ([side] if side else (-1, 1))))

    def log(self, name, solid):
        """What of the whole backbone a timber is cut from: in a scarf one half of it."""
        if name not in self.LOGS:
            return solid
        spans = np.array([self.span(name, s) for s in (-1, 1)])
        at = np.unique(spans[np.isfinite(spans)])
        has = [[bool(a <= x <= b) for x in [at[0] - 1, *(at[:-1] + at[1:]) / 2, at[-1] + 1]] for a, b in spans]
        parts = []
        for half, mine, other in zip(M.split(solid, (0, 0, 1), 0.0), has, has[::-1]):       # both cut alike, so what is left fits
            for k in range(len(mine)):
                m, half = M.split(half, (1, 0, 0), at[k]) if k < len(at) else (half, None)
                if mine[k]:                                  # without its faces towards the parts beside it
                    inner = [(0, at[max(k, n) - 1]) for n in (k - 1, k + 1) if 0 <= n < len(mine) and mine[n]]
                    T = np.abs(m.V[m.F])
                    gone = [(np.abs(T[:, :, ax] - v) < 1e-9).all(1) for ax, v in inner + [(2, 0.0)] * other[k]]
                    parts.append(M.Mesh(m.V, m.F[~np.any(gone, axis=0)] if gone else m.F))
        return M.weld(M.concat(parts))

    # ------------------------------------------------------------------------------------------ what lies against it
    def beside(self, x0, x1, side):
        """The timbers whose wing on a side lies along x0 to x1."""
        a, b = max(x0, self.ends[0]) + 0.02, min(x1, self.ends[1]) - 0.02
        return {n for n in self.LOGS for x in np.linspace(a, b, 40) if a < b and self.holds(n, x, side)}

    def seat(self, ship):
        """A floor over a scarf's end lies on both logs."""
        for name, t in ship.timbers.items():
            if t.kind != "floor":
                continue
            a, b = t.mesh.bounds[:, 0]
            for (c, q), logs in zip(self.B.scarfs, (self.LOGS[:2], self.LOGS[1:])):
                if min(b, c + q / 2) - max(a, c - q / 2) > 0.01:
                    for log in logs:
                        ship.join(name, log, "notch", note="over the scarf, on both its halves")
