"""The stern's frame as Red Bay 24M's (Parks Canada 2007 III pp. 132-144), for a ship with `transom.whole`: each lower transom one
timber from fashion piece to fashion piece, halved over the sternpost; at their foot the crotch, a V-timber on the post's shoulder;
the wing transom deeper in its middle and held on the post's head by a dovetail, tenoned into the fashion pieces' heads, the counter
timbers let into its top; each fashion piece in three lengths, its foot lapped on the post; lodging knees that tie some of the transoms
to the side's frames, and two standing knees on the wing transom.

Above the crotch's foot the post is thinned from its fore side (Backbone.y_thin), so that the transoms lie on the planks' inside
with the rest, and the inner post ends under the crotch.
"""
import numpy as np

from . import mesh as M
from .parts import Timber


def over_post(T, ys):
    """A whole transom over the heights ys: from fashion piece to fashion piece, a notch in its after face for the post."""
    w, n = T.B.w2, T.whole["halved"]
    rings = []
    for y in ys:
        E = T._edge(y)
        xa, xb, ia, ib = E[0, 0], E[-1, 0], E[0, 2], E[-1, 2]
        rings.append(np.array([[x, y, z] for x, z in ((xa, -ia), (xa, -w), (xa + n, -w), (xa + n, w), (xa, w), (xa, ia), (xb, ib), (xb, -ib))]))
    return M.loft(rings)


def dovetailed(post, y0, y1, neck, rake):
    """The post's mesh with its head above y0 made anew: a neck `neck` half wide on its shoulders, widening upward to the post's own
    breadth at y1, so that what it stands in cannot lift."""
    low, _ = M.split(post, (0, 1, 0), y0)
    top = (np.abs(low.V[low.F][:, :, 1] - y0) < 1e-9).all(1)
    body = M.Mesh(low.V, low.F[~top])
    (loop,) = M.boundary_loops(body)
    P = low.V[loop]
    w = np.abs(P[:, 2]).max()
    at = lambda y, half: P * [1, 1, half / w] + [-rake * (y - y0), y - y0, 0]
    head = M.loft([P, at(y0, neck), at(y1, w)])
    base = np.linalg.norm(head.V[:, None] - P[None], axis=2).min(1) < 1e-9
    return M.weld(M.concat([body, M.Mesh(head.V, head.F[~base[head.F].all(1)])]))


def wing(T, W, yt):
    """The wing transom: its full length above T.yb, its middle `deeper` below that, `half` wide at the bottom and where it meets the
    rest, in its after face the mortise for the post's dovetail, in its upper fore edge a notch for each counter timber's foot, and
    under its ends the tenons into the fashion pieces."""
    y0, y1, n = T.yb - W["deeper"], T.yb + W["dovetail"]["high"], T.whole["halved"]
    mortise = lambda y: float(np.interp(y, [y0, y1], [W["dovetail"]["neck"], T.B.w2]))

    F = W.get("feet")
    feet = [(z + s * T.st_sided / 2, s) for z in sorted(T.counter_z, reverse=True) for s in (1, -1)] if F else []

    def ring(y, half=None, cut=True, let=False):
        R = T._ring(y, T.ys, 1e-4)
        if half:
            R[:, 2] = np.sign(R[:, 2]) * half
        x, d = R[0, 0], mortise(y)
        x1 = float(T.H.x_after(y)) + n if cut else x
        k = len(R) // 2                                      # the fore face's two corners, starboard first
        x2, x3, zs = R[k, 0], R[k, 0] - (F["thick"] if let else 0.0), np.abs(R[k, 2])
        N = [[[x2, y, z], [x3, y, z]][::s] for z, s in ((np.clip(z, -zs, zs), s) for z, s in feet)]
        return np.vstack([R[:1], [[x, y, -d], [x1, y, -d], [x1, y, d], [x, y, d]], R[1:k + 1], *N, R[k + 1:]])
    bps = [p[0] for p in T.C["transom"]["halfWidth"] if T.yb < p[0] < yt and abs(p[0] - y1) > 1e-3]
    yf = yt - F["deep"] if F else yt
    body = M.loft([ring(y0, W["half"][0]), ring(T.yb, W["half"][1]), *(ring(y) for y in [T.yb, *(b for b in bps if b < y1), y1]),
                   *(ring(y, cut=False) for y in [y1, *(b for b in bps if y1 < b < yf), yf]),
                   *(ring(y, cut=False, let=True) for y in ([yf, *(b for b in bps if yf < b), yt] if F else []))])
    return M.concat([body, *(T.fashion.tenon(sg) for sg in (1, -1))]) if T.fashion else body


