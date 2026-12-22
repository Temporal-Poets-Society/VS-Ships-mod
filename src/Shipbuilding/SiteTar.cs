using Vintagestory.API.Common;
using Vintagestory.GameContent;

namespace Hansa
{
    /// <summary>Tar in a bucket, a jug or whatever else of the game's holds liquid.</summary>
    public static class SiteTar
    {
        static readonly AssetLocation portion = new("game:tarportion");

        public static bool Holds(ItemStack vessel) => Content(vessel)?.Collectible.Code.Equals(portion) == true;

        /// <summary>Takes a litre out of it. False: there is no whole litre in it.</summary>
        public static bool Take(ItemStack vessel)
        {
            int litre = (int)(BlockLiquidContainerBase.GetContainableProps(Content(vessel))?.ItemsPerLitre ?? 100);
            if (Content(vessel).StackSize < litre) return false;
            ((BlockLiquidContainerBase)vessel.Block).TryTakeContent(vessel, litre);
            return true;
        }

        static ItemStack Content(ItemStack vessel) => (vessel?.Block as BlockLiquidContainerBase)?.GetContent(vessel);
    }
}
