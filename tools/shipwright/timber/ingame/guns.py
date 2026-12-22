"""Her guns as the game works them: the heavy ones behind the ports, run in behind the shut lid until they are laid, and the versos on the rails.

A heavy gun slides in and out, trains about the side's inside and is laid up and down about her wheels' axle, bed and all. Her ropes are parts of
their own, from what holds them in the side to the gun.
"""
import numpy as np

from .model import about
from .moving import SIDES, UP
from .ropes import Thin, paths

BEHIND = 0.43                                                # m from a gun's tail to the gunner
QUOIN = 0.04                                                 # m the quoin is drawn out for a degree


class Guns:
    def __init__(self, model, game):
        self.model, self.game, self.P, self.thin = model, game, model.C["guns"], Thin()
        ports = model.C["ports"]
        self.y = [model.level(y) for y in ports["y"]]
        for k, place in enumerate(self.P["places"], 1):
            for side, sg in SIDES:
                self._gun(k, side, sg, place, ports["wide"] / 2)

    def _gun(self, k, side, sg, place, half):
        model, game, P = self.model, self.game, self.P
        name, code = f"gun {k} {side}", f"gun-{side}-{k}"
        own = {n[len(name) + 1:]: n for n in model.timbers if n.startswith(name + " ")}
        game.taken.update(own.pop(w) for w in [w for w in own if w.endswith("sheave")])           # inside their blocks
        x, y, z = place["muzzle"]
        y = model.level(y)
        floor = max(f for f in game.floors(x) if f < y)
        at = lambda u, h: np.array([x, h, sg * (z - u)])     # u from her muzzle inboard
        out, across = np.array([0.0, 0.0, sg]), np.array([-float(sg), 0.0, 0.0])
        pivot, axle = at(P["pivot"], floor), at(P["axle"], floor + P["wheel"][0])
        # what turns and slides, each on the one before it
        game.part(f"{code}-train", axisPoint=pivot, axisDir=[0.0, float(sg), 0.0], source=f"train:{code}", angle=1.0)
        game.part(code, [own["chock"]], kind="slide", axisPoint=axle, axisDir=-out, distance=P["recoil"], source=f"fire:{code}", parent=f"{code}-train")
        wheels = [own["wheel fore"], own["wheel aft"]]
        ropes = {n: paths(model.timbers[own[n]].mesh) for n in ("breeching", "tackle fore", "tackle aft")}
        still = [n for w, n in own.items() if w.startswith(("ring", "lid cleat")) or w.startswith("tackle") and " block 2" in w]
        lid = [own["lid ring"], own["lid rope"]]
        tilts = [n for w, n in own.items() if n not in wheels + still + lid and w not in (*ropes, "chock", "quoin")]
        game.part(f"{code}-barrel", tilts, axisPoint=axle, axisDir=across, source=f"elevate:{code}", angle=1.0, parent=code)
        turn = 22.5 * round(P["recoil"] / (P["wheel"][0] * np.radians(22.5)))          # whole sides of the wheel in the whole run, as the model has it
        game.part(f"{code}-wheels", wheels, axisPoint=axle, axisDir=across, source=f"fire:{code}", angle=turn, parent=code)
        game.part(f"{code}-quoin", [own["quoin"]], kind="slide", axisPoint=axle, axisDir=-0.981 * out - [0, 0.196, 0], distance=QUOIN, source=f"elevate:{code}", parent=code)
        game.put(None, still)
        self._breeching(code, model.timbers[own["breeching"]], ropes["breeching"], lambda q: z - sg * q[:, 2])
        for tag in ("fore", "aft"):
            t = model.timbers[own[f"tackle {tag}"]]
            run = max(ropes[f"tackle {tag}"], key=lambda r: len(r[1]))[1]
            ends = run[[0, -1]] if abs(run[0][2]) > abs(run[-1][2]) else run[[-1, 0]]
            self._stretch(f"{code}-tackle-{tag}", code, t, ends, [self.thin(t.mesh)])
        self._lid(k, side, sg, code, lid)
        # what the game asks of a gun
        box, bed = model.box(tilts + wheels), P["bed"]["half"] + 0.05
        tail = at(P["bed"]["x"][1], floor)
        frame = model.box([n for n in model.named(f"gun port {k} post", f"gun port {k} sill") if n.endswith(side)])
        inner, outer = sorted((abs(frame[0][2]), abs(frame[1][2])))
        box[0 if sg > 0 else 1][2] = tail[2]
        box[1 if sg > 0 else 0][2] = sg * inner
        game.fixture("gun", code, at(P["bed"]["x"][1] - 1.0, floor), 90.0 if sg < 0 else 270.0,
                     sel=[x - 0.5, floor, box[0][2] - 0.05, x + 0.5, y + 0.25, box[1][2] + 0.05], box=[x - bed, floor, box[0][2], x + bed, y + 0.15, box[1][2]],
                     muzzle=at(0, y), out=out, elevation=1.0, material="iron", bore=P["bore"], shot=4.1, trunnion=axle, pivot=pivot,
                     seat=tail - BEHIND * out, trainLimits=[float(v) for v in place["train"]], elevationLimits=[float(v) for v in P["elevation"]],
                     trainRate=10.0, elevationRate=6.0, port=[x - half, self.y[0], x + half, self.y[1]], wall=[inner, inner, outer, outer], lid=f"{code}-lid", housed=P["recoil"])
        game.keys.setdefault("gunPlaces", []).append({"id": code, "gun": code, "cells": []})

    def _stretch(self, code, gun, t, ends, meshes, **keys):
        """A rope from what stays to the gun's bed."""
        self.game.part(code, kind="follow", follow=f"{gun}-barrel", anchor=ends[0], tip=ends[1], **keys)
        for m in meshes:
            self.game.put(f"part:{code}", t.name, mesh=m)

    def _breeching(self, code, t, ropes, inboard):
        """Round the tail it goes with the gun. From there to each ring it lies slack on the deck while she is run out, and is taut when she is in."""
        _, P, r, _ = max(ropes, key=lambda q: len(q[1]))
        tail = np.nonzero(inboard(P) > self.P["bed"]["x"][1] - 0.13)[0]
        a, b = tail[0], tail[-1]
        self.game.put(f"part:{code}-barrel", t.name, mesh=self.thin.drawn(P[a:b + 1], r))
        loops = [(Q.mean(0), self.thin.drawn(Q, s, closed)) for _, Q, s, closed in ropes if Q is not P]
        for tag, run in (("a", P[:a + 1]), ("b", P[b:][::-1])):
            near = min(loops, key=lambda q: np.linalg.norm(q[0] - run[0]))[1]
            ends = run[[0, -1]]
            self._stretch(f"{code}-breeching-{tag}", code, t, ends, [Thin(0.02).drawn(run, r)], shown=f"runout:{code}")
            self._stretch(f"{code}-breeching-{tag}-taut", code, t, ends, [self.thin.drawn(ends, r)], shown=f"runin:{code}")
            self.game.put(None, t.name, mesh=near)

    def _lid(self, k, side, sg, code, rope):
        """Hung from the port's upper edge; drawn shut, it lies on her side, which leans. Its rope goes over the rail to its cleat."""
        model, game = self.model, self.game
        names = [n for n in model.named(f"gun port {k} lid") if n.endswith(side)] + rope[:1]
        V = model.timbers[f"gun port {k} lid {side}"].mesh.V
        near = V[np.argsort(V[:, 2] * sg)[:4]]
        hinge = near[np.argsort(near[:, 1])[:2]].mean(0)     # the upper edge's lower corner, against the planking
        far = V[np.argsort(-V[:, 2] * sg)[:4]]
        tip = far[np.argsort(far[:, 1])[:2]].mean(0)
        up = np.arctan2(tip[1] - hinge[1], (tip[2] - hinge[2]) * sg)
        reach = np.linalg.norm((tip - hinge)[1:])
        side_at = lambda y: game.outline.half(hinge[0], y)
        lean = max(np.arctan2(side_at(hinge[1] - s) - abs(hinge[2]), s) for s in np.linspace(0.15, reach, 8))
        fall = np.degrees(up + np.pi / 2 - lean) - 1.0       # from where it stands open down to the side
        R, t = carry = about(hinge, (1.0, 0.0, 0.0), sg * fall)
        game.part(f"{code}-lid", names, carry, axisPoint=hinge, axisDir=[1.0, 0.0, 0.0], source=f"open:{code}", angle=-sg * fall)
        rope = model.timbers[rope[1]]
        (_, P, r, _), *turns = sorted(paths(rope.mesh), key=lambda q: -len(q[1]))
        P = P if abs(P[0][2]) > abs(P[-1][2]) else P[::-1]
        rail = int(np.argmax(P[:, 1] > P[:, 1].max() - 0.02))          # where it comes over the rail
        ends = np.array([P[rail], R @ P[0] + t])
        game.part(f"{code}-lidrope", kind="follow", follow=f"{code}-lid", anchor=ends[0], tip=ends[1])
        game.put(f"part:{code}-lidrope", rope.name, mesh=self.thin.drawn(ends, r))
        for Q, s, closed in [(P[rail:], r, False), *((Q, s, c) for _, Q, s, c in turns)]:
            if np.abs(Q[:, 2]).mean() < abs(P[0][2]) - 0.15:
                game.put(None, rope.name, mesh=self.thin.drawn(Q, s, closed))


