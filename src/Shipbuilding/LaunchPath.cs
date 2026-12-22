using System;
using System.Collections.Generic;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>How she lies at one place of the slide: down from where she stood, her bow's pitch, and how far the water carries her (0 to 1).</summary>
    public readonly record struct LaunchPose(double Down, double Pitch, double Afloat);

    /// <summary>The slide of a launch for one drop from the ground to the water, as ingame/launch.py worked it out.</summary>
    public class LaunchPath
    {
        public double[][] Rows;
        /// <summary>The blocks of water she needs over each block out from the shore: x in her frame on the slip, how many.</summary>
        public int[][] Bed;
    }

    /// <summary>The launch of a ship from her slip: a path for each drop in blocks, by the metres she has slid.</summary>
    public class LaunchPlan
    {
        /// <summary>m of the slide from one row to the next.</summary>
        public double Step;
        public LaunchPath[] Paths;

        public int MaxDrop => Paths.Length - 1;
        public double Length(int drop) => (Paths[drop].Rows.Length - 1) * Step;

        public LaunchPose At(int drop, double slid)
        {
            var rows = Paths[drop].Rows;
            double at = Math.Clamp(slid / Step, 0, rows.Length - 1);
            int i = Math.Min((int)at, rows.Length - 2);
            double f = at - i;
            double Mix(int k) => rows[i][k] + (rows[i + 1][k] - rows[i][k]) * f;
            return new LaunchPose(Mix(0), Mix(1), Mix(2));
        }
    }

    /// <summary>A launch under way: where she stood, how far she has slid and how fast.</summary>
    public class Launch
    {
        /// <summary>The shove she starts with (m/s), what she gathers on the greased ways (m/s2), the most she makes, and how her hawser stops her (m/s2).</summary>
        const double Shove = 0.15, Gather = 0.3, Most = 3.6, Check = 0.45;

        public readonly LaunchPlan Plan;
        public readonly SiteFrame From;
        public readonly int Drop;
        /// <summary>x of the water's edge in her frame on the slip.</summary>
        public readonly int Shore;
        public double Slid, Speed;

        public Launch(SitePlan plan, SiteFrame from, int drop)
        {
            Plan = plan.Launch; Shore = plan.ShoreX; From = from; Drop = drop;
        }

        public bool Over => Slid >= Plan.Length(Drop) - 1e-3;
        public LaunchPose Pose => Plan.At(Drop, Slid);

        /// <summary>The place of her frame's origin, so far down the ways.</summary>
        public Vec3d Place(double slid) => From.ToWorld(-slid, -Plan.At(Drop, slid).Down, 0);

        /// <summary>How far she has slid, from where she is.</summary>
        public double SlidAt(double x, double z) => -From.ToLocal(x, From.Y, z).X;

        /// <summary>On by a moment; false if she strikes something and stops there.</summary>
        public bool Go(double dt, System.Func<Vec3d, double, bool> clear)
        {
            double left = Plan.Length(Drop) - Slid;
            Speed = Math.Min(Math.Max(Speed, Shove) + Gather * dt, Math.Min(Most, Math.Sqrt(2 * Check * left) + 0.02));
            double next = Math.Min(Slid + Speed * dt, Plan.Length(Drop));
            if (!clear(Place(next), Plan.At(Drop, next).Pitch)) { Speed = 0; return false; }
            Slid = next;
            return true;
        }
    }
}
