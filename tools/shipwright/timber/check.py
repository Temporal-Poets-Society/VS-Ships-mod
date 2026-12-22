"""The joint check: every timber closed, no two overlapping, every declared joint touching, no contact undeclared.

Timbers are rasterized along rays on three axes (a tri-dexel grid): on each ray a closed timber is a set of intervals
from where the ray enters it to where it leaves. Two timbers overlap where their intervals overlap; they touch where
one's interval ends within `eps` of where the other's begins; a joint is open by the distance between them when
nothing lies between. Overlap volumes are the overlapping lengths times the ray's cell area, averaged over the axes.
"""
import time

import numpy as np

from . import mesh as M
from .parallel import spread

OFFSET = 0.3183098861837907   # rays sit off the cell centres by an irrational fraction, so they miss edges


def _each(first, last):
    """(which, value): every whole number from first[i] to last[i], for all i."""
    n = np.maximum(last - first + 1, 0)
    which = np.repeat(np.arange(len(n)), n)
    return which, first[which] + np.arange(len(which)) - np.repeat(np.cumsum(n) - n, n)


def ray_hits(m, axis, h, origin):
    """(ray (iu, iv), depth) of every crossing of a mesh's triangles by the rays along `axis`."""
    a, b = [k for k in range(3) if k != axis]
    V = m.V
    T = V[m.F]
    U, W, D = T[:, :, a], T[:, :, b], T[:, :, axis]
    u0, w0 = origin
    iu0 = np.ceil((U.min(1) - u0) / h - OFFSET).astype(np.int64)
    iu1 = np.floor((U.max(1) - u0) / h - OFFSET).astype(np.int64)
    iw0 = np.ceil((W.min(1) - w0) / h - OFFSET).astype(np.int64)
    iw1 = np.floor((W.max(1) - w0) / h - OFFSET).astype(np.int64)
    # row by row of u: between which w the row crosses the triangle (a rope's long slanting faces fill little of their box)
    ri, gu = _each(iu0, iu1)
    pu = u0 + (gu + OFFSET) * h
    lo, hi = np.full(len(ri), np.inf), np.full(len(ri), -np.inf)
    for p, q in ((0, 1), (1, 2), (2, 0)):
        a0, a1, b0, b1 = U[ri, p], U[ri, q], W[ri, p], W[ri, q]
        on = (np.minimum(a0, a1) <= pu) & (pu <= np.maximum(a0, a1)) & (a0 != a1)
        at = b0 + np.where(on, (pu - a0) / np.where(on, a1 - a0, 1.0), 0.0) * (b1 - b0)
        lo, hi = np.where(on, np.minimum(lo, at), lo), np.where(on, np.maximum(hi, at), hi)
    ok = hi >= lo
    ri, gu, lo, hi = ri[ok], gu[ok], lo[ok] - 1e-7, hi[ok] + 1e-7
    row, gw = _each(np.maximum(np.ceil((lo - w0) / h - OFFSET).astype(np.int64), iw0[ri]), np.minimum(np.floor((hi - w0) / h - OFFSET).astype(np.int64), iw1[ri]))
    ti, gu = ri[row], gu[row]
    if not len(ti):
        return np.zeros((0, 2), np.int64), np.zeros(0)
    pu = u0 + (gu + OFFSET) * h
    pw = w0 + (gw + OFFSET) * h
    x0, y0 = U[ti, 0], W[ti, 0]
    x1, y1 = U[ti, 1], W[ti, 1]
    x2, y2 = U[ti, 2], W[ti, 2]
    det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    ok = np.abs(det) > 1e-18
    det = np.where(ok, det, 1.0)
    l0 = ((y1 - y2) * (pu - x2) + (x2 - x1) * (pw - y2)) / det
    l1 = ((y2 - y0) * (pu - x2) + (x0 - x2) * (pw - y2)) / det
    l2 = 1 - l0 - l1
    inside = ok & (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
    depth = l0 * D[ti, 0] + l1 * D[ti, 1] + l2 * D[ti, 2]
    return np.stack([gu[inside], gw[inside]], 1), depth[inside]


ORIGIN = -64.0                # the rays' grid is the same for every check, so a mesh keeps its crossings from one to the next


def intervals(m, axis, h):
    """Intervals (ray key, enter, leave) of a closed mesh along the rays; rays crossing it an odd number of times
    are left out (and counted)."""
    if getattr(m, "_rays", (None,))[0] is not m.V:
        m._rays = (m.V, {})
    kept = m._rays[1]
    if (axis, h) not in kept:
        kept[axis, h] = _intervals(m, axis, h, (ORIGIN, ORIGIN))
    return kept[axis, h]


class _Crossings:
    """The meshes' crossings, all three ways, worked out on several cores."""
    def __init__(self, meshes, h):
        self.meshes, self.h = [type(m)(m.V, m.F) for m in meshes], h

    def part(self, axis, k, of):
        return [_intervals(m, axis, self.h, (ORIGIN, ORIGIN)) for m in self.meshes[k::of]]

    def keep(self, meshes, of=4):
        for (axis, k, _), rows in zip(jobs := [(a, k, of) for a in range(3) for k in range(of)], spread(self, "part", jobs)):
            for m, r in zip(meshes[k::of], rows):
                if getattr(m, "_rays", (None,))[0] is not m.V:
                    m._rays = (m.V, {})
                m._rays[1][axis, self.h] = r


def _intervals(m, axis, h, origin):
    G, d = ray_hits(m, axis, h, origin)
    if len(d) == 0:
        return np.zeros(0, np.int64), np.zeros(0), np.zeros(0), 0
    key = G[:, 0] * 1_000_003 + G[:, 1]
    o = np.lexsort((d, key))
    key, d = key[o], d[o]
    # drop exact duplicate crossings (a ray through a shared edge of two triangles)
    dup = np.concatenate([[False], (key[1:] == key[:-1]) & (np.abs(d[1:] - d[:-1]) < 1e-12)])
    key, d = key[~dup], d[~dup]
    uk, start, cnt = np.unique(key, return_index=True, return_counts=True)
    odd = cnt % 2 == 1
    bad = int(odd.sum())
    keep = np.repeat(~odd, cnt)
    key, d = key[keep], d[keep]
    return key[0::2], d[0::2], d[1::2], bad


def run(ship, names=None, h=0.02, eps=1e-3, gap_max=0.05, tol_volume=2e-6, tol_depth=2e-3):
    """The check on the named timbers (default: all). Returns the report as a dict."""
    t0 = time.time()
    names = list(names or ship.timbers)
    idx = {n: i for i, n in enumerate(names)}
    meshes = [ship.timbers[n].mesh for n in names]
    if len(meshes) > 1000:
        _Crossings(meshes, h).keep(meshes)
    pair = {}

    def acc(i, j, k, v):
        a, b = (i, j) if i < j else (j, i)
        d = pair.setdefault((a, b), {"overlap": 0.0, "depth": 0.0, "contact": [0.0, 0.0, 0.0], "gap": np.inf,
                                     "where": None, "gapWhere": None})
        if k == "overlap":
            vol, depth, where = v
            d["overlap"] += vol
            if depth > d["depth"]:
                d["depth"], d["where"] = depth, where
        elif k == "contact":
            ax, area, where = v
            d["contact"][ax] += area
            if d["where"] is None:
                d["where"] = where
        elif k == "gap":
            g, where = v
            if g < d["gap"]:
                d["gap"], d["gapWhere"] = g, where
    odd_rays = np.zeros(len(names), int)
    for axis in range(3):
        a, b = [k for k in range(3) if k != axis]
        origin = (ORIGIN, ORIGIN)
        K, A, B, I = [], [], [], []
        for i, m in enumerate(meshes):
            key, en, le, bad = intervals(m, axis, h)
            odd_rays[i] += bad
            K.append(key)
            A.append(en)
            B.append(le)
            I.append(np.full(len(key), i))
        K, A, B, I = (np.concatenate(z) for z in (K, A, B, I))
        o = np.lexsort((A, K))
        K, A, B, I = K[o], A[o], B[o], I[o]
        if len(K) < 2:
            continue
        same = K[1:] == K[:-1]
        # the running end on each ray and the interval that set it
        span = 200.0                 # more than the ship's size: each ray's ends are lifted above the last ray's
        newray = np.concatenate([[True], ~same])
        grp = np.cumsum(newray) - 1
        off = grp.astype(float) * span
        Bs = B + off
        cm = np.maximum.accumulate(Bs)
        pos = np.where(Bs >= cm - 1e-15, np.arange(len(Bs)), 0)
        pos = np.maximum.accumulate(pos)
        cmax = cm - off
        cidx = pos
        prev_end = cmax[:-1]
        prev_i = I[cidx[:-1]]
        nxt_a, nxt_b, nxt_i = A[1:], B[1:], I[1:]
        u = ((K[1:] // 1_000_003) + OFFSET) * h + origin[0]
        w = ((K[1:] % 1_000_003) + OFFSET) * h + origin[1]
        cell = h * h
        ovl = same & (nxt_a < prev_end - 1e-7) & (prev_i != nxt_i)
        for k in np.nonzero(ovl)[0]:
            L = min(nxt_b[k], prev_end[k]) - nxt_a[k]
            p = np.zeros(3)
            p[axis], p[a], p[b] = nxt_a[k] + L / 2, u[k], w[k]
            acc(prev_i[k], nxt_i[k], "overlap", (L * cell / 3.0, L, p))
        gapv = nxt_a - prev_end
        con = same & (np.abs(gapv) <= eps) & (prev_i != nxt_i)       # touching, or overlapping by less than eps
        if con.any():
            ks = np.nonzero(con)[0]
            pi, ni = prev_i[ks], nxt_i[ks]
            lo_ = np.minimum(pi, ni)
            hi_ = np.maximum(pi, ni)
            pk = lo_.astype(np.int64) * 100000 + hi_
            up, first, c = np.unique(pk, return_index=True, return_counts=True)
            for q, f, n in zip(up, first, c):
                k = ks[f]
                p = np.zeros(3)
                p[axis], p[a], p[b] = nxt_a[k], u[k], w[k]
                acc(int(q // 100000), int(q % 100000), "contact", (axis, n * cell, p))
        gp = same & (gapv > eps) & (gapv <= gap_max) & (prev_i != nxt_i)
        if gp.any():
            ks = np.nonzero(gp)[0]
            pi, ni = prev_i[ks], nxt_i[ks]
            pk = np.minimum(pi, ni).astype(np.int64) * 100000 + np.maximum(pi, ni)
            o2 = np.lexsort((gapv[ks], pk))
            pk_s = pk[o2]
            firsts = np.concatenate([[True], pk_s[1:] != pk_s[:-1]])
            for k in ks[o2][firsts]:
                p = np.zeros(3)
                p[axis], p[a], p[b] = prev_end[k], u[k], w[k]
                acc(prev_i[k], nxt_i[k], "gap", (float(gapv[k]), p))
    t_rays = time.time() - t0
    # ------------------------------------------------------------------ judge
    faults = []
    overl = []
    for (i, j), d in pair.items():
        if d["overlap"] > 0:
            overl.append({"a": names[i], "b": names[j], "volume": d["overlap"], "depth": d["depth"],
                          "where": None if d["where"] is None else [round(float(c), 3) for c in d["where"]],
                          "fail": d["overlap"] > tol_volume or d["depth"] > tol_depth})
    overl.sort(key=lambda r: -r["volume"])
    declared = {(min(idx[j["a"]], idx[j["b"]]), max(idx[j["a"]], idx[j["b"]])): j for j in ship.joints.values()
                if j["a"] in idx and j["b"] in idx}
    joints = []
    for key, j in declared.items():
        d = pair.get(key)
        area = max(d["contact"]) if d else 0.0
        gap = d["gap"] if d else np.inf
        exp = j.get("gap", 0.0)
        if exp > 0:
            # along an axis a gap between slanted faces reads up to 1.42 times its width
            tol = max(0.01, 0.5 * exp)
            ok = (d is not None) and (exp - tol <= gap <= np.sqrt(2) * exp + tol or area > 0)
        else:
            ok = area > 0
        joints.append({"a": j["a"], "b": j["b"], "kind": j["kind"], "contactArea": round(area, 5),
                       "gap": None if not np.isfinite(gap) else round(float(gap), 4), "ok": bool(ok),
                       "where": None if not d or d["where"] is None else [round(float(c), 3) for c in d["where"]],
                       "gapWhere": None if not d or d["gapWhere"] is None else [round(float(c), 3) for c in d["gapWhere"]]})
    undeclared = []
    for (i, j), d in pair.items():
        if (i, j) in declared:
            continue
        area = max(d["contact"])
        if area > 2 * h * h:
            undeclared.append({"a": names[i], "b": names[j], "contactArea": round(area, 5),
                               "where": None if d["where"] is None else [round(float(c), 3) for c in d["where"]]})
    undeclared.sort(key=lambda r: -r["contactArea"])
    # ------------------------------------------------------------------ each timber on its own
    closure, slivers, grain, odd = [], [], [], []
    for n, i in idx.items():
        t = ship.timbers[n]
        e = M.edges_report(t.mesh)
        vol = t.mesh.volume()
        if any(e.values()) or vol <= 0:
            closure.append({"timber": n, **e, "volume": round(vol, 6), "oddRays": int(odd_rays[i])})
        elif odd_rays[i]:
            odd.append({"timber": n, "rays": int(odd_rays[i])})
        V, F = t.mesh.V, t.mesh.F
        T = V[F]
        el = np.linalg.norm(T - np.roll(T, 1, axis=1), axis=2)
        area = M.tri_areas(V, F)
        alt = 2 * area / np.maximum(el.max(1), 1e-12)
        sl = int(((alt < 5e-4) & (area > 0)).sum())
        if sl:
            slivers.append({"timber": n, "faces": sl, "of": len(F), "thinnest": float(alt.min())})
        c = V - V.mean(0)
        w, U = np.linalg.eigh(c.T @ c)
        ax = U[:, -1]
        ang = float(np.degrees(np.arccos(min(1.0, abs(float(ax @ t.grain))))))
        elong = float(np.sqrt(w[-1] / max(w[-2], 1e-12)))
        if ang > 30 and elong > 1.5:
            grain.append({"timber": n, "kind": t.kind, "angle": round(ang, 1), "elongation": round(elong, 2)})
    fail_overlap = [o for o in overl if o["fail"]]
    open_j = [j for j in joints if not j["ok"]]
    rep = {
        "timbers": len(names),
        "grid": {"cell": h, "touch": eps, "toleranceVolume": tol_volume, "toleranceDepth": tol_depth},
        "seconds": round(time.time() - t0, 2), "secondsRays": round(t_rays, 2),
        "closure": {"failing": len(closure), "list": closure,
                    "raysCrossingOddly": {"timbers": len(odd), "rays": int(sum(o["rays"] for o in odd))}},
        "overlaps": {"pairs": len(overl), "overTolerance": len(fail_overlap), "worst": overl[:60], "list": overl},
        "joints": {"declared": len(joints), "touching": len(joints) - len(open_j), "open": len(open_j),
                   "openList": sorted(open_j, key=lambda r: -(r["gap"] or 1)), "kinds": _kinds(joints)},
        "undeclared": {"pairs": len(undeclared), "list": undeclared},
        "slivers": {"timbers": len(slivers), "faces": int(sum(s["faces"] for s in slivers)),
                    "worst": sorted(slivers, key=lambda r: -r["faces"])[:30]},
        "grain": {"off": len(grain), "list": grain[:40]},
        "dropped": list(getattr(ship, "dropped", [])),       # built but left out: their meshes do not close
        "pass": not fail_overlap and not closure and not getattr(ship, "dropped", []),
    }
    rep["all"] = {"joints": joints}
    return rep


def _kinds(joints):
    out = {}
    for j in joints:
        k = out.setdefault(j["kind"], {"declared": 0, "touching": 0})
        k["declared"] += 1
        k["touching"] += int(j["ok"])
    return out
