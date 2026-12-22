using System;
using System.Collections.Generic;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// Server: a player's right-click on a site. It is checked here (their reach, the land's owner) and goes to the job the step asks
    /// for: putting materials in, caulking and tarring, striking the scaffold, knocking the shores out, or taking the whole site apart.
    /// </summary>
    public static class SiteWork
    {
        /// <summary>How long Shift and the right button are held with an empty hand to take a site apart (seconds).</summary>
        public const float ApartSeconds = 4;

        public static void Use(EntityShipSite site, IServerPlayer player, SiteUsePacket use)
        {
            if (site.Plan == null || !site.Alive) return;
            var at = site.Frame.ToWorld(use.X, use.Y, use.Z);
            var eye = player.Entity.Pos.XYZ.Add(player.Entity.LocalEyePos);
            if (player.Entity.Pos.Dimension != site.Pos.Dimension || eye.DistanceTo(at) > player.WorldData.PickingRange + 1) return;
            if (!site.World.Claims.TryAccess(player, at.AsBlockPos, EnumBlockAccessFlags.BuildOrBreak)) return;
            Use(site, new PlayerHand(player), use);
        }

        /// <summary>The same on a ship being fitted out afloat: her crew puts in what the step in hand needs, from anywhere on her.</summary>
        public static void Use(EntityShip ship, IServerPlayer player, SiteUsePacket use)
        {
            if (ship.Outfit is not { Finished: false } || !ship.Alive || ship.Launching != null || ship.GoneDown || player.Entity?.Alive != true) return;
            ship.LocalToWorld(use.X, use.Y, use.Z, out double x, out double y, out double z);
            var eye = player.Entity.Pos.XYZ.Add(player.Entity.LocalEyePos);
            if (player.Entity.Pos.Dimension != ship.Pos.Dimension || eye.DistanceTo(new Vec3d(x, y, z)) > player.WorldData.PickingRange + Sway) return;
            if (HansaMod.CrewOnly(player, ship)) return;
            var hand = new PlayerHand(player);
            if (SitePutting.Put(ship, hand, use.Shift) is string error) hand.Tell(error);
        }

        /// <summary>How far she may have moved on since the click (blocks).</summary>
        const double Sway = 2;

        public static void Use(EntityShipSite site, IYardHand hand, SiteUsePacket use)
        {
            if (use.Shift && hand.Held.Empty && CanTakeApart(site.Progress))
            {
                if (use.Held >= ApartSeconds) SiteApart.TakeApart(site, hand);
                return;
            }
            if (site.Progress.Now.Surface != null)
            {
                if (!SiteSeams.InTime(hand.Name, site.World.ElapsedMilliseconds)) return;
                // (held along the seams it says nothing of a place that is done)
                if (SiteSeams.Stroke(site, hand, new Vec3d(use.X, use.Y, use.Z)) is string why && (use.Held == 0 || why != "ships:seam-done-here")) hand.Tell(why);
                return;
            }
            if (use.Held > 0) return;
            string error = site.Progress.Now.Work switch
            {
                "fill" => SitePutting.Put(site, hand, use.Shift),
                "strike" => SiteStriking.Strike(site, hand),
                "free" => SiteStriking.KnockOut(site, hand, new Vec3d(use.X, use.Y, use.Z)),
                _ => "ships:site-work-" + site.Progress.Now.Work
            };
            if (error != null) hand.Tell(error);
        }

        /// <summary>Until the shores go she can still be taken apart.</summary>
        public static bool CanTakeApart(SiteState state) => state.Now.OnSlip && state.Now.Work is not ("free" or "launch");

        /// <summary>The step is done: what comes down with it is given back, and the next begins; one that asks for nothing is done too.</summary>
        public static void Finish(IBuilding site, IYardHand hand)
        {
            var state = site.Progress;
            do
            {
                if (state.Now.Work == "fill")
                    foreach (var b in state.Now.Back) GiveBack(site, hand, b.Item, state.Need(b));
                state.Next();
            }
            while (state.Passed);
        }

        public static void GiveBack(IBuilding site, IYardHand hand, string item, int count)
        {
            if (count <= 0) return;
            site.Progress.Return(item, count);
            Give(site, hand, item, count);
        }

        public static void Give(IBuilding site, IYardHand hand, string item, int count)
        {
            foreach (var stack in Stacks(site, item, count)) hand.Give(stack);
        }

        /// <summary>So many of an item, in whole stacks.</summary>
        public static IEnumerable<ItemStack> Stacks(IBuilding site, string item, int count)
        {
            while (count > 0)
            {
                var stack = SiteMaterials.Stack(site.World, item, site.Progress.Woods, count);
                if (stack == null) { site.World.Logger.Error("[ships] There is no item {0} to give back", SiteMaterials.Code(item, site.Progress.Woods)); yield break; }
                stack.StackSize = Math.Min(count, stack.Collectible.MaxStackSize);
                count -= stack.StackSize;
                yield return stack;
            }
        }

        public static void Sound(IBuilding site, string sound, Vec3d at, float range = 32) =>
            site.World.PlaySoundAt(new AssetLocation("game:sounds/" + sound), at.X, at.Y, at.Z, null, true, range);
    }
}
