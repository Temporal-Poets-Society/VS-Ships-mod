using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Hansa;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using Vintagestory.API.MathTools;

namespace HansaTests
{
    static partial class Program
    {
        /// <summary>
        /// The nao as tools/shipwright/timber/game.py writes her: every stair walked both ways, every ladder climbed, a place to
        /// stand by each thing she is worked with, a dry hull, guns on both sides and the rig within its limits.
        ///   dotnet run --project tests/HansaTests -- nao
        /// </summary>
        static void NaoTests(string root, string code = "nao")
        {
            string path = Path.Combine(root, "assets", "ships", "config", "ships", code + ".json");
            if (!File.Exists(path)) { Console.WriteLine($"  --   no {code}: python tools/shipwright/timber/game.py <ship.pkl>"); return; }
            Console.WriteLine("The nao");
            var (def, file) = LoadHullDesign(root, code);
            var open = def.Grid.Clone();
            ShipFittings.ApplySolids(def, open, f => true, f => null);
            var shut = def.Grid.Clone();
            ShipFittings.ApplySolids(def, shut, f => false, f => null);

            double low = def.HullSamples.Min(h => h[1]), drawn = file.Groups["exterior"].Min(q => Enumerable.Range(0, 4).Min(k => q[2 + 8 * k]));
            Check(Math.Abs(def.KeelY - low) < 0.01 && Math.Abs(def.Draft + low) < 0.01 && Math.Abs(drawn - low) < 0.03, $"her draught ({def.Draft:0.00}), her keel, where she touches the ground and what is drawn are one ({low:0.00}, {drawn:0.00})");
            NaoParts(def, file);
            NaoFurled(def, file);
            NaoPlanking(def, file);
            NaoOutfit(def, file);
            foreach (var s in (JArray)JObject.Parse(File.ReadAllText(path))["stairs"]) NaoStair(def, open, s);
            foreach (var l in def.Ladders) if (l.Outside) SideLadder(def, l); else ClimbRoundTrip(shut, def.Ladders, l, 0.12);
            NaoReach(def, open, shut);
            NaoFloor(def, file);
            NaoDry(def);
            DryHull(def, 0.5);                 // her transom curves in over the tuck: above the waterline the cut stands a little off it
            NaoPaint(def, file, shut);
            NaoSailing(def);
            NaoSteps(def, JsonConvert.DeserializeObject<ShipDefinition>(File.ReadAllText(path.Replace("nao.json", "caravel.json"))));
            Pointing(def);
        }

        /// <summary>What she has not got when she is launched: each face of it in one timber, its solid cells hers, and her speed growing with each sail bent.</summary>
        static void NaoOutfit(ShipDefinition def, ShipSkinFile file)
        {
            var groups = file.Groups.Keys.Where(OutfitDef.IsGroup).ToList();
            var bad = groups.Where(g => def.Outfit.OfGroup(g) < 0 || file.OutfitQuads[g] is var q && (q.Ends[^1] != file.Groups[g].Length || q.Ends.Zip(q.Ends.Skip(1)).Any(p => p.First >= p.Second) ||
                q.Ends.Length != q.Item.Length || q.Ends.Length != q.Share.Length || q.Item.Any(i => i >= q.Items.Length) || q.Of(0) != 0 || q.Of(q.Ends[0]) != 1 && q.Ends.Length > 1)).ToList();
            Check(groups.Count > 15 && bad.Count == 0, $"{groups.Count} groups of what is fitted afloat, each face in one timber ({string.Join(", ", bad)})");
            var bare = def.Grid.Clone();
            def.Outfit.Empty(bare, 0);
            int left = bare.CountSolid();
            Check(def.Masts.All(m => !bare.SolidAt(m.X, m.Y1 - (m.Y1 - def.DeckY) / 2, m.Z)) && left > def.Grid.CountSolid() * 0.8, $"launched she has no mast that is solid, and {left} of {def.Grid.CountSolid()} cells");
            var bent = def.Outfit.Steps.SelectMany(s => s.Sails).ToArray();
            var speeds = Enumerable.Range(0, bent.Length + 1).Select(n =>
            {
                var s = SailSteps.Of(def, bent.Take(n).ToArray());
                return Sailing.TargetSpeed(0, 0.4, 0, s.Set(s.Goal(s.Full)), def.MaxSpeed, s.Under(s.Goal(s.Full)));
            }).ToList();
            Check(speeds[0] == 0 && speeds.Zip(speeds.Skip(1)).All(p => p.Second > p.First - 0.02) && speeds[^1] > speeds[1] * 1.2, "before a 10 m/s breeze with no sail, one, two...: " + string.Join(", ", speeds.Select(v => v.ToString("0.00"))));
        }

