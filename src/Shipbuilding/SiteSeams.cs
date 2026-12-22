using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>One job along her seams: what it is done with, the level a block is at after it, the item it uses up (null: none).</summary>
    public sealed record SeamJob(string Tool, byte Level, string Item);

    /// <summary>
    /// Her sides and decks, caulked and tarred by hand, some blocks at each stroke round the place that is aimed at. How far a block is: for
    /// the sides 1 caulked, 2 scorched, 3 its first coat, 4 its second; for the decks 1 caulked, 2 its seams tarred.
    /// </summary>
    public static class SiteSeams
    {
        public const byte Caulked = 1, Scorched = 2, FirstCoat = 3, SecondCoat = 4, SeamsTarred = 2;
        public const string Oakum = "ships:tarredoakum", Tar = "tar";

        /// <summary>How far round the aim a stroke reaches (blocks), the blocks it does at most, and how long one takes (ms).</summary>
        public const double Reach = 2;
        const int MostBlocks = 6, StrokeMs = 450;

        static readonly SeamJob[]
            caulkSides = { new("oakum", Caulked, Oakum) },
            firstTar = { new("torch", Scorched, null), new("tar", FirstCoat, Tar) },
            secondTar = { new("tar", SecondCoat, Tar) },
            caulkDecks = { new("oakum", Caulked, Oakum), new("tar", SeamsTarred, Tar) };

        /// <summary>The jobs of a step, in the order each block gets them.</summary>
        public static SeamJob[] Jobs(SiteStep step) => step.Code switch
        {
            "caulk sides" => caulkSides,
            "first tar" => firstTar,
            "second tar" => secondTar,
            "caulk decks" => caulkDecks,
            _ => Array.Empty<SeamJob>()
        };

        /// <summary>Which of a look's textures a block this far is drawn with: bare, caulked, first coat, second coat.</summary>
        public static int Look(byte done) => done <= Caulked ? done : done == Scorched ? Caulked : done - 1;

        /// <summary>Inside, the thin coat goes on with the first on her sides.</summary>
        public static int InsideLook(SiteState state) => state.Step > state.Plan.StepOf("first tar") ? 1 : 0;

        /// <summary>The blocks as the steps before the one in hand leave them.</summary>
        public static void SetDone(SiteState state)
        {
            var plan = state.Plan;
            foreach (var done in state.Worked.Values) Array.Clear(done);
            foreach (var step in plan.Steps.Take(state.Step))
                if (Jobs(step) is { Length: > 0 } jobs) Array.Fill(state.Worked[step.Surface], jobs[^1].Level);
        }

        /// <summary>The share of a job that is done (0..1).</summary>
        public static double Done(SiteState state, SeamJob job)
        {
            var patches = state.Plan.Patches[state.Now.Surface];
            var worked = state.Worked[state.Now.Surface];
            double all = 0, done = 0;
            for (int i = 0; i < patches.Length; i++)
            {
                all += patches[i][3];
                if (worked[i] >= job.Level) done += patches[i][3];
            }
            return done / all;
        }

        // ------------------------------------------------------------------ the strokes (server)

        static readonly Dictionary<string, long> last = new();

        /// <summary>Is it time for this player's next stroke, the button held?</summary>
        public static bool InTime(string player, long now)
        {
            if (last.TryGetValue(player, out long ms) && now - ms is >= 0 and < StrokeMs) return false;
            last[player] = now;
            return true;
        }

        /// <summary>A stroke at a place (ship-local) with what is in hand; an error's language code, or null.</summary>
        public static string Stroke(EntityShipSite site, IYardHand hand, Vec3d at)
        {
            var state = site.Progress;
            var job = Array.Find(Jobs(state.Now), j => Holds(hand, j.Tool));
            if (job == null) return "ships:site-work-" + state.Now.Code.Replace(' ', '-');
            if (job.Tool == "oakum" && !hand.Free && hand.OffHand?.Itemstack?.Collectible is not { Tool: EnumTool.Hammer }) return "ships:seam-needs-hammer";

            var patches = state.Plan.Patches[state.Now.Surface];
            var worked = state.Worked[state.Now.Surface];
            double Off(int i) => Math.Sqrt(at.SquareDistanceTo(patches[i][0], patches[i][1], patches[i][2]));
            var near = Enumerable.Range(0, patches.Length).Where(i => worked[i] == job.Level - 1 && Off(i) <= Reach).OrderBy(Off).Take(MostBlocks).ToArray();
            if (near.Length == 0) return Enumerable.Range(0, patches.Length).Any(i => worked[i] < job.Level && Off(i) <= Reach) ? "ships:seam-first" : "ships:seam-done-here";

            var item = Array.Find(state.Now.Items, i => i.Item == job.Item);
            double all = patches.Sum(p => p[3]), done = Done(state, job);
            bool fed = false;
            int blocks = 0;
            foreach (int i in near)
            {
                done += patches[i][3] / all;
                if (item != null && state.Put.GetValueOrDefault(item.Item) < Math.Ceiling(state.Need(item) * done - 1e-6))
                {
                    if (fed || !Feed(hand, job.Tool)) break;
                    fed = true;
                    state.Add(item.Item, 1);
                    if (state.Put[item.Item] < Math.Ceiling(state.Need(item) * done - 1e-6)) break;
                }
                worked[i] = job.Level;
                blocks++;
            }
            if (blocks == 0 && !fed) return "ships:seam-empty";
            SiteWork.Sound(site, job.Tool switch { "oakum" => "block/wood-tool", "torch" => "held/torch-attack", _ => "effect/squish1" }, hand.At);
            if (worked.All(w => w >= Jobs(state.Now)[^1].Level)) SiteWork.Finish(site, hand);
            site.Changed();
            return null;
        }

        static bool Holds(IYardHand hand, string tool) => tool switch
        {
            "oakum" => hand.Held.Itemstack?.Collectible.Code.ToString() == Oakum,
            "torch" => EntityShip.Igniter(hand.Held.Itemstack) == 2,
            _ => SiteTar.Holds(hand.Held.Itemstack)
        };

        /// <summary>One oakum, or a litre of tar, out of the hand.</summary>
        static bool Feed(IYardHand hand, string tool)
        {
            if (hand.Free) return true;
            if (tool == "tar" && !SiteTar.Take(hand.Held.Itemstack)) return false;
            if (tool == "oakum") hand.Held.TakeOut(1);
            hand.Held.MarkDirty();
            return true;
        }
    }
}
