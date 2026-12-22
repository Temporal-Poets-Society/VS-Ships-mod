using System;
using Vintagestory.API.Client;

namespace Hansa
{
    /// <summary>
    /// Ship-local frame. Yaw follows the vanilla convention: an entity with yaw y faces (sin y, 0, cos y).
    /// Local +X is the bow, +Z is starboard (right when facing the bow).
    /// The drawn tilt: roll about the keel (+ = starboard down), then pitch (+ = bow up), then the yaw.
    /// </summary>
    public static class ShipFrame
    {
        public static void ToWorld(double yaw, double pitch, double roll, double lx, double ly, double lz, out double wx, out double wy, out double wz)
        {
            if (pitch == 0 && roll == 0) { ToWorld(yaw, lx, ly, lz, out wx, out wy, out wz); return; }
            double cr = Math.Cos(roll), sr = Math.Sin(roll), cp = Math.Cos(pitch), sp = Math.Sin(pitch);
            double y1 = ly * cr - lz * sr, z1 = ly * sr + lz * cr;
            double x2 = lx * cp - y1 * sp, y2 = lx * sp + y1 * cp;
            ToWorld(yaw, x2, y2, z1, out wx, out wy, out wz);
        }

        public static void ToLocal(double yaw, double pitch, double roll, double dx, double dy, double dz, out double lx, out double ly, out double lz)
        {
            ToLocal(yaw, dx, dy, dz, out double x2, out double y2, out double z1);
            if (pitch == 0 && roll == 0) { lx = x2; ly = y2; lz = z1; return; }
            double cr = Math.Cos(roll), sr = Math.Sin(roll), cp = Math.Cos(pitch), sp = Math.Sin(pitch);
            lx = x2 * cp + y2 * sp;
            double y1 = -x2 * sp + y2 * cp;
            ly = y1 * cr + z1 * sr;
            lz = -y1 * sr + z1 * cr;
        }

        /// <summary>
        /// m = the tilt as a turn in world axes (about the origin): what a passenger's body is turned by, so it leans
        /// with the deck. The same as going into the level ship frame, tilting, and coming back.
        /// </summary>
        public static Matrixf TiltMatrix(Matrixf m, double yaw, double pitch, double roll)
        {
            m.Identity();
            if (pitch == 0 && roll == 0) return m;
            float my = ModelYaw(yaw);
            return m.RotateY(my).RotateZ((float)pitch).RotateX((float)roll).RotateY(-my);
        }

        /// <summary>
        /// The tilted waterline (ship-local height h) as the water shader wants it: its world height at the origin, and
        /// how much it rises per block toward the bow and toward starboard, measured level from the origin.
        /// </summary>
        public static void WaterlinePlane(double pitch, double roll, double h, out double y0, out double slopeAlong, out double slopeAcross)
        {
            double cp = Math.Cos(pitch), cr = Math.Cos(roll);
            y0 = h / (cp * cr);
            slopeAlong = Math.Tan(pitch);
            slopeAcross = -Math.Tan(roll) / cp;
        }

        public static void ToWorld(double yaw, double lx, double ly, double lz, out double wx, out double wy, out double wz)
        {
            double s = Math.Sin(yaw), c = Math.Cos(yaw);
            wx = lx * s - lz * c;
            wy = ly;
            wz = lx * c + lz * s;
        }

        public static void ToLocal(double yaw, double dx, double dy, double dz, out double lx, out double ly, out double lz)
        {
            double s = Math.Sin(yaw), c = Math.Cos(yaw);
            lx = dx * s + dz * c;
            ly = dy;
            lz = -dx * c + dz * s;
        }

        /// <summary>Rotation for Mat4f.RotateY that maps ship-local axes to world axes.</summary>
        public static float ModelYaw(double yaw) => (float)(yaw - Math.PI / 2);

        /// <summary>The renderer's complete hull transform; also used by headless pose measurements.</summary>
        public static Matrixf ModelMatrix(Matrixf m, double x, double y, double z, double yaw, double pitch, double roll) =>
            m.Identity().Translate(x, y, z).RotateY(ModelYaw(yaw)).RotateZ((float)pitch).RotateX((float)roll);
    }
}
