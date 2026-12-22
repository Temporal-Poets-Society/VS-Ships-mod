using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using Hansa;
using Newtonsoft.Json;

namespace HansaTests
{
    static partial class Program
    {
        /// <summary>
        /// What moving things aboard costs, and that it's the same movement: each job runs seeded on the caravel, gives µs a
        /// step (the best of 5 rounds) and a hash of every bit of where things went. Compare both across a change:
        /// dotnet run -c Release -- deck-speed
        /// </summary>
        static void DeckSpeed(string root)
        {
            var def = JsonConvert.DeserializeObject<ShipDefinition>(File.ReadAllText(Path.Combine(root, "assets", "ships", "config", "ships", "caravel.json")));
            def.Init();
            var g = def.Grid.Clone();
            new SlotStates(def.Slots).Apply(g);
            Console.WriteLine($"caravel's grid {g.NX} x {g.NY} x {g.NZ} cells of {g.V}");

            void Job(string name, int steps, Action<Random, Action<double>> run)
            {
                double best = double.MaxValue, bytes = 0;
                ulong hash = 0;
                for (int round = 0; round < 5; round++)
                {
                    ulong h = 14695981039346656037;
                    long b0 = GC.GetAllocatedBytesForCurrentThread();
                    var w = Stopwatch.StartNew();
                    run(new Random(7), v => h = (h ^ (ulong)BitConverter.DoubleToInt64Bits(v)) * 1099511628211);
                    best = Math.Min(best, w.Elapsed.TotalMilliseconds * 1000 / steps);
                    bytes = (GC.GetAllocatedBytesForCurrentThread() - b0) / (double)steps;
                    hash = h;
                }
                Console.WriteLine($"  {name,-34} {best,9:0.000} µs  {bytes,7:0} bytes  {hash:x16}");
            }
            var floor = (from i in Enumerable.Range(-6, 13) from k in Enumerable.Range(-2, 5) select (X: i * 1.0, Z: k * 0.6))
                .Where(p => DeckMover.HasFloor(g, p.X, def.DeckY, p.Z) && !DeckMoveCheck.BodyIn(g, p.X, def.DeckY, p.Z)).ToArray();

            Job("a player walking", 40000, (r, put) =>
            {
                DeckMover m = null;
                double wx = 0, wz = 0;
                bool jump = false, sneak = false;
                for (int n = 0; n < 40000; n++)
                {
                    if (m == null) { var p = floor[r.Next(floor.Length)]; m = new DeckMover(p.X, def.DeckY, p.Z); }
                    if (n % 25 == 0) { double a = r.NextDouble() * 6.283; bool go = r.Next(5) > 0; wx = go ? Math.Sin(a) : 0; wz = go ? Math.Cos(a) : 0; jump = r.Next(6) == 0; sneak = r.Next(6) == 0; }
                    var res = m.Step(g, 1 / 30.0, wx, wz, 5, jump, sneak, 1, def.Ladders, 1);
                    put(m.X); put(m.Y); put(m.Z); put(m.SmoothOffset);
                    if (res != DeckMover.Result.Ok) m = null;
                }
            });
            Job("the server checking a player's move", 40000, (r, put) =>
            {
                var from = new Vintagestory.API.MathTools.Vec3d();
                for (int n = 0; n < 40000; n++)
                {
                    var p = floor[r.Next(floor.Length)];
                    from.Set(p.X, def.DeckY, p.Z);
                    double x = p.X + r.NextDouble() - 0.5, z = p.Z + r.NextDouble() - 0.5;
                    put(DeckMoveCheck.BodyIn(g, x, def.DeckY, z) ? 1 : DeckMoveCheck.PathFree(g, from, x, def.DeckY, z, false) ? 2 : 3);
                }
            });
            Job("an elk walking aboard", 40000, (r, put) =>
            {
                CreatureDeckMotion m = null;
                double yaw = 0;
                for (int n = 0; n < 40000; n++)
                {
                    if (m == null) { var p = floor[r.Next(floor.Length)]; m = CreatureDeckMotion.Of(p.X, def.DeckY, p.Z, 1.3, 1.5, 0); if (!m.Catch(g, 0)) { m = null; put(0); continue; } }
                    if (n % 25 == 0) yaw = r.NextDouble() * 6.283;
                    m.Turn(g, yaw);
                    bool kept = m.Move(g, Math.Sin(yaw) * 0.05, -0.05, Math.Cos(yaw) * 0.05);
                    put(m.X); put(m.Y); put(m.Z); put(m.HalfX);
                    if (!kept) m = null;
                }
            });
            Job("an animal ashore near her", 20000, (r, put) =>
            {
                for (int n = 0; n < 20000; n++)
                {
                    double a = r.NextDouble() * 6.283, d = 3 + r.NextDouble() * 20;
                    var m = CreatureDeckMotion.Of(Math.Sin(a) * d, def.DeckY - r.NextDouble() * 3, Math.Cos(a) * d, 1.3, 1.5, a);
                    put(m.Catch(g, a, CreatureDeckMotion.Hop, def.DeckY) ? m.X + m.Y + m.Z : 0);
                }
            });
            Job("a dropped item", 60000, (r, put) =>
            {
                DeckItemMover m = null;
                for (int n = 0; n < 60000; n++)
                {
                    if (n % 60 == 0) { var p = floor[r.Next(floor.Length)]; m = new DeckItemMover(p.X, def.DeckY + 1.2, p.Z) { VX = r.NextDouble() * 4 - 2, VZ = r.NextDouble() * 4 - 2 }; }
                    m.Step(g, 1 / 30.0);
                    put(m.X); put(m.Y); put(m.Z);
                }
            });
            Job("rebuilding her collision", 200, (r, put) =>
            {
                var t = g.Clone();
                for (int n = 0; n < 200; n++)
                {
                    t.CopyFrom(g);
                    for (int k = 0; k < 100; k++)
                    {
                        double x = r.NextDouble() * 10 - 5, y = def.DeckY + r.NextDouble() * 2, z = r.NextDouble() * 4 - 2;
                        t.Fill(new[] { x, y, z, x + 1, y + 1, z + 1 }, k % 3 > 0);
                    }
                }
                put(t.CountSolid());
            });
            def.Waterplane(out double hl, out double hb, out double mid);
            var hull = new ShipWaveHull(def);
            var waves = new WaveTrains { Count = WaveTrains.MaxWaves };
            var wr = new Random(3);
            for (int i = 0; i < waves.Count; i++)
            {
                double len = 4 + i * 3, a = wr.NextDouble() * 1.5, k = 2 * Math.PI / len;
                waves.Kx[i] = k * Math.Sin(a); waves.Kz[i] = k * Math.Cos(a); waves.Omega[i] = Math.Sqrt(9.81 * k);
                waves.Phase[i] = wr.NextDouble() * 6; waves.Amp[i] = 0.01 * len / 4;
            }
            // (rounded: the sum of sines may be worked out in another order)
            Job("her motion on 24 waves", 20000, (r, put) =>
            {
                for (int n = 0; n < 20000; n++)
                {
                    var at = ShipMotion.Waves(waves, 0.9, n * 0.05, n, 3, n * 0.01, 3, hl, hb, mid, def.Motion, 0.5);
                    put(Math.Round(at.Heave, 8)); put(Math.Round(at.Pitch, 8)); put(Math.Round(at.Roll, 8));
                    put(Math.Round(ShipMotion.WaveYawRate(waves, 0.9, n * 0.05, n, 3, n * 0.01, 3, hull), 8));
                }
            });
        }
    }
}