        /// <summary>Her speeds in a 10 m/s breeze by the server's two settings: SpeedMultiplier scales them all, PointCloser moves her no-go and what is forward of 120 degrees.</summary>
        static void NaoSailing(ShipDefinition def)
        {
            const double breeze = 10 / 25.0;                // vanilla units
            double Speed(double angle, double multiplier, double closer)
            {
                double yaw = Math.PI - angle * Math.PI / 180;       // the air going to +z: the wind's eye is at yaw pi
                return Sailing.TargetSpeed(0, breeze, yaw, 1, def.MaxSpeed * multiplier, Sailing.Tuned(def.Sailing, closer));
            }
            var angles = new double[] { 67, 70, 75, 90, 120, 180 };
            foreach (double m in new[] { 1, 1.5, 2 })
                Check(angles.All(a => Math.Abs(Speed(a, m, 0) - m * Speed(a, 1, 0)) < 1e-9) && Speed(90, m, 0) > 0,
                    $"SpeedMultiplier {m}: " + string.Join(", ", angles.Select(a => $"{Speed(a, m, 0):0.00} at {a}")));
            foreach (double c in new[] { 0, 5, 7, -5.0 })
            {
                double no = def.Sailing.NoGo - c;
                Check(Speed(no - 1, 1, c) <= 0 && Speed(no + 1.5, 1, c) > 0 && new[] { 120, 150, 180.0 }.All(a => Math.Abs(Speed(a, 1, c) - Speed(a, 1, 0)) < 1e-6)
                        && Math.Sign(Speed(75, 1, c) - Speed(75, 1, 0)) == Math.Sign(c),
                    $"PointCloser {c}: no way on closer than {no:0}; " + string.Join(", ", angles.Select(a => $"{Speed(a, 1, c):0.00} at {a}")));
            }
        }

        static ModularPieceDef[] ModularOf(ShipDefinition def) => def.ModularPieces ?? Array.Empty<ModularPieceDef>();