def counter_foot(T, zc, ys):
    """A counter timber from its foot in the wing transom's fore edge (`wing.feet`) over the heights ys."""
    F, h = T.whole["wing"]["feet"], T.st_sided / 2

    def ring(y, aft):
        x = float(T.H.x_after(y))
        return np.array([[x + aft, y, zc - h], [x + aft, y, zc + h], [x + T.depth, y, zc + h], [x + T.depth, y, zc - h]])
    a = T.ys + 1e-4 - F["thick"]
    return M.loft([ring(ys[0] - F["deep"], a), ring(ys[0], a), *(ring(y, 0.0) for y in ys)])


def glued(a, b, y, cut):
    """Two solids under and over the level y, parts of one timber: `cut` is what else lies on that level, whose face there closes the
    step between them."""
    flat = lambda m: (np.abs(m.V[:, 1] - y) < 1e-9)[m.F].all(1)
    step = M.Mesh(cut.V, cut.F[flat(cut)][:, ::-1])
    return M.split_tjunctions(M.weld(M.concat([M.Mesh(a.V, a.F[~flat(a)]), M.Mesh(b.V, b.F[~flat(b)]), step])))


class FashionPieces:
    """Each fashion piece in three lengths (`transom.whole.fashion`): the two lower ones meet in a butt that slants across them, the
    upper two lie over each other in a flat scarf, the lower one abaft; the joints are in the gaps between the transoms. The foot goes
    on down beside the post and laps on its side, as thick as the post is there, and the head takes the wing transom's tenon."""

    def __init__(self, T, P):
        self.T, self.P = T, P
        self.depth = T.depth

    def plan(self, spans):
        """The joints' heights, from the transoms' own."""
        T, P = self.T, self.P
        gap = lambda k: 0.5 * (spans[k - 1][1] + (spans[k][0] if k < len(spans) else T.yb))
        self.butt, self.scarf = gap(P["butt"]["over"]), [gap(k) for k in P["scarf"]["over"]]
        s = P["butt"]["slant"] / 2
        self.spans = [(T.fp_y0 - P["lap"], self.butt + s), (self.butt - s, self.scarf[1]), (self.scarf[0], T.yb)]

    @staticmethod
    def name(k, side):
        return f"fashion piece {k + 1} {side.strip()}"

    def fore(self, side, y):
        """The length whose fore face is at height y."""
        return self.name(int(y > self.spans[0][1]) + int(y > self.spans[2][0]), side)

    def build(self, ship, ys):
        T, names = self.T, []
        xa = lambda y: float(T.H.x_after(y))
        for side, sg in (("starboard", 1), ("port", -1)):
            m = M.loft([T._side(r, sg) for r in self._rings(ys)])
            low, rest = self._cut(m, *((xa(y) + d, y) for y, d in ((self.spans[1][0], 0.0), (self.spans[0][1], self.depth))))
            (y0, y1), nib = self.scarf, self.P["scarf"]["nib"] * self.depth
            below, rest = M.split(rest, (0, 1, 0), y0)
            between, above = M.split(rest, (0, 1, 0), y1)
            aft, fore = self._cut(between, (xa(y1) + nib, y1), (xa(y0) + self.depth - nib, y0))
            for k, mesh in enumerate((low, glued(below, aft, y0, fore), glued(fore, above, y1, aft))):
                nm = self.name(k, side)
                names.append(nm)
                own, F = np.unique(mesh.F, return_inverse=True)                   # (a split keeps the other part's points)
                ship.add(Timber(nm, "fashion piece", 2, M.Mesh(mesh.V[own], F.reshape(-1, 3)), grain=(-T.B.k, 1, 0), group="transom"))
            a, b, c = names[-3:]
            ship.join(a, b, "butt", note="a slanting butt, nailed")
            ship.join(b, c, "scarf", note="a flat scarf, the upper length before the lower, nailed", pins=[("nail", *q, 0.012) for q in self._through(sg, [np.interp(t, [0, 1], self.scarf) for t in (0.2, 0.5, 0.8)])])
            ship.join(a, "sternpost", "lap", note="its foot lapped on the post's side", pins=[("nail", *self._into_post(y, sg), 0.012) for y in (T.fp_y0 - 0.06, T.fp_y0 - 0.14)])
            ship.join(c, "yugo", "tenon", note="the wing transom's tenon in its head", pins=[(what, *q, d) for (what, d), q in zip((("treenail", 0.028), ("nail", 0.012)), self._through(sg, [T.yb - 0.5 * self.P["tenon"]["long"]] * 2, (0.25, 0.55)))])
        return names

    @staticmethod
    def _cut(m, p, q):
        """(what lies below or abaft, the rest) of a mesh cut by the plane across her through two points (x, y), the first abaft."""
        n = np.array([p[1] - q[1], q[0] - p[0], 0.0])
        n = n / np.linalg.norm(n)
        return M.split(m, n, float(n[:2] @ p))

    def _slot(self, y):
        """The mortise at height y: its after and fore side, the fashion piece's inner face there, and its outer end."""
        T, Q, E = self.T, self.P["tenon"], self.T._edge(y)
        xs = E[0, 0] + 0.5 * self.depth + np.array([-0.5, 0.5]) * Q["thick"]
        return xs, np.interp(xs, E[[0, -1], 0], E[[0, -1], 2]), E[1, 2] - Q["shoulder"]

    def _rings(self, ys):
        """The whole piece's level sections (starboard), its foot beside the post first."""
        T, n, lap = self.T, self.T.whole["halved"], self.P["lap"]
        y0, ym, w = T.fp_y0, T.yb - self.P["tenon"]["long"], T.B.w2

        def foot(y):
            x = float(T.H.x_after(y))
            xs = x + np.minimum(np.linspace(0, T.depth, 7), n)                    # the whole section's columns
            return np.array([[x, y, w], *([q, y, max(T._si_z(q + 1e-4 * (q == x), y), w)] for q in xs), [x + n, y, w]])

        def ring(y, slot=None):
            E = foot(y) if y < y0 - 1e-9 or slot == "foot" else T._edge(y)
            if slot in (None, "foot"):
                return np.vstack([E, E[[-1] * 4]])
            (x1, x2), (z1, z2), z = self._slot(y)
            at = (z, z) if slot == "cut" else (z2, z1)
            return np.vstack([E, [[x2, y, z2], [x2, y, at[0]], [x1, y, at[1]], [x1, y, z1]]])
        up = [y for y in ys if y0 < y < ym - 1e-6]
        return [*(ring(y) for y in np.linspace(y0 - lap, y0, 5)[:-1]), ring(y0, "foot"), ring(y0), *(ring(y) for y in up), ring(ym), ring(ym, "line"), ring(ym, "cut"), ring(T.yb, "cut")]

    def tenon(self, sg):
        """The wing transom's tenon in one fashion piece's head."""
        def ring(y):
            (x1, x2), (z1, z2), z = self._slot(y)
            return self.T._side(np.array([[x1, y, z1], [x1, y, z], [x2, y, z], [x2, y, z2]]), sg)
        return M.loft([ring(self.T.yb - self.P["tenon"]["long"]), ring(self.T.yb)])

    def _through(self, sg, ys, across=(0.5, 0.5, 0.5)):
        """What is driven from the fore face aft at some heights: [(from, to)], `across` the breadth."""
        out = []
        for y, f in zip(ys, across):
            E = self.T._edge(y)
            z = (1 - f) * E[[0, -1], 2] + f * E[[1, -2], 2]
            out.append(([E[-1, 0], y, sg * z[1]], [E[0, 0] + 0.03, y, sg * z[0]]))
        return out

    def _into_post(self, y, sg):
        x, w = float(self.T.H.x_after(y)) + 0.5 * self.T.whole["halved"], self.T.B.w2
        return [x, y, sg * float(self.T._si_z(x, y))], [x, y, sg * 0.3 * w]


