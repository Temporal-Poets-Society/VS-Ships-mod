using System;
using System.Collections.Generic;
using System.Globalization;

namespace Hansa
{
    /// <summary>Counts and extremes of a run, and what they say of each mechanic: it works, it does not, or it wasn't tried.</summary>
    public sealed class DuelTally
    {
        sealed class Figure { public long Count; public double Sum, Min = double.MaxValue, Max = double.MinValue; }

        readonly Dictionary<string, long> counts = new();
        readonly Dictionary<string, Figure> figures = new();

        public void Count(string what) => counts[what] = Of(what) + 1;
        public long Of(string what) => counts.TryGetValue(what, out long n) ? n : 0;

        public void Measure(string what, double value)
        {
            if (double.IsNaN(value)) return;
            if (!figures.TryGetValue(what, out var f)) figures[what] = f = new Figure();
            f.Count++;
            f.Sum += value;
            f.Min = Math.Min(f.Min, value);
            f.Max = Math.Max(f.Max, value);
        }

        public bool Has(string what) => figures.ContainsKey(what);
        public double Max(string what) => figures.TryGetValue(what, out var f) ? f.Max : 0;
        public double Min(string what) => figures.TryGetValue(what, out var f) ? f.Min : 0;
        public double Mean(string what) => figures.TryGetValue(what, out var f) ? f.Sum / f.Count : 0;
        public double Widest(string what) => Math.Max(Math.Abs(Max(what)), Math.Abs(Min(what)));

        public sealed record Verdict(string Mechanic, bool Tried, bool Works, string Why)
        {
            public string Says => !Tried ? "not tried" : Works ? "works" : "DOES NOT WORK";
        }

        /// <summary>Each mechanic from what a run counted and measured (<see cref="DuelLog"/>, <see cref="DuelCaptain"/>, <see cref="DuelGunner"/> and <see cref="DuelPump"/> name them).</summary>
        public IReadOnlyList<Verdict> Verdicts()
        {
            var v = new List<Verdict>();
            void Add(string mechanic, bool tried, bool works, FormattableString why) => v.Add(new Verdict(mechanic, tried, works, why.ToString(CultureInfo.InvariantCulture)));
            bool sailed = Of("sails ordered") > 0;
            long shots = Of("shot fired"), hits = Of("shot hit");
            long hurt = Of("hit Hull") + Of("hit Deck") + Of("hit Rudder") + Of("hit Mast") + Of("hit Sail") + Of("hit Rigging");
            Add("anchor", Of("anchor weighed") > 0, Max("speed") > 0.5, $"weighed {Of("anchor weighed")}, then up to {Max("speed"):0.0} blocks/s");
            Add("sails", sailed, Max("sail") > 0.5, $"ordered {Of("sails ordered")} times, up to {Max("sail"):0.00} set");
            Add("speed by the polar", Has("share steady"), Mean("share steady") is > 0.75 and < 1.25, $"{Mean("share steady"):0.00} of her polar's speed when steady");
            Add("helm", sailed, Widest("yaw rate") > 0.5, $"rudder to {Widest("rudder"):0.00}, up to {Widest("yaw rate"):0.0} degrees/s");
            Add("tacking", Of("tack started") > 0, Of("tack finished") > 0, $"{Of("tack finished")} of {Of("tack started")} done, {Of("tack missed")} missed");
            Add("wearing", Of("wear started") > 0, Of("wear finished") > 0, $"{Of("wear finished")} of {Of("wear started")} done, {Of("wear missed")} missed");
            Add("bracing", sailed, Max("brace") - Min("brace") > 5, $"{Min("brace"):0} to {Max("brace"):0} degrees");
            Add("heel", sailed, Widest("heel") > 0.3, $"{Min("heel"):0.0} to {Max("heel"):0.0} degrees");
            Add("gun ports", Of("guns loaded") > 0 && Of("ports opened") > 0, shots > 0, $"{Of("ports opened")} opened, {Of("ports shut")} shut");
            Add("loading and laying", Of("guns loaded") > 0, Max("guns ready") > 0, $"{Of("guns loaded")} loaded, up to {Max("guns ready"):0} laid on at once");
            Add("broadsides", Of("guns loaded") > 0, Of("broadsides") > 0 && shots > 0, $"{Of("broadsides")} fired, {shots} shots");
            Add("hits", shots > 0, hits > 0, $"{hits} strikes of {shots} shots, {Of("shot pierced")} went through");
            Add("damage", hits > 0, hurt > 0, $"hull {Of("hit Hull")}, deck {Of("hit Deck")}, rudder {Of("hit Rudder")}, mast {Of("hit Mast")}, sail {Of("hit Sail")}, rigging {Of("hit Rigging")}");
            Add("flooding", Of("hit Hull") > 0, Max("water") > 0.05, $"{Of("flooding started")} started, up to {Max("water"):0.0} t");
            Add("pumping", Of("pumping started") > 0, Max("pumped") > 0, $"up to {Max("pumpers"):0} at the pumps, {Max("pumped"):0.00} t/s");
            Add("sinking", Of("foundering") + Of("sunk") > 0, Of("sunk") > 0, $"{Of("sunk")} sunk");
            return v;
        }
    }
}
