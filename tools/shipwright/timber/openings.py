"""Is her side whole? Each side is looked at square from outside: where neither planking, backbone, port frame nor covering board shows, and
something of them does all round, there is a hole. The ports and the gate are openings by design (their frames bound them), and so
is what is smaller than `LEAST`, as the hawse holes and scuppers are.
"""
import numpy as np
from scipy import ndimage

from .finish import SKIN

CELL = 0.02
LEAST = 0.02                                             # square metres
BOUNDS = SKIN | {"keel", "stem", "post", "port frame"}


def _seen(shape, lo, T):
    """Which of a side view's cells the triangles `T`, in (x, y), cover at their middles."""
    seen = np.zeros(shape, bool)
    for t in T:
        a = np.maximum(np.ceil((t.min(0) - lo) / CELL - 0.5).astype(int), 0)
        b = np.minimum(np.floor((t.max(0) - lo) / CELL - 0.5).astype(int) + 1, shape)
        if (b <= a).any():
            continue
        P = np.stack(np.meshgrid(*(np.arange(p, q) for p, q in zip(a, b)), indexing="ij"), -1) * CELL + lo + CELL / 2
        s = [(q[0] - p[0]) * (P[..., 1] - p[1]) - (q[1] - p[1]) * (P[..., 0] - p[0]) for p, q in zip(t, np.roll(t, -1, 0))]
        seen[a[0]:b[0], a[1]:b[1]] |= np.all([k >= -1e-9 for k in s], 0) | np.all([k <= 1e-9 for k in s], 0)
    return seen


def holes(ship):
    """[(side, area, its lowest corner, its highest)] of each hole in her sides."""
    out = []
    for side, sg in (("starboard", 1), ("port", -1)):
        skin = [t.mesh for t in ship.timbers.values() if (t.kind in BOUNDS and not t.name.startswith("head knee") or t.name.startswith(("cap ", "sternpost knee"))) and sg * t.mesh.bounds[:, 2].sum() > -1e-6]
        T = np.concatenate([m.V[m.F][:, :, :2] for m in skin])
        lo = T.min((0, 1)) - 2 * CELL
        seen = _seen(tuple(np.ceil((T.max((0, 1)) - lo) / CELL).astype(int) + 2), lo, T)
        for n, t in ship.timbers.items():                    # a port's opening, and the gate's
            if t.kind == "port frame" and n.endswith(f" post aft {side}"):
                a, b = t.mesh.bounds, ship.timbers[n.replace(" aft ", " fore ")].mesh.bounds
                over = ship.timbers.get(n.replace(" post aft ", " lintel "))
                top = over.mesh.bounds[0, 1] if over else b[1, 1]
                (i, j), (p, q) = (np.round((np.array(v) - lo) / CELL).astype(int) for v in (a[0, :2], (b[1, 0], top)))
                seen[i:p, j:q] = True
        of, n = ndimage.label(~seen)
        for k, at in enumerate(ndimage.find_objects(of), 1):
            area = (of[at] == k).sum() * CELL ** 2
            if k != of[0, 0] and area >= LEAST:
                out.append((side, round(float(area), 3), *((lo + CELL * np.array([s[e] for s in ((q.start, q.stop) for q in at)])).round(2).tolist() for e in (0, 1))))
    return out