        /// <summary>What a new ship has standing on her floors has its place there, on whole blocks; HANSA_BP_MAP: each floor's map.</summary>
        static void NaoFloor(ShipDefinition def, ShipSkinFile file)
        {
            var l = def.Mounts;
            if (Environment.GetEnvironmentVariable("HANSA_BP_MAP") != null) FloorMap(def);
            Console.WriteLine("  --   places to build on: " + string.Join(", ", l.Floors.Where(m => m.Level == 0).GroupBy(m => m.Deck).Select(d => $"{d.Key} {d.Count()}")));
            var drawn = new PlacementMesh(PlacementMesh.Prepare(def, file));
            var poses = new Dictionary<string, float[]>(); PlacementMesh.RigPoses(def, poses, -1, 0, 0, SailSteps.Of(def));
            var shut = new List<string>();
            var block = new FakePiece { Code = "game:planks-oak-ud", Family = "game:planks-oak", Planks = true };
            foreach (var m in l.All.Where(m => m.Kind == MountKind.Floor))
            {
                var plan = PiecePlanner.Plan(l, m, block, 0);
                if (plan.Error != null) { shut.Add($"{m.Id} plan {plan.Error}"); continue; }
                if (PiecePlanner.GridClash(l, plan, def.Grid) is double[] c) shut.Add($"{m.Id} grid {string.Join(",", c.Select(v => v.ToString("0.00")))}");
                if (drawn.Hit(m.Box, null, g => poses.TryGetValue(g.StartsWith("part:") ? g.Substring(5) : g, out var q) ? q : null, room: PiecePlanner.ClearRoom(l, plan)) is string group)
                {
                    var f = file.Groups[group][drawn.LastFace]; var P = Enumerable.Range(0, 4).Select(k => new[] { f[1 + 8 * k], f[2 + 8 * k], f[3 + 8 * k] }).ToList();
                    string R(int i) => $"{P.Min(p => p[i]) - m.Box[i]:0.000}..{P.Max(p => p[i]) - m.Box[i]:0.000}";
                    shut.Add($"{m.Id} {group} y {R(1)} x {R(0)} z {R(2)}");
                }
            }
            var tops = shut.Where(t => t.Split(' ')[0].Count(c => c == ':') > 3).ToList();      // (f:deck:i:k:level: only a rope may run there)
            Check(shut.Count == tops.Count, $"a whole block can be put on each of them ({string.Join("; ", shut.Except(tops))})");
            Check(tops.Count < 20, $"and on top of it where she has the room: {l.All.Count(m => m.Level > 0 && m.Kind == MountKind.Floor) - tops.Count} more, {tops.Count} with a rope in the way");
            var stands = def.StartPieces.Where(p => p.Mount.StartsWith("f:")).ToList();
            var none = stands.Where(p => l.Get(p.Mount) == null).Select(p => p.Block + " " + p.Mount).Concat(ModularOf(def).Where(e => l.ForModular(e) == null).Select(e => e.Code)).ToList();
            Check(stands.Count >= 2 && none.Count == 0, $"the {stands.Count + ModularOf(def).Length} things beside her hearth have places on her deck ({string.Join(", ", none)})");
            var h = def.Fixtures.First(f => f.Type == "hearth");
            Check(Math.Abs(h.Pot[1] - h.Box[4]) < 0.15 && h.Pot[0] > h.Box[0] && h.Pot[0] < h.Box[3] && h.Pot[2] > h.Box[2] && h.Pot[2] < h.Box[5], $"the pot stands over her hearth's rim ({h.Pot[1]:0.00} over {h.Box[4]:0.00})");
        }

        static void NaoParts(ShipDefinition def, ShipSkinFile file)
        {
            string Fixture(string source) => source.Contains(':') ? source.Substring(source.IndexOf(':') + 1) : null;
            var bad = def.MovingParts.Where((p, i) =>
                p.Source is string s && Fixture(s) is string f && def.Fixture(f) == null ||
                p.Parent != null && Array.FindIndex(def.MovingParts, q => q.Code == p.Parent) is var at && (at < 0 || at >= i) ||
                p.Follow != null && Array.FindIndex(def.MovingParts, q => q.Code == p.Follow) < 0 ||
                p.Sail != null && def.Sails.All(x => x.Code != p.Sail)).Select(p => p.Code).ToList();
            Check(bad.Count == 0, $"each of her {def.MovingParts.Length} moving parts has what moves it ({string.Join(", ", bad)})");
            var drawn = file.Groups.Keys.Where(g => g.StartsWith("part:")).Select(g => OutfitDef.PartOf(g.Substring(5))).Distinct().Except(def.MovingParts.Select(p => p.Code)).ToList();
            Check(drawn.Count == 0, $"each part drawn is a part she has ({string.Join(", ", drawn)})");
            Check(def.Sails.Length == 6 && def.Sails.All(s => def.MovingParts.Any(p => p.Code == "yard-" + s.Code)), $"six sails, each on its yard ({string.Join(", ", def.Sails.Select(s => s.Code))})");
            var guns = def.Fixtures.Where(f => f.Type == "gun").ToList();
            var small = guns.Where(g => g.Swivel).ToList();
            guns = guns.Except(small).ToList();
            NaoGuns(def, file, guns, small);
            Check(guns.Count == 8 && guns.Count(g => g.Out[2] > 0) == 4 && guns.All(g => g.Out[2] * g.Pos[2] > 0 && Math.Abs(g.Muzzle[2]) > Math.Abs(g.Pos[2])), "eight guns, four a side, each pointing out over its own side");
            foreach (var t in new[] { "helm", "pump", "anchor", "storage", "attach", "plaque" }) Check(def.Fixtures.Count(f => f.Type == t) == 1, $"one {t}");
            Check(def.Fixtures.Count(f => f.Type == "gate") == 2 && def.Fixtures.Count(f => f.Type == "hatch") == 2, "two gates and two hatches");
        }

