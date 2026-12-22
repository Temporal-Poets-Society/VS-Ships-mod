using System;
using System.IO;
using System.Linq;
using TarBurning;

namespace HansaTests
{
    static partial class Program
    {
        /// <summary>
        /// (SH-0050) The tar pit's amounts over time, and that its code knows nothing of ships. The pits themselves (containers,
        /// fire, charcoal, chunks unloaded) burn in the server self-test (SelfTestTar.cs, HANSA_SELFTEST_ONLY=tar).
        /// </summary>
        static void TarBurns(string root)
        {
            Console.WriteLine("Tar burning:");
            var cfg = new TarConfig();
            TarBurn Burn(double step, double to, double blocks = 3)
            {
                var b = new TarBurn();
                for (double h = 0; h < to - 1e-9; h += step) b.Advance(Math.Min(step, to - h), true, blocks, cfg);
                return b;
            }
            var day = Burn(0.05, 24);
            Check(day.Pending == 0 && day.InWood == 1 && !day.Finished(cfg), "no tar in the first 24 hours");
            var half = Burn(0.05, 36);
            Check(Math.Abs(half.Pending - 30) < 1e-6, $"half of three blocks' 60 litres at 36 hours ({half.Pending:0.00})");
            var all = Burn(0.05, 48);
            Check(Math.Abs(all.Pending - 60) < 1e-6 && all.InWood < 1e-9 && all.Finished(cfg), $"all of it at 48 ({all.Pending:0.00}), and done");
            var once = Burn(500, 500);
            Check(Math.Abs(once.Pending - 60) < 1e-9 && once.Finished(cfg), "hours given all at once (a chunk loaded again) give the same");
            var uneven = new TarBurn();
            foreach (double h in new[] { 3.0, 25, 0.1, 7, 30 }) uneven.Advance(h, true, 3, cfg);
            Check(Math.Abs(uneven.Pending - 60) < 1e-9, "in uneven spans too");

            var open = Burn(0.05, 36);
            double ran = open.Pending;
            open.Advance(2, false, 3, cfg);
            Check(open.Pending == ran && Math.Abs(open.InWood - 0.3) < 1e-6 && Math.Abs(open.Covered - 36) < 1e-6,
                $"two hours open: no tar runs, a fifth of the pit's tar burns, the time stands still ({open.InWood:0.00} left of 0.50)");
            open.Advance(100, true, 2, cfg);
            Check(Math.Abs(open.Pending - ran - 0.3 * 40) < 1e-6 && open.Finished(cfg), $"covered again with one block of its wood burned: {open.Pending - ran:0.0} litres more, then done");
            open.Advance(100, false, 2, cfg);
            Check(open.InWood == 0, "never less than none");

            var p = new TarBurn();
            int portions = 0;
            for (int i = 0; i < 20000 && !p.Finished(cfg); i++) { p.Advance(0.0137, true, 2, cfg); portions += p.TakePortions(100); }
            Check(portions == 4000, $"poured bit by bit in whole portions nothing is lost between: {portions} of 4000 (40 litres)");

            // 2.5 litres of tar an hour from three blocks; an hour's worth of it waits for a vessel
            var w = new TarBurn();
            w.Advance(24.5, true, 3, cfg);
            int lost = w.NoRoom(w.TakePortions(100), 100, 3, cfg);
            Check(lost == 0 && Math.Abs(w.Pending - 1.25) < 0.011, $"no vessel for half an hour: {w.Pending:0.00} litres wait, none is lost");
            Check(w.TakePortions(100) == 125, "and come out when one stands there");
            w.Pending += 1.25;
            w.Advance(3, true, 3, cfg);
            lost = w.NoRoom(w.TakePortions(100), 100, 3, cfg);
            Check(Math.Abs(w.Pending - 2.5) < 0.011 && Math.Abs(w.Lost - 6.25) < 0.021 && lost > 600, $"three hours more: {w.Pending:0.00} still wait, {w.Lost:0.00} are lost");
            w.Advance(100, true, 3, cfg);
            w.NoRoom(w.TakePortions(100), 100, 3, cfg);
            Check(w.Pending < 0.011 && Math.Abs(w.Lost - 60) < 0.03, $"the pit done, nothing waits any more ({w.Lost:0.00} of 60 lost)");

            var bad = new TarConfig { LitresPerFullBlock = -5, TarHours = 0, CharcoalShare = 7, CharcoalSpread = 9, HeatingHours = float.NaN }.Checked();
            Check(bad.LitresPerFullBlock == 0 && bad.TarHours > 0 && bad.CharcoalShare == 1 && bad.CharcoalSpread <= 1 && bad.HeatingHours == 0, "a config out of range is put right");

            var own = Directory.GetFiles(Path.Combine(root, "src", "Tar"), "*.cs").Concat(Directory.GetFiles(Path.Combine(root, "assets", "tarburning"), "*.json", SearchOption.AllDirectories)).ToList();
            var knows = own.Where(f => { var s = File.ReadAllText(f); return s.Contains("Hansa") || s.Contains("ships:") || s.Contains("\"ships\""); }).Select(Path.GetFileName).ToList();
            Check(own.Count > 8 && knows.Count == 0, $"the tar pit's {own.Count} files name nothing of Ships ({(knows.Count == 0 ? "none" : string.Join(", ", knows))})");
        }
    }
}
