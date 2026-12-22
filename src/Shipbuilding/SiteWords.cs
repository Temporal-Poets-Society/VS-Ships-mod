using System.Collections.Generic;
using System.Linq;
using System.Text;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Config;
using Vintagestory.API.Util;

namespace Hansa
{
    /// <summary>What a site, or a ship being fitted out, tells who looks at it: the step, what is missing for it, and what the hands can do.</summary>
    public static class SiteWords
    {
        /// <summary>A step's name in the player's language, or as the plan has it.</summary>
        public static string Name(SiteStep step) => Lang.GetIfExists("ships:buildstep-" + step.Code.Replace(' ', '-')) ?? step.Name;

        public static string Info(IWorldAccessor world, SiteState state)
        {
            var text = new StringBuilder();
            text.AppendLine(state.Now.OnSlip ? Lang.Get("ships:site-step", state.Step + 1, state.Plan.SlipSteps, Name(state.Now))
                : Lang.Get("ships:outfit-step", state.Step + 1 - state.Plan.SlipSteps, state.Plan.AfloatSteps, Name(state.Now)));
            foreach (var i in state.Now.Items)
                if (state.Missing(i) is int n && n > 0) text.AppendLine(Lang.Get("ships:site-missing", n, SiteMaterials.Name(world, i.Item, state.Woods), state.Need(i)));
            foreach (var job in SiteSeams.Jobs(state.Now)) text.AppendLine(Lang.Get("ships:seam-share-" + job.Tool, (int)(SiteSeams.Done(state, job) * 100)));
            if (state.Now.Work != "fill") text.AppendLine(Lang.Get("ships:site-work-" + (state.Now.Surface != null ? state.Now.Code.Replace(' ', '-') : state.Now.Work)));
            return text.ToString();
        }

        public static WorldInteraction[] Help(IClientWorldAccessor world, SiteState state)
        {
            var help = new List<WorldInteraction>();
            if (state.Now.Work == "fill")
            {
                var stacks = state.Now.Items.Where(i => state.Missing(i) > 0).Select(i => SiteMaterials.Stack(world, i.Item, state.Woods, 1)).Where(s => s != null).ToArray();
                if (stacks.Length > 0)
                {
                    help.Add(new WorldInteraction { ActionLangCode = "ships:site-help-put", MouseButton = EnumMouseButton.Right, Itemstacks = stacks });
                    help.Add(new WorldInteraction { ActionLangCode = "ships:site-help-put-all", MouseButton = EnumMouseButton.Right, HotKeyCode = "shift", Itemstacks = stacks });
                }
            }
            else if (state.Now.Work is "strike" or "free")
                help.Add(new WorldInteraction { ActionLangCode = "ships:site-help-" + state.Now.Work, MouseButton = EnumMouseButton.Right, Itemstacks = Hammers(world) });
            foreach (var job in SiteSeams.Jobs(state.Now))
                help.Add(new WorldInteraction { ActionLangCode = "ships:seam-help-" + job.Tool, MouseButton = EnumMouseButton.Right, Itemstacks = SeamTools(world, job.Tool) });
            if (SiteWork.CanTakeApart(state)) help.Add(new WorldInteraction { ActionLangCode = "ships:site-help-apart", MouseButton = EnumMouseButton.Right, HotKeyCode = "shift", RequireFreeHand = true });
            return help.ToArray();
        }

        static ItemStack[] SeamTools(IWorldAccessor world, string tool)
        {
            var thing = tool switch
            {
                "oakum" => world.GetItem(new AssetLocation(SiteSeams.Oakum)),
                "torch" => world.GetBlock(new AssetLocation("game:torch-basic-lit-up")),
                _ => (CollectibleObject)world.GetBlock(new AssetLocation("game:woodbucket"))
            };
            return thing == null ? null : new[] { new ItemStack(thing) };
        }

        public static ItemStack[] Hammers(IWorldAccessor world) =>
            ObjectCacheUtil.GetOrCreate(world.Api, "ships-hammers", () => world.SearchItems(new AssetLocation("game:hammer-*")).Select(i => new ItemStack(i)).ToArray());
    }
}
