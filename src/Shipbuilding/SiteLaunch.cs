using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// Server: the last shore is out and she goes. The ship herself takes the place of her timbers on the slip; the ways stay till she
    /// floats, then what they and her cradle were made of lies on the shore and the site is done.
    /// </summary>
    public static class SiteLaunch
    {
        /// <summary>How long a site whose ship is not to be found waits for her (seconds): she may load later.</summary>
        const float Patience = 30;
        /// <summary>Where the post her hawser is made fast to stands: so far in from the water's edge, and beside the ways (blocks).</summary>
        const double PostInland = 1.5, PostAside = 4.5;

        public static void Go(EntityShipSite site)
        {
            var world = site.World;
            var mod = site.Api.ModLoader.GetModSystem<HansaMod>();
            var ship = (EntityShip)world.ClassRegistry.CreateEntity(world.GetEntityType(new AssetLocation("ships", site.Plan.Code)));
            var f = site.Frame;
            ship.Pos.SetPos(f.X, f.Y, f.Z);
            ship.Pos.Dimension = f.Dimension;
            ship.Pos.Yaw = (float)f.Yaw;
            ship.PositionBeforeFalling.Set(f.X, f.Y, f.Z);
            ship.Attributes.SetString("origin", "playerplaced");
            EntityShip.LaunchUnarmed(ship, mod.GetShip(site.Plan.Code));
            EntityShip.OnTheWays(ship, site.Plan, f, Drop(site));
            EntityShip.FitOutFrom(ship, site.Progress, f.ToWorld(site.Plan.ShoreX + PostInland, site.Plan.Ground, PostAside));
            world.SpawnEntity(ship);
            site.Progress.ShipId = ship.EntityId;
            site.Changed();
            world.Logger.Audit("[ships] The {0} built at {1} is launched as ship #{2}", site.Plan.Code, site.Pos.AsBlockPos, ship.EntityId);
            world.PlaySoundAt(new AssetLocation("game:sounds/block/creak/woodcreak_long1"), f.X, f.Y, f.Z, null, false, 64);
        }

        /// <summary>How many blocks the water lies under the ground now.</summary>
        static int Drop(EntityShipSite site)
        {
            var plan = site.Plan;
            int level = (int)Math.Round(site.Pos.Y);
            for (int d = 0; d < plan.Launch.MaxDrop; d++)
                if (site.World.BlockAccessor.GetBlock(site.Frame.Block(plan.ShoreX - 2, level - 1 - d, 0), BlockLayersAccess.Fluid).IsLiquid()) return d;
            return plan.Launch.MaxDrop;
        }

        /// <summary>Is she still on the ways?</summary>
        public static bool Sliding(EntityShipSite site, ref float waited, float dt)
        {
            if (site.World.GetEntityById(site.Progress.ShipId) is EntityShip ship) { waited = 0; return ship.Launching != null; }
            waited += dt;
            return waited < Patience;
        }

        public static void ClearAway(EntityShipSite site)
        {
            var state = site.Progress;
            var at = site.Frame.ToWorld(site.Plan.ShoreX + 3.5, site.Plan.Ground + 0.5, 0);
            foreach (var b in state.Now.Back)
                foreach (var stack in SiteWork.Stacks(site, b.Item, state.Need(b))) site.World.SpawnItemEntity(stack, at);
            site.Die(EnumDespawnReason.Removed);
        }
    }
}
