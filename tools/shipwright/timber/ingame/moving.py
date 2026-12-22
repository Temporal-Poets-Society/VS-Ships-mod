"""What moves on her but the rig: one mechanic a class; each takes its timbers, shuts what the model shows open, and says how it moves."""
import numpy as np

from .model import about

UP = (0.0, 1.0, 0.0)
SIDES = (("starboard", 1), ("port", -1))


class Helm:
    """The rudder and the tiller about the pintles, the whipstaff about its rowle."""

    def __init__(self, model, game):
        m = model.motions["helm"]
        full = m.values[-1]
        staff = [n for n in m.rigid if n.startswith("whipstaff")]
        tiller = [n for n in m.rigid if n.startswith("tiller")]
        rudder = [n for n in m.rigid if n not in staff + tiller]
        at, axis, angle = model.axis("helm", "rudder", full)
        for code, names, inside in (("rudder", rudder, False), ("tiller", tiller, True)):
            game.part(code, names, axisPoint=at, axisDir=axis, source="rudder", angle=angle, interior=inside)
        at, axis, angle = model.axis("helm", "whipstaff rowle", full)
        game.part("whipstaff", staff, axisPoint=at, axisDir=axis, source="rudder", angle=angle, interior=True)
        lo, hi = model.box(["whipstaff"])
        floor = min(game.floors(at[0] - 0.8), key=lambda y: abs(y - at[1]))          # the deck the staff's rowle lies in
        game.fixture("helm", "helm", [lo[0] - 0.7, floor, 0.0], sel=[lo[0] - 0.15, floor + 0.1, -0.35, hi[0] + 0.15, hi[1], 0.35])
        lo, hi = model.box(["rudder"])
        game.keys["rudderBox"] = [*(lo - 0.05), *(hi + 0.05)]


class Pump:
    """The brake about its pin, the rod up and down; the water leaves by the dale's end."""

    def __init__(self, model, game):
        m = model.motions["pump"]
        at, axis, angle = model.axis("pump", "pump brake", m.values[-1])
        brake = [n for n in m.rigid if n.startswith("pump brake")]
        rod = [n for n in m.rigid if n not in brake]
        game.part("pump-brake", brake, axisPoint=at, axisDir=axis, source="pump:pump", angle=angle)
        lift = m.rigid["pump rod"][-1][1]
        game.part("pump-rod", rod, kind="slide", axisPoint=m.pivot["pump rod"], axisDir=UP, distance=lift, source="pump:pump")
        lo, hi = model.box(model.named("pump tube", "pump post"))
        lo2, hi2 = model.box(brake)
        floor = max(y for y in game.floors(hi[0]) if y < hi[1])
        dale = model.box(model.named("dale"))
        side = 1.0                                           # it runs out on either side; the game pours at one
        end = dale[1][2]
        game.fixture("pump", "pump", [(lo[0] + hi[0]) / 2, floor, (lo[2] + hi[2]) / 2], sel=[lo2[0], floor, lo[2] - 0.1, hi[0], hi2[1], hi[2] + 0.1],
                     spout=[(dale[0][0] + dale[1][0]) / 2, (dale[0][1] + dale[1][1]) / 2, end + side * 0.05], spoutDir=[0.0, -0.2588, side * 0.9659])


class Anchor:
    """The starboard anchor goes down clear of her side, its cable's end after it, while the capstan turns."""

    DOWN, TURNS = 8.5, 720.0

    def __init__(self, model, game):
        m = model.motions["anchor"]
        stays = [n for n in m.rigid if n.startswith(("cat block", "anchor lashing"))]
        turns = [n for n in m.rigid if n.startswith("capstan")]
        anchor = [n for n in m.rigid if n not in stays + turns]
        game.part("anchor", anchor, kind="slide", axisPoint=[0.0, 0.0, 0.0], axisDir=self._clear(model, game, anchor), distance=self.DOWN, source="anchor")
        for n in m.morph:
            if n.startswith("cable end"):
                P = model.timbers[n].mesh.V.reshape(-1, 6, 3).mean(1)
                ring = model.box([a for a in anchor if a.startswith("anchor ring")])
                P = P if np.linalg.norm(P[-1] - np.mean(ring, 0)) < np.linalg.norm(P[0] - np.mean(ring, 0)) else P[::-1]
                game.part("anchorcable", [n], kind="follow", follow="anchor", anchor=P[0], tip=P[-1])
        lo, hi = model.box(["capstan"])
        top = model.box(turns)[1][1]
        c = (lo + hi) / 2
        game.part("capstan", turns, axisPoint=c, axisDir=UP, source="anchor", angle=self.TURNS)
        floor = max(y for y in game.floors(c[0]) if y < hi[1] - 0.1)
        game.fixture("anchor", "capstan", [c[0], floor, c[2]], sel=[lo[0] - 0.2, floor, lo[2] - 0.2, hi[0] + 0.2, top, hi[2] + 0.2])

    def _clear(self, model, game, names):
        """The steepest way down on which it goes into nothing that it does not touch where it hangs."""
        V = np.vstack([model.timbers[n].mesh.V for n in names])
        V = np.unique(np.round(V / 0.1), axis=0) * 0.1
        side = np.sign(V[:, 2].mean())
        hull = game.solid
        at_rest = hull.hits(V)
        for out in np.arange(0.0, 0.5, 0.02):
            d = np.array([0.0, -np.sqrt(1 - out * out), side * out])
            if all(not (hull.hits(V + s * d) & ~at_rest).any() for s in np.arange(0.25, self.DOWN, 0.2)):
                break
        return d


