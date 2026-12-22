using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>/ships-site: for whoever runs the server, to look at a site's steps without putting the materials in.</summary>
    public static class SiteCommands
    {
        public static void Register(ICoreServerAPI api, Shipyard yard)
        {
            var parse = api.ChatCommands.Parsers;
            api.ChatCommands.Create("ships-site").WithDescription("Ships being built: list them, or set the step of the nearest").RequiresPrivilege(Privilege.controlserver)
                .BeginSubCommand("list").HandleWith(_ => TextCommandResult.Success(string.Join("\n", yard.Sites.Select(s => $"#{s.EntityId} {s.Plan.Code} at {s.Pos.AsBlockPos}, step {s.Progress.Step + 1} {s.Progress.Now.Code}, {s.Solid.Boxes} boxes")))).EndSubCommand()
                .BeginSubCommand("step").WithArgs(parse.All("code")).HandleWith(a => Step(yard, a)).EndSubCommand();
        }

        static TextCommandResult Step(Shipyard yard, TextCommandCallingArgs a)
        {
            var by = a.Caller.Pos;
            var site = yard.Sites.OrderBy(s => s.Pos.SquareDistanceTo(by)).FirstOrDefault();
            int step = site?.Plan.StepOf((string)a[0]) ?? -1;
            if (step < 0 || !site.Plan.Steps[step].OnSlip) return TextCommandResult.Error("No site, or no such step on the slip");
            SetStep(site, step);
            return TextCommandResult.Success($"#{site.EntityId}: {site.Progress.Now.Name}");
        }

        /// <summary>As if all before it had been put in and done.</summary>
        public static void SetStep(EntityShipSite site, int step)
        {
            var state = site.Progress;
            state.Holds.Clear();
            for (int i = 0; i < step; i++)
            {
                foreach (var q in site.Plan.Steps[i].Items) state.Holds[q.Item] = state.Holds.GetValueOrDefault(q.Item) + state.Need(q);
                foreach (var q in site.Plan.Steps[i].Back) state.Return(q.Item, state.Need(q));
            }
            state.Step = step - 1;
            state.Next();
            SiteSeams.SetDone(state);
            site.Changed();
        }
    }
}