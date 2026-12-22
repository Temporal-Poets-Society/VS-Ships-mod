using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Datastructures;

namespace Hansa
{
    /// <summary>
    /// How far a ship has come, on the slip and then fitted out afloat: the step, what was put in for it, the woods she is of, which blocks of her sides and decks
    /// are caulked and tarred, which timbers of the yard are already down. All of it is saved and sent as one tree.
    /// </summary>
    public class SiteState
    {
        public readonly SitePlan Plan;
        public int Step;
        public BuildingShares Shares = new();
        public readonly Dictionary<string, string> Woods = new();
        /// <summary>For the step in hand, by item.</summary>
        public readonly Dictionary<string, int> Put = new();
        /// <summary>All that is in her and her yard now, by item.</summary>
        public readonly Dictionary<string, int> Holds = new();
        /// <summary>How far each block of a surface is: 0 bare, then a level for each job done on it (SiteSeams).</summary>
        public readonly Dictionary<string, byte[]> Worked = new();
        /// <summary>Timbers of the yard knocked out or struck in the step in hand.</summary>
        public readonly HashSet<int> Down = new();
        /// <summary>The ship she has become, once she is launched.</summary>
        public long ShipId;

        /// <param name="afloat">off the slip: her seams and the yard are done with</param>
        public SiteState(SitePlan plan, bool afloat = false)
        {
            Plan = plan;
            if (!afloat) foreach (var (surface, patches) in plan.Patches) Worked[surface] = new byte[patches.Length];
        }

        public SiteStep Now => Plan.Steps[Math.Min(Step, Plan.Steps.Length - 1)];

        public int Need(SiteItem i) => Shares.Whole(i);
        public int Missing(SiteItem i) => Now.Later ? 0 : Math.Max(0, Need(i) - Put.GetValueOrDefault(i.Item));
        public bool Filled => Now.Items.All(i => Missing(i) == 0);

        public void Add(string item, int count)
        {
            Put[item] = Put.GetValueOrDefault(item) + count;
            Holds[item] = Holds.GetValueOrDefault(item) + count;
        }

        public void Return(string item, int count)
        {
            int left = Holds.GetValueOrDefault(item) - count;
            if (left > 0) Holds[item] = left; else Holds.Remove(item);
        }

        public void Next()
        {
            Step++;
            Put.Clear();
            Down.Clear();
        }

        /// <summary>The step in hand is one that materials are put into, and it has all it needs.</summary>
        public bool Passed => Now.Work == "fill" && !Now.Later && Filled;

        /// <summary>Does this timber stand there now?</summary>
        public bool Stands(int timber)
        {
            var t = Plan.Timbers;
            int from = t.Step[timber], until = t.Until[timber];
            if (until < 0 && Now.Work == "launch") return false;                     // the ship herself is on the ways
            if (Plan.From[timber] > Step || until >= 0 && until < Step) return false;
            if (until == Step) return !Down.Contains(timber);
            if (from < Step) return true;
            var item = Now.Items[t.Item[timber]];
            int need = Need(item);
            return need == 0 || Put.GetValueOrDefault(item.Item) >= Plan.Share[timber] * need - 1e-6;
        }

        // ------------------------------------------------------------------ saved and sent

        public void ToTree(ITreeAttribute tree)
        {
            tree.SetInt("step", Step);
            tree["woods"] = Strings(Woods);
            tree["put"] = Counts(Put);
            tree["holds"] = Counts(Holds);
            foreach (var (surface, done) in Worked) tree.SetBytes("worked-" + surface, (byte[])done.Clone());
            tree.SetLong("ship", ShipId);
            tree["down"] = new IntArrayAttribute(Down.OrderBy(i => i).ToArray());
            tree["shares"] = new FloatArrayAttribute(new[] { Shares.Wood, Shares.Iron, Shares.Rope, Shares.Cloth, Shares.Oakum });
        }

        public void FromTree(ITreeAttribute tree)
        {
            Step = tree.GetInt("step");
            ShipId = tree.GetLong("ship");
            Read(tree, "woods", Woods, a => (a as StringAttribute)?.value);
            Read(tree, "put", Put, a => (a as IntAttribute)?.value ?? 0);
            Read(tree, "holds", Holds, a => (a as IntAttribute)?.value ?? 0);
            foreach (var (surface, done) in Worked)
                if (tree.GetBytes("worked-" + surface) is byte[] b && b.Length == done.Length) b.CopyTo(done, 0);      // (another model's blocks: begun anew)
            Down.Clear();
            if (tree["down"] is IntArrayAttribute d) Down.UnionWith(d.value);
            if (tree["shares"] is FloatArrayAttribute { value.Length: 5 } s)
                Shares = new BuildingShares { Wood = s.value[0], Iron = s.value[1], Rope = s.value[2], Cloth = s.value[3], Oakum = s.value[4] };
        }

        static TreeAttribute Strings(Dictionary<string, string> from)
        {
            var t = new TreeAttribute();
            foreach (var (k, v) in from) t.SetString(k, v);
            return t;
        }

        static TreeAttribute Counts(Dictionary<string, int> from)
        {
            var t = new TreeAttribute();
            foreach (var (k, v) in from) t.SetInt(k, v);
            return t;
        }

        static void Read<T>(ITreeAttribute tree, string key, Dictionary<string, T> to, Func<IAttribute, T> value)
        {
            to.Clear();
            if (tree.GetTreeAttribute(key) is ITreeAttribute t) foreach (var (k, v) in t) to[k] = value(v);
        }
    }
}
