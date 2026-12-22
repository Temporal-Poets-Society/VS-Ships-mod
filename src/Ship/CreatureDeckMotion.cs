using System;
using System.Collections.Generic;

namespace Hansa
{
    /// <summary>
    /// An animal's own movement (its AI and gravity stay vanilla's) taken against the ship. Vanilla gives a creature one
    /// square box as long as the animal (an elk's 1.3), which can't pass her 0.82 entry ports or turn in her hold. Aboard,
    /// its body is that length along its heading and half of it across, boxed in her frame as it turns. It turns where the
    /// turned body fits; where it doesn't it squares itself to her timbers (lines up with a gate or a hatchway); and walking
    /// into an opening a little to one side it eases over into the gap.
    /// </summary>
    public sealed class CreatureDeckMotion : DeckBody
    {
        /// <summary>A step it walks up on deck, how far it's eased sideways into a gap in a tick, and how far it looks for the gap.</summary>
        public const double Step = 0.5, Ease = 0.05, EaseReach = 0.3;
        /// <summary>How high it hops from the quay onto her sill when she's lifted on a swell.</summary>
        public const double Hop = 1.0;
        const double EaseEvery = 0.025, Same = 1e-8, Quarter = Math.PI / 2;

        public readonly double Length, Width;

        public CreatureDeckMotion(double x, double y, double z, double length, double height, double width, double yaw = 0) : base(x, y, z, 0, 0, height)
        {
            Length = length;
            Width = Math.Min(width, length);
            Body(yaw, out HalfX, out HalfZ);
        }

        /// <summary>A creature by its vanilla box: its side the length, half that the width.</summary>
        public static CreatureDeckMotion Of(double x, double y, double z, double boxSide, double boxHeight, double yaw) =>
            new(x, y, z, Math.Max(.1, boxSide), Math.Max(.1, boxHeight), Math.Max(.1, boxSide) / 2, yaw);

        /// <summary>The body's half extents in her frame headed along yaw (vanilla: walking toward (sin yaw, cos yaw)).</summary>
        public void Body(double yaw, out double hx, out double hz)
        {
            double s = Math.Abs(Math.Sin(yaw)), c = Math.Abs(Math.Cos(yaw));
            hx = (s * Length + c * Width) / 2;
            hz = (c * Length + s * Width) / 2;
        }

        static double Squared(double yaw) => Math.Round(yaw / Quarter) * Quarter;

        bool Fits(VoxelGrid g, double x, double y, double z, double hx, double hz) => !g.Collides(x - hx, y + .001, z - hz, x + hx, y + Tall, z + hz);

        bool Supported(VoxelGrid g) => g.Collides(X - HalfX, Y - .04, Z - HalfZ, X + HalfX, Y - .001, Z + HalfZ);

        /// <summary>Turn the body to its heading where it fits, else square it to her timbers; else it stays as it was.</summary>
        public void Turn(VoxelGrid g, double yaw)
        {
            if (!TurnTo(g, yaw)) TurnTo(g, Squared(yaw));
        }

        bool TurnTo(VoxelGrid g, double yaw)
        {
            Body(yaw, out double hx, out double hz);
            if (!Fits(g, X, Y, Z, hx, hz)) return false;
            HalfX = hx; HalfZ = hz;
            return true;
        }

        /// <summary>
        /// Catch a creature stepping aboard at the start of its move: its body turned to its heading or squared to her (either
        /// way: so it may have been saved), on its feet or hopped up onto her sill (sill: her deck's level at her entry ports;
        /// hop: how far below it the creature's feet may be, <see cref="Hop"/> for one standing on the quay, 0 for one
        /// swimming), and set over by up to <see cref="EaseReach"/> into an opening it's walking into. Only onto the sill: never
        /// up onto her rail or a wale. False: it isn't over her, or there's no room for it there.
        /// </summary>
        public bool Catch(VoxelGrid g, double yaw, double hop = 0, double sill = double.NaN)
        {
            double x0 = X, y0 = Y, z0 = Z, lift = sill - y0 > 1e-6 && sill - y0 <= hop + 1e-9 ? sill - y0 : 0;
            // (most that are near her aren't over her at all: nothing of her under anywhere it could be set)
            double wide = (Length + Width) / 2 + EaseReach;
            if (!g.Collides(x0 - wide, g.OY, z0 - wide, x0 + wide, y0 + lift + .01, z0 + wide)) return false;
            for (int turn = 0; turn < 3; turn++)
            {
                double a = turn == 0 ? yaw : Squared(yaw) + (turn - 1) * Quarter;
                Body(a, out double hx, out double hz);
                bool alongX = Math.Abs(Math.Sin(Squared(a))) > .5;
                for (int hopped = 0; hopped <= (lift > 0 ? 1 : 0); hopped++)
                    for (double s = 0; s <= EaseReach + 1e-9; s += EaseEvery)
                        for (int sign = 1; sign >= (s == 0 ? 1 : -1); sign -= 2)
                        {
                            double x = x0 + (alongX ? 0 : sign * s), y = y0 + hopped * lift, z = z0 + (alongX ? sign * s : 0);
                            if (!Fits(g, x, y, z, hx, hz)) continue;
                            X = x; Y = y; Z = z; HalfX = hx; HalfZ = hz;
                            if (!Over(g)) continue;
                            OnGround = Supported(g);
                            return true;
                        }
            }
            X = x0; Y = y0; Z = z0;
            return false;
        }

