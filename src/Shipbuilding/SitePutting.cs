using System;
using Vintagestory.API.Common;

namespace Hansa
{
    /// <summary>Server: materials put into a site or a ship being fitted out, by as many players as like and in any portions. What is held goes in, or with Shift all that fits from the bags.</summary>
    public static class SitePutting
    {
        /// <summary>An error's language code, or null.</summary>
        public static string Put(IBuilding site, IYardHand hand, bool all)
        {
            int put = 0;
            foreach (var slot in all ? hand.Bags : new[] { hand.Held }) put += From(slot, site.Progress, hand.Free);
            if (put == 0) return all ? "ships:site-nothing-fits" : "ships:site-not-needed";
            SiteWork.Sound(site, "block/planks", hand.At);
            if (site.Progress.Filled) SiteWork.Finish(site, hand);
            site.Changed();
            return null;
        }

        /// <summary>Takes from a slot what the step still needs of it; how many. The first wood put in is the ship's.</summary>
        static int From(ItemSlot slot, SiteState state, bool free)
        {
            foreach (var item in state.Now.Items)
            {
                int missing = state.Missing(item);
                if (missing == 0 || !SiteMaterials.Matches(slot.Itemstack, item.Item, state.Woods, out string wood)) continue;
                int n = Math.Min(missing, slot.StackSize);
                if (wood != null) state.Woods[SiteMaterials.KindOf(item.Item)] = wood;
                state.Add(item.Item, n);
                if (!free) { slot.TakeOut(n); slot.MarkDirty(); }
                return n;
            }
            return 0;
        }
    }
}
