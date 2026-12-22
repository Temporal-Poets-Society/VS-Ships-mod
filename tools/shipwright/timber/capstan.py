"""Stage 10: the capstan (`capstan` in construction.json): it turns upright on its spindle, which goes through partners in its
deck (`Inner` cuts the beam and lays them) down to a step on the deck below, a timber `block` (along her, across, high) that lies across
the boards, or whose ends go down through them on to two `carlings` let in between the beams under it.

Its barrel has 12 sides, a `head` [over the deck, thickness] wider than the rest, and `whelps` on every second side. Through the head
go `holes` {at: heights over the deck, wide}, turned a third from each other, for the bars, which are put in to heave and are not
built. Everything stands in the middle of its `cell`.
"""
import numpy as np

from . import mesh as M
from .parts import Timber, near, settle, stand, step
from .rig import SIDES


def prism(x, levels, n, phase):
    """Rings of n points at (height, radius to the flats)."""
    a = (np.arange(n) + phase) * 2 * np.pi / n
    k = 1.0 / np.cos(np.pi / n)
    m = M.loft([np.stack([x + r * k * np.cos(a), np.full(n, y), r * k * np.sin(a)], 1) for y, r in levels])
    return m if m.volume() > 0 else m.flipped()


class StepCarlings:
    """What the step's ends stand on (Red Bay 24M, Parks Canada 2007 III-190, 199: notched over two carlings): `apart` from middle to
    middle, `size` across and high, flush with the beams between which they lie. The board over them ends at the step."""

    def __init__(self, C):
        K = C.get("capstan") or {}
        self.P, self.C, self.K = K.get("carlings"), C, K

    def foot(self):
        """(how long the step's end is that goes down through the deck, a board's breadth to its seam, how deep); None on the boards."""
        if not self.P:
            return None
        half, bw = self.K["block"][1] / 2, self.C["decks"]["board"]
        return half - (np.ceil(half / bw - 0.5 - 1e-6) - 0.5) * bw, self.C["scantlings"]["deckPlank"]

    def span(self):
        x, a = self.K["cell"] + 0.5 - self.C["grid"]["offset"][0], self.K["block"][0] / 2
        return x - a, x + a

    def holes(self):
        """The openings in the boards for the step's ends, as `Inner.cuts` has them."""
        if not self.P:
            return []
        half, (long, _) = self.K["block"][1] / 2, self.foot()
        return [(self.K["step"], *self.span(), *sorted((sg * (half - long), sg * half))) for sg in (-1, 1)]

    def build(self, ship, deck, beams, top):
        """Between each two beams next to each other that the step reaches in between."""
        (a, b), (wide, high) = self.span(), self.P["size"]
        E, n = sorted(beams), 0
        for (p, x0), (x1, q) in zip(E, E[1:]):
            if min(x1, b) - max(x0, a) < 0.02:
                continue
            n += 1
            for side, sg in (("starboard", 1), ("port", -1)):
                z = sg * self.P["apart"] / 2
                nm = f"{deck} carling {n} under the capstan {side}"
                ship.add(Timber(nm, "partner", 5, M.box((x0, top - high, z - wide / 2), (x1, top, z + wide / 2)), grain=(1, 0, 0), group=f"{deck} deck"))
                for bn, t in near(ship, nm, ("beam",), 1e-4):
                    ship.join(nm, bn, "butt", note="its end let in to the beam")

    def join(self, ship, step):
        """The step over what its ends stand on, and the boards that end at it."""
        for n, _ in near(ship, step, ("partner", "beam"), 1e-4):
            ship.join(step, n, "notch", note="its end notched over the carling and the deck's plank" if " carling " in n else "its ends on the beam between the carlings")
        for n, _ in near(ship, step, ("deck plank",), 1e-4):
            ship.join(step, n, "butt", note="the board ends at the step")
        settle(ship, [step])


class Capstan:
    def __init__(self, inner, C):
        self.I, self.C, self.P = inner, C, C.get("capstan")

    def build(self, ship):
        P = self.P
        if not P:
            return
        O, XS, u = self.I.H.O, self.I.H.XS, self.I.H.O.under
        xg = P["cell"] + 0.5
        x, y0, y1 = xg + XS, O.floor(P["deck"], xg) - u, O.floor(P["step"], xg) - u
        add = lambda nm, m, grain=(0, 1, 0): ship.add(Timber(nm, "capstan", 10, m, grain=grain, group="capstan"))
        carlings = StepCarlings(self.C)
        block = step(add, "capstan step", x, y1, P["block"], carlings.foot())
        stand(ship, "capstan step", y1, "fay", "bolted to the deck below")
        if carlings.P:
            carlings.join(ship, "capstan step")
        foot = y0 + 0.02
        s = np.cos(np.pi / SIDES)                            # the partners' opening is measured to the corners
        add("capstan spindle", prism(x, [(y1 + block, P["spindle"] / 2 * s), (foot, P["spindle"] / 2 * s)], SIDES, 0.0))
        ship.join("capstan spindle", "capstan step", "tenon", note="it turns in its step")
        for side in ("starboard", "port"):
            ship.join("capstan spindle", f"{P['deck']} capstan partner {side}", "wedged", gap=self.I.wedge, note="it turns in the deck's partners")
        r, (hy, hd) = P["across"] / 2, P["head"]
        # cut at each hole: under it, its two cheeks, over it
        at, hw = [y0 + h for h in P["holes"]["at"]], P["holes"]["wide"] / 2
        low = [(foot, r), (y0 + hy - 0.06, r), (y0 + hy, hd / 2)]
        add("capstan", prism(x, [*low, (at[0] - hw, hd / 2)], 12, 0.5))
        under = ["capstan"]
        for i, y in enumerate(at):
            a = i * np.pi / len(at)
            n, whole, cheeks = np.array([-np.sin(a), 0.0, np.cos(a)]), prism(x, [(y - hw, hd / 2), (y + hw, hd / 2)], 12, 0.5), []
            for tag, sg in (("one", 1), ("other", -1)):
                cheeks.append(f"capstan head {i + 1} {tag} cheek")
                add(cheeks[-1], M.split(whole, sg * n, float(sg * n @ [x, 0, 0]) + hw)[1])
            over = f"capstan head {i + 1}"
            add(over, prism(x, [(y + hw, hd / 2), (at[i + 1] - hw if i + 1 < len(at) else y0 + P["height"], hd / 2)], 12, 0.5))
            for c in cheeks:
                for other in (*under, over):
                    ship.join(c, other, "fay", note="one log, drawn in pieces round the bars' holes")
            under = [over]
        ship.join("capstan", "capstan spindle", "butt", note="one with its spindle (drawn in two)")
        wide, deep = P["whelp"]
        turn = lambda m, a: M.Mesh((m.V - [x, 0, 0]) @ np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]) + [x, 0, 0], m.F)
        for i in range(P["whelps"]):
            b = r + deep
            R = [np.array([[x + r, y, -wide / 2], [x + r, y, wide / 2], [x + q, y, wide / 2], [x + q, y, -wide / 2]])
                 for y, q in ((foot + 0.08, b + 0.04), (foot + 0.4, b), (y0 + hy - 0.07, b))]
            m = M.loft(R)
            add(f"capstan whelp {i + 1}", turn(m if m.volume() > 0 else m.flipped(), i * 2 * np.pi / P["whelps"]))
            ship.join(f"capstan whelp {i + 1}", "capstan", "fay", note="nailed to the barrel")