class StandingKnees:
    """Two upright knees on the wing transom: one arm on its top, the other up the side counter timber's inner face
    (`transom.whole.standing`)."""

    def __init__(self, inner, transom):
        self.bed, self.T = inner.bed, transom

    def build(self, ship):
        T, K = self.T, self.T.whole and self.T.whole.get("standing")
        for side, sg in (("starboard", 1), ("port", -1)) if K else ():
            R = self._rings(K)
            nm = f"yugo knee {side}"
            ship.add(Timber(nm, "knee", 5, M.loft([T._side(r, sg) for r in R]), grain=(0, 0, 1), group="transom"))
            at = lambda i, j, e: R[i][[j, j + 1]].mean(0) * [1, 1, sg] + e
            ship.join(nm, "yugo", "knee", note="its arm bolted down on the wing transom", pins=[("bolt", at(i, 2, 0.0), at(i, 0, [0, -0.25, 0]), 0.025) for i in (1, 2)])
            ship.join(nm, f"side counter timber {side}", "knee", gap=self.bed, note="its arm bolted to the timber's inner face", pins=[("bolt", at(i, 2, 0.0), at(i, 0, [0, 0, sg * 0.25]), 0.025) for i in (-3, -2)])

    def _rings(self, K):
        """Sections across the knee from its level arm's end to its upper arm's (starboard): the side against the timbers, then the other."""
        T, t, r = self.T, K["moulded"], K["throat"]
        y0, half = T.yb + T.yh, K["sided"] / 2
        if K["across"] < 2 * (t + r):
            raise AssertionError("transom.whole.standing: its level arm is too short for its throat")

        def ring(yo, zo, yi, zi):
            x = [float(T.H.x_after(y)) + 0.5 * T.depth for y in (yo, yi)]
            return np.array([[x[0] - half, yo, zo[0]], [x[0] + half, yo, zo[1]], [x[1] + half, yi, zi[1]], [x[1] - half, yi, zi[0]]])

        def face(y):
            """The side counter timber's inner face at the knee's after and fore side."""
            E = T._edge(y)
            return np.interp(E[0, 0] + 0.5 * T.depth + np.array([-half, half]), E[[0, -1], 0], E[[0, -1], 2]) - self.bed
        c = face(y0)
        level = [(c.min() - K["across"], K["tip"]), (c.min() - 0.5 * K["across"], 0.5 * (K["tip"] + t)), (c.min() - t - r, t)]
        up = np.linspace(y0 + t + r, y0 + K["up"], 7)
        thick = np.interp(up, [up[0], up[-1]], [t, K["tip"]])
        m = face(up[0])
        return [*(ring(y0, [z, z], y0 + h, [z, z]) for z, h in level), ring(y0, c, y0 + t + 0.5 * r, 0.5 * (c + m) - t - 0.5 * r),
                *(ring(y, face(y), y, face(y) - h) for y, h in zip(up, thick))]