        /// <summary>Furled, a square sail lies along its own yard, and no rope that goes with it is left behind in the air.</summary>
        static void NaoFurled(ShipDefinition def, ShipSkinFile file)
        {
            var m = new float[16];
            double[] At(double x, double y, double z) => new double[] { m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13], m[2] * x + m[6] * y + m[10] * z + m[14] };
            foreach (var sail in def.Sails)
            {
                var yard = def.MovingParts.First(p => p.Code == "yard-" + sail.Code);
                foreach (double set in new[] { 0.75, 0.5, 0.25, 0.02 }) NaoRolling(sail, file, set);
                new RolledSail(sail, 0).BundleMatrix(Mat4f.Create(), m);
                if (yard.Source == "sheet") continue;
                double half = file.Groups["part:" + yard.Code].Max(q => Enumerable.Range(0, 4).Max(k => Math.Abs(q[3 + 8 * k])));
                double wide = 0, low = 0;
                foreach (var q in file.Groups[sail.Roll.Bundle])
                    for (int k = 0; k < 4; k++)
                    {
                        var p = At(q[1 + 8 * k], q[2 + 8 * k], q[3 + 8 * k]);
                        wide = Math.Max(wide, Math.Abs(p[2]));
                        low = Math.Max(low, sail.AxisPoint[1] - p[1]);
                    }
                Check(wide < half + 0.1 && low < 1, $"{sail.Code} furled lies along its yard ({wide:0.0} out of {half:0.0}, {low:0.0} under it)");
                var loose = def.MovingParts.Where(p => p.Sail == sail.Code).Where(p =>
                {
                    new RolledSail(sail, 0).TipMatrix(p.Tip, m);
                    var tip = At(p.Tip[0], p.Tip[1], p.Tip[2]);
                    return sail.AxisPoint[1] - tip[1] > low + 0.35 || Math.Abs(tip[2]) > half;
                }).Select(p => p.Code).ToList();
                Check(loose.Count == 0, $"{sail.Code} furled takes its ropes' ends up with it ({string.Join(", ", loose)})");
            }
            var stray = def.MovingParts.Where(p => p.Kind == "follow" && p.Follow?.StartsWith("yard-") == true && p.Sail == null).Where(p =>
            {
                double d = double.MaxValue;
                foreach (var q in file.Groups["part:" + p.Follow])
                    for (int k = 0; k < 4; k++)
                        d = Math.Min(d, Math.Sqrt(Math.Pow(q[1 + 8 * k] - p.Tip[0], 2) + Math.Pow(q[2 + 8 * k] - p.Tip[1], 2) + Math.Pow(q[3 + 8 * k] - p.Tip[2], 2)));
                return d > 1.5;
            }).Select(p => p.Code).ToList();
            Check(stray.Count == 0, $"a rope that goes with a yard ends at that yard ({string.Join(", ", stray)})");
        }

        /// <summary>A sail partly taken in hangs from its yard down to as far as it's set, its edge up at the yard where it was and no point of it under its own foot's.</summary>
        static void NaoRolling(SailDef sail, ShipSkinFile file, double set)
        {
            var rolled = new RolledSail(sail, (float)set);
            double Down(double x, double y, double z) => (x - sail.AxisPoint[0]) * sail.Roll.Down[0] + (y - sail.AxisPoint[1]) * sail.Roll.Down[1] + (z - sail.AxisPoint[2]) * sail.Roll.Down[2];
            double lowest = 0, moved = 0;
            foreach (var q in file.Groups[sail.Mesh])
                for (int k = 0; k < 4; k++)
                {
                    double x = q[1 + 8 * k], y = q[2 + 8 * k], z = q[3 + 8 * k], was = Down(x, y, z);
                    rolled.Move(ref x, ref y, ref z);
                    lowest = Math.Max(lowest, Down(x, y, z));
                    if (was <= 0) moved = Math.Max(moved, Math.Abs(Down(x, y, z) - was));
                }
            double over = lowest - set * sail.Roll.Drop;        // its boltrope, or the block at a clew
            Check(over > -0.05 && over < 0.65 && moved < 1e-3, $"{sail.Code} at {set:0.00} hangs {lowest:0.0} of its {sail.Roll.Drop:0.0} under its yard");
        }

