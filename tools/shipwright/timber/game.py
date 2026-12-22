"""A built ship into the game: python tools/shipwright/timber/game.py <ship.pkl or its folder> [--code nao] [--quick] [--data] [--assets <folder>]

Reads timber/make.py's ship.pkl and writes assets/ships/config/ships/<code>.json (what she is and does) and
config/shipmeshes/<code>.json (what is drawn). --quick looks from fewer places for faces no one can see; --data leaves the mesh as it is.
"""
import argparse
import itertools
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT / "tools"))
    __package__ = "shipwright.timber"

from .cells import EDGE, LOW, floors                                           # noqa: E402
from .ingame import moving                                                  # noqa: E402
from .ingame.coat import Coat                                            # noqa: E402
from .ingame.drawn import Drawn, too_far                                       # noqa: E402
from .ingame.outfit import Outfit                                       # noqa: E402
from .ingame.fittings import Fittings                                       # noqa: E402
from .ingame.guns import Guns, Versos                                       # noqa: E402
from .ingame.hearth import Hearth, in_the_way                                     # noqa: E402
from .ingame.hull import Aloft, Hull                                        # noqa: E402
from .ingame.model import Game, Model                                       # noqa: E402
from .ingame.outline import Outline                                         # noqa: E402
from .ingame.rig import Rig                                                 # noqa: E402
from .ingame.solid import SOFT, Solid                                       # noqa: E402
from .ingame.ways import Ways                                               # noqa: E402
from .ingame.zones import zones                                             # noqa: E402

LEAVES = ("gate board", "gate batten")
HEARTH = ("hearth skid", "hearth floor", "hearth side", "hearth lining", "hearth bed", "hearth embers", "hearth fire")      # a fixture's own box
STORE = 4                                                    # slots to a cubic metre of the hold
STACK = 2                                                    # blocks on top of one on her floor, as the game lets them stand (ShipMounts.MaxStack)


def solid(model, outline, outfit):
    moved = {n for m in model.motions.values() for n in (*m.rigid, *m.morph) if not n.startswith("capstan")}
    hard = [t for t in model.timbers.values() if t.kind not in SOFT and t.stage not in (13, 15, 16, 17) and not t.name.startswith(HEARTH) and t.name not in moved and not t.name.startswith(LEAVES)]
    low = [t for t in hard if t.kind not in ("mast", "spar")]
    g = Solid.around(np.min([t.mesh.V.min(0) for t in low], 0), np.max([t.mesh.V.max(0) for t in low], 0), np.floor(outline.lo[1] / Solid.V) * Solid.V - Solid.V / 2)
    outfit.fill(g, hard)
    return g


def doors(model, game):
    """The ways between the open air and the rooms below, as boxes."""
    C, out = model.C, []
    for h in C["hatches"]:
        if h["deck"] == "main" and h["name"] == "hatch":
            y = model.level(C["grid"]["levels"]["main"])
            out.append(([h["x"][0], y - 0.25, -h["wide"] / 2], [h["x"][1], y + 0.25, h["wide"] / 2]))
    for b in C["bulkheads"]:
        y = model.level(C["grid"]["levels"][b["deck"]])
        out += [([b["x"] - 0.25, y, a], [b["x"] + 0.25, y + high + 0.25, c]) for a, c, high in b["doors"]]
    for n in model.timbers:
        if "scuttle" in n and n.endswith("coaming"):
            lo, hi = model.box([n])
            out.append((lo - 0.25, hi + 0.25))
    lo, hi = model.box(["tiller"])                           # the helm port, where the tiller comes in
    out.append((lo - [0.25, 0.5, 0.5], [lo[0] + 2.0, hi[1] + 0.5, hi[2] + 0.5]))
    if "lookout" in C:
        names = model.named("lookout")
        lo, hi = model.box(names)
        out.append((lo - [0.13, 0.25, 1.0], hi + [0.13, 0.25, 1.0]))
    return out


def floor_places(model, found, origin, own):
    """{deck: [[i, k, n], ...]}: the whole blocks of her floors that cells.py's plan (`found`) shows as free, or that the game's own things stand on
    (`own`), and how many more are free on top of each, two at most."""
    out = {}
    for (deck, x, z), (y, side, other) in found.items():
        if (deck, x, z) in own or not side and not other:
            out.setdefault(deck, []).append([x - int(origin[0]), int(np.floor(z - 0.5 - origin[2] + 1e-6)), next((n for n in range(STACK) if in_the_way(model, x + 0.5, y + n + 1, z)), STACK)])
    return out


