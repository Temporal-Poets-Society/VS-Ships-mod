"""What a ship's site needs in the game: python tools/shipwright/timber/building.py <ship.pkl or its folder> [--code nao] [--assets <folder>]

Writes config/shipbuilding/<code>.json (steps, timbers in order, caulked blocks) and <code>.bin (what is drawn and walked on) beside the files
of timber/game.py, whose ships/<code>.json it reads for her decks.
"""
import argparse
import json
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT / "tools"))
    __package__ = "shipwright.timber"

from .ingame.coat import Coat                                            # noqa: E402
from .ingame.model import Model                                       # noqa: E402
from .ingame.site import Site                                            # noqa: E402


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("ship", type=Path)
    a.add_argument("--code", default="nao")
    a.add_argument("--assets", type=Path, default=ROOT / "assets/ships/config")
    a = a.parse_args()
    t0, path = time.time(), a.ship / "ship.pkl" if a.ship.is_dir() else a.ship
    model = Model(path)
    with open(path, "rb") as f:
        raw = pickle.load(f)[0]
    ship = json.loads((a.assets / "ships" / f"{a.code}.json").read_text(encoding="utf-8"))
    site = Site(model, raw, Coat(model, ship), ship)
    out = a.assets / "shipbuilding"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.code}.json").write_text(json.dumps(site.data(a.code), separators=(",", ":")), encoding="utf-8", newline="\n")
    (out / f"{a.code}.bin").write_bytes(site.blob())
    print(f"{len(site.steps)} steps, {len(site.rows)} timbers on the slip, {len(site.quads)} faces, {', '.join(f'{len(p)} blocks of {s}' for s, p in site.patches.items())}; "
          + ", ".join(f"{p.name} {p.stat().st_size / 1e6:.1f} MB" for p in (out / f"{a.code}.json", out / f"{a.code}.bin")) + f"; {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
