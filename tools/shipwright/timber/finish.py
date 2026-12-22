"""The colours she is built in (agreed 19 December 2026), for the viewer: the means of the game's textures, before light.

Pine tar outside, the beakhead's sides, the port lids and the gate too, the wales nearly black with it, thicker on the channels; a thin coat inside up to the main deck; bare oak above; bare larch
decks with dark seams. A paint is {c: the bare wood, out: on the side to the sea, low: inside below the main deck, all: tarred all round,
to: only the faces that look this way, z counted outward, seam: between boards}; what it leaves out is bare.
"""
from .render import colour

OAK, TIMBER, LARCH, SPAR = (128, 98, 70), (136, 103, 73), (195, 164, 133), (150, 126, 93)
PINE, THICK, BLACK, THIN, SEAM = (74, 52, 36), (54, 38, 27), (33, 21, 13), (104, 77, 54), (20, 16, 12)
HEMP, TARRED_HEMP = (195, 185, 154), (81, 75, 46)
OF = {"iron": (67, 57, 49), "leather": (116, 96, 89)}         # by its material
KINDS = {
    **{k: OAK for k in ("bulkhead", "hatch cover", "nest stave", "pump", "hearth box", "cask", "head")},
    **{k: SPAR for k in ("mast", "yard", "spar", "boomkin")}, "deck plank": LARCH, "nest floor": LARCH, "sail": HEMP, "iron": OF["iron"],
    **{k: LARCH for k in ("keel block", "shore", "ribband", "pole", "staging board", "ground way", "cradle")},
    "brick": (152, 131, 93), "earth": (100, 80, 58), "firewood": (71, 59, 54),
}
SKIN = {"plank", "garboard", "wale", "transom plank", "hawse piece", "fashion piece"}     # one side to the sea, one to a room
RIBS = {"floor", "half floor", "futtock", "top", "keelson", "step", "clamp", "ceiling", "transom", "wing transom", "stern timber", "breast hook", "limber"}
ROUND = {"keel": PINE, "stem": PINE, "post": PINE, "channel": THICK, "postario": THICK}
NAMED = ("rudder", "sternpost knee", "beakhead timber", "beakhead post")      # tarred all round, as ROUND
OPENED = {"port lid": (0, 1, 0), "gate": (1, 0, 0)}          # shown open: where their outer faces look then
STANDING = ("shroud", "stay", "ratline", "gammoning")
AS_SHOWN = {"ember", "charred"}                              # render.COLOURS


def paint(t, main):
    """The paint of timber `t`; `main` the main deck's height."""
    if t.material in OF:
        return {"c": OF[t.material]}
    if t.kind == "rope" or t.material == "hemp":
        return {"c": TARRED_HEMP if t.stage in (11, 13) and any(w in t.name for w in STANDING) else HEMP}
    if t.kind in AS_SHOWN:
        return {"c": tuple(round(255 * v) for v in colour(t))}
    if t.kind in ROUND or t.name in NAMED or t.name.startswith("gate step") or " channel bracket " in t.name:
        return {"c": TIMBER, "out": THICK if " channel bracket " in t.name else ROUND.get(t.kind, PINE), "all": 1}
    if t.kind in SKIN:
        return {"c": OAK, "out": BLACK if t.kind == "wale" else PINE, "low": THIN}
    if t.name.startswith("beakhead plank"):                  # as the hull beside it (the author, 20 December 2026); its rails and floor bare
        return {"c": OAK, "out": PINE}
    if t.name.startswith("beakhead beam"):                   # it comes through those planks
        return {"c": OAK, "out": PINE, "to": (0, 0, 1)}
    if t.kind in OPENED or t.name == "helm port lintel":     # the side to the sea when shut (the author, 20 December 2026)
        return {"c": OAK, "out": PINE, "to": OPENED.get(t.kind, (-1, 0, 0))}
    if t.kind in RIBS:
        return {"c": TIMBER, "low": THIN}
    if t.kind == "deck plank" and not t.name.startswith("beakhead") and t.mesh.V[:, 1].max() > main - 3:
        return {"c": LARCH, "seam": SEAM}
    return {"c": KINDS.get(t.kind, TIMBER)}


def paints(ship, names, main):
    """([a paint, its colours as #rrggbb, ...], the number of each timber's)."""
    table, of = [], []
    for n in names:
        p = {k: v if k in ("all", "to") else "#%02x%02x%02x" % tuple(v) for k, v in paint(ship.timbers[n], main).items()}
        if p not in table:
            table.append(p)
        of.append(table.index(p))
    return table, of
