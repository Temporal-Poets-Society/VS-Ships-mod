using Vintagestory.API.Common;

namespace Hansa
{
    /// <summary>
    /// (SH-0056) A teleport takes someone aboard off the ship. Vanilla teleports what a mounted entity sits on, and
    /// everyone aboard is mounted on a <see cref="ShipSeat"/>, so a /tp of a player on her deck carried the whole ship
    /// ashore. Prefix of <c>EntityAgent.TeleportToDouble</c> and <c>EntityPlayer.TeleportToDouble</c>, server only.
    /// </summary>
    public static class TeleportOffDeck
    {
        public static void Before(EntityAgent __instance)
        {
            if (__instance.World?.Side == EnumAppSide.Server && __instance.MountedOn is ShipSeat) __instance.TryUnmount(force: true);
        }
    }
}
