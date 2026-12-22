using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// Whether a slip can be laid at a place: level, solid, clear ground under her and her yard, and off its end water that is
    /// deep enough at every block of her slide.
    /// </summary>
    public class SiteGround
    {
        public readonly SitePlan Plan;
        public readonly SiteFrame Frame;
        /// <summary>The level of the ground, the first block over it.</summary>
        public readonly int Level;
        /// <summary>Why not (a language code), or null; and the blocks that are in the way.</summary>
        public string Error { get; private set; }
        public readonly List<BlockPos> Bad = new();
        /// <summary>The water's level: the first block over it.</summary>
        public int Water { get; private set; } = int.MinValue;

        readonly IBlockAccessor blocks;

        public SiteGround(IBlockAccessor blocks, SitePlan plan, SiteFrame frame, int level)
        {
            this.blocks = blocks; Plan = plan; Frame = frame; Level = level;
            CheckGround();
            CheckWater();
        }

        /// <summary>The slip whose water's edge is at the block aimed at, seen by a player who looks out over the water.</summary>
        public static SiteGround At(IWorldAccessor world, SitePlan plan, BlockPos aimed, double lookX, double lookZ)
        {
            int turn = SiteFrame.TurnToward(-lookX, -lookZ), level = aimed.Y + 1;
            var f = new SiteFrame(0, 0, 0, turn, aimed.dimension);
            var edge = f.Block(plan.ShoreX, 0, 0);
            return new SiteGround(world.BlockAccessor, plan, new SiteFrame(aimed.X - edge.X, level - plan.Ground, aimed.Z - edge.Z, turn, aimed.dimension), level);
        }

        void Fail(string error, BlockPos at)
        {
            Error ??= error;
            Bad.Add(at);
        }

        void CheckGround()
        {
            for (int x = Plan.ShoreX; x < Plan.InlandX; x++)
                for (int z = -Plan.HalfWidth; z < Plan.HalfWidth; z++)
                {
                    var p = Frame.Block(x, Level - 1, z);
                    if (!blocks.GetBlock(p).SideSolid[BlockFacing.UP.Index]) { Fail("ships:slip-not-level", p); continue; }
                    for (int y = 0; y < Plan.Height; y++)
                    {
                        p.Y = Level + y;
                        if (Clear(p)) continue;
                        Fail("ships:slip-in-the-way", p);
                        break;
                    }
                }
        }

        bool Clear(BlockPos p)
        {
            if (blocks.GetBlock(p, BlockLayersAccess.Fluid).IsLiquid()) return false;
            var b = blocks.GetBlock(p);
            return b.Id == 0 || b.GetCollisionBoxes(blocks, p) is not { Length: > 0 };
        }

        void CheckWater()
        {
            for (int drop = 0; drop <= Plan.Launch.MaxDrop && Water == int.MinValue; drop++)
                if (Wet(Frame.Block(Plan.ShoreX - 2, Level - 1 - drop, 0))) Water = Level - drop;
            if (Water == int.MinValue) { Fail("ships:slip-no-water", Frame.Block(Plan.ShoreX - 1, Level - 1, 0)); return; }
            foreach (var column in Plan.Launch.Paths[Level - Water].Bed)
                for (int z = -Beam; z < Beam; z++) CheckWater(column[0], z, column[1]);
        }

        /// <summary>Deep enough, and nothing over it that she would run into.</summary>
        void CheckWater(int x, int z, int deep)
        {
            for (int d = 1; d <= deep; d++)
                if (Frame.Block(x, Water - d, z) is var p && !Wet(p)) { p.Y = Water - 1; Fail("ships:slip-too-shallow", p); return; }
            for (int y = 0; y < Plan.Height; y++)
                if (Frame.Block(x, Water + y, z) is var p && !Clear(p)) { Fail("ships:slip-in-the-way", p); return; }
        }

        int Beam => Math.Min(Plan.HalfWidth, 5);

        /// <summary>The most water she needs.</summary>
        public static int Depth(SitePlan plan) => plan.Launch.Paths.Max(p => p.Bed.Max(b => b[1]));

        bool Wet(BlockPos p) => blocks.GetBlock(p, BlockLayersAccess.Fluid).IsLiquid() && blocks.GetBlock(p, BlockLayersAccess.Solid) is var s && (s.Id == 0 || s.GetCollisionBoxes(blocks, p) is not { Length: > 0 });

        /// <summary>The edge of the ground she stands on, and of the water she goes into.</summary>
        public IEnumerable<BlockPos> Outline()
        {
            foreach (var p in Edge(Plan.ShoreX, Plan.InlandX, Plan.HalfWidth, Level - 1)) yield return p;
            if (Water == int.MinValue) yield break;
            foreach (var p in Edge(Plan.Launch.Paths[Level - Water].Bed[0][0], Plan.ShoreX - 1, Beam, Water - 1)) yield return p;
        }

        IEnumerable<BlockPos> Edge(int x0, int x1, int half, int y)
        {
            for (int x = x0; x < x1; x++) { yield return Frame.Block(x, y, -half); yield return Frame.Block(x, y, half - 1); }
            for (int z = 1 - half; z < half - 1; z++) { yield return Frame.Block(x0, y, z); yield return Frame.Block(x1 - 1, y, z); }
        }
    }
}