using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;

namespace Hansa
{
    /// <summary>What one ship has of her fitting out: the steps done (its <see cref="SiteState"/> goes on counting where the slip's left off), and all that follows from them.</summary>
    public sealed class Outfit
    {
        public readonly OutfitDef Def;
        public readonly SiteState State;
        readonly ShipDefinition ship;
        readonly int first;

        /// <summary>Her sails as they are set with those she has.</summary>
        public SailSteps Sails { get; private set; }
        /// <summary>How many of the steps are done; the next is in hand.</summary>
        public int Done { get; private set; } = -1;
        /// <summary>A number that changes with whatever is put in.</summary>
        public int Version { get; private set; }

        public Outfit(ShipDefinition ship, SitePlan plan)
        {
            this.ship = ship;
            Def = ship.Outfit;
            State = new SiteState(plan, afloat: true);
            first = plan.StepOf(Def.Steps[0].Code);
        }

        /// <summary>After the state changed; true if a step was done.</summary>
        public bool Follow()
        {
            Version++;
            standing.Clear();
            int now = Math.Clamp(State.Step - first, 0, Def.Steps.Length);
            if (now == Done) return false;
            Done = now;
            Sails = SailSteps.Of(ship, Def.Steps.Take(Done).SelectMany(s => s.Sails).ToArray());
            return true;
        }

        /// <summary>Nothing is left but what is added later.</summary>
        public bool Finished => Def.Steps.Skip(Done).All(s => s.Later);

        public bool Has(int step) => step < Done;
        public bool HasStep(string code) => Has(Array.FindIndex(Def.Steps, s => s.Code == code));
        public bool HasPart(string group) => Has(Def.OfGroup(group));
        public bool HasFixture(string code) => Has(Def.OfFixture(code));
        public bool HasLadder(string code) => Has(Def.OfLadder(code));
        public bool HasMast(string code) => Has(Def.OfMast(code));
        public bool HasMasthead(string code) => Has(Def.OfMasthead(code));
        public bool HasRigging(string code) => Has(Def.OfRigging(code));
        public bool HasSail(string code) => Has(Def.OfSail(code));

        IEnumerable<OutfitStepDef> Missing => Def.Steps.Skip(Done);
        /// <summary>How much higher she floats than when she is finished, and how far her bow is up.</summary>
        public double Lift => Missing.Sum(s => s.Lift);
        public double Trim => Missing.Sum(s => s.Trim);

        /// <summary>Does the step in hand still need this?</summary>
        public bool Needs(ItemStack stack) =>
            stack != null && State.Now.Items.Any(i => State.Missing(i) > 0 && SiteMaterials.Matches(stack, i.Item, State.Woods, out _));

        /// <summary>Which timbers of a group of the step in hand stand already.</summary>
        public bool[] Standing(OutfitQuads q)
        {
            if (standing.TryGetValue(q, out var there)) return there;
            return standing[q] = q.Share.Select((share, n) =>
            {
                var item = State.Now.Items.FirstOrDefault(i => i.Item == q.Items[q.Item[n]]);
                return item != null && State.Put.GetValueOrDefault(item.Item) >= share * State.Need(item) - 1e-3;
            }).ToArray();
        }
        readonly Dictionary<OutfitQuads, bool[]> standing = new();
    }
}
