using System;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// A sail as it's taken in (<see cref="SailDef.Roll"/>): its foot comes up, what still hangs keeps its shape, and what's
    /// gathered grows as a bundle under the yard, tied round with gaskets once it's all there. In the sail's own frame
    /// (before its yard turns it): along the yard, down from it, and out of its plane.
    /// </summary>
    public readonly struct RolledSail
    {
        /// <summary>Set less than this, the sail is all in its bundle.</summary>
        public const float AllIn = 0.01f;
        /// <summary>How far under the bundle its ropes' ends hang when it's all in (blocks).</summary>
        const double TipBelow = 0.35;

        readonly SailDef sail;
        readonly float set;
        readonly double vx, vy, vz, nx, ny, nz, narrow;

        public RolledSail(SailDef s, float setTo)
        {
            (sail, set) = (s, Math.Clamp(setTo, 0, 1));
            var u = s.AxisDir;
            (vx, vy, vz) = (s.Roll.Down[0], s.Roll.Down[1], s.Roll.Down[2]);
            (nx, ny, nz) = (u[1] * vz - u[2] * vy, u[2] * vx - u[0] * vz, u[0] * vy - u[1] * vx);
            narrow = s.Gather > 0 ? s.Gather : 1;
        }

        /// <summary>A skin group that's canvas or goes with it: drawn with the sails, in nobody's way and not to be painted.</summary>
        public static bool Canvas(string group) => group.StartsWith("sail:") || group.StartsWith("roll:") || group.StartsWith("gaskets:");

        public bool Hangs => set > AllIn;
        public bool Bundled => set < 0.98f;

        /// <summary>A sail wider at its foot than its yard comes in to the yard's width on its way up.</summary>
        double Width(double down) => narrow + (1 - narrow) * Math.Clamp(down / sail.Roll.Drop, 0, 1.2);

        /// <summary>Where a point of the whole sail is now; tip: a rope's end at its edge, which hangs clear of the bundle.</summary>
        public void Move(ref double x, ref double y, ref double z, bool tip = false)
        {
            double[] a = sail.AxisPoint, d = sail.AxisDir;
            double px = x - a[0], py = y - a[1], pz = z - a[2];
            double u = px * d[0] + py * d[1] + pz * d[2], v = px * vx + py * vy + pz * vz, n = px * nx + py * ny + pz * nz;
            double w = v > 0 ? Math.Max(v - (1 - set) * sail.Roll.Drop, 0) : v;
            if (v > 1e-6) n *= w / v;
            u *= Width(w) / Width(v);
            if (tip) w += (1 - set) * TipBelow;
            x = a[0] + u * d[0] + w * vx + n * nx;
            y = a[1] + u * d[1] + w * vy + n * ny;
            z = a[2] + u * d[2] + w * vz + n * nz;
        }

        public void Move(float[] xyz, int vertices)
        {
            for (int i = 0; i < 3 * vertices; i += 3)
            {
                double x = xyz[i], y = xyz[i + 1], z = xyz[i + 2];
                Move(ref x, ref y, ref z);
                (xyz[i], xyz[i + 1], xyz[i + 2]) = ((float)x, (float)y, (float)z);
            }
        }

        /// <summary>The move that takes a rope's end along with the sail.</summary>
        public void TipMatrix(double[] tip, float[] m)
        {
            double x = tip[0], y = tip[1], z = tip[2];
            Move(ref x, ref y, ref z, true);
            Mat4f.Identity(m);
            (m[12], m[13], m[14]) = ((float)(x - tip[0]), (float)(y - tip[1]), (float)(z - tip[2]));
        }

        /// <summary>The bundle on a yard (whose own turn is <paramref name="yard"/>): as thick as what's gathered in it makes it, its length the yard's.</summary>
        public void BundleMatrix(float[] yard, float[] m)
        {
            double k = Math.Sqrt(1 - set);
            double[] a = sail.AxisPoint, d = sail.AxisDir;
            var s = new float[16];
            for (int c = 0; c < 3; c++)
                for (int r = 0; r < 3; r++) s[c * 4 + r] = (float)((r == c ? k : 0) + (1 - k) * d[r] * d[c]);
            for (int r = 0; r < 3; r++) s[12 + r] = (float)(a[r] - s[r] * a[0] - s[4 + r] * a[1] - s[8 + r] * a[2]);
            s[15] = 1;
            Mat4f.Mul(m, yard, s);
        }
    }
}
