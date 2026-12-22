using System;
using System.Linq;
using System.Numerics;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// The quick answer to "is her way clear" (<see cref="EntityShip.PoseToward"/>) while she sails in open water: between
    /// two ticks nearly all of her is in blocks she was in already, so only those that are new to her are looked at. Near
    /// anything solid or icy, or where chunks aren't loaded, it doesn't know, and the whole check answers.
    /// </summary>
    sealed class OpenWater
    {
        /// <summary>
        /// For each block of a box that holds her and wraps round (its sides powers of two), the last pose she was in it with
        /// nothing there she could touch.
        /// </summary>
        int[] seen = Array.Empty<int>();
        int pose, acrossBits, upBits;
        double lastX, lastY, lastZ;
        ShipDefinition of;
        BlockPos at = new(0);

        public void Forget() => of = null;

        void Begin(ShipDefinition def, int dimension)
        {
            of = def;
            at = new BlockPos(dimension);
            // (two blocks over: her cells' edges, and how far she may move between poses)
            static int Bits(double span) => BitOperations.Log2((uint)span + 3) + 1;
            acrossBits = Bits(2 * Math.Sqrt(def.HullSamples.Max(s => s[0] * s[0] + s[2] * s[2])));
            upBits = Bits(def.HullSamples.Max(s => s[1]) - def.HullSamples.Min(s => s[1]));
            int size = 1 << 2 * acrossBits + upBits;
            if (seen.Length == size) Array.Clear(seen);
            else seen = new int[size];
            pose = 1;
        }

        /// <summary>Is there nothing at all near her hull at this pose? Ask it for each pose she takes, and Forget one she didn't.</summary>
        public bool Still(IBlockAccessor blocks, ShipDefinition def, double x, double y, double z, double yaw, int dimension)
        {
            if (def.HullSamples.Length == 0) return true;
            if (of != def || at.dimension != dimension || Math.Abs(x - lastX) + Math.Abs(y - lastY) + Math.Abs(z - lastZ) > 1 || pose == int.MaxValue) Begin(def, dimension);
            (lastX, lastY, lastZ) = (x, y, z);
            pose++;
            double sy = Math.Sin(yaw), cy = Math.Cos(yaw);
            int across = (1 << acrossBits) - 1, up = (1 << upBits) - 1;
            bool all = true;
            foreach (var s in def.HullSamples)
            {
                int i = (int)Math.Floor(x + s[0] * sy - s[2] * cy), j = (int)Math.Floor(y + s[1]), k = (int)Math.Floor(z + s[0] * cy + s[2] * sy);
                ref int last = ref seen[((i & across) << acrossBits | k & across) << upBits | j & up];
                if (last >= pose - 1 || Clear(blocks, i, j, k)) last = pose;
                else all = false;
            }
            return all;
        }

        bool Clear(IBlockAccessor blocks, int i, int j, int k)
        {
            at.Set(i, j, k);
            return blocks.GetChunkAtBlockPos(at) != null && blocks.GetBlock(at, BlockLayersAccess.Solid) is not { Id: not 0, CollisionBoxes.Length: > 0 } &&
                !EntityShip.IsIce(blocks.GetBlock(at, BlockLayersAccess.Fluid));
        }
    }
}
