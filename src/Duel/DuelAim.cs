using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>The lay that sends a gun's ball to a point: its drop, its drag, both ships' way and her own pitch and roll.</summary>
    public static class DuelAim
    {
        /// <summary>Seconds a ball takes to go this far (blocks).</summary>
        public static double Flight(double range, CannonDef d)
        {
            double v = Math.Max(1, d.MuzzleVelocity), k = d.AirDrag;
            return k > 1e-9 ? (Math.Exp(k * range) - 1) / (k * v) : range / v;
        }

        /// <summary>
        /// Ship and target are places in the world, shipGoes and targetGoes their velocities (blocks a second); now is the
        /// gun's present lay, which says where its muzzle is. Not within the gun's limits.
        /// </summary>
        public static GunLay Lay(FixtureDef gun, GunLay now, double yaw, double pitch, double roll, Vec3d ship, Vec3d shipGoes,
            Vec3d target, Vec3d targetGoes, CannonDef d)
        {
            GunLaying.Muzzle(gun, now, yaw, pitch, roll, out var muzzle, out _);
            double x = 0, z = 0, t = 0;
            for (int i = 0; i < 6; i++)
            {
                x = target.X + (targetGoes.X - shipGoes.X) * t - ship.X - muzzle.X;
                z = target.Z + (targetGoes.Z - shipGoes.Z) * t - ship.Z - muzzle.Z;
                t = Flight(Math.Sqrt(x * x + z * z), d);
            }
            double y = target.Y - ship.Y - muzzle.Y + 0.5 * d.Gravity * t * t;
            ShipFrame.ToLocal(yaw, pitch, roll, x, y, z, out double lx, out double ly, out double lz);
            return GunLaying.FromLocalDir(gun, lx, ly, lz);
        }

        /// <summary>The lay on whichever of these points the gun trains least for. False when it can be laid on none (then the nearest to its limits).</summary>
        public static bool Bears(FixtureDef gun, GunLay now, double yaw, double pitch, double roll, Vec3d ship, Vec3d shipGoes,
            IEnumerable<Vec3d> points, Vec3d targetGoes, CannonDef d, bool gateOpen, out GunLay best)
        {
            best = now;
            bool bears = false;
            double least = double.MaxValue;
            foreach (var p in points)
            {
                var lay = Lay(gun, now, yaw, pitch, roll, ship, shipGoes, p, targetGoes, d);
                bool within = !GunLaying.Beyond(gun, lay, gateOpen);
                if (bears && !within || bears == within && Math.Abs(lay.Train) >= least) continue;
                (bears, least, best) = (within, Math.Abs(lay.Train), lay);
            }
            return bears;
        }

        /// <summary>Points along a hull's middle, not quite to her ends, just over the water (ship-local).</summary>
        public static List<Vec3d> AlongHull(ShipDefinition def)
        {
            const double over = 0.6, share = 0.7;
            const int each = 3;
            double lo = def.HullSamples.Min(s => s[0]), hi = def.HullSamples.Max(s => s[0]), mid = (lo + hi) / 2;
            return Enumerable.Range(-each, 2 * each + 1).Select(i => new Vec3d(mid + i * share * (hi - lo) / 2 / each, over, 0)).ToList();
        }

        /// <summary>Is a gun laid this near its aim (degrees)?</summary>
        public static bool On(GunLay lay, GunLay aim, double train, double elevation) =>
            Math.Abs(lay.Train - aim.Train) <= train && Math.Abs(lay.Elevation - aim.Elevation) <= elevation;
    }
}
