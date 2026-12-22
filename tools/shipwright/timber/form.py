"""The midbody-ends hull form: a parallel middle body with superellipse ends, a stem table, a post with a counter and an
upright transom, every constant from a ship's outline (outline.py). Also the sheer: the side's top along her length."""
import numpy as np


def smooth(a, b, t):
    """Smoothstep from a to b as t goes 0 to 1 (clamped)."""
    t = min(max(t, 0.0), 1.0)
    t = t * t * (3 - 2 * t)
    return a + (b - a) * t


def sheer(segments, x):
    """The side's top at x (array) from a design's form.sheer: segments from the stern forward, each from where the one
    before ends to its own 'to', reaching its 'top' by its ease from the top before it. The first runs from her stern;
    past the last the side holds its top (or, with 'extend', the last curve goes on)."""
    x = np.asarray(x, float)
    y = np.full_like(x, segments[-1]["top"])
    x0, top0 = -np.inf, segments[0]["top"]
    for n, s in enumerate(segments):
        last = n == len(segments) - 1
        x1 = s["to"]
        m = (x > x0) & (x <= (np.inf if (last and s["extend"]) else x1)) if n else (x <= x1)
        ease, t = s["ease"], s["top"]
        if n == 0 or ease == "level":
            y[m] = t
        else:
            u = (x[m] - x0) / (x1 - x0)
            if ease == "line":
                y[m] = top0 + (t - top0) * u
            elif ease == "quadratic-out":
                y[m] = t + (top0 - t) * (1.0 - u) ** 2
            elif ease == "quadratic-in":
                y[m] = top0 + (t - top0) * u ** 2
            elif ease == "ellipse-out":
                # (a quarter ellipse: upright at its start, level at its end)
                y[m] = t + (top0 - t) * (1.0 - np.sqrt(np.clip(1.0 - (1.0 - u) ** 2, 0.0, 1.0)))
            elif ease == "ellipse-in":
                # (a quarter ellipse: level at its start, upright at its end)
                y[m] = top0 + (t - top0) * (1.0 - np.sqrt(np.clip(1.0 - u ** 2, 0.0, 1.0)))
            else:
                raise ValueError(f"unknown sheer ease {ease!r}")
        x0, top0 = x1, t
    return y


class Stretch:
    """Heights below `top` squeezed so the shape tables' 0 sits at the underside (form.midbodyEnds.stretch). `top`
    is a height, a level's name (with `levels`), or None."""

    def __init__(self, underside, top, levels=None):
        if isinstance(top, str):
            top = levels[top]
        self.u, self.t = underside, top

    def shape(self, y):
        """A real height to the shape tables' height."""
        if self.t is None or y >= self.t:
            return y
        return (y - self.u) * self.t / (self.t - self.u)

    def real(self, s):
        """A shape tables' height to the real height."""
        if self.t is None or s >= self.t:
            return s
        return self.u + s * (self.t - self.u) / self.t


def _interp_extrapolated(z, zs, vs):
    """Linear through a table, extended past its ends along its first and last segments."""
    if zs[0] <= z <= zs[-1]:
        return float(np.interp(z, zs, vs))
    if z < zs[0]:
        return float(vs[0] + (vs[1] - vs[0]) * (z - zs[0]) / (zs[1] - zs[0]))
    return float(vs[-1] + (vs[-1] - vs[-2]) * (z - zs[-1]) / (zs[-1] - zs[-2]))


def _ends_clustered(n):
    s = np.linspace(0.0, 1.0, n)
    return 0.5 - 0.5 * np.cos(np.pi * s)


