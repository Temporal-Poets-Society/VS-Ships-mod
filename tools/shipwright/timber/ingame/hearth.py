"""Her hearth as the game's: the box with its hook stays; the fire in it, the pot over it and what stands beside it (`things`) are the game's own."""
import numpy as np

from ..cells import EDGE, LOW, _points

FIRE = ("hearth fire", "hearth embers")                      # the game draws its own as it burns
WORDS = {"game:clayoven": "oven"}                            # what is a piece of a kind of its own


def in_the_way(model, x, y, z, low=0.0):
    """What of hers reaches into the block standing at y round (x, z), as cells.py tells a free block."""
    lo, hi = np.array([x - 0.5 + EDGE, y + low, z - 0.5 + EDGE]), np.array([x + 0.5 - EDGE, y + 1, z + 0.5 - EDGE])
    if not hasattr(model, "stands"):
        model.stands = [(n, t.mesh, *t.mesh.bounds) for n, t in model.timbers.items() if t.kind not in ("rope", "sail")]
    return [n for n, m, a, b in model.stands if (a < hi).all() and (b > lo).all() and len(_points(m, lo, hi))]


class Hearth:
    def __init__(self, model, game):
        self.C, self.game = model.C["hearth"], game
        C = self.C
        x, y, z = C["fire"]
        bed = model.box(["hearth bed"])[1][1]
        self.floor = floor = max(f for f in game.floors(x) if f < bed)
        a, b = model.box(model.named("hearth skid", "hearth floor", "hearth side", "hearth band"))
        game.taken.update(model.named(*FIRE))
        pot = [C["pot"][0], model.level(C["pot"][1]), C["pot"][2]]
        game.solid.on |= game.solid.box([a[0], floor, a[2]], b)      # (the game looks for its bricks in her collision)
        game.fixture("hearth", "hearth", [x, bed, z], 0.0, box=[a[0], floor, a[2], b[0], b[1], b[2]], sel=[a[0] - 0.02, floor, a[2] - 0.02, b[0] + 0.02, pot[1] + 0.5, b[2] + 0.02],
                     fire=[x, model.level(y), z], pot=pot, block="game:firepit-cold", size=C["box"]["lined"] - 0.06)
        kept = model.box(model.named("hearth skid"))
        clear = np.array(C["clear"], float)
        game.keys.setdefault("keepClear", []).extend([
            {"what": "hearth", "box": [round(float(v), 3) for v in (*kept[0], kept[1][0], model.box(["hearth bar"])[1][1], kept[1][2])]},
            {"what": "cook", "box": [round(float(v), 3) for v in (clear[0], model.level(clear[1]), clear[2], clear[3], model.level(clear[4]), clear[5])]}])

    def at(self):
        """The blocks of her deck with something of the game's own on them."""
        return {(self.C["deck"], int(np.floor(t["at"][0])), int(t["at"][1])) for t in self.C["things"] if "on" not in t and not self._in_the_way(*t["at"], False)}

    def _in_the_way(self, x, z, up):
        """What of hers is in the block on her deck at (x, z), or in the one over it."""
        return in_the_way(self.game.model, x, self.floor + up, z, 0 if up else LOW)

    def things(self, data):
        """What a new ship has beside it, each in a whole block of her deck: (start pieces, modular pieces) into her file."""
        ox, _, oz = data["grid"]["origin"]
        for t in self.C["things"]:
            x, z = t["at"]
            if who := self._in_the_way(x, z, "on" in t):
                print(f"left out: {t['block']} on the {t.get('on', self.C['deck'] + ' deck')} at {x}, {z}: {', '.join(who)} in its place")
                continue
            if t["block"] in WORDS:
                data.setdefault("modularPieces", []).append({"kind": WORDS[t["block"]], "at": [x, round(self.floor + ("on" in t), 3), z], "facing": t["facing"], "code": WORDS[t["block"]]})
            else:
                data["startPieces"].append({"block": t["block"], "mount": f"f:{self.C['deck']}:{int(np.floor(x - ox))}:{int(np.floor(z - oz))}", "yaw": 0.0})