        /// <summary>Is it inside her: her timbers on both sides of it, across her, below its feet (not out over her side).</summary>
        public bool Inside(VoxelGrid g) =>
            g.Collides(X - .01, Y - 1, Z, X + .01, Y - .05, g.MaxZ) && g.Collides(X - .01, Y - 1, g.OZ, X + .01, Y - .05, Z);

        /// <summary>Is it standing on a floor: under each corner of its body.</summary>
        public bool Standing(VoxelGrid g)
        {
            for (int corner = 0; corner < 4; corner++)
            {
                double x = X + ((corner & 1) * 2 - 1) * (HalfX - .05), z = Z + ((corner >> 1) * 2 - 1) * (HalfZ - .05);
                if (!g.Collides(x - .04, Y - .04, z - .04, x + .04, Y - .001, z + .04)) return false;
            }
            return true;
        }

        /// <summary>Its own move, as far as she lets it. False: nothing of her is under it any more.</summary>
        public bool Move(VoxelGrid g, double dx, double dy, double dz)
        {
            double fell = Go(g, 1, dy);
            OnGround = dy < 0 && fell - dy > Same || Supported(g);
            bool footed = OnGround;
            double x0 = X, z0 = Z;
            dx -= Go(g, 0, dx);
            dz -= Go(g, 2, dz);
            bool Stopped() => Math.Abs(dx) > Same || Math.Abs(dz) > Same;
            // up a step, where there's room over it (not through a deck or a low beam)
            if (footed && Stopped() && Math.Abs(Reach(g, 1, Step) - Step) < Same)
            {
                Y += Step;
                if (Math.Abs(Go(g, 0, dx)) + Math.Abs(Go(g, 2, dz)) < Same) Y -= Step;
                else { Go(g, 1, -Step); dx = dz = 0; }
            }
            if (Stopped()) EaseInto(g, dx, dz);
            // down a step at once, so it's footed again on the lower floor and the next one is judged from there; but not into
            // a hatchway or off a deck's edge inside her, a drop deeper than a step (out through her entry port it goes)
            if (footed && !Supported(g))
            {
                double down = Reach(g, 1, -(Step + .01));
                if (down + Step + .01 > Same) Y += down;
                else if (Inside(g)) { X = x0; Z = z0; }
            }
            OnGround = Supported(g);
            return Over(g);
        }

        /// <summary>Into an opening a little to one side (a gate, a hatchway): over toward the gap a little each tick, on through once lined up.</summary>
        void EaseInto(VoxelGrid g, double dx, double dz)
        {
            int main = Math.Abs(dx) >= Math.Abs(dz) ? 0 : 2, side = 2 - main;
            double on = main == 0 ? dx : dz;
            if (Math.Abs(on) < 1e-4) return;
            for (double s = EaseEvery; s <= EaseReach + 1e-9; s += EaseEvery)
                for (int sign = 1; sign >= -1; sign -= 2)
                {
                    if (Math.Abs(Reach(g, side, sign * s) - sign * s) > Same) continue;
                    double x = X, z = Z;
                    Shift(side, sign * s);
                    bool gap = Math.Abs(Reach(g, main, on)) > 1e-4;
                    X = x; Z = z;
                    if (!gap) continue;
                    Go(g, side, Math.Min(s, Ease) * sign);
                    if (s <= Ease + 1e-9) Go(g, main, on);
                    return;
                }
        }

