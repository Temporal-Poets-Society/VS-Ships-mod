using System;
using System.Collections.Generic;
using Vintagestory.API.Common;
using Vintagestory.API.Config;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;
using Vintagestory.Server;

namespace Hansa
{
    /// <summary>The water a run is sailed on: its chunks kept loaded without a player, deep enough water found, room looked for ahead.</summary>
    public sealed class DuelGround
    {
        const int Cell = 4;

        readonly ICoreServerAPI sapi;
        readonly ShipDefinition def;
        readonly HashSet<(int X, int Z)> held = new();
        readonly HashSet<(int X, int Z)> deep = new();

        /// <summary>The middle of the place, and how far from it a captain may go (0: anywhere).</summary>
        public double X, Z, Radius;
        /// <summary>Chunk columns asked for and not loaded yet.</summary>
        public int Pending { get; private set; }

        public DuelGround(ICoreServerAPI sapi, ShipDefinition def, double x, double z)
        {
            this.sapi = sapi;
            this.def = def;
            X = x;
            Z = z;
        }

        /// <summary>Load the chunks this near a place and keep them.</summary>
        public void Hold(double x, double z, double near)
        {
            const int size = GlobalConstants.ChunkSize;
            for (int cx = (int)Math.Floor((x - near) / size); cx <= (int)Math.Floor((x + near) / size); cx++)
                for (int cz = (int)Math.Floor((z - near) / size); cz <= (int)Math.Floor((z + near) / size); cz++)
                {
                    if (cx < 0 || cz < 0 || cx >= sapi.WorldManager.MapSizeX / size || cz >= sapi.WorldManager.MapSizeZ / size || !held.Add((cx, cz))) continue;
                    Pending++;
                    sapi.WorldManager.LoadChunkColumnPriority(cx, cz, new ChunkLoadOptions { KeepLoaded = true, OnLoaded = () => Pending-- });
                }
        }

        /// <summary>Let the chunks go again (the engine unloads them when nobody's near).</summary>
        public void Release()
        {
            if (sapi.World is ServerMain server)
                foreach (var (x, z) in held) server.RemoveChunkColumnFromForceLoadedList(server.WorldMap.MapChunkIndex2D(x, z));
            held.Clear();
        }

        /// <summary>The water's surface here if it's deep enough for her, else NaN.</summary>
        public double Surface(double x, double z)
        {
            var ba = sapi.World.BlockAccessor;
            var at = new BlockPos((int)Math.Floor(x), 0, (int)Math.Floor(z), 0);
            at.Y = ba.GetRainMapHeightAt(at);
            double y = EntityShip.FindWaterSurface(sapi.World, at, 2, 4);
            if (double.IsNaN(y)) return y;
            at.Y = (int)Math.Floor(y + def.KeelY);
            return ba.GetBlock(at, BlockLayersAccess.Fluid)?.IsLiquid() == true ? y : double.NaN;
        }

        /// <summary>Deep enough here? (Yes is remembered, for each few blocks.)</summary>
        bool Deep(double x, double z)
        {
            var cell = ((int)Math.Floor(x / Cell), (int)Math.Floor(z / Cell));
            if (deep.Contains(cell)) return true;
            if (double.IsNaN(Surface(x, z))) return false;
            deep.Add(cell);
            return true;
        }

        /// <summary>How clear a course (a yaw) is from here, 0 to 1. Past the radius only the way back in is.</summary>
        public double Room(double x, double z, double yaw, double far)
        {
            var (bx, bz) = HelmMath.Bow(yaw);
            double here = FromMiddle(x, z);
            for (double d = def.Length / 2 + 2; d <= far; d += 8)
            {
                double px = x + bx * d, pz = z + bz * d, there = FromMiddle(px, pz);
                if (Radius > 0 && there > Radius && there > here || !Deep(px, pz)) return 0.9 * d / far;
            }
            return 1;
        }

        double FromMiddle(double x, double z) => Math.Sqrt((x - X) * (x - X) + (z - Z) * (z - Z));

        /// <summary>Make the roomiest place near the middle that fits the new middle. False when none does.</summary>
        public bool Settle(double within, System.Func<double, double, bool> fits)
        {
            const double step = 12;
            const int ways = 12;
            double best = -1, bx = X, bz = Z;
            for (double r = 0; r <= within && best < 0.95; r += step)
            {
                int n = Math.Max(1, (int)Math.Ceiling(2 * Math.PI * r / step));
                for (int i = 0; i < n; i++)
                {
                    double a = 2 * Math.PI * i / n, x = X + r * Math.Sin(a), z = Z + r * Math.Cos(a), room = 0;
                    if (!fits(x, z)) continue;
                    for (int k = 0; k < ways; k++) room += Room(x, z, 2 * Math.PI * k / ways, 80) / ways;
                    if (room > best) (best, bx, bz) = (room, x, z);
                }
            }
            (X, Z) = (bx, bz);
            return best >= 0;
        }
    }
}
