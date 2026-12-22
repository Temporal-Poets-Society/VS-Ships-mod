"""Stage 10: the pump's well (`pump.well` in construction.json): a boarded trunk round its foot, so that the stowage in the hold does not
choke it.

Red Bay 24M's stood round pump and keelson close abaft the main mast's step, 0.81 to 0.95 a side, four posts 9 cm square with planks of 2.5 cm
nailed on, up to the lower deck (Parks Canada 2007 III-154, 164). Ours fills whole blocks on the grid, `x` and `z` from and to, from the deck
`on` to the beams of the deck `under`. No floor lies inside, and some planks are left out, `open` {side: their numbers from below}:
there the pump's foot is seen.
"""
import numpy as np

from . import mesh as M
from .parts import Timber, near, settle, stand

WALL, POST, PLANK = 0.03, 0.105, 0.27                        # the planks' thickness, the posts' side, about a plank's breadth


def well_box(C):
    """Where it stands on the grid: (aft, fore, port, starboard); None without one."""
    W = (C.get("pump") or {}).get("well")
    return (*W["x"], *W["z"]) if W else None


class Well:
    def __init__(self, inner, C):
        self.I, self.C = inner, C

    def build(self, ship):
        box = well_box(self.C)
        if not box:
            return
        W, o = self.C["pump"]["well"], self.C["grid"]["offset"]
        a, b, c, d = box[0] - o[0], box[1] - o[0], *box[2:]
        y0 = self.I.H.O.floor(W["on"], 0.5 * (box[0] + box[1])) - o[1]
        y1 = min(t.mesh.bounds[0, 1] for n, t in ship.timbers.items()
                 if t.kind == "beam" and n.startswith(W["under"] + " ") and t.mesh.bounds[0, 0] < b and t.mesh.bounds[1, 0] > a)
        add = lambda nm, lo, hi, grain: ship.add(Timber(nm, "bulkhead", 10, M.box(lo, hi), grain=grain, group="pump")).name
        posts = [add(f"pump well post {e} {side}", (x, y0, z), (x + POST, y1, z + POST), (0, 1, 0))
                 for e, x in (("aft", a + WALL), ("fore", b - WALL - POST)) for side, z in (("port", c + WALL), ("starboard", d - WALL - POST))]
        walls = {"aft": ((a, c), (a + WALL, d)), "fore": ((b - WALL, c), (b, d)), "port": ((a + WALL, c), (b - WALL, c + WALL)), "starboard": ((a + WALL, d - WALL), (b - WALL, d))}
        ys, planks = np.linspace(y0, y1, int(round((y1 - y0) / PLANK)) + 1), []
        for wall, (lo, hi) in walls.items():
            for i, (p, q) in enumerate(zip(ys[:-1], ys[1:]), 1):
                if i not in W.get("open", {}).get(wall, []):
                    planks.append(add(f"pump well plank {i} {wall}", (lo[0], p, lo[1]), (hi[0], q, hi[1]), (1, 0, 0) if wall in ("port", "starboard") else (0, 0, 1)))
        for nm in (*posts, *planks):
            if ship.timbers[nm].mesh.bounds[0, 1] < y0 + 1e-6:
                stand(ship, nm, y0, "butt", "it stands on the floor")
            for n, t in near(ship, nm, ("bulkhead", "beam", "partner"), 1e-4):
                if t.group == "pump":
                    one = n.split()[-1] == nm.split()[-1]
                    ship.join(nm, n, "fay" if " post " in n + nm else "seam" if one else "butt", note="nailed to the posts" if " post " in n + nm else "plank by plank")
                elif n.startswith(W["under"] + " "):
                    ship.join(nm, n, "butt", note="its head under the deck's beams")
        settle(ship, [*posts, *planks])
