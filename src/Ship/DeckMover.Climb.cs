using System;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>Climbing her ladders, ratlines and rope ladders.</summary>
    public partial class DeckMover
    {
        public const double ClimbSpeed = 2.2;
        /// <summary>How near a ladder's top (level, toward its foot) a walker gets onto it from its top: as near as its top exit, or this.</summary>
        public const double TopReach = 0.75;

        /// <summary>The ladder being climbed (null when walking), and how far up it (0 = bottom, 1 = top).</summary>
        public LadderDef Climbing;
        public double ClimbT;
        LadderDef rearm;     // the ladder just left: not grabbed again until you let go of the keys or walk away
        bool descendLatch;   // stepped off its top: whatever key walked you over the edge takes you down until you let go

        /// <summary>Ladders whose top can't be passed right now (their entry port gate is shut).</summary>
        public Func<LadderDef, bool> TopClosed;
        /// <summary>The hatch a ladder passes through is shut (<see cref="LadderDef.Through"/>).</summary>
        public Func<LadderDef, bool> ThroughClosed;
        /// <summary>The underside (ship-local y) of a shut hatch over a ladder's top, or NaN: the climber's head stops under it.</summary>
        public Func<LadderDef, double> CoverUnder;

        bool Shut(LadderDef l) => TopClosed?.Invoke(l) == true;
        bool FarFrom(double[] p) => Sq(p[0] - X) + Sq(p[1] - Y) + Sq(p[2] - Z) > 1.5 * 1.5;
        static double Sq(double v) => v * v;

        /// <summary>The level direction from a to b.</summary>
        static void Level(double[] a, double[] b, out double x, out double z)
        {
            x = b[0] - a[0]; z = b[2] - a[2];
            double l = Math.Sqrt(x * x + z * z);
            if (l < 1e-9) { x = 1; z = 0; return; }
            x /= l; z /= l;
        }

        static double[] PathPoint(LadderDef l, double t)
        {
            double[] a = l.Bottom, b = l.Top;
            return new[] { a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t };
        }

        /// <summary>The ladder we'd start climbing if we kept walking this way, or null.</summary>
        /// <param name="g">her collision, to know a walker stopped at a ladder's top by her (<see cref="StoppedAtTop"/>); null: not known</param>
        public LadderDef LadderAhead(LadderDef[] ladders, double wishX, double wishZ, out double startT, VoxelGrid g = null)
        {
            startT = 0;
            double wl = Math.Sqrt(wishX * wishX + wishZ * wishZ);
            if (ladders == null || wl < 1e-6) return null;
            wishX /= wl; wishZ /= wl;
            foreach (var l in ladders)
            {
                if (l == rearm) continue;
                // from its foot: walking into it (a ladder-stair from anywhere over its foot cell too: nobody walks up its treads)
                Level(l.ExitBottom, l.Bottom, out double ax, out double az);
                double px = l.Bottom[0] - X, pz = l.Bottom[2] - Z, along = px * ax + pz * az, side = Math.Abs(px * az - pz * ax);
                bool stair = l.Kind == "stair", level = Math.Abs(Y - l.ExitBottom[1]) < 0.6 || Math.Abs(Y - l.Bottom[1]) < 0.6;
                if (level && along > (stair ? -0.8 : -0.3) && along < 1.4 && side < (stair ? 0.6 : 0.8) && wishX * ax + wishZ * az > 0.7) return l;
                // from its top: walking over the edge
                Level(l.Top, l.Bottom, out double ox, out double oz);
                if (Math.Abs(Y - l.ExitTop[1]) < 0.4 && wishX * ox + wishZ * oz > 0.7 && (AtTop(l, X, Z) || StoppedAtTop(g, l)) && !Shut(l))
                {
                    startT = 1;
                    return l;
                }
            }
            return null;
        }

        /// <summary>
        /// Is a walker at (x, z) where a ladder is got onto from its top: at its edge, as near its top (level, the way down it)
        /// as where it brings a climber off, or <see cref="TopReach"/> if that's nearer, within 0.6 to the side of its top exit
        /// and within 1 of it. (Not anywhere near it: the caravel's rope ladders snapped up people well short of her gate.)
        /// </summary>
        public static bool AtTop(LadderDef l, double x, double z)
        {
            if (l?.Top == null || l.Bottom == null || l.ExitTop == null) return false;
            Level(l.Top, l.Bottom, out double ox, out double oz);
            double along = (l.Top[0] - x) * ox + (l.Top[2] - z) * oz, exitAlong = (l.Top[0] - l.ExitTop[0]) * ox + (l.Top[2] - l.ExitTop[2]) * oz;
            return ByTopExit(l, x, z, ox, oz) && along > -0.3 && along < Math.Max(TopReach, exitAlong) + 0.05;
        }

        static bool ByTopExit(LadderDef l, double x, double z, double ox, double oz)
        {
            double ex = l.ExitTop[0] - x, ez = l.ExitTop[2] - z;
            return ex * ex + ez * ez < 1.0 && Math.Abs(ex * oz - ez * ox) < 0.6;
        }

        /// <summary>
        /// Or stopped short of that by her: by its top exit, with her in the way above a step's height a tick's walk further
        /// on. (The timbers beside the caravel's entry ports leave a gap a man doesn't fit, 0.33 short of the top exit.)
        /// </summary>
        bool StoppedAtTop(VoxelGrid g, LadderDef l)
        {
            if (g == null || l?.Top == null || l.Bottom == null || l.ExitTop == null) return false;
            Level(l.Top, l.Bottom, out double ox, out double oz);
            double x = X + ox * 0.06, z = Z + oz * 0.06;
            return ByTopExit(l, X, Z, ox, oz) && g.Collides(x - HalfX, Y + StepHeight + 0.02, z - HalfZ, x + HalfX, Y + Height, z + HalfZ);
        }

        /// <summary>
        /// Up (+1) or down (-1) on a ladder by the walk's direction against the way onto it from its foot; walking across it,
        /// the keys' own.
        /// </summary>
        public static int ClimbFromWish(LadderDef l, double wishX, double wishZ, int keys)
        {
            double wl = Math.Sqrt(wishX * wishX + wishZ * wishZ);
            if (wl < 1e-6 || l?.ExitBottom == null || l.Bottom == null) return keys;
            Level(l.ExitBottom, l.Bottom, out double ax, out double az);
            double onto = (wishX * ax + wishZ * az) / wl;
            return Math.Abs(onto) < 0.3 ? keys : Math.Sign(onto);
        }

        bool TryStartClimb(LadderDef[] ladders, double wishX, double wishZ, VoxelGrid g)
        {
            var l = LadderAhead(ladders, wishX, wishZ, out double t, g);
            if (l == null) return false;
            StartClimb(l, t);
            return true;
        }

        /// <summary>Put the walker on a ladder at its bottom (boarding from the water).</summary>
        public void StartClimbAtBottom(LadderDef l) => StartClimb(l, 0);

        void StartClimb(LadderDef l, double t)
        {
            Climbing = l;
            ClimbT = t;
            descendLatch = t >= 1;
            MoveTo(PathPoint(l, t));
            VX = VY = VZ = 0;
            OnGround = false;
        }

        /// <summary>Move somewhere; the camera glides there vertically.</summary>
        void MoveTo(double[] p)
        {
            SmoothOffset -= p[1] - Y;
            X = p[0]; Y = p[1]; Z = p[2];
        }

        Result StepClimb(VoxelGrid g, double dt, int climb, LadderDef[] ladders)
        {
            var l = Climbing;
            double foot = l.Bottom[1], rise = l.Top[1] - foot;
            double len = Math.Max(0.1, Math.Sqrt(Sq(l.Top[0] - l.Bottom[0]) + rise * rise + Sq(l.Top[2] - l.Bottom[2])));
            if (climb == 0) descendLatch = false;
            else if (descendLatch) climb = -1;
            double was = ClimbT;
            ClimbT += climb * ClimbSpeed * dt / len;
            Moving = climb != 0;
            VX = VY = VZ = 0;
            void StopAt(double t) { ClimbT = t; Moving = false; }
            if (Math.Abs(rise) > 1e-3)
            {
                // a shut hatch on the way: from below your head stops under it, from above your feet on it
                if (l.Through != null && !double.IsNaN(l.ThroughY) && ThroughClosed?.Invoke(l) == true)
                {
                    double hatch = (l.ThroughY - foot) / rise, under = hatch - Height / len;
                    if (was <= under + 1e-6 && ClimbT > under) StopAt(under);
                    else if (was >= hatch - 1e-6 && ClimbT < hatch) StopAt(hatch);
                }
                // a shut hatch over its top: your head stops under it
                double cover = climb > 0 && CoverUnder != null ? CoverUnder(l) : double.NaN, most = (cover - Height - foot) / rise;
                if (ClimbT > most && was <= most + 1e-6) StopAt(Math.Max(0, most));
            }
            // the gate at the top is shut: hang on until someone opens it
            bool shut = ClimbT >= 1 && Shut(l);
            if (shut) StopAt(1);
            if (ClimbT >= 1 && !shut) StepOff(g, l, l.ExitTop);
            else if (ClimbT <= 0 && climb < 0)
            {
                if (l.Outside)
                {
                    StepOff(g, l, l.ExitBottom, false);
                    SmoothOffset = 0;
                    return Result.LeftShip;
                }
                var below = LadderBelow(g, l, ladders);
                if (below != null)
                {
                    rearm = null;
                    StartClimb(below, 1);
                    return Result.Ok;
                }
                StepOff(g, l, l.ExitBottom);
            }
            else
            {
                ClimbT = Math.Clamp(ClimbT, 0, 1);
                var p = PathPoint(l, ClimbT);
                X = p[0]; Y = p[1]; Z = p[2];   // moving along the ratlines is already smooth
            }
            Glide(dt, climb != 0 ? ClimbSpeed : 0);
            return Result.Ok;
        }

        void StepOff(VoxelGrid g, LadderDef l, double[] at, bool ontoDeck = true)
        {
            Climbing = null;
            rearm = l;
            MoveTo(at);
            if (!ontoDeck) return;
            Unstick(g);
            OnGround = true;
        }

        /// <summary>
        /// The ladder going on down from one's foot, where that stands on an open hatch (no floor there), its own top not shut;
        /// or null.
        /// </summary>
        LadderDef LadderBelow(VoxelGrid g, LadderDef l, LadderDef[] ladders)
        {
            if (ladders == null || HasFloor(g, l.ExitBottom[0], l.ExitBottom[1], l.ExitBottom[2])) return null;
            foreach (var b in ladders)
            {
                double drop = l.Bottom[1] - b.Top[1];
                if (b != l && !b.Outside && drop >= -0.1 && drop <= 1.0 && Sq(b.Top[0] - l.Bottom[0]) + Sq(b.Top[2] - l.Bottom[2]) <= 0.5 * 0.5 && !Shut(b)) return b;
            }
            return null;
        }

        /// <summary>
        /// (for the tests) Climb a ladder-stair up and down again as a player would: on from half a block before it, off at the
        /// top, then back into the well and down. top, back: how high over its foot each ended. True if both ended on her floor
        /// at the right decks. headClear: the climber never in her collision on the way (a deck's edge over the well).
        /// </summary>
        public static bool ClimbStair(VoxelGrid g, LadderDef l, out double top, out double back, out bool headClear)
        {
            headClear = true;
            for (int k = 0; k <= 24 && headClear; k++)
            {
                var p = PathPoint(l, k / 24.0);
                headClear = !g.Collides(p[0] - 0.18, p[1] + PiecePlanner.ClimberLow(k / 24.0), p[2] - 0.18, p[0] + 0.18, p[1] + Height - 0.02, p[2] + 0.18);
            }
            var ladders = new[] { l };
            double foot = l.ExitBottom[1];
            Level(l.ExitBottom, l.Bottom, out double ax, out double az);
            var m = new DeckMover(l.ExitBottom[0], foot, l.ExitBottom[2]) { OnGround = true };
            m.Unstick(g);
            // walk this way till off the ladder by that exit, then stand
            double WalkTo(int way, double[] exit)
            {
                m.rearm = null;
                for (int n = 0; n < 400; n++)
                {
                    m.Step(g, 0.05, way * ax, way * az, 3.0, false, false, 1, ladders, way);
                    if (m.Climbing == null && !m.FarFrom(exit) && n > 5) break;
                }
                for (int n = 0; n < 10; n++) m.Step(g, 0.05, 0, 0, 3.0, false, false);
                return m.Y - foot;
            }
            top = WalkTo(1, l.ExitTop);
            bool up = m.Climbing == null && !m.FarFrom(l.ExitTop) && HasFloor(g, m.X, m.Y + 0.01, m.Z);
            back = WalkTo(-1, l.ExitBottom);
            return up && m.Climbing == null && Math.Abs(back) < 0.1 && Math.Abs(top - (l.ExitTop[1] - foot)) < 0.1;
        }
    }

    /// <summary>Getting aboard from the water or a dock (ShipClientSystem's clicks).</summary>
    public static class Boarding
    {
        /// <summary>How far (level) from a ladder's foot it may be clicked to climb on: the server allows as much.</summary>
        public const double LadderReach = 5;

        /// <summary>
        /// A right-click on her side from the water or a dock (ship-local: where the player is, where the crosshair meets
        /// her): the rope ladder to climb (standing within <see cref="LadderReach"/> of its foot, aiming within 2 blocks of it
        /// empty-handed, 1 with anything in hand), or none; hint: say how to get aboard (empty-handed, no ladder there; with
        /// something in hand the click on her plain side is the item's: mending her).
        /// </summary>
        public static LadderDef OutsideClick(LadderDef[] ladders, Vec3d me, Vec3d aim, bool holding, out bool hint)
        {
            LadderDef best = null;
            double nearest = holding ? 1.0 : 2.0;
            foreach (var l in ladders ?? Array.Empty<LadderDef>())
            {
                if (!l.Outside || l.Bottom == null || l.Top == null) continue;
                double fx = l.Bottom[0] - me.X, fz = l.Bottom[2] - me.Z, fy = l.Bottom[1] - me.Y;
                if (fx * fx + fz * fz > LadderReach * LadderReach || fy < -2.5 || fy > 2.0) continue;
                double d = NearestOn(l, aim.X, aim.Y, aim.Z).DistanceTo(aim);
                if (d < nearest) { nearest = d; best = l; }
            }
            hint = ladders != null && best == null && !holding;
            return best;
        }

        /// <summary>The place on a ladder's line, from its foot to its top, nearest to a point.</summary>
        public static Vec3d NearestOn(LadderDef l, double x, double y, double z)
        {
            double[] a = l.Bottom, b = l.Top;
            double vx = b[0] - a[0], vy = b[1] - a[1], vz = b[2] - a[2], len2 = vx * vx + vy * vy + vz * vz;
            double t = len2 < 1e-9 ? 0 : Math.Clamp(((x - a[0]) * vx + (y - a[1]) * vy + (z - a[2]) * vz) / len2, 0, 1);
            return new Vec3d(a[0] + vx * t, a[1] + vy * t, a[2] + vz * t);
        }
    }
}
