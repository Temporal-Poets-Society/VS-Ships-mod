"""The tar overlays of coat.py: python tools/shipwright/timber/ingame/tar.py <the game's assets folder>

Each is the caravel's tar.png, its streaks kept, made so light that oak under it comes out at the agreed mean colour.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SHIPS = Path(__file__).resolve().parents[4] / "assets/ships/textures/block"
OVER = {"tar-pine": (74, 52, 36), "tar-thick": (54, 38, 27), "tar-thin": (104, 77, 54)}     # agreed 19 December 2026, before light


def picture(path):
    return np.asarray(Image.open(path).convert("RGB"), float)


def main(game):
    wood = Path(game) / "survival/textures/block/wood"
    under = [picture(wood / f) for f in ("planks/oak1.png", "planks/oak2.png", "planks/oak3.png", "planks/oak4.png")]
    streaks = picture(SHIPS / "tar.png")
    streaks /= streaks.mean((0, 1))
    for name, colour in OVER.items():
        means = np.mean([(u * streaks).mean((0, 1)) for u in under], 0)
        out = np.clip(streaks * np.array(colour) / means * 255, 0, 255).round().astype(np.uint8)
        Image.fromarray(out).convert("RGBA").save(SHIPS / f"{name}.png", optimize=True)
        print(name, [np.round((u * out / 255).mean((0, 1))).astype(int).tolist() for u in (under[0], picture(wood / "debarked/oak.png"))], "on planks, on timber")


if __name__ == "__main__":
    main(sys.argv[1])
