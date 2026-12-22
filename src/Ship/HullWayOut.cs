using System;

namespace Hansa
{
    /// <summary>
    /// The way out of a hull for someone who has got into it: the shortest, along her width (either side) or her length (either end),
    /// but never ahead of her where she is moving, or she would shove them before her all the way (SH-0055: down the ways into the sea);
    /// a moving hull puts them aside.
    /// </summary>
    public static class HullWayOut
    {
        const double Step = 0.1, Far = 20, Clear = 0.05;

        /// <summary>
        /// How far to move them, ship-local (x, z); false if no way out is near. inHull: is a body at ship-local (x, z) in her (at their
        /// height); speed: her way along her length (blocks/s, negative astern).
        /// </summary>
        public static bool Find(Func<double, double, bool> inHull, double x, double z, double speed, out double bx, out double bz)
        {
            bx = bz = 0;
            double best = double.MaxValue, side = z == 0 ? 1 : Math.Sign(z);
            int ahead = Math.Abs(speed) > 0.05 ? Math.Sign(speed) : 0;
            foreach (var (dx, dz) in new[] { (0.0, side), (0.0, -side), (1.0, 0.0), (-1.0, 0.0) })
            {
                if (dx != 0 && dx == ahead) continue;
                for (double d = Step; d < Math.Min(best, Far); d += Step)
                {
                    if (inHull(x + dx * d, z + dz * d)) continue;
                    if (d < best) { best = d; bx = dx * (d + Clear); bz = dz * (d + Clear); }
                    break;
                }
            }
            return best != double.MaxValue;
        }
    }
}