class Versos:
    """Swivel guns: the fork turns in the rail, what lies in it is laid up and down on its trunnions."""

    STAND = 1.25                                             # m from the trunnions inboard to the gunner

    def __init__(self, model, game):
        P = model.C["versos"]
        for k, _ in enumerate(P["x"], 1):
            for side, sg in SIDES:
                code, fork = f"verso-{side}-{k}", f"verso {k} fork {side}"
                gun = [n for n in model.named(f"verso {k} ", side=side) if n != fork]
                lo, hi = model.box([f"verso {k} barrel {side}"])
                y = (lo[1] + hi[1]) / 2
                breech, muzzle = (lo[2], hi[2]) if sg > 0 else (hi[2], lo[2])
                pin = np.array([(lo[0] + hi[0]) / 2, y, breech + sg * P["back"]])
                tail = model.box(gun)[0 if sg > 0 else 1][2]
                foot = pin - [0, P["high"], 0]
                out = [0.0, 0.0, float(sg)]
                game.part(f"{code}-train", [fork], axisPoint=foot, axisDir=[0.0, float(sg), 0.0], source=f"train:{code}", angle=1.0)
                game.part(f"{code}-barrel", gun, axisPoint=pin, axisDir=[-float(sg), 0.0, 0.0], source=f"elevate:{code}", angle=1.0, parent=f"{code}-train")
                stand = pin - sg * self.STAND * np.array([0, 0, 1.0])
                floor = max(f for f in game.floors(pin[0]) if f < y)
                ends = sorted((tail, muzzle))
                game.fixture("gun", code, foot, 90.0 if sg < 0 else 270.0, kind="swivel", out=out, pivot=foot, trunnion=pin, muzzle=[pin[0], y, muzzle],
                             tail=abs(tail - pin[2]), seat=[stand[0], floor, stand[2]], sel=[pin[0] - 0.15, foot[1] - 0.1, ends[0], pin[0] + 0.15, y + 0.15, ends[1]],
                             trainLimits=[float(v) for v in P["train"]], elevationLimits=[float(v) for v in P["elevation"]], bore=P["bore"], material="iron")