class MidbodyEnds:
    """The midbody-ends method: a parallel middle body with superellipse ends, a stem table, a post with an optional
    counter and transom. Heights in the shape tables (section, stem, transom, fullness) are 'shape' heights; the
    waterlines are written at real heights (Stretch)."""

    def __init__(self, me, levels):
        self.me = me
        self.st = Stretch(levels["underside"], me["stretch"], levels)
        self.under = levels["underside"]
        s = me["stern"]
        self.sec_y, self.sec_b = me["section"]["y"], me["section"]["halfBreadth"]
        self.stem_y = [p[0] for p in me["stem"]]
        self.stem_x = [p[1] for p in me["stem"]]
        self.tr_y, self.tr_e = s["transom"]["y"], s["transom"]["halfWidth"]
        self.xm_a, self.xm_f = me["midbody"]
        self.post_hw = me["postHalfWidth"]
        self.profile = self._stern_profile()
        self._prof_y = [p[0] for p in self.profile]
        self._prof_x = [p[1] for p in self.profile]

    # the stern
    def post_line(self, y):
        """x of the sternpost's after face at real height y."""
        s = self.me["stern"]
        return s["postX"] - s["rake"] * (y - self.under)

    def _stern_profile(self):
        """The stern's after outline [(real y, x)] bottom up: the post, a counter rounding out from the post to the
        transom's foot (a quarter of a sine), then the transom upright to above the loft."""
        s = self.me["stern"]
        top = self.me["loftTop"] + 1.0
        if s.get("profile"):
            # the after face drawn point by point from the post's heel up (an S-curved upper stern)
            pr = [(float(y), float(x)) for y, x in s["profile"]]
            return [(self.under, self.post_line(self.under))] + [q for q in pr if q[0] > self.under]
        c = s["counter"]
        if not c:
            return [(self.under, self.post_line(self.under)), (top, self.post_line(top))]
        z0, z1, xt = c["postTop"], c["footY"], c["transomX"]
        x0 = self.post_line(z0)
        us = np.linspace(0.0, 1.0, c["points"])
        return ([(self.under, self.post_line(self.under))]
                + [(z0 + (z1 - z0) * u, x0 + (xt - x0) * np.sin(np.pi / 2 * u)) for u in us] + [(top, xt)])

    def stern_line(self, y):
        return float(np.interp(y, self._prof_y, self._prof_x))

    # the shape tables (shape heights)
    def B(self, s):
        return float(np.interp(s, self.sec_y, self.sec_b))

    def x_stem(self, s):
        return _interp_extrapolated(s, self.stem_y, self.stem_x)

    def x_post(self, s):
        """The post / transom plane at shape height s."""
        return self.stern_line(self.st.real(s))

    def e_transom(self, s):
        return float(np.interp(s, self.tr_y, self.tr_e)) if s >= self.tr_y[0] else 0.0

    def q_bow(self, s):
        a, b, over = self.me["fullness"]["bow"]
        return smooth(a, b, s / over)

    def p_bow(self, s):
        """The bow's p (how long a waterline holds its breadth before it rounds in), from `fullness.pBow` [at the keel,
        at the height, height] if given, else the shared p."""
        f = self.me["fullness"]
        if "pBow" not in f:
            return f["p"]
        a, b, over = f["pBow"]
        return smooth(a, b, s / over)

    def q_run(self, s):
        a, b, over = self.me["fullness"]["run"]
        return smooth(a, b, s / over)

    @staticmethod
    def g(u, p, q):
        u = np.clip(u, 0.0, 1.0)
        return (1.0 - u ** p) ** (1.0 / q)

    _t = np.linspace(0.0, 1.0, 1601)
    QUARTIC = np.stack([(1 - _t) ** 4, 4 * _t * (1 - _t) ** 3, 6 * _t ** 2 * (1 - _t) ** 2, 4 * _t ** 3 * (1 - _t), _t ** 4], 1)

    def curve(self, end, s, u):
        """A waterline's share of its breadth at u (0 on the master section, 1 at the end) from `curves`: one quartic
        Bezier whose first three control points lie on the full breadth, so the curvature grows from nothing at the
        master and nowhere jumps. `curves.bow` / `.run` give [a, b, d, c] at two heights, `low` and `high`: the second
        and third points at a and b of the length, the fourth at 1 - d of it and c of the breadth (the end's angle).
        Up from `low` they change by tanh(2 u), u the
        height's share of the way to `high`: no corner in the sections at either height."""
        K = self.me["curves"][end]
        (y0, low), (y1, high) = K["low"], K["high"]
        w = float(np.tanh(2.0 * max(s - y0, 0.0) / (y1 - y0)))
        a, b, d, c = (p + (q - p) * w for p, q in zip(low, high))
        return np.interp(np.clip(u, 0.0, 1.0), self.QUARTIC @ (0.0, a, b, 1.0 - d, 1.0), self.QUARTIC @ (1.0, 1.0, 1.0, c, 0.0))

    def middle(self, s):
        """Where the full section ends forward of the master (x 0) at a height: `curves.middle` [[height, x], [height,
        x]], changing smoothly between them; 0 without it."""
        M = self.me["curves"].get("middle")
        if not M:
            return 0.0
        (y0, x0), (y1, x1) = M
        u = float(np.clip((s - y0) / (y1 - y0), 0.0, 1.0))
        return x0 + (x1 - x0) * u ** 3 * (10 - 15 * u + 6 * u * u)

    def breadth(self, s, x):
        """The breadth a waterline is drawn from at x (array): the master section's, its tumblehome dying out toward
        the bow where `curves.tumble` {from, to, share} is given (the topsides stand up there)."""
        b = self.B(s)
        T = self.me["curves"].get("tumble")
        bm = max(self.sec_b)
        if not T or s <= self.sec_y[int(np.argmax(self.sec_b))]:
            return np.full_like(x, b)
        w = np.clip((x - T["from"]) / (T["to"] - T["from"]), 0.0, 1.0)
        w = w ** 3 * (10 - 15 * w + 6 * w * w)                     # no jump in curvature at either end
        return bm - (bm - b) * (1.0 - (1.0 - T["share"]) * w)

    def _edge_smoothed(self, s, sigma):
        """The transom's half-width (the post's below its foot) and the stern's after line, smoothed up and down by a
        Gaussian of `sigma` m."""
        q = np.linspace(-3.0, 3.0, 41)
        k = np.exp(-0.5 * q * q)
        k /= k.sum()
        y, Y, X = s + sigma * q, self._prof_y, self._prof_x
        e = np.where(y >= self.tr_y[0], np.interp(y, self.tr_y, self.tr_e), 0.0)
        x = np.interp(y, Y, X) + np.minimum(y - Y[0], 0.0) * (X[1] - X[0]) / (Y[1] - Y[0]) \
            + np.maximum(y - Y[-1], 0.0) * (X[-1] - X[-2]) / (Y[-1] - Y[-2])
        return float(k @ np.maximum(e, self.post_hw)), float(k @ x)

    PAST = 0.4                       # m the sides are carried on past the stern's face, for what is cut there

    def _half_breadth_curves(self, xs, yv):
        """half_breadth at one height where the form has `curves`. Abaft the stern's face (the caller cuts there) the
        sides run on straight for `PAST` m above the transom's foot."""
        s = self.st.shape(yv)
        xe = self.x_post(s)
        past = (xs < xe) & (xs >= xe - self.PAST)
        if past.any() and self.e_transom(s) > 0.0:
            h = self._half_breadth_curves(np.where(past, xe, xs), yv)
            a, b = self._half_breadth_curves(np.array([xe, xe + 0.05]), yv)
            h[past] = np.maximum(a + (xs[past] - xe) * (b - a) / 0.05, 0.0)
            return h
        xa, xs0 = self.x_post(s), self.x_stem(s)
        hood = self.me["curves"].get("hood")                       # where the planking meets the stem
        xf = _interp_extrapolated(s, hood[0], hood[1]) if hood else xs0
        e, _ = self.end_close(s)
        n = self.me["curves"].get("hoodHalf", self.post_hw)
        b = self.breadth(s, xs)
        h = np.zeros(len(xs))
        run = (xs >= xa) & (xs < 0.0)
        tf = self.me["curves"].get("transomFade")
        if tf:
            # the transom's edge drives the run beside it only: forward of it the edge's own turns (its foot on the
            # post, the counter's head) ease out over `over` m into the edge smoothed up and down by `sigma`
            w = np.clip((xs[run] - xa) / tf["over"], 0.0, 1.0)
            w = w ** 3 * (10 - 15 * w + 6 * w * w)
            es, xs_ = self._edge_smoothed(s, tf["sigma"])
            e, xa = e + (es - e) * w, xa + (xs_ - xa) * w
        h[run] = e + (b[run] - e) * self.curve("run", s, xs[run] / xa)
        bow = (xs >= 0.0) & (xs <= xf)
        m = self.middle(s)
        h[bow] = n + (b[bow] - n) * self.curve("bow", s, np.maximum(xs[bow] - m, 0.0) / (xf - m))
        h[(xs > xf) & (xs <= xs0)] = self.post_hw                  # the stem itself
        return h

    def end_close(self, s):
        ec = self.me["endClose"]
        et = self.e_transom(s)
        return max(et, self.post_hw), ec["base"] + ec["perTransom"] * min(et / ec["transomRef"], 1.0)

    def half_breadth(self, x, y):
        """The method's own half-breadth at points (x, y) (arrays, real heights): its curves at any x and height, not
        the waterlines sampled from them; 0 where she is not."""
        x = np.asarray(x, float)
        y = np.asarray(y, float)
        xb, yb = np.broadcast_arrays(x, y)
        out = np.zeros(xb.shape)
        p = self.me["fullness"]["p"]
        key = np.round(yb, 4)
        for yv in np.unique(key):
            sel = key == yv
            xs = xb[sel]
            if "curves" in self.me:
                out[sel] = self._half_breadth_curves(xs, float(yv))
                continue
            s = self.st.shape(float(yv))
            b = self.B(s)
            xf = self.x_stem(s)
            xa = self.x_post(s)
            e, delta = self.end_close(s)
            h = np.zeros(len(xs))
            arc = (xs >= xa - delta) & (xs < xa)
            h[arc] = e * np.sqrt(np.clip(1.0 - ((xa - xs[arc]) / delta) ** 2, 0.0, 1.0))
            run = (xs >= xa) & (xs < self.xm_a)
            h[run] = e + (b - e) * self.g((self.xm_a - xs[run]) / (self.xm_a - xa), p, self.q_run(s))
            mid = (xs >= self.xm_a) & (xs <= self.xm_f)
            h[mid] = b
            bow = (xs > self.xm_f) & (xs <= xf)
            h[bow] = self.post_hw + (b - self.post_hw) * self.g((xs[bow] - self.xm_f) / (xf - self.xm_f),
                                                               self.p_bow(s), self.q_bow(s))
            out[sel] = h
        return out

    def waterline(self, y):
        """The port half-breadths (xs, half-breadths) from the after end to the stem at real height y."""
        sm = self.me["sampling"]
        ec = self.me["endClose"]
        p = self.me["fullness"]["p"]
        s = self.st.shape(y)
        b = self.B(s)
        xf = self.x_stem(s)
        xa = self.x_post(s)
        e, delta = self.end_close(s)
        th = np.radians(np.linspace(ec["angle"], 0.0, ec["points"] + 1)[:-1])
        xs_c = xa - delta * np.sin(th)
        ys_c = e * np.cos(th)
        u = _ends_clustered(sm["aft"])
        xs_a = xa + (self.xm_a - xa) * u[:-1]
        xs_m = np.linspace(self.xm_a, self.xm_f, sm["mid"])[:-1]
        xs_f = self.xm_f + (xf - self.xm_f) * _ends_clustered(sm["fore"])
        xs = np.concatenate([xs_a, xs_m, xs_f])
        ys = np.full_like(xs, b)
        ma = xs < self.xm_a
        ys[ma] = e + (b - e) * self.g((self.xm_a - xs[ma]) / (self.xm_a - xa), p, self.q_run(s))
        mf = xs > self.xm_f
        ys[mf] = self.post_hw + (b - self.post_hw) * self.g((xs[mf] - self.xm_f) / (xf - self.xm_f), self.p_bow(s),
                                                            self.q_bow(s))
        return np.concatenate([xs_c, xs]), np.concatenate([ys_c, ys])
