using System;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// Where a site stands: her frame (x to the bow, y from the water, z to starboard) set on whole blocks of the world, her bow
    /// to one of four sides. The turns are a ship's yaw in quarters, so the launched ship lies where the site was.
    /// </summary>
    public readonly struct SiteFrame
    {
        /// <summary>The world place of her frame's origin: whole blocks in x and z; y so that her ground is a block's top.</summary>
        public readonly double X, Y, Z;
        public readonly int Turn, Dimension;
        readonly int s, c;

        public SiteFrame(int x, double y, int z, int turn, int dimension)
        {
            X = x; Y = y; Z = z;
            Turn = GameMath.Mod(turn, 4);
            Dimension = dimension;
            (s, c) = Turn switch { 0 => (0, 1), 1 => (1, 0), 2 => (0, -1), _ => (-1, 0) };
        }

        public double Yaw => Turn * Math.PI / 2;

        public Vec3d ToWorld(double x, double y, double z) => new(X + x * s - z * c, Y + y, Z + x * c + z * s);

        public Vec3d ToLocal(double wx, double wy, double wz) => new((wx - X) * s + (wz - Z) * c, wy - Y, (wz - Z) * s - (wx - X) * c);

        public Vec3d DirToLocal(double x, double y, double z) => new(x * s + z * c, y, z * s - x * c);

        public Vec3d DirToWorld(double x, double y, double z) => new(x * s - z * c, y, x * c + z * s);

        /// <summary>A box of her frame in the world.</summary>
        public Cuboidd Box(double x0, double y0, double z0, double x1, double y1, double z1)
        {
            Vec3d a = ToWorld(x0, y0, z0), b = ToWorld(x1, y1, z1);
            return new Cuboidd(Math.Min(a.X, b.X), a.Y, Math.Min(a.Z, b.Z), Math.Max(a.X, b.X), b.Y, Math.Max(a.Z, b.Z));
        }

        /// <summary>The block of the world that holds the block of her frame from (x, z) to (x + 1, z + 1).</summary>
        public BlockPos Block(int x, int y, int z)
        {
            var m = ToWorld(x + 0.5, 0, z + 0.5);
            return new BlockPos((int)Math.Floor(m.X), y, (int)Math.Floor(m.Z), Dimension);
        }

        /// <summary>The quarter turn whose bow looks most nearly along a direction.</summary>
        public static int TurnToward(double dx, double dz) => GameMath.Mod((int)Math.Round(Math.Atan2(dx, dz) / (Math.PI / 2)), 4);
    }
}
