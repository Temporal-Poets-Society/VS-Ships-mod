using System;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;
using Vintagestory.GameContent;

namespace TarBurning
{
    /// <summary>
    /// Tar wood: an item of vanilla's firewood class (so it stacks and burns, and vanilla's charcoal pit sees it, as firewood)
    /// with the attribute <c>tarWood</c>.
    /// </summary>
    public static class TarWood
    {
        /// <summary>The tar wood in a stack on the ground, in full blocks (0: none, or something else lies there).</summary>
        public static float FullBlocks(IWorldAccessor world, BlockPos pos)
        {
            var pile = world.BlockAccessor.GetBlockEntity<BlockEntityGroundStorage>(pos);
            var stack = pile?.Inventory[0]?.Itemstack;
            if (stack?.Collectible?.Attributes?["tarWood"].AsBool() != true) return 0;
            return stack.StackSize / (float)Math.Max(1, pile.StorageProps?.StackingCapacity ?? 32);
        }
    }
}
