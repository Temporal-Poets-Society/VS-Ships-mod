"""Her side from outside: its half-breadth over her length and height, from the planks as they lie."""
import numpy as np

from .solid import skin

KINDS = {"plank", "garboard", "wale", "transom plank", "keel", "stem", "post", "deadwood", "rudder"}


class Outline:
    DX, DY = 0.125, 0.25

    def __init__(self, timbers):
        hull = [t for t in timbers if t.kind in KINDS and t.stage <= 7]
        P = np.vstack([skin(t.mesh, 0.05, 0.0) for t in hull])
        lo, hi = P.min(0), P.max(0)
        self.x0, self.y0 = np.floor(lo[0]) - 1.0, np.floor(lo[1] / self.DY) * self.DY - 0.25
        self.nx, self.ny = int((np.ceil(hi[0]) + 1 - self.x0) / self.DX) + 1, int((hi[1] + 0.5 - self.y0) / self.DY) + 1
        W = np.zeros((self.ny, self.nx))
        i = np.rint((P[:, 0] - self.x0) / self.DX).astype(int)
        j = np.rint((P[:, 1] - self.y0) / self.DY).astype(int)
        np.maximum.at(W, (j, i), np.abs(P[:, 2]))
        self.low = np.full(self.nx, np.inf)                  # her bottom along the middle, as it lies and not by rows
        np.minimum.at(self.low, i, P[:, 1])
        for r in W:                                          # no gaps along a row between the ship's ends
            on = np.nonzero(r)[0]
            if len(on) > 1:
                r[on[0]:on[-1] + 1] = np.interp(np.arange(on[0], on[-1] + 1), on, r[on])
        self.W, self.lo, self.hi = W, lo, hi

    def half(self, x, y):
        u, v = np.clip((x - self.x0) / self.DX, 0, self.nx - 1.001), np.clip((y - self.y0) / self.DY, 0, self.ny - 1.001)
        i, j = int(u), int(v)
        a, b = (self.W[r, i] * (1 - u + i) + self.W[r, i + 1] * (u - i) for r in (j, j + 1))
        return float(a * (1 - v + j) + b * (v - j))

    def water_clip(self):
        row = self.W[int(round(-self.y0 / self.DY))]
        on = self.x0 + np.nonzero(row > 0.05)[0] * self.DX
        a, b = float(on[0]), float(on[-1])
        return {"centerX": round((a + b) / 2, 4), "halfLength": round((b - a) / 2 + 1, 4), "halfWidth": round(float(row.max()) + 1, 4), "height": 0.1,
                "dryOutline": {"x0": self.x0, "dx": self.DX, "y0": self.y0, "dy": self.DY, "nx": self.nx, "ny": self.ny,
                               "halfWidths": np.round(self.W, 4).ravel().tolist()}}

    def samples(self, deck):
        """Points of her bottom and sides, half a block apart, for the ground and other ships."""
        out = []
        for x in np.arange(np.ceil(self.lo[0] * 2) / 2, self.hi[0], 0.5):
            i = int(round((x - self.x0) / self.DX))
            keel = self.low[max(i - 1, 0):i + 2].min()
            if not keel < deck:
                continue
            out.append([x, keel, 0.0])
            for y in [*np.arange(keel + 0.75, deck, 0.75), deck]:
                w = self.half(x, y)
                if w > 0.2:
                    out += [[x, y, -w], [x, y, w]]
        return np.round(out, 4).tolist()
