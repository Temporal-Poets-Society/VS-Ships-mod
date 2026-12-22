"""Her yards, sails and the ropes that work them.

Each yard turns as the model's wind motion turns it. A rope is cut where what holds it changes: a stretch that stays still is the
ship's, one that goes with a yard or a sail is that one's, and a stretch between two of them is a rope of its own from one to the other.
"""
import numpy as np

from .. import gear, mesh as M
from ..furled import ROPE, rolled
from .ropes import Thin, merged, paths, rings

CODES = {"main": "main-course", "main topsail": "main-topsail", "fore": "fore-course", "fore topsail": "fore-topsail",
         "spritsail": "fore-spritsail", "mizzen": "mizzen-lateen"}
WINDS = (90.0, -90.0, 120.0)                                 # degrees off the bow at which the model's poses are compared
NEAR = 0.8                                                   # m: a rope's turns there and back between two holds this near each other are one part
SAG = 0.4                                                    # m: a rope that bends less than this runs straight from one hold to the next
AT = 0.9                                                     # m: a rope this near a yard or a sail's cloth is made fast there
BY = 2.5                                                     # m: one that goes with a sail's canvas, but further than this from any yard, hangs from the sail
STITCH = (0.3, 0.08, 4, 0.012)                               # m: from one stitch of a bonnet's lacing to the next, its reach on either cloth; the sides of the model's line; its radius
LACED = 0.05                                                # m: the bonnet's edge this near the sail's is laced to it
STILL = "still"


