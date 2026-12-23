using Vintagestory.API.Common;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// Server: things given to a player. Vanilla's TryGiveItemstack says yes when only part of a stack went into the bags and
    /// leaves the rest in the stack it was handed: here the rest falls at their feet.
    /// </summary>
    public static class Giving
    {
        /// <summary>False if nothing of it fitted, and then nothing was given.</summary>
        public static bool TryGive(this IServerPlayer player, ItemStack stack)
        {
            if (!player.InventoryManager.TryGiveItemstack(stack, true)) return false;
            if (stack.StackSize > 0) Drop(player, stack);
            return true;
        }

        /// <summary>Into their bags, what doesn't fit at their feet.</summary>
        public static void GiveOrDrop(this IServerPlayer player, ItemStack stack)
        {
            if (stack is not { StackSize: > 0 }) return;
            player.InventoryManager.TryGiveItemstack(stack, true);
            if (stack.StackSize > 0) Drop(player, stack);
        }

        static void Drop(IServerPlayer player, ItemStack stack) => player.Entity.World.SpawnItemEntity(stack, player.Entity.Pos.XYZ.Add(0, 0.5, 0));
    }
}
