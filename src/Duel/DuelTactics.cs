using System;

namespace Hansa
{
    /// <summary>What a captain sees: her own yaw and speed, the other ship from her, that one's yaw, speed and the course she's steering for; the yaw into the wind's eye and how near it she may go (radians).</summary>
    public readonly record struct DuelSight(double Yaw, double Speed, double Dx, double Dz, double OtherYaw, double OtherSpeed, double OtherCourse, double Eye, double Closest)
    {
        public double Range => Math.Sqrt(Dx * Dx + Dz * Dz);
    }

    /// <summary>Where a captain wants to go to fight: the other ship abeam and going her way, 20 to 40 blocks off, in water there's room in.</summary>
    public static class DuelTactics
    {
        public const double Near = 20, Far = 40, Middle = 30;
        /// <summary>Degrees she's turned toward the other for each block too far off (away, too near), at most so much.</summary>
        const double TurnIn = 2.5, MostIn = 85, MostOut = 60;
        /// <summary>What the courses are weighed by, in degrees off the one wished for.</summary>
        const double Step = 5, ChangeSides = 25, PerDegreeTurned = 0.2, PerDegreeFromHers = 1.5, NoRoom = 400, PerBlockTooClose = 15;
        /// <summary>Seconds ahead she looks for a collision, and how near the other may come (blocks).</summary>
        const double LookFor = 14, Clear = 18;

        /// <summary>The best course (a yaw). side: the side she fights (+1 starboard), kept or changed; room: how clear a course is (0..1).</summary>
        public static double Course(DuelSight see, ref int side, Func<double, double> room)
        {
            double bearing = Math.Atan2(see.Dx, see.Dz), range = see.Range;
            double abeam = DuelHelm.Rad(90 - Math.Clamp((range - Middle) * TurnIn, -MostOut, MostIn));
            double together = range < 2 * Far ? PerDegreeFromHers : 0;
            double best = double.MaxValue, course = see.Yaw;
            int fights = side;
            for (double at = 0; at < 360; at += Step)
            {
                double h = see.Yaw + DuelHelm.Rad(at);
                if (Math.Abs(DuelHelm.Wrap(h - see.Eye)) < see.Closest) continue;
                double cost = Apart(h, see.Yaw) * PerDegreeTurned + Apart(h, see.OtherCourse) * together + (1 - room(h)) * NoRoom +
                              Math.Max(0, Clear - NearestPass(see, h)) * PerBlockTooClose;
                for (int s = -1; s <= 1; s += 2)
                {
                    double all = cost + Apart(h, bearing + s * abeam) + (s == side ? 0 : ChangeSides);
                    if (all >= best) continue;
                    (best, course, fights) = (all, h, s);
                }
            }
            side = fights;
            return course;
        }

        /// <summary>How near the two come if she takes this course now and the other holds hers (blocks).</summary>
        static double NearestPass(DuelSight see, double course)
        {
            double vx = Math.Sin(see.OtherYaw) * see.OtherSpeed - Math.Sin(course) * see.Speed, vz = Math.Cos(see.OtherYaw) * see.OtherSpeed - Math.Cos(course) * see.Speed;
            double vv = vx * vx + vz * vz, t = vv < 1e-6 ? 0 : Math.Clamp(-(see.Dx * vx + see.Dz * vz) / vv, 0, LookFor);
            return Math.Sqrt(Math.Pow(see.Dx + vx * t, 2) + Math.Pow(see.Dz + vz * t, 2));
        }

        /// <summary>The radius she turns in with full rudder at her top speed (blocks). turnRate in degrees a second.</summary>
        public static double TurningRadius(double maxSpeed, double turnRate) => maxSpeed / DuelHelm.Rad(Math.Max(1, turnRate));
        /// <summary>How far ahead she must look to come about in time, and the radius of water two such ships need (blocks).</summary>
        public static double LookAhead(double turningRadius) => Math.Clamp(2 * turningRadius, 60, 200);
        public static double Field(double turningRadius) => Math.Clamp(2.5 * turningRadius, 200, 400);

        static double Apart(double a, double b) => Math.Abs(DuelHelm.Wrap(a - b)) * 180 / Math.PI;

        /// <summary>How far the other ship bears off the bow (degrees, 0 ahead .. 180 astern), and on which side (+1 starboard).</summary>
        public static double Bears(double yaw, double dx, double dz, out int side)
        {
            double bearing = Math.Atan2(dx, dz);
            side = DuelHelm.Wrap(bearing - yaw) <= 0 ? 1 : -1;
            return Apart(bearing, yaw);
        }

        /// <summary>
        /// The sail to set (SailSet): less while the other drops astern of her beam, for her to come up (half hardly slows a
        /// ship in a fresh breeze, so well astern it's furled; with sail steps the first); all of it to turn or to close.
        /// </summary>
        public static int Sails(double bears, double range, bool turning, int full = 2) =>
            turning || range > 4 * Far || bears < 105 ? full : bears < 125 ? 1 : 0;
    }
}
