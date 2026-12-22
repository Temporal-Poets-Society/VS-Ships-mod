using System;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;
using Vintagestory.GameContent;

namespace TarBurning
{
    /// <summary>Barrels, buckets and other liquid containers that stand where the tar comes out (<see cref="TarDrain"/>).</summary>
    public static class TarVessels
    {
        /// <summary>Pours tar into what stands at a place. Returns how many portions went in.</summary>
        public static int Pour(IWorldAccessor world, BlockPos pos, ItemStack tar, float perLitre)
        {
            // (a hair more than asked for: vanilla cuts litres x portions to a whole number)
            var be = world.BlockAccessor.GetBlockEntity(pos);
            if (be is BlockEntityGroundStorage ground)
            {
                int into = 0;
                foreach (var slot in ground.Inventory)
                {
                    if (into >= tar.StackSize) break;
                    if (slot.Itemstack is not { StackSize: 1 } held || held.Collectible is not ILiquidSink vessel) continue;
                    var rest = tar.Clone();
                    rest.StackSize -= into;
                    int n = vessel.TryPutLiquid(held, rest, (rest.StackSize + 0.01f) / perLitre);
                    if (n <= 0) continue;
                    into += n;
                    slot.MarkDirty();
                }
                if (into > 0) ground.MarkDirty(true);
                return into;
            }
            if (be is not BlockEntityContainer || be is BlockEntityBarrel { Sealed: true } || be.Block is not ILiquidSink box) return 0;
            return box.TryPutLiquid(pos, tar, (tar.StackSize + 0.01f) / perLitre);
        }

        /// <summary>Whether a liquid container stands at a place, with room for tar or not.</summary>
        public static bool Stands(IWorldAccessor world, BlockPos pos) => world.BlockAccessor.GetBlockEntity(pos) is { } be &&
            (be is BlockEntityGroundStorage ground ? ground.Inventory.Any(s => s.Itemstack?.Collectible is ILiquidSink) : be is BlockEntityContainer && be.Block is ILiquidSink);

        /// <summary>Litres of tar that what stands at a place can still take.</summary>
        public static float Room(IWorldAccessor world, BlockPos pos, Item tar)
        {
            static float Left(ILiquidSink sink, ItemStack content, float litres, Item tar) =>
                content == null || content.Collectible == tar ? Math.Max(0, sink.CapacityLitres - litres) : 0;

            var be = world.BlockAccessor.GetBlockEntity(pos);
            if (be is BlockEntityGroundStorage ground)
                return ground.Inventory.Where(s => s.Itemstack is { StackSize: 1 } h && h.Collectible is ILiquidSink)
                    .Sum(s => Left((ILiquidSink)s.Itemstack.Collectible, ((ILiquidSink)s.Itemstack.Collectible).GetContent(s.Itemstack), ((ILiquidSink)s.Itemstack.Collectible).GetCurrentLitres(s.Itemstack), tar));
            if (be is not BlockEntityContainer || be is BlockEntityBarrel { Sealed: true } || be.Block is not ILiquidSink box) return 0;
            return Left(box, box.GetContent(pos), box.GetCurrentLitres(pos), tar);
        }
    }
}