        /// <summary>Her sail steps (SH-0051): what each sets, one sail after another; her speed across the wind under each by the item's table; a ship without steps as ever.</summary>
        static void NaoSteps(ShipDefinition def, ShipDefinition caravel)
        {
            var s = SailSteps.Of(def);
            string Up(float f) => string.Join("+", def.Sails.Select((x, i) => (x.Code, Set: s.Sail(i, f))).Where(x => x.Set > 0.999).Select(x => x.Code).OrderBy(c => c));
            Check(s.Full == 3 && Up(s.Goal(1)) == "fore-course+mizzen-lateen" && Up(s.Goal(2)) == "fore-course+main-course+mizzen-lateen" && Up(s.Goal(3)).Split('+').Length == 6 && Up(0) == "",
                $"her steps: {string.Join("; ", Enumerable.Range(0, s.Full + 1).Select(k => s.Name(k) + " " + Up(s.Goal(k))))}");
            float f = 0;
            double seconds = 0;
            bool one = true;
            for (; f < 1 && seconds < 60; seconds += 0.05)
            {
                f = s.Work(f, 3, 0.05f);
                one &= def.Sails.Select((_, i) => s.Sail(i, f)).Count(x => x > 0.001 && x < 0.999) <= 1;
            }
            Check(one && Math.Abs(seconds - 6 * SailSteps.SetSeconds) < 0.5, $"all her sail is set one sail after another, in {seconds:0} s");
            double At(float fraction, double wind, double angle)
            {
                double yaw = Math.PI - angle * Math.PI / 180;
                return Sailing.TargetSpeed(0, wind / 25, yaw, s.Set(fraction), def.MaxSpeed, s.Under(fraction));
            }
            var table = new[] { new[] { 1.2, 1.9, 2.4 }, new[] { 1.8, 2.6, 3.2 }, new[] { 2.2, 3.0, 3.7 } };
            for (int k = 1; k <= 3; k++)
            {
                var v = new[] { 4, 6, 8.0 }.Select(w => At(s.Goal(k), w, 90)).ToArray();
                // (the table is by her heading; the game's polar is by the course she makes good, leeway counted: a little less)
                Check(v.Zip(table[k - 1], (a, b) => Math.Abs(a - b)).Max() <= 0.22, $"{s.Name(k)}: {string.Join(", ", v.Select(x => x.ToString("0.00")))} across 4, 6, 8 m/s (the table: {string.Join(", ", table[k - 1])})");
                double no = s.Under(s.Goal(k)).NoGo;
                Check(At(s.Goal(k), 10, no + 5) > 1 && no + 5 < 80, $"{s.Name(k)}: she works to windward, {At(s.Goal(k), 10, no + 5):0.0} at {no + 5:0} off a 10 m/s wind");
            }
            foreach (double angle in new[] { 80, 90, 120, 180.0 })
            {
                double before = 0, jump = 0, back = 0;
                for (float p = 0.005f; p <= 1; p += 0.005f)
                {
                    double v = At(p, 10, angle);
                    (jump, back, before) = (Math.Max(jump, v - before), Math.Max(back, before - v), v);
                }
                Check(jump < 0.5 && back < 0.03, $"at {angle}, the more sail the faster, without a jump (at most {jump:0.00} more and {back:0.00} less in an eighth of a second's work)");
            }
            Check(Math.Abs(s.Canvas(1) - 1) < 1e-6 && s.Canvas(s.Goal(1)) < 0.35, $"her first step is {s.Canvas(s.Goal(1)):P0} of her canvas, her second {s.Canvas(s.Goal(2)):P0}");
            var c = SailSteps.Of(caravel);
            Check(!c.Any && c.Full == 2 && c.Goal(1) == 0.55f && c.Sail(1, 0.3f) == 0.3f && c.Canvas(0.3f) == 0.3f && c.Set(0.3f) == 0.3f && ReferenceEquals(c.Under(0.3f), caravel.Sailing)
                    && Math.Abs(c.Work(0, 2, 1) - 0.25) < 1e-6 && Math.Abs(c.Work(1, 0, 1) - 0.65) < 1e-6 && c.Name(1) == "ships:sails-half", "a ship without sail steps sets all her sails together, half and full, as before");
        }

