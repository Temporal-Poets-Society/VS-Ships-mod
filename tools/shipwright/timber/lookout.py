"""Stage 8: the helmsman's lookout (`lookout` in construction.json), a step of the deck over them left open.

As on Vasa (1628), whose steerage has a balustraded opening at the height of the deck before it: the helmsman stands under the higher part of
`deck`, close abaft its step at `x`, and sees out over the lower part. Two beams frame the opening (`Inner.deck`): the lower deck's, `sill` over its
boards, and the higher one's; between them stand balusters `apart` from middle to middle, squared pieces in whole
chisel steps, none on the centreline, where he looks out.
"""
import numpy as np

from . import mesh as M
from .parts import CHISEL, Timber


class Lookout:
    FOOT, NECK, BELLY = (3, 2), 2, (3, 3)                    # chisel steps: (breadth, height) of its foot and head, the shaft's breadth, the belly's

    def __init__(self, decks, C):
        self.D, self.I, self.P = decks, decks.I, C.get("lookout")

    def build(self, ship):
        P, I = self.P, self.I
        if not P:
            return
        i, (xe, d, lo, hi) = next((i, s) for i, s in enumerate(I.steps(P["deck"]), 1) if I._lookout(P["deck"], s[0]))
        x, h = xe + d * I.step / 2, self.FOOT[0] * CHISEL / 2
        y0, y1 = lo["top"] + P["sill"], hi["h"][1]
        wide = min(self.D.side.inside(x, y) for y in (y0, y1)) - I.ct - h - 0.02
        n = int(wide / P["apart"] + 0.5)                     # a side
        (b0, h0), (b1, h1) = self.FOOT, self.BELLY
        low = round((y0 + 0.4 * (y1 - y0)) / CHISEL) * CHISEL
        shape = [(y0, b0), (y0 + h0 * CHISEL, b0), (low, b1), (low + h1 * CHISEL, b1), (y1 - h0 * CHISEL, b0), (y1, b0)]
        shape = [q for i in (0, 2, 4) for q in ([(shape[i][0], self.NECK)] * (i > 0) + shape[i:i + 2] + [(shape[i + 1][0], self.NECK)] * (i < 4))]
        for k in range(2 * n):
            z, nm = (k - n + 0.5) * P["apart"], f"lookout baluster {k + 1}"
            R = [np.array([[x + a * s * CHISEL / 2, y, z + b * s * CHISEL / 2] for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))]) for y, s in shape]
            m = M.loft(R)
            ship.add(Timber(nm, "baluster", 8, m if m.volume() > 0 else m.flipped(), grain=(0, 1, 0), group=f"{P['deck']} deck"))
            ship.join(nm, f"{P['deck']} step beam {i}", "tenon", note="its foot in the lower beam")
            ship.join(nm, f"{P['deck']} step beam {i} part 2", "tenon", note="its head in the higher beam")
