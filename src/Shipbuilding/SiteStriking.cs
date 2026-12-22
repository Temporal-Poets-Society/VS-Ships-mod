using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// Server: the yard taken down by hand, a hammer in it. The scaffold goes lift by lift from the top; the shores and keel blocks one
    /// by one, the one nearest to where the blow falls. What each was made of goes back to whoever struck it, in whole items as they add up.
    /// </summary>
    public static class SiteStriking
    {
        /// <summary>The height of a lift: what has its foot this near the highest foot comes down together.</summary>
        const double Lift = 1.9;
        /// <summary>How far past what is aimed at the hammer gets: the keel blocks stand behind the cradle.</summary>
        public const double Past = 2.5;

        public static string Strike(EntityShipSite site, IYardHand hand)
        {
            if (!HasHammer(hand)) return "ships:site-needs-hammer";
            var t = site.Plan.Timbers;
            var left = Left(site.Progress);
            double top = left.Max(i => t.Box[i][1]);
            TakeDown(site, hand, left.Where(i => t.Box[i][1] > top - Lift));
            SiteWork.Sound(site, "block/planks", hand.At);
            return null;
        }

        /// <param name="at">where it was aimed at, in her frame</param>
        public static string KnockOut(EntityShipSite site, IYardHand hand, Vec3d at)
        {
            if (!HasHammer(hand)) return "ships:site-needs-hammer";
            var t = site.Plan.Timbers;
            double Off(int i) => Math.Sqrt(Enumerable.Range(0, 3).Sum(k => Math.Pow(Math.Max(0, Math.Max(t.Box[i][k] - at[k], at[k] - t.Box[i][k + 3])), 2)));
            int timber = Left(site.Progress).MinBy(Off);
            if (Off(timber) > Past) return "ships:site-aim-at-shore";
            TakeDown(site, hand, Stack(site.Plan, timber));
            SiteWork.Sound(site, "block/wood-tool", hand.At);
            return null;
        }

        /// <summary>A shore alone; a keel block with those it is stacked with.</summary>
        static IEnumerable<int> Stack(SitePlan plan, int timber)
        {
            var t = plan.Timbers;
            if (t.Kind[timber] != "keel block") return new[] { timber };
            return Enumerable.Range(0, t.Count).Where(i => t.Kind[i] == "keel block" && Math.Abs(t.Box[i][0] - t.Box[timber][0]) < 0.1);
        }

        static bool HasHammer(IYardHand hand) => hand.Held.Itemstack?.Collectible is { Tool: EnumTool.Hammer };

        static int[] Left(SiteState state) =>
            Enumerable.Range(0, state.Plan.Timbers.Count).Where(i => state.Plan.Timbers.Until[i] == state.Step && !state.Down.Contains(i)).ToArray();

        static void TakeDown(EntityShipSite site, IYardHand hand, IEnumerable<int> timbers)
        {
            var state = site.Progress;
            var before = state.Now.Back.ToDictionary(b => b.Item, b => Given(state, b));
            state.Down.UnionWith(timbers);
            foreach (var b in state.Now.Back) SiteWork.GiveBack(site, hand, b.Item, Given(state, b) - before[b.Item]);
            if (Left(state).Length == 0) SiteWork.Finish(site, hand);
            site.Changed();
        }

        /// <summary>How many of an item the timbers already down have given back.</summary>
        static int Given(SiteState state, SiteItem back)
        {
            var t = state.Plan.Timbers;
            double all = 0, down = 0;
            for (int i = 0; i < t.Count; i++)
            {
                if (t.Until[i] != state.Step || state.Plan.Steps[t.Step[i]].Items[t.Item[i]].Item != back.Item) continue;
                all += t.Amount[i];
                if (state.Down.Contains(i)) down += t.Amount[i];
            }
            return (int)Math.Floor(state.Need(back) * down / Math.Max(all, 1e-9) + 1e-6);
        }
    }
}