        // ------------------------------------------------------------------ slung through a hatch

        /// <summary>
        /// The way an animal is slung through a hatch's opening (x0..x1 × z0..z1, its deck's top at deck), as points
        /// (ship-local feet; the last carries its body's heading): from the deck beside the opening up over the coaming, across
        /// and down through it to the floor below; or from under it up and onto the deck beside it. Its body goes through
        /// lengthwise and must reach a floor under all four corners (the hold ladder standing in the opening is in the way).
        /// Null, and why (a lang key).
        /// </summary>
        public static List<double[]> Sling(VoxelGrid g, CreatureDeckMotion m, double x0, double z0, double x1, double z1, double deck, double clear, out string why)
        {
            double top = deck + clear;
            double gapX = Math.Max(0, Math.Max(x0 - m.X, m.X - x1)), gapZ = Math.Max(0, Math.Max(z0 - m.Z, m.Z - z1)), gap = Math.Sqrt(gapX * gapX + gapZ * gapZ);
            bool down = m.Y > deck - .6;
            why = "ships:sling-too-far";
            if (down && (Math.Abs(m.Y - deck) > .6 || gap > 1.5)) return null;
            var column = SlingColumn(g, m, x0, z0, x1, z1, deck, top, out bool fits);
            why = fits ? "ships:sling-blocked" : "ships:sling-too-small";
            if (column == null) return null;
            var path = new List<double[]> { new[] { m.X, m.Y, m.Z } };
            if (down) path.AddRange(new[] { new[] { m.X, top, m.Z }, new[] { column[0], top, column[2] }, column });
            else
            {
                // it stands under the opening
                why = "ships:sling-not-under";
                if (Math.Abs(m.Y - column[1]) > .6 || gap > .5) return null;
                var spot = SlingSpot(g, m, (x0 + x1) / 2, (z0 + z1) / 2, deck);
                why = "ships:sling-no-room";
                if (spot == null) return null;
                path.AddRange(new[] { new[] { column[0], m.Y, column[2] }, new[] { column[0], top, column[2] }, new[] { spot[0], top, spot[2] }, spot });
            }
            why = null;
            return path;
        }

        /// <summary>Where its body comes down through the opening onto a floor, nearest the animal: lengthwise along the opening's longer side first.</summary>
        static double[] SlingColumn(VoxelGrid g, CreatureDeckMotion m, double x0, double z0, double x1, double z1, double deck, double top, out bool fits)
        {
            var body = new CreatureDeckMotion(x0, top, z0, m.Length, m.Tall, m.Width);
            double[] column = null;
            double best = double.MaxValue;
            fits = false;
            double first = x1 - x0 >= z1 - z0 ? Quarter : 0;
            foreach (double a in new[] { first, Quarter - first })
            {
                body.Body(a, out double hx, out double hz);
                if (x1 - x0 < 2 * hx - 1e-9 || z1 - z0 < 2 * hz - 1e-9) continue;
                fits = true;
                body.HalfX = hx; body.HalfZ = hz;
                for (double x = x0 + hx; x <= x1 - hx + 1e-9; x += .125)
                    for (double z = z0 + hz; z <= z1 - hz + 1e-9; z += .125)
                    {
                        body.X = x; body.Y = top; body.Z = z;
                        if (body.Stuck(g)) continue;
                        body.Go(g, 1, g.OY - top);
                        double d = (x - m.X) * (x - m.X) + (z - m.Z) * (z - m.Z);
                        if (d >= best || body.Y > deck - 1.5 || !body.Standing(g)) continue;
                        best = d;
                        column = new[] { x, body.Y, z, a };
                    }
            }
            return column;
        }

        /// <summary>Where it's set on the deck beside the opening: as near as there's room.</summary>
        static double[] SlingSpot(VoxelGrid g, CreatureDeckMotion m, double ox, double oz, double deck)
        {
            for (double r = 1; r <= 3.5 + 1e-9; r += .25)
                for (int k = 0; k < 32; k++)
                {
                    double around = k / 2 * Math.PI / 8, a = k % 2 * Quarter;
                    var s = new CreatureDeckMotion(ox + r * Math.Sin(around), deck, oz + r * Math.Cos(around), m.Length, m.Tall, m.Width, a);
                    if (!s.Stuck(g) && s.Standing(g)) return new[] { s.X, deck, s.Z, a };
                }
            return null;
        }
    }
}