class Crotch:
    """The V-timber at the foot of the flat stern: its foot on the sternpost's shoulder, notched over what goes on up of the post,
    its arms up the fashion pieces' inner faces under the lowest transom."""
    NAME = "stern crotch"

    def __init__(self, T, P):
        self.T, self.P = T, P
        self.foot = T.fp_y0 - P["below"]
        self.top = self.foot + P["high"]

    def build(self, ship, ys):
        """The timber, its arms on the fashion pieces' own heights ys. Gives (its name, from, to)."""
        ship.add(Timber(self.NAME, "transom", 2, self._mesh(ys[ys <= self.top - self.P["tip"]]), grain=(0, 0, 1), group="transom"))
        ship.join(self.NAME, "sternpost", "notch", note="its foot on the post's shoulder, halved over the post above it, nailed")
        for side in ("starboard", "port"):
            for fp in self.T.fashion_over(side, self.foot, self.top):
                ship.join(self.NAME, fp, "fay", note="its arm up the fashion piece's inner face, nailed")
        return self.NAME, self.foot, self.top

    def _mesh(self, ys):
        T, w, n, f, throat = self.T, self.T.B.w2, self.T.whole["halved"], self.foot, self.foot + self.P["throat"]
        xa = lambda y: float(T.H.x_after(y))
        E = [T._edge(y) for y in ys]
        tip = E[-1][0, 2], E[-1][-1, 2]                      # the arms' ends, at the after and the fore face
        top = lambda z, k: throat + (self.top - throat) * z / tip[k]

        def ring(bottom, z, aft=0.0):
            """A section across an arm: its underside's and its sides' places at the after and the fore face."""
            t = [top(q, k) for k, q in enumerate(z)]
            t[0] += aft / T.depth * (t[1] - t[0])            # the notch's corner on the line of its upper side
            return np.array([[xa(bottom) + aft, bottom, z[0]], [xa(bottom) + T.depth, bottom, z[1]], [xa(t[1]) + T.depth, t[1], z[1]], [xa(t[0]) + aft, t[0], z[0]]])
        arm = [ring(y, (e[0, 2], e[-1, 2])) for y, e in zip(ys[::-1], E[::-1])]
        half = [*arm, ring(ys[0], (w, w)), ring(ys[0], (w, w), n), ring(f, (w, w), n)]
        return M.loft([*half, ring(f, (0.0, 0.0), n), *(r * [1, 1, -1] for r in half[::-1])])


