"""How she goes into the water: the greased ways under it, and how she lies at every half metre of the slide, worked out once for the game to follow.

On the land the ways lie level, as the yard's rules have them; past the shore they bend down under the water in a long curve, so that she tips a
little at a time. She comes to rest, at any place on the slide, where her weight, the water's lift and the ways under the cradle balance: the
lowest she can lie without the cradle going through the ways. She is weighed at the water she floats in as a finished ship.
"""
import itertools

import numpy as np

from ..yard import SKIN, Shape, baulk

BEND, RUN = 110.0, 24.0                                      # m: the radius the ways bend down on, and how far they go out from the shore
PIECE = 4.0                                                  # m of it to a timber
STEP = 0.5                                                   # m of the slide from one row to the next
OVER = 10.0                                                  # m she runs on, afloat, until her hawser stops her
DROPS = (0, 1)                                               # blocks the water's surface lies under the ground
SURFACE = 0.125                                              # m the water's surface lies under its block's top
GRAVITY_ABOVE = 0.4                                          # m her middle of weight lies over the water she floats at


class Launch:
    """Everything in the game's ship frame: x to the bow, y from the water she floats at."""

    def __init__(self, timbers, ground, shore, cradle):
        """timbers: hers. ground: the land's height. shore: x of the water's edge. cradle: the sliding ways' (aft end, fore end, underside)."""
        self.ground, self.shore, self.cradle = ground, shore, cradle
        self.end = shore - RUN
        hull = Shape([t for t in timbers if t.kind in SKIN + ("keel", "stem", "post")])
        lo, hi = hull.lo, hull.hi
        self.dx, self.dy = 0.5, 0.2
        X, Y = np.arange(lo[0] + self.dx / 2, hi[0], self.dx), np.arange(lo[1] + self.dy / 2, 3.5, self.dy)
        area = 2 * self.dx * self.dy * np.array([[hull.breadth(x, y) for y in Y] for x in X])
        self.X, self.Y = (g[area > 0] for g in np.meshgrid(X, Y, indexing="ij"))
        self.A = area[area > 0]
        under = self.Y < 0
        self.weight = self.A[under].sum()                    # m3 of water
        self.middle = np.array([np.average(self.X[under], weights=self.A[under]), GRAVITY_ABOVE])
        keel = [(x, hull.bottom(x, 0.05)) for x in X]
        self.keel = np.array([p for p in keel if p[1] is not None])

    def way(self, x):
        """The top of the ways under their level on the land."""
        x = np.asarray(x, float)
        return np.where(x < self.end, -99.0, -np.maximum(self.shore - x, 0) ** 2 / (2 * BEND))

    def lies(self, s, water, pitch):
        """With her slid s astern and pitched (bow up +): (the energy, how far she has sunk from her place on the blocks)."""
        c, n = np.cos(pitch), np.sin(pitch)
        a, b, sole = self.cradle
        x = np.linspace(a, b, 60)
        touch = (self.way(x * c - sole * n - s) + self.sole - (x * n + sole * c)).max()
        wy, wx = self.X * n + self.Y * c, self.middle[0] * n + self.middle[1] * c

        def energy(up):
            sunk = np.clip(water - (wy + up), 0, None)
            return self.weight * (wx + up) + (self.A * sunk).sum()
        low, high = -12.0, 4.0                               # the height at which the water alone would carry her
        for _ in range(40):
            mid = (low + high) / 2
            if self.A[wy + mid < water].sum() > self.weight:
                low = mid
            else:
                high = mid
        up = max(touch, low)
        return energy(up), up, touch < low

    @property
    def sole(self):
        return self.cradle[2]

    def path(self, drop):
        """Rows [down, pitch, afloat 0..1] by STEP of the slide, and the blocks of water she needs over each block out from the shore: [(x, how many)]."""
        water = self.ground - drop - SURFACE
        free = self.cradle[1] - self.end
        S = np.arange(0, free + OVER + STEP, STEP)
        rows, guess = [], 0.0
        for s in S:
            P = guess + np.linspace(-0.04, 0.04, 33)
            for _ in range(3):
                E = [self.lies(s, water, p)[0] for p in P]
                guess = P[int(np.argmin(E))]
                P = guess + np.linspace(-1, 1, 17) * (P[1] - P[0]) * 1.5
            _, up, afloat = self.lies(s, water, guess)
            rows.append((-up, guess, float(afloat)))
        R = np.array(rows)
        k = np.exp(-np.linspace(-2, 2, 9) ** 2 / 2)
        R = np.column_stack([np.convolve(np.pad(c, 4, mode="edge"), k / k.sum(), "valid") for c in R.T])     # no jerk where the ways let go of her
        R[0] = 0, 0, 0
        rest = np.clip((S - free) / (OVER / 2), 0, 1)[:, None]                       # she ends as the game floats her, level
        R = R * (1 - rest) + np.array([-water, 0, 1]) * rest
        bed = {}
        for s, (down, pitch, _) in zip(S, R):
            x = self.keel[:, 0] * np.cos(pitch) - self.keel[:, 1] * np.sin(pitch) - s
            y = self.keel[:, 0] * np.sin(pitch) + self.keel[:, 1] * np.cos(pitch) - down
            for k, v in zip(np.floor(x).astype(int), y):
                if k < self.shore:
                    bed[k] = max(bed.get(k, 0), int(np.ceil(self.ground - drop - v)))
        return R, [[int(k), n] for k, n in sorted(bed.items()) if n > 0]

    def data(self):
        paths = [self.path(d) for d in DROPS]
        return {"step": STEP, "paths": [{"rows": np.round(R, 4).tolist(), "bed": bed} for R, bed in paths]}

    def ways(self, T):
        """The yard's ground ways, those past the shore bent down under the water. T: the level ones."""
        lo, hi = np.min([t.mesh.bounds[0] for t in T], 0), np.max([t.mesh.bounds[1] for t in T], 0)
        wide = max(np.ptp(t.mesh.bounds[:, 2]) for t in T)
        for s in (1, -1):
            z = s * (hi[2] - wide / 2)
            for a, b in itertools.pairwise(np.linspace(hi[0], self.shore, 5)):
                yield baulk([(a, (lo[1] + hi[1]) / 2, z), (b, (lo[1] + hi[1]) / 2, z)], wide, hi[1] - lo[1])
            for a, b in itertools.pairwise(np.linspace(self.shore, self.end, round(RUN / PIECE) + 1)):
                yield baulk([(x, (lo[1] + hi[1]) / 2 - (self.shore - x) ** 2 / (2 * BEND), z) for x in np.linspace(a, b, 5)], wide, hi[1] - lo[1], True)
