"""What the model has no timbers for, placed by her masts: lanterns, the plate that makes her a home and the plaque with her crew."""

import numpy as np

from .quads import Quad
from .ropes import paths

LANTERN = {"block": "game:lantern-small-up", "attributes": {"material": "tinbronze", "lining": "plain", "glass": "quartz"}}
HIGH, CLEAR = 1.9, 0.3                                       # m over the deck; from the mast


def _ropes(model):
    """Points along every rope, close together."""
    out = []
    for t in model.timbers.values():
        for _, P, *_ in paths(t.mesh) if t.kind == "rope" else ():
            for a, b in zip(P, P[1:]):
                out.append(a + np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.1)))[:, None] * (b - a))
    return np.vstack(out)


class Fittings:
    def __init__(self, game, data):
        self.game, self.masts = game, {m["code"]: m for m in data["masts"]}
        data["hooks"], data["startPieces"] = [], []
        main, mizzen = self.masts["main"], self.masts["mizzen"]
        ropes = _ropes(game.model)
        hold, lower, deck = game.floors(main["x"])[:3]
        stern = game.floors(mizzen["x"])
        for code, mast, y in (("hold", main, hold), ("lower", main, lower), ("main", main, deck), ("steerage", mizzen, stern[-2]), ("poop", mizzen, stern[-1])):
            off = mast["radius"] + CLEAR                     # on the side of the mast its ropes leave freest
            sides = ((0, -1), (0, 1), (1, 0), (-1, 0))[:3 if code == "main" else 4]      # (the plaque has her after face)
            at = max(([mast["x"] + dx * off, y + HIGH, dz * off] for dx, dz in sides),
                     key=lambda p: min(0.5, np.linalg.norm((ropes - p) * [1, 0.6, 1], axis=1).min()))
            at = [round(float(v), 3) for v in at]
            data["hooks"].append({"code": f"lantern-{code}", "pos": at, "hang": "down", "kinds": ["light"], "yaw": 0.0})
            data["startPieces"].append({**LANTERN, "mount": f"h:lantern-{code}", "yaw": 0.0})
        self._plate(mizzen, stern[-2])
        self._plaque(main, deck, data)

    def _plate(self, mast, floor):
        x, y, z = mast["x"], floor + 1.45, -mast["radius"] - 0.02
        self.game.fixture("attach", "plate", [x, y, z], yaw=90, sel=[x - 0.35, y - 0.35, z - 0.25, x + 0.35, y + 0.35, z + 0.07], kind="plate",
                          spawn=[x, floor, z - 0.75])

    def _plaque(self, mast, floor, data):
        """Bronze, on the mast's after face at eye height."""
        x, y, half, thick = mast["x"] - mast["radius"] - 0.01, floor + 1.47, 0.18, 0.02
        c = np.array([x, y, 0.0])
        for n, u, v, (a, b, d) in (((-1, 0, 0), (0, 0, 1), (0, 1, 0), (half, half, thick)), ((0, 1, 0), (0, 0, 1), (1, 0, 0), (half, thick, half)),
                                   ((0, -1, 0), (0, 0, 1), (-1, 0, 0), (half, thick, half)), ((0, 0, 1), (1, 0, 0), (0, 1, 0), (thick, half, half)),
                                   ((0, 0, -1), (-1, 0, 0), (0, 1, 0), (thick, half, half))):
            n, u, v = (np.array(q, float) for q in (n, u, v))
            P = np.array([c + d * n + i * a * u + j * b * v for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            uv = np.array([(8 + 16 * i * a, 8 - 16 * j * b) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            self.game.quads.append((None, Quad(P, uv, n, ("bronze", 0), "plaque")))
        solid, i = self.game.solid, self.game.solid.at([x, y, 0.01])
        while solid.on[tuple(i)]:                            # the crosshair stops at the mast's cells, before her drawn face
            i[0] -= 1
        box = [min(x - 0.06, float(solid.o[0] + (i[0] + 1) * solid.V) - 0.03), y - 0.2, -0.2, x + 0.04, y + 0.2, 0.2]
        self.game.fixture("plaque", "plaque", [x - thick, y, 0.0], yaw=180, sel=box)
        data["keepClear"] = [{"what": "plaque", "box": [round(v, 3) for v in (x - 0.15, y - 0.22, -0.25, x + 0.04, y + 0.22, 0.25)]}]