def hold_steps(found, decks):
    """Her decks with the hold's floor at each height it has, the longest stretch first: its ends lie higher, over the floor timbers' rise."""
    at = {x: y for (deck, x, _), (y, _, _) in found.items() if deck == "hold"}
    xs = sorted(at)
    runs = [list(r) for _, r in itertools.groupby(xs, at.get)]
    own = [{"code": "hold", "y": at[r[0]], **({"x0": r[0]} if r[0] != xs[0] else {}), **({"x1": r[-1] + 1} if r[-1] != xs[-1] else {})} for r in sorted(runs, key=len, reverse=True)]
    return own + [d for d in decks if d["code"] != "hold"]


def export(path, code, quick=False, mesh=True):
    model = Model(path)
    game = Game(model)
    game.outline = Outline(model.timbers.values())
    with open(path, "rb") as f:
        outfit = Outfit(model, pickle.load(f)[0])
    game.solid = solid(model, game.outline, outfit)
    for job in (moving.Helm, moving.Pump, moving.Anchor, moving.Gates, moving.Hatches, Guns, Versos):
        job(model, game)
    hearth = Hearth(model, game)
    Aloft(model, game)
    Rig(model, game)
    game.put(None, [n for n in model.timbers if n not in game.taken])
    shut = np.any([game.solid.box(*b) for b in doors(model, game)], 0)
    air = game.solid.reached(shut=shut)
    game.ways = Ways(model, game)
    game.ways.shape()
    data = {"code": code, **game.solid.keys(), "shapes": {"skin": f"ships:config/shipmeshes/{code}.json"}, **Hull(model, game).keys()}
    Fittings(game, data)
    found = floors(model.S, model.C)
    data["decks"] = hold_steps(found, data["decks"])
    hearth.things(data)
    data["panelPlaces"] = False                                                   # (along her side stand her ribs)
    data["floorPlaces"], data["floorEase"] = floor_places(model, found, data["grid"]["origin"], hearth.at()), [EDGE, LOW]
    dry = ~game.solid.reached(under=data["deckY"] - 0.25)
    inside = dry & ~game.solid.on[:, :dry.shape[1]]
    floor = game.solid.at([0, game.hold, 0])[1]
    lower = game.solid.at([0, next(d["y"] for d in data["decks"] if d["code"] == "lower"), 0])[1]
    room = inside[:, floor:lower].sum() * Solid.V ** 3
    game.fixture("storage", "hold", [0.0, game.hold, 0.0], slots=int(room) * STORE)
    V = np.vstack([t.mesh.V for t in model.timbers.values()])
    data.setdefault("keepClear", []).extend(game.keys.get("keepClear", []))
    data["gunPlaces"] = game.keys.get("gunPlaces", [])                          # (each heavy gun a gun block the player sets on its place)
    data.update(bounds=np.round([V.min(0), V.max(0)], 3).tolist(), fixtures=game.fixtures, movingParts=game.parts, sails=game.keys["sails"], paintZones=zones())
    game.pieces = outfit.split(game.pieces)
    data["outfit"] = outfit.keys(game)
    say = {"hold": round(float(inside.sum() * Solid.V ** 3)), "displaced": round(float(dry[:, :int(round(-game.solid.o[1] / Solid.V))].sum() * Solid.V ** 3)),
           "afloat": f"{sum(outfit.mass.values()):.0f} t"}
    if not mesh:
        return data, None, say
    drawn = Drawn(game, air, Coat(model, data), outfit, quick)
    worst = sorted(drawn.astray.items(), key=lambda x: -x[1][0])
    print("fibres off their timber's run, of", round(sum(a[1] for _, a in worst)), "m2:", ", ".join(f"{k} {a:.1f} m2 ({a / b:.1%})" for k, (a, b) in worst[:8]))
    if too_far(drawn.astray):
        raise SystemExit(f"the grain runs the wrong way: {too_far(drawn.astray)}")
    return data, drawn.file(), {**say, **drawn.count}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("ship", type=Path)
    a.add_argument("--code", default="nao")
    a.add_argument("--quick", action="store_true")
    a.add_argument("--data", action="store_true")
    a.add_argument("--assets", type=Path, default=ROOT / "assets/ships/config")
    a = a.parse_args()
    t0 = time.time()
    data, mesh, say = export(a.ship / "ship.pkl" if a.ship.is_dir() else a.ship, a.code, a.quick, not a.data)
    for kind, d in (("ships", data), ("shipmeshes", mesh)):
        if d is None:
            continue
        out = a.assets / kind / f"{a.code}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8", newline="\n")
        print(out, f"{out.stat().st_size / 1e6:.1f} MB")
    print(", ".join(f"{k} {v}" for k, v in say.items()), f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