        /// <summary>Her guns are drawn where the game lays them: the bore's mouth, at any lay, is where the shot leaves; run in, the breeching is taut.</summary>
        static void NaoGuns(ShipDefinition def, ShipSkinFile file, List<FixtureDef> guns, List<FixtureDef> small)
        {
            Check(small.Count == 8 && small.All(g => g.Out[2] * g.Pos[2] > 0 && g.Seat[1] < g.Pos[1] - 0.5), "eight versos, each over its own side, its gunner on the deck under the rail");
            double off = 0, rope = 0;
            foreach (var g in guns.Concat(small))
                foreach (double at in new[] { 0.0, 1.0 })
                    for (int k = 0; k < 4; k++)
                    {
                        GunLaying.Limits(g, out float t0, out float t1, out float e0, out float e1);
                        var lay = new GunLay((k & 1) == 0 ? t0 : t1, (k & 2) == 0 ? e0 : e1);
                        var mats = new Dictionary<string, float[]>();
                        foreach (var p in def.MovingParts.Where(p => p.Kind != "follow" && p.Code.StartsWith(g.Code)))
                            PartMotion.Place(p, p.Source.StartsWith("train:") ? lay.Train : p.Source.StartsWith("elevate:") ? lay.Elevation : p.Source.StartsWith("fire:") ? (float)at : 0, mats[p.Code] = new float[16], mats);
                        double back = g.Swivel ? 0 : at * def.MovingParts.First(p => p.Code == g.Code).Distance;
                        GunLaying.MuzzleLocal(g, lay, out var m, out var dir, back);
                        // the drawn barrel's outermost corner along the bore, at its place
                        double far = file.Groups["part:" + g.Code + "-barrel"].SelectMany(q => Enumerable.Range(0, 4).Select(i =>
                            PlacementMesh.Transform(mats[g.Code + "-barrel"], new double[] { q[1 + 8 * i], q[2 + 8 * i], q[3 + 8 * i] }))).Max(p => (p[0] - m.X) * dir.X + (p[1] - m.Y) * dir.Y + (p[2] - m.Z) * dir.Z);
                        off = Math.Max(off, Math.Abs(far));
                        foreach (var p in def.MovingParts.Where(p => p.Kind == "follow" && p.Code.StartsWith(g.Code + "-breeching")))
                        {
                            var f = new float[16];
                            PartMotion.FollowMatrix(p, mats[p.Follow], f);
                            var tip = PlacementMesh.Transform(mats[p.Follow], p.Tip);
                            var drawn = PlacementMesh.Transform(f, p.Tip);
                            rope = Math.Max(rope, Enumerable.Range(0, 3).Max(i => Math.Abs(tip[i] - drawn[i])));
                        }
                    }
            Check(off < 0.03, $"her guns are drawn where they are laid, run out and in: the shot leaves the drawn muzzle ({off:0.000} off at worst)");
            Check(rope < 0.01, $"and each breeching ends at its gun's tail ({rope:0.000} off at worst)");
        }

        /// <summary>Every panel of her hull under her rails has planking of hers for a shot to cut open.</summary>
        static void NaoPlanking(ShipDefinition def, ShipSkinFile file)
        {
            var skin = new HullDamageSkin(file, def.DamageParts);
            var drawn = skin.Chunks.SelectMany(c => c.OuterPanels).ToHashSet();
            var hull = def.DamageParts.Parts.Where(p => p.Kind == DamageKind.Hull).ToList();
            // (over her waist's rail, 4.12 above the water, and her stem and beakhead, have none)
            bool open(DamagePart p) => def.PartMap.BandY(p.Part.Band) > 4.2 || def.PartMap.StationX(p.Part.Station) > def.HullSamples.Max(h => h[0]);
            var bare = hull.Where(p => !drawn.Contains(p.Index)).ToList();
            Check(skin.Usable && bare.All(open), $"{hull.Count - bare.Count} of her {hull.Count} hull panels have planking to draw damage on ({string.Join(", ", bare.Where(p => !open(p)).Select(p => p.Part.ToString()))})");
        }