class LodgingKnees:
    """Level knees in the corners between some of the transoms and the side's frames: one arm on the transom's fore face, the other
    forward along the frames' inside (`transom.whole.knees`)."""

    def __init__(self, inner, transom):
        self.I, self.T = inner, transom

    def build(self, ship):
        K = self.T.whole and self.T.whole.get("knees")
        for q in K["on"] if K else []:
            nm, y0, _ = next(b for b in self.T.beams if b[0] == f"transom {q['transom']}")
            self._pair(ship, nm, y0, K, q)

    def _pair(self, ship, beam, y0, K, q):
        """The two knees on one transom, level with its underside."""
        I, y1 = self.I, y0 + K["sided"]
        R, x0, x1 = self._rings(y0, y1, K, q)
        m = M.loft(R)
        for side, mesh in (("starboard", m), ("port", M.mirrored(m))):
            nm = f"{beam} knee {side}"
            ship.add(Timber(nm, "knee", 5, mesh, grain=(1, 0, 0), group="transom"))
            ship.join(nm, beam, "knee", gap=I.bed, note="its arm bolted to the transom's fore face")
            ship.join(nm, self.T.fashion_at(side, 0.5 * (y0 + y1)), "knee", gap=I.bed, note="its corner against the fashion piece")
            for tn in I._frame_pieces(x0, x1, y0, y1, "CS", " " + side, least=0.025):
                ship.join(nm, tn, "knee", gap=I.bed, note="its long arm bolted to the frame")

    def _rings(self, y0, y1, K, q):
        """(level sections, the long arm's after and fore end)."""
        I, T, t, r = self.I, self.T, K["moulded"], K["throat"]
        ys = np.linspace(y0, y1, I.n)
        corner = [float(T.H.x_after(y)) + T.depth + I.bed for y in ys]
        a, e = corner[0], corner[0] + q["along"]             # the lowest height's corner lies furthest forward
        xs = I.L.xs[(I.L.xs > corner[-1] - 0.3) & (I.L.xs < e + 0.3)]
        xs = np.array([x for x in xs if not I.L.col(x).free])
        Z = np.array([I._clamp_face(I.L.col(x), y0, y1)[:, 2] for x in xs]) - I.bed
        out = [*xs[(xs > a + 0.02) & (xs < e - 0.02)], e]
        back = [x for x in out[::-1] if x > a + t + r + 0.02]
        rings, end = [], float(np.interp(a, xs, Z[:, 0])) - q["across"]
        for j in range(0, I.n, (I.n - 1) // 2):
            z, c, y = lambda x: float(np.interp(x, xs, Z[:, j])), corner[j], ys[j]
            s = c + t + r                                    # where the throat leaves the long arm
            P = [(c, end), (c, z(c)), *((x, z(x)) for x in out), *((x, z(x) - t) for x in back), (s, z(s) - t), (c + t, z(s) - t - r), (c + t, end)]
            rings.append(np.array([[x, y, v] for x, v in P]))
        return rings, a, e
