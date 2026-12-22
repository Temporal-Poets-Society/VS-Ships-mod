using System;
using System.Linq;
using System.Runtime.CompilerServices;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// One step of a ship's sail (<see cref="ShipDefinition.SailSteps"/>): the sails it sets besides the steps before it, in the
    /// order they're set, and how she sails under what's set then. The last step is all her sail: her design's own
    /// <see cref="ShipDefinition.Sailing"/>, so it has no numbers here.
    /// </summary>
    public class SailStepDef
    {
        /// <summary>Its name: "ships:sails-step-" and this.</summary>
        public string Code;
        public string[] Adds = Array.Empty<string>();
        public float NoGo;
        public float[][] Polar;
        public float FullWind;
        /// <summary>Her top speed under these sails against that under all of them (a little over 1: what's lost is that it takes more wind).</summary>
        public float Top = 1;
    }

    /// <summary>
    /// How her sails are set: in steps with sails of their own (SH-0051), one sail after another, or (a ship without steps)
    /// all of them together, half and full. <see cref="EntityShip.SailFraction"/> is how much of it is done, 0..1: with steps,
    /// each sail its own equal share of it in turn. Everything else follows from that one number, on the server and on
    /// every client alike.
    /// </summary>
    public sealed class SailSteps
    {
        /// <summary>Seconds to set one sail, and to take one in (a ship without steps: all of them, at her own rates).</summary>
        public const float SetSeconds = 4, TakeInSeconds = 3;
        const float Half = 0.55f, SetRate = 0.25f, TakeInRate = 0.35f;

        static readonly ConditionalWeakTable<ShipDefinition, SailSteps> all = new();
        public static SailSteps Of(ShipDefinition def) => all.GetValue(def, d => new SailSteps(d));

        /// <summary>The same for a ship that has only some of her sails yet: those of her steps that can be set whole, and one more for all she has.</summary>
        public static SailSteps Of(ShipDefinition def, string[] have) => have.Length == def.Sails.Length ? Of(def) : new SailSteps(def, have);

        readonly ShipDefinition def;
        readonly SailStepDef[] steps;
        /// <summary>When each sail (by its index) is set, counted from 0; and how many are set by the end of each step.</summary>
        readonly int[] turn, upTo;
        readonly double area;
        readonly SailingDef[] sailing;

        SailSteps(ShipDefinition d, string[] have = null)
        {
            def = d;
            Any = d.SailSteps is { Length: > 0 };
            steps = !Any ? Array.Empty<SailStepDef>() : have == null ? d.SailSteps : Within(d, have);
            turn = new int[d.Sails.Length];
            Count = have?.Length ?? turn.Length;
            area = d.Sails.Sum(s => Math.Max(0, s.Area));
            if (!Any) return;
            var order = steps.SelectMany(s => s.Adds).ToList();
            if (order.Count != Count || order.Distinct().Count() != Count || have == null && d.Sails.Any(s => !order.Contains(s.Code)))
                throw new InvalidOperationException($"{d.Code}: her sail steps must set each of her sails once");
            for (int i = 0; i < turn.Length; i++) turn[i] = order.IndexOf(d.Sails[i].Code);
            upTo = new int[steps.Length];
            for (int k = 0, n = 0; k < steps.Length; k++) upTo[k] = n += steps[k].Adds.Length;
            sailing = steps.Select((s, k) =>
            {
                var c = d.Sailing.Clone();
                if (s == d.SailSteps[^1]) return c;
                (c.NoGo, c.FullWind, c.Top) = (s.NoGo, s.FullWind, s.Top);
                c.Polar = s.Polar;
                return c;
            }).ToArray();
        }

        /// <summary>Her design's steps as far as her sails go; and what is left over as one more, with the numbers for all she has.</summary>
        static SailStepDef[] Within(ShipDefinition d, string[] have)
        {
            var whole = d.SailSteps.TakeWhile(s => s.Adds.All(have.Contains)).ToArray();
            var rest = have.Except(whole.SelectMany(s => s.Adds)).ToArray();
            if (rest.Length == 0) return whole;
            var all = d.Outfit.Sails.First(s => s.Adds.Length == have.Length && s.Adds.All(have.Contains));
            return whole.Append(new SailStepDef { Adds = rest, NoGo = all.NoGo, Polar = all.Polar, FullWind = all.FullWind, Top = all.Top }).ToArray();
        }

        /// <summary>Are her sails set in steps?</summary>
        public readonly bool Any;
        /// <summary>How many sails she has.</summary>
        public readonly int Count;
        /// <summary>Has she this sail (by its index)?</summary>
        public bool Has(int sail) => !Any || turn[sail] >= 0;

        /// <summary>The <see cref="EntityShip.SailSet"/> that is all her sail.</summary>
        public int Full => Any ? steps.Length : 2;

        /// <summary>What her sails are called at this SailSet, a lang key.</summary>
        public string Name(int set) => "ships:sails-" + (set <= 0 ? "furled" : set >= Full ? "full" : Any ? "step-" + steps[set - 1].Code : "half");

        /// <summary>The SailFraction this SailSet is worked toward.</summary>
        public float Goal(int set) => set <= 0 ? 0 : set >= Full ? Math.Min(1, Count) : Any ? upTo[set - 1] / (float)Count : Half;

        /// <summary>SailFraction after dt more seconds of the crew's work toward a SailSet.</summary>
        public float Work(float fraction, int set, float dt)
        {
            float n = Math.Max(1, Count);
            return fraction + GameMath.Clamp(Goal(set) - fraction, -dt * (Any ? 1 / (n * TakeInSeconds) : TakeInRate), dt * (Any ? 1 / (n * SetSeconds) : SetRate));
        }

        /// <summary>How far one of her sails is set (0..1).</summary>
        public float Sail(int sail, float fraction) =>
            !Any || sail < 0 || sail >= turn.Length ? fraction : turn[sail] < 0 ? 0 : Math.Clamp(fraction * Count - turn[sail], 0, 1);

        /// <summary>The share of her canvas that's set (0..1): what heels and steadies her and strains in a gale.</summary>
        public double Canvas(float fraction)
        {
            if (!Any || area <= 0) return fraction;
            double set = 0;
            for (int i = 0; i < turn.Length; i++) set += Math.Max(0, def.Sails[i].Area) * Sail(i, fraction);
            return set / area;
        }

        /// <summary>The least canvas she carries with any sail set.</summary>
        public double Least => Canvas(Goal(1));

        /// <summary>The sail set for <see cref="Sailing"/>'s speeds: with steps, 1 from the first on (what's set beyond it is in <see cref="Under"/>).</summary>
        public float Set(float fraction) => !Any ? fraction : Count == 0 ? 0 : Math.Min(1, fraction / Goal(1));

        /// <summary>How she sails at this SailFraction: the step's own numbers, and between two steps between theirs. Furled: as under all her sail.</summary>
        public SailingDef Under(float fraction)
        {
            if (!Any || Count == 0) return def.Sailing;
            if (fraction <= 0) return sailing[^1];
            float done = fraction * Count;
            int k = 0;
            while (k < steps.Length - 1 && done > upTo[k] + 1e-3f) k++;
            if (k == 0 || done >= upTo[k] - 1e-3f) return sailing[k];
            return Between(sailing[k - 1], sailing[k], (done - upTo[k - 1]) / (upTo[k] - upTo[k - 1]));
        }

        /// <summary>From a to b by t: her polars meet at the same share of the way from each one's no-go angle to right astern.</summary>
        static SailingDef Between(SailingDef a, SailingDef b, float t)
        {
            float Mix(float p, float q) => p + (q - p) * t;
            var c = b.Clone();
            (c.NoGo, c.FullWind, c.Top) = (Mix(a.NoGo, b.NoGo), Mix(a.FullWind, b.FullWind), Mix(a.Top, b.Top));
            float Share(float angle, SailingDef d) => (angle - d.NoGo) / (180 - d.NoGo);
            double At(float share, SailingDef d) => Sailing.Polar(d.NoGo + share * (180 - d.NoGo), d);
            var shares = a.Polar.Select(p => Share(p[0], a)).Concat(b.Polar.Select(p => Share(p[0], b))).Where(s => s >= 0).Append(0).Distinct().OrderBy(s => s);
            c.Polar = shares.Select(s => new[] { c.NoGo + s * (180 - c.NoGo), Mix((float)At(s, a), (float)At(s, b)) }).ToArray();
            return c;
        }
    }
}