class Rig:
    def __init__(self, model, game):
        self.model, self.game, self.thin = model, game, Thin()
        self.wind = model.motions["wind"]
        self.at = [int(np.argmin(np.abs(np.array(self.wind.values) - w))) for w in WINDS]
        self.yards = {n: f"{n} yard" for n in sorted(CODES, key=len, reverse=True) if f"{n} yard" in model.timbers}
        self.legs = {}
        self._stations()
        for n in self.yards:
            self._yard(n)
        for t in list(model.timbers.values()):
            if t.name in game.taken or t.name not in self.wind.rigid and t.name not in self.wind.morph:
                continue
            own = next((n for n in self.yards if t.name.startswith(n + " ")), None)
            ropes = paths(t.mesh) if t.kind == "rope" and t.name in self.wind.morph else []
            if own and (t.kind == "sail" or t.name.endswith(("bolt-rope", "robands", "latchings"))):
                drawn = next((f for end, f in ((" bonnet", self._laced), (" latchings", self._stitches)) if t.name.endswith(end)), None)
                game.put(f"sail:{CODES[own]}", t.name, **({"mesh": drawn(t, own)} if drawn else {}))
            elif sum(len(r[1]) for r in ropes) > 6:
                for first, P, r, closed in ropes:
                    self._rope(t, own, first, P, r, closed)
            else:
                P = t.mesh.V.mean(0)[None]
                Q = self._moved(t.name, P) if t.name in self.wind.rigid else self._moved(t.name, P, len(t.mesh.V))
                game.put(self._group(self._nearest(P, Q, own)[0][0]), t.name)
        for n in self.yards:
            self._sail(n)

    def _laced(self, bonnet, own):
        """A bonnet drawn up to its sail's foot: the model leaves the width of the lacing between them, and the sky showed through."""
        V, foot = bonnet.mesh.V.copy(), self.model.timbers[f"{own} sail"].mesh.V
        far = np.linalg.norm(V[:, None] - foot[None], axis=2)
        near = far.min(1) < LACED
        V[near] = foot[far.argmin(1)[near]]
        return M.Mesh(V, bonnet.mesh.F)

    def _stitches(self, line, own):
        """The latchings as even stitches over the seam: the model's one line goes to and fro only twice a cloth's width, and from the
        deck that looked like a crack in the sail."""
        sail, bonnet = (self.model.timbers[f"{own} {k}"].mesh.V for k in ("sail", "bonnet"))
        own_ = line.mesh.V.reshape(-1, STITCH[2], 3).mean(1)[::2]                  # over each of the cloth's columns, on the side it is laced from
        n = len(own_)
        sail, bonnet = sail.reshape(2, -1, n, 3), bonnet.reshape(2, -1, n, 3)
        side = int(np.argmin([np.linalg.norm(s[-1] - own_, axis=1).mean() for s in sail]))
        foot, unit = sail[side, -1], lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)
        up, down = unit(sail[side, -2] - foot), unit(bonnet[side, 1] - foot)
        out = foot - sail[1 - side, -1]
        out = unit(out - (out * unit(np.gradient(foot, axis=0))).sum(1)[:, None] * unit(np.gradient(foot, axis=0)))
        ends = [foot + STITCH[1] * w + (STITCH[3] + 0.02) * out for w in (up, down)]      # (clear of her cloth as it is drawn, with fewer facets than it has)
        far = np.r_[0, np.cumsum(np.linalg.norm(np.diff(foot, axis=0), axis=1))]
        at = np.linspace(0, far[-1], max(2, round(far[-1] / STITCH[0])) + 1)
        at = (at[1:] + at[:-1]) / 2
        A, B = (np.stack([np.interp(at, far, e[:, i]) for i in range(3)], 1) for e in ends)
        return merged([gear.rope(np.stack([a, b]), STITCH[3], 4) for a, b in zip(A, B)])

    # --- where things go

    def _moved(self, name, P, ring=None):
        """Points of a timber at each of the compared winds; `ring` how many of its vertices make one point."""
        if name in self.wind.rigid:
            return np.array([P @ R.T + t for R, t in (self.model.carried("wind", name, w) for w in WINDS)])
        Q = self.wind.morph[name][self.at]
        return Q if ring is None else Q.reshape(len(WINDS), -1, ring, 3).mean(2)

    def _stations(self):
        self.carry = {n: [self.model.carried("wind", y, w) for w in WINDS] for n, y in self.yards.items()}
        self.cloth = {}
        for n in self.yards:
            sails = [s for s in (f"{n} sail", f"{n} bonnet") if s in self.wind.morph]
            self.cloth[n] = (np.vstack([self.model.timbers[s].mesh.V for s in sails]),
                             np.concatenate([self.wind.morph[s][self.at] for s in sails], 1))

    def _off(self, P, Q, station):
        """How far each point's way is from that of a station, at the worst of the winds; P at rest, Q (wind, point, 3)."""
        if station == STILL:
            return np.linalg.norm(Q - P, axis=2).max(0)
        what, n = station
        if what == "yard":
            far = np.max([np.linalg.norm(q - (P @ R.T + t), axis=1) for q, (R, t) in zip(Q, self.carry[n])], 0)
            return far + 0.01 * np.abs(P[:, 1] - self.model.timbers[self.yards[n]].mesh.V[:, 1].mean())     # yards that swing alike: the nearer
        V, W = self.cloth[n]
        D = np.linalg.norm(P[:, None] - V[None], axis=2)
        k = D.argmin(1)
        far = np.linalg.norm((Q - P) - (W[:, k] - V[k]), axis=2).max(0)
        return np.where(D.min(1) < 0.6, far, np.inf)

    def _nearest(self, P, Q, own):
        """For each point the station whose way it goes most nearly, and how far it is from it. A rope is held by the ship, its own
        sail and yard, and the yard under that."""
        yards = [n for n in self.yards if own and own.startswith(n)]
        stations = [STILL] + [("yard", n) for n in yards] + ([("sail", own)] if own else [])
        D = np.array([self._off(P, Q, s) for s in stations])
        hold = [stations[k] for k in D.argmin(0)]
        if own and self.model.S.sailing["sails"][own]["cut"] != "lateen":          # the winds alone can't tell a yard from the canvas under it
            D = D.copy()
            far = {n: np.linalg.norm(P[:, None] - self.model.timbers[self.yards[n]].mesh.V[None], axis=2).min(1) for n in yards}
            for k, h in enumerate(hold):
                by = min(far, key=lambda n: far[n][k])
                if h != STILL and h[0] == "yard" and far[by][k] > BY:
                    hold[k] = ("sail", own)
                elif far[by][k] < AT and (h == STILL or h[0] == "yard") and np.ptp(Q[:, k], 0).max() > 0.02:
                    hold[k], D[0, k] = ("yard", by), 0.0
        return hold, D.min(0)

    def _group(self, station):
        if station == STILL:
            return None                                      # the ship's own: told by where it is
        what, n = station
        return f"part:yard-{CODES[n]}" if what == "yard" else f"sail:{CODES[n]}"

    # --- parts

    def _yard(self, n):
        name, code = self.yards[n], CODES[n]
        lateen = self.model.S.sailing["sails"][n]["cut"] == "lateen"
        turns = [self.model.axis("wind", name, v) for v in WINDS[:2]]             # braced up on either tack, as the parrel lets it
        at = np.mean([t[0] for t in turns], 0)
        axis = np.mean([t[1] * np.sign(t[1][1]) for t in turns], 0)
        more = {"limit": float(self.model.S.sailing["sails"][n]["limit"])} if lateen else {}
        self.game.part(f"yard-{code}", [name], axisPoint=at, axisDir=axis, source="sheet" if lateen else "brace", angle=57.29578, **more)

    def _sail(self, n):
        code, sail = CODES[n], self.model.S.sailing["sails"][n]
        V = self.model.timbers[f"{n} sail"].mesh.V
        yard = self.model.timbers[self.yards[n]].mesh.V
        along = np.linalg.svd(yard - yard.mean(0), full_matrices=False)[2][0]
        along = along if along[1] > 1e-3 or along[2] > 0.5 else -along
        off = (V - yard.mean(0)) - np.outer((V - yard.mean(0)) @ along, along)
        head = V[np.linalg.norm(off, axis=1) < np.linalg.norm(off, axis=1).min() + 0.15]
        at = head[np.argmin(head @ along)] if sail["cut"] == "lateen" else head.mean(0) * [1, 1, 0]
        u = (V - at) @ along
        drop = np.linalg.norm((V - at) - np.outer(u, along), axis=1)
        top, foot = (np.abs(u[m]).max() for m in (drop < drop.min() + 0.3, drop > drop.max() - 0.6))
        more = {"gather": round(float(top / foot), 3)} if sail["cut"] != "lateen" and foot > top * 1.1 else {}       # rolled up, its wide foot lies on its yard
        cloth = np.vstack([self.model.timbers[s].mesh.V for s in (f"{n} sail", f"{n} bonnet") if s in self.model.timbers])
        hung = (cloth - at) - np.outer((cloth - at) @ along, along)
        far = np.linalg.norm(hung, axis=1)
        down = hung[far > far.max() - 0.6].mean(0)           # from the yard to the foot, past the belly
        drop = float((hung @ (down / np.linalg.norm(down))).max())
        bundle, ties = rolled(cloth, head, yard, along, sail["cut"] != "lateen")
        self.game.put(f"roll:{code}", f"{n} sail", mesh=bundle)
        self.game.put(f"gaskets:{code}", f"{n} robands", mesh=merged([self.thin.drawn(P, ROPE, True) for P in ties]))
        self.game.keys.setdefault("sails", []).append({"code": code, "mesh": f"sail:{code}", "axisPoint": np.round(at, 4).tolist(),
                                                       "axisDir": np.round(along, 5).tolist(), "area": float(sail["area"]), **more,
                                                       "roll": {"bundle": f"roll:{code}", "gaskets": f"gaskets:{code}", "down": np.round(down / np.linalg.norm(down), 5).tolist(), "drop": round(drop, 3)}})

    def _rope(self, t, own, first, P, r, closed):
        Q = self._moved(t.name, P, rings(t.mesh))[:, first:first + len(P)]
        if closed:                                           # turns round what holds it
            hold = self._nearest(P.mean(0)[None], Q.mean(1)[:, None], own)[0][0]
            return self._draw(self._group(self._clew(t, own, P.mean(0)) or hold), t, P, r, True)
        bends = np.array(sorted(M.spare(P[None], SAG)))
        hold, off = self._nearest(P[bends], Q[:, bends], own)
        for k in (0, -1):
            hold[k] = self._clew(t, own, P[k]) or hold[k]
        held = (off < NEAR) | np.isin(bends, (0, len(P) - 1))          # the rest is where it sags
        bends, hold = bends[held], [h for h, k in zip(hold, held) if k]
        i = 0
        while i < len(bends) - 1:
            j = i + 1
            while hold[j] == hold[i] and j + 1 < len(bends) and hold[j + 1] == hold[i]:
                j += 1
            run = P[bends[i]:bends[j] + 1]
            if hold[j] == hold[i]:
                self._draw(self._group(hold[i]), t, run, r)
            else:
                self._leg(t, hold[i], hold[j], run, r)
            i = j

    def _leg(self, t, a, b, P, r):
        rank = lambda s: 0 if s == STILL else 1 if s[0] == "yard" else 2
        if rank(a) > rank(b):
            a, b, P = b, a, P[::-1]
        for (what, code), (A, B) in self.legs.items():
            if what == (t.name, a, b) and max(np.linalg.norm(A - P[0]), np.linalg.norm(B - P[-1])) < NEAR:
                return self._draw(f"part:{code}", t, P, r)
        k = 1 + sum(what[0] == t.name for what, _ in self.legs)
        code = t.name.replace(" ", "-") + (f"-{k}" if k > 1 else "")
        self.legs[(t.name, a, b), code] = P[0], P[-1]
        keys = {"follow": f"yard-{CODES[b[1]]}", "anchor": P[0], "tip": P[-1]}
        if a != STILL:
            keys["anchorFollow"] = f"yard-{CODES[a[1]]}"
        if b[0] == "sail":
            keys["sail"] = CODES[b[1]]
        self.game.part(code, kind="follow", **keys)
        self._draw(f"part:{code}", t, P, r)

    def _clew(self, t, own, p):
        """Its own sail, where a rope that works a square sail's clew ends at it."""
        if own and self.model.S.sailing["sails"][own]["cut"] != "lateen" and any(w in t.name for w in (" sheet", " tack", " clewline")):
            return ("sail", own) if np.linalg.norm(self.cloth[own][0] - p, axis=1).min() < AT else None

    def _draw(self, group, t, P, r, closed=False):
        m = self.thin.drawn(P, r, closed)
        if m is not None:
            self.game.put(group, t.name, mesh=m)
