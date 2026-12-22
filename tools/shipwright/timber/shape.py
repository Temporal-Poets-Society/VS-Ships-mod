"""The shape check: every lofted timber's own geometry, beside the joint check (check.py) which looks only at how
timbers meet.

A timber is lofted through rings (mesh.loft keeps them as `mesh.rings`). Three faults are looked for:

- a kink along the timber: one of its long edges (a point of the ring, followed from ring to ring) turns tighter
  than the wood would bend. Planks bend to about `R_PLANK`, everything else is cut to shape and may turn to
  `R_CUT`;
- a facet in its cross-section: a corner in a ring beyond the ones it is drawn with (a ring of n parts has n
  corners, and those hewn in it on purpose, `mesh.hewn`), sharper than `CORNER` degrees;
- a step between two rings: the cross-section jumps by more than `STEP` m from one ring to the next (a frame's
  slab is only two or three rings thick, so a row that moves between them shows as a jagged end);
- and two of size: a plank narrower than `SLIVER` away from its ends (a plank's mesh may name how many of its rings
  at each end are its hood or transom end, `mesh.ends`, where it narrows to its end), a frame timber shorter than
  `framing.minLength` along the hull.
"""
import numpy as np

R_PLANK = 1.5        # m: the tightest a plank's edge may bend
R_CUT = 0.4          # m: the tightest turn along a sawn timber
CORNER = 20.0        # degrees: a turn in a cross-section that shows as an edge
STEP = 0.12          # m: a jump between neighbouring rings of a frame
SLIVER = 0.06        # m: a plank's least width away from its ends
PLANK = ("plank", "garboard", "wale")
FRAME = ("floor", "half floor", "futtock", "top")
PARTS = {"floor": 4, "half floor": 2, "futtock": 2, "top": 2}   # the polylines a frame ring is drawn from


STEP_K = 0.1        # m: the long edges are followed in steps this long
END = 0.15          # m: a plank's ends, left out of the kink check


def _resample(P, step, trim):
    """A polyline resampled every `step` along its length, `trim` left off each end."""
    keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-6]
    P = P[keep]
    if len(P) < 2:
        return P
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    if s[-1] - 2 * trim < 2 * step:
        return P[:0]
    u = np.arange(trim, s[-1] - trim + 1e-9, step)
    return np.stack([np.interp(u, s, P[:, a]) for a in range(3)], 1)


def _turn(P):
    """Turning angle (degrees) and the mean length of the two segments at each interior point of a polyline."""
    d = np.diff(P, axis=0)
    ln = np.linalg.norm(d, axis=1)
    ok = (ln[:-1] > 1e-6) & (ln[1:] > 1e-6)
    a, b = d[:-1], d[1:]
    c = np.einsum("ij,ij->i", a, b) / np.maximum(ln[:-1] * ln[1:], 1e-12)
    th = np.degrees(np.arccos(np.clip(c, -1, 1)))
    th[~ok] = 0.0
    return th, 0.5 * (ln[:-1] + ln[1:])


def _ring_corners(r):
    """Turning angles (degrees) at every vertex of a closed ring, duplicate points skipped."""
    keep = np.r_[True, np.linalg.norm(np.diff(r, axis=0), axis=1) > 1e-6]
    q = r[keep]
    if len(q) > 1 and np.linalg.norm(q[0] - q[-1]) < 1e-6:
        q = q[:-1]
    if len(q) < 3:
        return np.zeros(0)
    a = q - np.roll(q, 1, axis=0)
    b = np.roll(q, -1, axis=0) - q
    c = np.einsum("ij,ij->i", a, b) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-12)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def timber(t, min_frame=1.2):
    """The faults of one timber: a list of (fault, measure, where)."""
    R = getattr(t.mesh, "rings", None)
    if R is None or len(R) < 2:
        return []
    R = np.array([np.asarray(r, float) for r in R])          # (rings, K, 3)
    out = []
    plank = t.kind in PLANK
    frame = t.kind in FRAME
    # kinks along the timber: each long edge resampled every STEP_K m (so close columns at the ends do not read as
    # sharp turns) and its ends' END m left out (a plank's end is cut square or along the transom's plane)
    if len(R) >= 3 and (plank or frame or t.kind in ("keel", "post", "stem", "deadwood")):
        rmin = R_PLANK if plank else R_CUT
        worst = None
        n = R.shape[1] // 2 - (t.kind == "wale")     # a wale has one more point in each edge (planks._ring)
        ea, ef = getattr(t.mesh, "ends", (0, 0)) if plank else (0, 0)
        for k in range(R.shape[1]):
            # in a plank's hood or transom end only its upper edge runs on: the others turn onto the end's slanting cut
            Q = R[:, k] if n - 1 <= k <= n + (t.kind == "wale") else R[ea:len(R) - ef, k]
            P = _resample(Q, STEP_K, END if plank else 0.0) if len(Q) > 2 else Q[:0]
            if len(P) < 3:
                continue
            th, ln = _turn(P)
            rad = ln / np.maximum(np.radians(th), 1e-9)
            bad = (th > 3.0) & (rad < rmin)
            if bad.any():
                i = int(np.argmin(np.where(bad, rad, np.inf)))
                if worst is None or rad[i] < worst[1]:
                    worst = ("kink", float(rad[i]), P[i + 1].round(2).tolist())
        if worst:
            out.append(worst)
    # facets in the cross-section
    parts = PARTS.get(t.kind, 2)
    worst = None
    for i, r in enumerate(R if (plank or frame) else []):
        th = np.sort(_ring_corners(r))[::-1]
        extra = th[2 * parts + getattr(t.mesh, "hewn", 0):] if frame else th[6 if t.kind == "wale" else 4:]
        if len(extra) and extra[0] > CORNER:
            if worst is None or extra[0] > worst[1]:
                worst = ("facet", float(extra[0]), r.mean(0).round(2).tolist())
    if worst:
        out.append(worst)
    # steps between a frame's rings
    if frame:
        d = np.linalg.norm(np.diff(R[:, :, 1:], axis=0), axis=2).max()
        if d > STEP:
            out.append(("step", float(d), R[0].mean(0).round(2).tolist()))
        n = R.shape[1] // PARTS[t.kind]
        si = R[0, :n]
        ln = float(np.linalg.norm(np.diff(si, axis=0), axis=1).sum())
        if ln < min_frame - 1e-6 and t.kind != "floor":
            out.append(("stub", ln, si.mean(0).round(2).tolist()))
    # slivers of planking
    if plank and len(R) > 2:
        n = R.shape[1] // 2 - (t.kind == "wale")
        ea, ef = getattr(t.mesh, "ends", (0, 0))
        a, b = max(1, ea), min(len(R) - 1, len(R) - ef)
        w = np.array([np.linalg.norm(np.diff(r[:n], axis=0), axis=1).sum() for r in R[a:b]])
        if len(w) and w.min() < SLIVER:
            i = int(np.argmin(w))
            out.append(("sliver", float(w[i]), R[a + i, 0].round(2).tolist()))
    return out


def run(ship, names=None, min_frame=1.2):
    """Every timber's faults: {name: [(fault, measure, where), ...]} for those that have any."""
    res = {}
    for n, t in ship.timbers.items():
        if names is not None and n not in names:
            continue
        f = timber(t, min_frame)
        if f:
            res[n] = f
    return res


def summary(res, ship):
    """Counts of faults by kind of timber."""
    out = {}
    for n, fs in res.items():
        k = ship.timbers[n].kind
        for f in fs:
            out.setdefault(k, {}).setdefault(f[0], 0)
            out[k][f[0]] += 1
    return out