        /// <summary>Walked up from before its foot and down again from past its head.</summary>
        static void NaoStair(ShipDefinition def, VoxelGrid g, JToken s)
        {
            double[] foot = s["foot"].ToObject<double[]>(), head = s["head"].ToObject<double[]>();
            double dx = Math.Sign(head[0] - foot[0]), run = Math.Abs(head[0] - foot[0]) + 1.4;
            string code = (string)s["code"] + (foot[2] == 0 ? "" : foot[2] > 0 ? " (starboard)" : " (port)");
            Walk(g, $"{code} walked up from {foot[1]:0.0##} to {head[1]:0.0##}", foot[0] - dx * 0.7, foot[1], foot[2], dx, 0, run / 3.5 * 1.1, false, false, (m, r) => Math.Abs(m.Y - head[1]) < 0.6);
            // (a gun right before its foot: one steps off it toward the middle of the deck)
            if (def.Fixtures.Any(f => f.Type == "gun" && f.Box?.Length == 6 && PiecePlanner.Overlap(f.Box, new[] { foot[0] - 0.7, foot[1], foot[2] - 0.3, foot[0] + 0.7, foot[1] + 1.8, foot[2] + 0.3 })))
            {
                Walk(g, $"{code} walked down to a gun before its foot", head[0] + dx * 0.7, head[1], foot[2], -dx, 0, 2 * run / 3.5, false, false, (m, r) => Math.Abs(m.Y - foot[1]) < 0.6);
                Walk(g, $"{code} left toward the middle at its foot", foot[0] + dx * 0.3, foot[1] + 0.5, foot[2], 0, -Math.Sign(foot[2]), 0.9, false, false, (m, r) => Math.Abs(m.Y - foot[1]) < 0.1);
                return;
            }
            Walk(g, $"{code} walked down", head[0] + dx * 0.7, head[1], foot[2], -dx, 0, run / 3.5 * 1.3, false, false, (m, r) => Math.Abs(m.Y - foot[1]) < 0.6);
        }

        /// <summary>The places she can be walked to from her side ladder, hatches open, half a block a step; and from them every thing she is worked with within reach.</summary>
        static void NaoReach(ShipDefinition def, VoxelGrid open, VoxelGrid shut)
        {
            var seen = new HashSet<(int, int, int)>();
            var todo = new Queue<(double X, double Y, double Z)>();
            var places = new List<(double X, double Y, double Z)>();
            void Add(double x, double y, double z)
            {
                if (seen.Add(((int)Math.Round(x * 4), (int)Math.Round(y * 2), (int)Math.Round(z * 4)))) { todo.Enqueue((x, y, z)); places.Add((x, y, z)); }
            }
            foreach (var b in def.BoardPoints) Add(b[0], b[1], b[2]);
            while (todo.Count > 0 && places.Count < 60000)
            {
                var p = todo.Dequeue();
                foreach (var (dx, dz) in new[] { (1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0) })
                {
                    var m = new DeckMover(p.X, p.Y, p.Z);
                    m.Unstick(open);
                    var res = DeckMover.Result.Ok;
                    for (int i = 0; i < 12 && res == DeckMover.Result.Ok; i++) res = m.Step(open, 1 / 60f, dx, dz, 3.5, false, false);
                    for (int i = 0; i < 20 && res == DeckMover.Result.Ok && !m.OnGround; i++) res = m.Step(open, 1 / 60f, 0, 0, 0, false, false);
                    if (res == DeckMover.Result.Ok && m.OnGround) Add(m.X, m.Y, m.Z);
                }
            }
            foreach (var (name, y, x) in new[] { ("the hold", def.Decks[0].Y, 8.0), ("the lower deck", def.Decks.First(d => d.Code == "lower").Y, -6.0), ("the steerage", 2.625, -8.0), ("the quarterdeck", 5.125, -5.0), ("the poop", 6.625, -13.0), ("the forecastle", 5.125, 12.5) })
                Check(places.Any(p => Math.Abs(p.Y - y) < 0.1 && Math.Abs(p.X - x) < 1.5), $"{name} is walked to from the gates");
            foreach (var f in def.Fixtures.Where(f => f.Sel != null))
            {
                double[] at = { (f.Sel[0] + f.Sel[3]) / 2, (f.Sel[1] + f.Sel[4]) / 2, (f.Sel[2] + f.Sel[5]) / 2 };
                double near = places.Min(p => Math.Sqrt(Math.Pow(p.X - at[0], 2) + Math.Pow(p.Y + 1.6 - at[1], 2) + Math.Pow(p.Z - at[2], 2)));
                Check(near < 2.5, $"{f.Code}: its middle is {near:0.0} from the eyes of someone standing by");
            }
            foreach (var h in def.Fixtures.Where(f => f.Type == "hatch"))
            {
                double x = (h.Box[0] + h.Box[3]) / 2, z = (h.Box[2] + h.Box[5]) / 2;
                var m = new DeckMover(x, h.Box[4] + 0.25, z);                // (over the whole cell its top is in)
                for (int i = 0; i < 60; i++) m.Step(shut, 1 / 60f, 0, 0, 0, false, false);
                Check(Math.Abs(m.Y - h.Box[4]) < 0.2, $"{h.Code}: shut, it carries who stands on it (at {m.Y:0.00})");
            }
        }

