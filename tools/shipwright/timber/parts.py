"""Timbers and the joints between them: what a stage adds to the ship."""
import numpy as np

from . import mesh as M

CHISEL = 1 / 16                                          # the game's chisel step: her small parts are whole steps thick

JOINT_KINDS = {
    "butt": "end grain against end grain or a face, square",
    "scarf": "two ends tapered over each other on a long plane",
    "rabbet": "a plank's edge in a groove cut for it in the backbone, or a cover's in its coaming",
    "notch": "one timber let down over another (a cog)",
    "lap": "faces fastened side by side",
    "fay": "a face bedded on another's face and fastened",
    "seam": "two planks edge to edge, caulked",
    "knee": "a knee's arm fastened to the timber it braces",
    "tenon": "a tenon in its mortise",
    "wedged": "a spar in its partners or step, with room for the wedges",
    "hinge": "the rudder on its pintles: a gap by design",
    "lashed": "a yard against its mast, or a rope round a timber: a gap by design",
}


class Timber:
    def __init__(self, name, kind, stage, mesh, grain, group=None, material="oak"):
        self.name, self.kind, self.stage, self.mesh = name, kind, stage, mesh
        self.grain = np.asarray(grain, float) / max(np.linalg.norm(grain), 1e-12)
        self.group = group or kind
        self.material = material


class Ship:
    def __init__(self):
        self.timbers = {}
        self.joints = {}
        self.helm = None                                 # the rudder's axis and what turns on it (steering.py)
        self.moving, self.motions, self.sailing = [], [], None   # what records its motions once she is placed (motions.py); they; performance.py's report
        self.dropped = []                                # timbers left out because their mesh does not close

    def add(self, t):
        assert t.name not in self.timbers, t.name
        if len(t.mesh.F) == 0:
            return None
        self.timbers[t.name] = t
        return t

    def join(self, a, b, kind, gap=0.0, note="", pins=()):
        """`pins`: what is driven through both, [(what, from, to, thickness)], as data: it fills its own holes, so no mesh shows it."""
        if a not in self.timbers or b not in self.timbers or a == b:
            return
        assert kind in JOINT_KINDS, kind
        key = tuple(sorted((a, b)))
        old = self.joints.get(key)
        if old is None or (old["kind"] in ("lap", "fay") and kind not in ("lap", "fay")):
            self.joints[key] = {"a": key[0], "b": key[1], "kind": kind, "gap": gap, "note": note}
            if len(pins):
                self.joints[key]["pins"] = [(n, np.asarray(p, float), np.asarray(q, float), d) for n, p, q, d in pins]

    def place(self, offset):
        """Move every timber from the model's own frame onto the game's grid (the design's grid.offset)."""
        o = np.asarray(offset, float)
        for t in self.timbers.values():
            t.mesh.V = t.mesh.V + o
        for j in self.joints.values():
            if "pins" in j:
                j["pins"] = [(n, p + o, q + o, d) for n, p, q, d in j["pins"]]
        self.offset = o
        if self.helm:
            self.helm.update({k: (np.asarray(self.helm[k]) + o).tolist() for k in ("at", "tip")})
        self.motions, self.moving = [f(self) for f in self.moving], []

    def by_stage(self, upto):
        return [t for t in self.timbers.values() if t.stage <= upto]


def settle(ship, new):
    """Take off the joints of the named timbers that do not touch: they were declared with all that is near."""
    from . import check
    new = {n for n in new if n in ship.timbers}
    about = new | {n for k in ship.joints for n in k if new & set(k)}
    for j in check.run(ship, sorted(about))["joints"]["openList"]:
        if j["a"] in new or j["b"] in new:
            ship.joints.pop(tuple(sorted((j["a"], j["b"]))), None)


def settle_between(ship, these, those):
    """Take off the joints between any of `these` and any of `those` that do not touch: declared by what their heights reach."""
    from . import check
    these, those = {n for n in these if n in ship.timbers}, {n for n in those if n in ship.timbers}
    pairs = [k for k in ship.joints if (k[0] in these and k[1] in those) or (k[1] in these and k[0] in those)]
    for j in check.run(ship, sorted({n for k in pairs for n in k}))["joints"]["openList"]:
        k = tuple(sorted((j["a"], j["b"])))
        if k in pairs:
            ship.joints.pop(k, None)


WATER = 0.15, 2 * CHISEL, CHISEL                          # a step's water hole: from its end, its breadth and height


def underside(half, y, foot=None):
    """The underside, (z, y), of a step `half` long each way across a deck, from its middle out: a hole near its end lets the water by.
    `foot`: (how long its end is that goes down through the deck, how deep), the hole beside that."""
    end, wide, high = WATER
    end, deep = foot or (end, 0.0)
    return [(half - end - wide, y), (half - end - wide, y + high), (half - end, y + high), (half - end, y - deep), (half, y - deep)]


def step(add, name, x, y, size, foot=None):
    """A step lying across a deck at height y, its middle at x: `size` along her, across and high. Gives its height."""
    a, b, h = size
    low = underside(b / 2, y, foot)
    face = [(-z, v) for z, v in low[::-1]] + low + [(b / 2, y + h), (-b / 2, y + h)]
    m = M.loft([np.array([[e, v, z] for z, v in face]) for e in (x - a / 2, x + a / 2)])
    add(name, m if m.volume() > 0 else m.flipped(), (0, 0, 1))
    return h


def near(ship, name, kinds, gap=0.01):
    """The timbers of some kinds whose boxes reach within `gap` of a timber's, and share some breadth with it."""
    p = ship.timbers[name].mesh.bounds
    for n, t in list(ship.timbers.items()):
        q = t.mesh.bounds
        if n != name and t.kind in kinds and (np.minimum(p[1], q[1]) - np.maximum(p[0], q[0]) > -gap).all():
            yield n, t


def stand(ship, name, y, kind, note):
    """Join a timber to what it stands on: the decks' boards and framing whose top is at y under it."""
    p = ship.timbers[name].mesh
    p = p.V[p.V[:, 1] < y + 1e-6][:, [0, 2]]
    (x0, z0), (x1, z1) = p.min(0) + 0.005, p.max(0) - 0.005
    P = np.array([(x, z) for x in np.linspace(x0, x1, 5) for z in np.linspace(z0, z1, max(9, int((z1 - z0) / 0.12) + 2))])
    for n, t in list(ship.timbers.items()):
        q = t.mesh.bounds
        if t.kind not in ("deck plank", "nest floor", "coaming", "rail") or n == name or abs(q[1, 1] - y) > 1e-6 or \
                q[1, 0] < x0 or q[0, 0] > x1 or q[1, 2] < z0 or q[0, 2] > z1:
            continue
        T = t.mesh.V[t.mesh.F]
        T = T[(np.abs(T[:, :, 1] - y) < 1e-6).all(1)][:, :, [0, 2]]                    # its top's triangles
        s = [np.cross(b - a, P[:, None] - a) for a, b in ((T[:, i], T[:, (i + 1) % 3]) for i in range(3))]
        if (np.all([k > 0 for k in s], 0) | np.all([k < 0 for k in s], 0)).any():
            ship.join(name, n, kind, note=note)