class Gates:
    """The leaves in her sides, hung on their after posts, that swing inboard; ladders down the sides under them."""

    def __init__(self, model, game):
        for side, sg in SIDES:
            leaf = model.named("gate board", "gate batten", side=side)
            lo, hi = model.box(leaf)
            posts = model.box(model.named("gate post", side=side))
            hinge = np.array([lo[0], lo[1], hi[2] if sg > 0 else lo[2]])
            shut = about(hinge, UP, -90.0 * sg)
            code = f"gate-{side}"
            game.part(code, leaf, shut, axisPoint=hinge, axisDir=UP, source=f"open:{code}", angle=88.0 * sg)
            out = sorted([hinge[2], hinge[2] + sg * (hi[0] - lo[0])])
            x0, x1 = lo[0], lo[0] + hi[2] - lo[2]
            floor = max(y for y in game.floors(x0) if y < hi[1] - 0.5)
            mid = [(x0 + x1) / 2, floor, sum(out) / 2]
            game.fixture("gate", code, mid, sel=[x0, floor, mid[2] - 0.25, x1, hi[1], mid[2] + 0.25], box=[mid[0] - 0.5, floor, mid[2] - 0.2, mid[0] + 0.5, hi[1], mid[2] + 0.2], normal="z")
            steps = model.box(model.named("gate step", side=side))
            face = max(abs(steps[0][2]), abs(steps[1][2]), abs(posts[0][2]), abs(posts[1][2]))
            z = sg * (face + 0.12)
            game.ladder(f"sideladder-{side}", "rope", [mid[0], steps[0][1] - 0.6, z], [mid[0], floor - 0.2, z - sg * 0.05], [mid[0], steps[0][1] - 1.0, z + sg * 0.75],
                        [mid[0], floor, mid[2] - sg * 0.6], outside=True, gate=code)
            game.board.append([mid[0], floor, mid[2] - sg * 0.6])


class Hatches:
    """Two covers to a hatch: each turns over its outer edge and lies down beside the opening."""

    OVER = 176.0

    def __init__(self, model, game):
        for name, opened in (("main", False), ("lower", True)):
            code = f"hatch-{name}"
            covers = [model.named(f"{name} hatch cover {k} ") for k in (1, 2)]
            one, two = (model.box(c) for c in covers)
            put = np.array([one[1][0], one[0][1], one[0][2]]) - two[0]         # a cover that lies beside its hatch goes back on it
            whole = np.array([one[0], [one[1][0] + two[1][0] - two[0][0], one[1][1], one[1][2]]])
            hatch = next(h for h in model.C["hatches"] if h["deck"] == name and h["name"] == "hatch")
            inside = name != "main"
            for k, (names, x, turn) in enumerate(((covers[0], whole[0][0], self.OVER), (covers[1], whole[1][0], -self.OVER))):
                game.part(f"{code}-{'af'[k]}", names, (np.eye(3), put) if k else None, axisPoint=[x, whole[1][1], 0.0], axisDir=[0.0, 0.0, 1.0],
                          source=f"open:{code}", angle=turn, interior=inside)
            x0, x1 = hatch["x"]
            half = hatch["wide"] / 2
            mid = [(x0 + x1) / 2, whole[1][1], 0.0]
            game.fixture("hatch", code, mid, sel=[whole[0][0], whole[0][1] - 0.1, whole[0][2], whole[1][0], whole[1][1] + 0.05, whole[1][2]],
                         box=[x0, whole[0][1] - 0.05, -half, x1, whole[1][1] + 0.02, half],         # (a cover flush with its coaming ends on a voxel's middle)
                         unseals="hold" if inside else "lowerdeck", startOpen=opened)
