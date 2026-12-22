"""What each kind of timber is drawn with: the game's textures, under the coats of coat.py (their overlays by tar.py)."""

OAK = [f"game:block/wood/planks/oak{i}" for i in (1, 2, 3, 4)]
TEXTURES = {
    "planks": [f"game:block/wood/planks/birch{i}" for i in (1, 2, 3, 4)],
    "deck": [f"game:block/wood/planks/larch{i}" for i in (1, 2, 3, 4)],
    "boards": OAK,
    "tarred": [t + "++3~ships:block/tar" for t in OAK],
    "timber": ["game:block/wood/debarked/oak"],
    "caulked deck": [f"game:block/wood/planks/larch{i}++0~ships:block/caulk" for i in (1, 2, 3, 4)],
    **{name + wood: [t + f"++3~ships:block/{over}" for t in on] for name, over in (("pine tar", "tar-pine"), ("thick tar", "tar-thick"), ("thin coat", "tar-thin"))
       for wood, on in (("", OAK), (" timber", ["game:block/wood/debarked/oak"]))},
    "spar": ["game:block/wood/debarked/birch"],
    "hemp": ["game:block/linen"],
    "tarred hemp": ["game:block/cloth/reedrope"],
    "sail": ["game:block/linen"],
    "iron": ["game:block/metal/tarnished/iron"],
    "leather": ["game:block/wood/debarked/walnut"],
    "bronze": ["game:block/metal/plate/tinbronze"],
    "black": ["game:block/black"],
    "brick": ["game:block/clay/refractory/tier1/bricks"],
    "earth": ["game:block/soil/fertlow"],
    "firewood": ["game:block/wood/firewood/bark"],
}
KINDS = {
    "plank": "planks", "garboard": "planks", "transom plank": "planks", "head": "boards", "wale": "tarred", "channel": "timber",
    "deck plank": "deck", "nest floor": "deck", "bulkhead": "boards", "gate": "boards", "port lid": "boards", "hatch cover": "boards",
    "nest stave": "boards", "pump": "boards", "sail": "sail", "mast": "spar", "yard": "spar", "spar": "spar", "boomkin": "spar", "rope": "hemp",
    "iron": "iron", "rail": "timber", "hearth box": "boards", "brick": "brick", "earth": "earth", "firewood": "firewood", "cask": "boards",
}
BOARDS = {"planks": 3, "deck": 3, "boards": 3, "tarred": 3}  # boards side by side in one texture
PLAIN = {"sail", "iron", "bronze", "black", "brick", "earth"}  # no fibres that follow a timber's bend
RIGGING = ("shroud", "stay", "ratline", "gammoning")         # tarred: what stands


def material(t):
    if t.material in ("iron", "leather"):
        return t.material
    if t.kind == "rope" or t.material == "hemp":
        return "tarred hemp" if t.stage in (11, 13) and any(w in t.name for w in RIGGING) else "hemp"
    return KINDS.get(t.kind, "timber")
