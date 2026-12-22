"""Her sails rolled up, for the viewer: each sail's bundle on its yard (furled.py), and where the ropes that work it go meanwhile.

The cloth's edges come up to the bundle, each place to the one above it, and take what is made fast to them along: sheets with their blocks,
tacks, clewlines, bowlines with their bridles. A rope stays where the ship, a yard or a standing block holds it, and between two such places
each of its points goes a share of the way, by its length.
"""
import numpy as np

from . import gear, mesh as M
from .furled import ROPE, SIDES, rolled

SETS = [("All sails", None), ("Lower sails", ("fore", "mizzen", "main")), ("Slow: fore and mizzen", ("fore", "mizzen")), ("None", ())]      # SH-0051
WORKS = (" sheet", " tack", " clewline", " bowline")
CLOTH = ("sail", "bonnet", "bolt-rope", "robands", "latchings")      # gone while it is rolled up
ON, BY = 0.3, 0.9                                            # m from the cloth: a rope on it, a block at its corner
HELD = 0.5                                                   # m from a yard's middle line, or a block's
STILL = 0.25                                                 # m: what moves less with the wind is fast to the ship
TIED = 0.25                                                  # m between a rope's end and what it is tied to, at every wind
N = 6                                                        # gear.rope's sides


def lines(mesh):
    """The ropes of a timber: [(its first ring, its rings' middles), ...]."""
    if len(mesh.V) % N:
        return []
    P = mesh.V.reshape(-1, N, 3).mean(1)
    of = np.sort(np.asarray(mesh.F) // N, axis=1)
    joined = {(a, b) for a, b in of[of[:, 0] != of[:, 2]][:, [0, 2]].tolist()}
    cut = [0, *(k + 1 for k in range(len(P) - 1) if (k, k + 1) not in joined), len(P)]
    return [(a, P[a:b]) for a, b in zip(cut, cut[1:])]


class Stowed:
    """One sail's. `gone`: timbers not seen; `bundle`, `ties`: meshes that go with `yard`; `ways` (anchors, winds, 3): how far each place on the
    cloth has to go; `rows`: {timber: [(anchor, share, anchor, share) for each ring, or one for a stiff piece]}."""

    def __init__(self, ship, wind, name, sail):
        self.S, self.wind, self.name, self.yard = ship, wind, name, f"{name} yard"
        T = ship.timbers
        self.gone = [f"{name} {c}" for c in CLOTH if f"{name} {c}" in T]
        self._roll(T[f"{name} sail"].mesh.V, np.vstack([T[n].mesh.V for n in self.gone if T[n].kind == "sail"]), T[self.yard].mesh.V, sail["cut"] != "lateen")
        self._ropes([n for n in (*wind.rigid, *wind.morph) if n.startswith(name) and n[len(name):].startswith(WORKS)])

    def _roll(self, V, cloth, yard, square):
        along = np.linalg.svd(yard - yard.mean(0), full_matrices=False)[2][0]
        along = along if along[1] > 1e-3 or along[2] > 0.5 else -along
        off = (V - yard.mean(0)) - np.outer((V - yard.mean(0)) @ along, along)
        far = np.linalg.norm(off, axis=1)
        head = V[far < far.min() + 0.15]
        self.bundle, ties = rolled(cloth, head, yard, along, square)
        self.ties = [gear.grommet(P, ROPE) for P in ties]
        self.middle = self.bundle.V.reshape(-1, SIDES, 3).mean(1)
        self.along, self.mid = along, head.mean(0)
        u, d = (V - self.mid) @ along, np.linalg.norm((V - self.mid) - np.outer((V - self.mid) @ along, along), axis=1)
        top, foot = np.abs(u[d < d.min() + 0.3]).max(), np.abs(u[d > d.max() - 0.6]).max()
        self.gather = min(1.0, float(top / foot)) if square else 1.0
        self.cloth = cloth

    def _home(self, P):
        """The places on the bundle where points of the cloth come to."""
        u, s = (P - self.mid) @ self.along * self.gather, (self.middle - self.mid) @ self.along
        o = np.argsort(s)
        return np.stack([np.interp(u, s[o], self.middle[o, k]) for k in range(3)], 1)

    def _moved(self, n, P, ring=None):
        """Points of a timber at each wind: (winds, points, 3)."""
        if n in self.wind.rigid:
            from .motions import matrix
            p = self.wind.pivot[n]
            return np.array([(P - p) @ matrix(q[3:]).T + p + q[:3] for q in self.wind.rigid[n]])
        Q = self.wind.morph[n]
        return Q.reshape(len(Q), -1, ring, 3).mean(2) if ring else Q.mean(1)[:, None]

    def _ropes(self, names):
        T = self.S.timbers
        stiff = [n for n in names if n in self.wind.rigid or T[n].name.endswith("strop")]
        ropes = {n: lines(T[n].mesh) for n in names if n not in stiff}
        yards = [T[n].mesh.V for n in self.wind.rigid if T[n].kind == "yard"]
        self.ways, self.rows, tied = [], {}, []              # tied: where points that go are at each wind, and their anchors
        blocks = []                                          # (where its middle is at each wind, its anchor or None)
        for n in stiff:
            p = T[n].mesh.V.mean(0)
            q, k = self._moved(n, p[None]), None
            if np.ptp(q, 0).max() > 2 * STILL and self._far(p[None])[0] < BY and self._off(yards, p[None])[0] > HELD:
                k = self._anchor(p[None], q)[0]
                self.rows[n] = [(k, 1.0, k, 0.0)]
            blocks.append((q[:, 0], k))
        Q = {n: self._moved(n, None, N) for n in ropes}
        way = {}                                             # (rope, ring) -> its anchor, or None where it is held
        for n, parts in ropes.items():
            for a, P in parts:
                q = Q[n][:, a:a + len(P)]
                on = (self._far(P) < ON) & (self._off(yards, P) > HELD)
                at = self._anchor(P[on], q[:, on])
                held = (np.ptp(q, 0).max(1) < STILL) | (self._off(yards, P) < HELD)
                for k, i in zip(at, np.nonzero(on)[0]):
                    way[n, a + i] = k
                    tied.append((q[:, i], k))
                way.update({(n, a + i): None for i in np.nonzero(held & ~on)[0]})
                for i in np.nonzero(~on)[0]:                 # on a block: of two that all but touch, the one it goes about with
                    by = [(np.linalg.norm((q[:, i] - b) - (q[-1, i] - b[-1]), axis=1).max(), k) for b, k in blocks if np.linalg.norm(q[-1, i] - b[-1]) < HELD]
                    if by:
                        way[n, a + i] = min(by, key=lambda r: r[0])[1]
        for n in sorted(ropes, key=lambda n: not n.endswith("bridle")):      # a bridle first: its bowline is tied to it
            rows = []
            for a, P in ropes[n]:
                for i in range(len(P)):
                    if (n, a + i) not in way and tied:
                        d = [np.linalg.norm(Q[n][:, a + i] - q, axis=1).max() for q, _ in tied]
                        if min(d) < TIED:
                            way[n, a + i] = tied[int(np.argmin(d))][1]
                s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
                known = [i for i in range(len(P)) if (n, a + i) in way]
                for i in range(len(P)):
                    lo, hi = max((j for j in known if j <= i), default=None), min((j for j in known if j >= i), default=None)
                    lo, hi = hi if lo is None else lo, lo if hi is None else hi
                    f = 0.0 if lo == hi else (s[i] - s[lo]) / max(s[hi] - s[lo], 1e-9)
                    A, B = (None, None) if lo is None else (way[n, a + lo], way[n, a + hi])
                    rows.append((A or 0, 0.0 if A is None else 1 - f, B or 0, 0.0 if B is None else f))
                    if n.endswith("bridle") and i not in known:
                        x, f, y, g = rows[-1]
                        self.ways.append(f * self.ways[x] + g * self.ways[y])
                        tied.append((Q[n][:, a + i], len(self.ways) - 1))
            if any(r[1] or r[3] for r in rows):
                self.rows[n] = rows
        self.ways = np.array(self.ways).reshape(-1, len(self.wind.values), 3)

    def _far(self, P):
        return np.linalg.norm(P[:, None] - self.cloth[None], axis=2).min(1) if len(P) else np.zeros(0)

    @staticmethod
    def _off(yards, P):
        """From the yards' middle lines."""
        out = np.full(len(P), np.inf)
        for Y in yards:
            c = Y.mean(0)
            a = np.linalg.svd(Y - c, full_matrices=False)[2][0]
            u = ((P - c) @ a).clip(*np.percentile((Y - c) @ a, (0, 100)))
            out = np.minimum(out, np.linalg.norm(P - c - np.outer(u, a), axis=1))
        return out

    def _anchor(self, P, Q):
        """New anchors for points of the cloth, Q where they are at each wind: their numbers."""
        if not len(P):
            return []
        to = self._moved(self.yard, self._home(P))
        first = len(self.ways)
        self.ways += list(np.moveaxis(to - Q, 0, 1))
        return list(range(first, len(self.ways)))

    def at(self, value):
        """{timber: its points} at a wind, as the viewer shows them, to check them."""
        k = int(np.argmin(np.abs(np.array(self.wind.values) - value)))
        out = {}
        for n, rows in self.rows.items():
            V = self.S.timbers[n].mesh.V
            V = self._moved(n, V)[k] if n in self.wind.rigid else self.wind.morph[n][k]
            D = np.array([x * self.ways[a, k] + y * self.ways[b, k] for a, x, b, y in rows])
            out[n] = V + (np.repeat(D, N, 0) if len(rows) > 1 else D)
        for n, m in (("bundle", self.bundle), *((f"gasket {i + 1}", t) for i, t in enumerate(self.ties))):
            out[f"{self.name} {n}"] = self._moved(self.yard, m.V)[k]
        return out


def stow(ship):
    """Each sail's Stowed, or none if she has no wind motion."""
    wind = next((m for m in ship.motions if m.name == "wind"), None)
    if not wind:
        return []
    sails = ship.sailing["sails"]
    return [Stowed(ship, wind, n, s) for n, s in sails.items() if f"{n} sail" in ship.timbers and f"{n} yard" in wind.rigid]
