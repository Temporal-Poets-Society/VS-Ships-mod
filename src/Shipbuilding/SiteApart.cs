using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;

namespace Hansa
{
    /// <summary>Server: a site taken apart before the launch. All that is in her comes back but what is driven in or smeared on, and the slip's pegs with it.</summary>
    public static class SiteApart
    {
        static readonly string[] Lost = { "game:metalnailsandstrips-iron", "ships:tarredoakum", "tar", "game:fat" };

        public static void TakeApart(EntityShipSite site, IYardHand hand)
        {
            foreach (var (item, count) in site.Progress.Holds.ToArray())
                if (!Lost.Contains(item)) SiteWork.Give(site, hand, item, count);
            hand.Give(new ItemStack(site.World.GetItem(new AssetLocation("ships", "slip-" + site.Plan.Code))));
            SiteWork.Sound(site, "block/planks", hand.At);
            site.World.Logger.Audit("[ships] {0} took apart the site of a {1} at {2}, step {3}", hand.Name, site.Plan.Code, site.Pos.AsBlockPos, site.Progress.Now.Code);
            site.Die(EnumDespawnReason.Removed);
        }
    }
}