        /// <summary>Her inside is painted room by room: what the crosshair finds from the middle of each, and nothing from outside her.</summary>
        static void NaoPaint(ShipDefinition def, ShipSkinFile file, VoxelGrid shut)
        {
            long had = GC.GetTotalMemory(true);
            var watch = System.Diagnostics.Stopwatch.StartNew();
            var plan = PaintPlan.Build(def, file, null);
            double ms = watch.Elapsed.TotalMilliseconds, mb = (GC.GetTotalMemory(true) - had) / 1e6;
            Check(plan.Usable && plan.Area.All(a => a > 5), $"her {plan.Zones.Length} paint zones, {plan.Area.Min():0} to {plan.Area.Max():0} m2 each ({ms:0} ms, {mb:0} MB)");
            string Aim(double x, double y, double z, double dx, double dy, double dz)
            {
                Vec3d o = new(x, y, z), d = new Vec3d(dx, dy, dz).Normalize();
                int k = plan.Pick(o, d, PaintPlan.Reach(shut, o, d, 6, shut.Raycast(o, d, 7)), out _);
                return k < 0 ? null : plan.Zones[k].Code;
            }
            foreach (var (room, x, deck) in new[] { ("hold", 4.0, def.Decks[0].Y), ("lowerdeck", 4.0, def.Decks.First(d => d.Code == "lower").Y), ("steerage", -8.5, 2.625), ("halfdeck", -4.0, 2.625), ("forecastle", 13.0, 2.625) })
                foreach (int side in new[] { -1, 1 })
                {
                    var seen = new HashSet<string>();
                    for (double a = -0.5; a <= 0.5; a += 0.05)
                    {
                        seen.Add(Aim(x, deck + 1.6, side, a, -0.1, side));
                        seen.Add(Aim(x, deck + 1.6, side, a, 1, 0.1));
                    }
                    seen.Remove(null);
                    Check(new[] { "walls", "timbers", "ceiling" }.All(p => seen.Contains($"{room}-{p}")) && seen.All(s => s.StartsWith(room + "-")),
                        $"{room}, {(side < 0 ? "port" : "starboard")}: the crosshair finds {string.Join(", ", seen)}");
                }
            var outside = Enumerable.Range(0, 100).Select(i => Aim(-11 + 0.25 * i, 0.5 + i % 7 * 0.5, i % 2 == 0 ? 7 : -7, 0, 0, i % 2 == 0 ? -1 : 1)).Where(z => z != null).ToList();
            Check(outside.Count == 0, $"nothing to paint on her from outside ({string.Join(", ", outside.Distinct())})");
        }

        /// <summary>No way for water from outside into the rooms below the main deck, her hatches shut.</summary>
        static void NaoDry(ShipDefinition def)
        {
            var g = def.Grid;
            int band = g.CellY(def.DeckY - 0.25), inside = 0;
            for (int i = 0; i < g.NX; i++) for (int j = 0; j < band; j++) for (int k = 0; k < g.NZ; k++)
                if (!g.Solid(i, j, k) && def.DryMask?.Solid(i, j, k) == true) inside++;
            double m3 = inside * Math.Pow(g.V, 3);
            Check(m3 > 500 && m3 < 900, $"the dry inside of her hull below the main deck is {m3:0} m3");
        }
    }
}
