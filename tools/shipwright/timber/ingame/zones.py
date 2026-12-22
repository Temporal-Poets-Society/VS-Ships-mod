"""What of her inside is painted as one: each room's walls, its timbers and its ceiling, and the waist's bulwarks.

As on the caravel planks and ribs are zones of their own. Outside, decks and the open castles have none. As built a zone shows coat.py's colours.
"""
from .coat import ALSO, OPEN, SKIN

ROOMS = (("hold", "Hold"), ("lowerdeck", "Lower deck"), ("steerage", "Steerage"), ("halfdeck", "Half deck, before the steerage"), ("forecastle", "Room under the forecastle"))
OVER = {"hold": "lower", "lowerdeck": "main", "steerage": "quarterdeck", "halfdeck": "quarterdeck", "forecastle": "forecastle"}     # the deck a room has overhead
COATED = {"hold", "lowerdeck"}
WALLS = {*SKIN, "bulkhead", "gate", "port lid"}
TIMBERS = {"floor", "half floor", "futtock", "top", "keelson", "step", "clamp", "ceiling", "transom", "wing transom", "stern timber", "knee", "port frame"}
OVERHEAD = {"beam", "partner"}
NOT = ("beakhead", "gate step", "boomkin")
SIDED = {"gate", "port lid", "port frame"}                  # seen from outside as well


def zones():
    """The ship file's paintZones."""
    out = []
    for code, name in ROOMS:
        thin = code in COATED
        out += [{"code": f"{code}-walls", "name": f"{name}: the planking inside and the bulkheads", "kind": "panel", "default": "thincoat" if thin else "oak"},
                {"code": f"{code}-timbers", "name": f"{name}: ribs and knees", "kind": "moulding", "default": "thincoat" if thin else "timber"},
                {"code": f"{code}-ceiling", "name": f"{name}: the deck overhead and its beams", "kind": "ceiling", "default": "deck"}]
    return out + [{"code": "waist-bulwarks", "name": "Waist: the bulwarks inside", "kind": "panel", "default": "oak"},
                  {"code": "waist-frames", "name": "Waist: the ribs inside the bulwarks", "kind": "moulding", "default": "timber"}]


class Zones:
    def __init__(self, coat):
        self.coat = coat
        self.at = {z["code"]: k for k, z in enumerate(zones())}

    def of(self, name, kind, c, n):
        """The number of the zone that a face of the timber `name` is in, or -1."""
        if name in ALSO or name.startswith(NOT) or self.coat.seaward(name, kind, c, n) or "channel" in name or kind in SKIN and self.coat.side(kind, c, n) != 1 or kind in SIDED and n[2] * c[2] >= -0.3 * abs(c[2]):
            return -1
        part = "walls" if kind in WALLS else "timbers" if kind in TIMBERS else "ceiling" if kind in OVERHEAD or kind == "deck plank" and n[1] < -0.5 else None
        room = part and self.coat.room(c, n)
        if room == OPEN:
            part = {"walls": "bulwarks", "timbers": "frames"}.get(part)
        elif part == "ceiling" and room and not name.startswith(OVER[room]):      # the riser of a step in the deck one stands on
            return -1
        return self.at[f"{room}-{part}"] if room and part else -1

    @staticmethod
    def ranges(of):
        """[start, end, zone, ...] of the zones of a group's quads."""
        out = []
        for k, z in enumerate(of):
            if z >= 0 and out and out[-2:] == [k, z]:
                out[-2] = k + 1
            elif z >= 0:
                out += [k, k + 1, z]
        return out
