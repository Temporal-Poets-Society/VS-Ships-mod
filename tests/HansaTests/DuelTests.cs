using System;
using System.IO;
using System.Linq;
using Hansa;
using Newtonsoft.Json;
using Vintagestory.API.MathTools;

namespace HansaTests
{
    static partial class Program
    {
        /// <summary>
        /// The duel driver's own sums (/ships duel), on the caravel's, the carrack's and the nao's data: two ships steered by it through the
        /// engine's sailing (Sailing, HelmMath) stay near each other, off the no-go but for their tacks, and inside the field;
        /// a slow ship wears; a gun laid by it hits from a rolling, moving ship; what a run's counts say.
        /// </summary>
        static void DuelTests(string root)
        {
            Console.WriteLine("The duel driver: helm, tactics, laying, verdicts");
            ShipDefinition Def(string code) => JsonConvert.DeserializeObject<ShipDefinition>(File.ReadAllText(Path.Combine(root, "assets", "ships", "config", "ships", code + ".json")));
            foreach (string code in new[] { "caravel", "carrack", "nao" })
            {
                var def = Def(code);
                foreach (double strength in new[] { 0.25, 0.6, 1.1 }) DuelSailed(def, code, strength);
                DuelTurns(def, code);
                DuelFreed(def, code);
                DuelLaid(def, code);
            }
            DuelVerdicts();
        }

        /// <summary>A hull as the server moves her under sail (EntityShip.ServerTick's sailing, without waves or damage).</summary>
        sealed class DuelHull
        {
            public ShipDefinition Def;
            public double X, Z, Yaw, Speed, YawRate, Rudder, Sail;

            public void Step(double rudder, int set, double wx, double wz, double dt)
            {
                double max = Def.MaxSpeed * 1.5, rate = Def.RudderSpeed / 45 * dt;
                Rudder += Math.Clamp(rudder - Rudder, -rate, rate);
                Sail = Steps.Work((float)Sail, set, (float)dt);
                double target = Sailing.TargetSpeed(wx, wz, Yaw, Steps.Set((float)Sail), max, Now);
                Sailing.Windage(wx, wz, Yaw, Sail, Now, 1, out double ahead, out _);
                target += ahead;
                Speed += Math.Clamp(target - Speed, -Def.Deceleration * dt, Def.Acceleration * dt);
                YawRate = HelmMath.YawRate(Rudder, Def.TurnRate, Sailing.Steer(Speed, max, Sailing.HeadSailsBacked(wx, wz, Yaw, Sail, Speed, Now), Now));
                double next = Yaw + YawRate * dt;
                HelmMath.Advance(X, Z, Yaw, next, Speed, 0, dt, 0, out X, out Z);
                Yaw = next;
            }

            public SailSteps Steps => SailSteps.Of(Def);
            public SailingDef Now => Steps.Under((float)Sail);
            public double Closest => DuelHelm.Rad(Now.NoGo + DuelHelm.Margin);
            public double Share => Speed / (Def.MaxSpeed * 1.5);
        }

        static void DuelSailed(ShipDefinition def, string code, double strength)
        {
            const double dt = 0.05;
            const int seconds = 600;
            var w = Hansa.Wind.FromCompass(215, strength);
            double eye = DuelHelm.WindEye(w.X, w.Z), yaw = eye + Math.PI / 2;
            var (sx, sz) = HelmMath.Starboard(yaw);
            var hulls = new[] { 1, -1 }.Select(s => new DuelHull { Def = def, X = sx * 15 * s, Z = sz * 15 * s, Yaw = yaw }).ToArray();
            var helms = hulls.Select(h => new DuelHelm(h.Yaw)).ToArray();
            int[] sides = { -1, 1 };
            int tacks = 0, wears = 0, missed = 0, aback = 0, inRange = 0, inGunshot = 0, abeam = 0, ticks = 0;
            double least = double.MaxValue, farthest = 0;
            foreach (var h in helms)
                h.Turned = (turn, how, _) => { if (how == "missed") missed++; else if (how == "finished") { if (turn == DuelTurn.Tack) tacks++; else wears++; } };
            double radius = DuelTactics.TurningRadius(def.MaxSpeed * 1.5, def.TurnRate), far = DuelTactics.LookAhead(radius), field = DuelTactics.Field(radius);
            double Room(DuelHull h, double course)
            {
                var (bx, bz) = HelmMath.Bow(course);
                double here = Math.Sqrt(h.X * h.X + h.Z * h.Z);
                for (double d = def.Length / 2 + 2; d <= far; d += 8)
                {
                    double there = Math.Sqrt(Math.Pow(h.X + bx * d, 2) + Math.Pow(h.Z + bz * d, 2));
                    if (there > field && there > here) return 0.9 * d / far;
                }
                return 1;
            }
            for (int i = 0; i < seconds / dt; i++)
            {
                for (int k = 0; k < 2; k++)
                {
                    var h = hulls[k];
                    var o = hulls[1 - k];
                    double dx = o.X - h.X, dz = o.Z - h.Z, range = Math.Sqrt(dx * dx + dz * dz);
                    if (i % 20 == 0) helms[k].Order(DuelTactics.Course(new DuelSight(h.Yaw, h.Speed, dx, dz, o.Yaw, o.Speed, helms[1 - k].Course, eye, h.Closest), ref sides[k], c => Room(h, c)));
                    double bears = DuelTactics.Bears(h.Yaw, dx, dz, out _);
                    double rudder = helms[k].Steer(h.Yaw, h.YawRate, h.Share, w.X, w.Z, h.Now, def.TurnRate, dt);
                    h.Step(rudder, DuelTactics.Sails(bears, range, helms[k].Turn != DuelTurn.None, h.Steps.Full), w.X, w.Z, dt);
                    ticks++;
                    if (helms[k].Turn != DuelTurn.Tack && Sailing.Aback(w.X, w.Z, h.Yaw, h.Now)) aback++;
                    if (range >= DuelTactics.Near && range <= DuelTactics.Far) inRange++;
                    if (range < 60) { inGunshot++; if (Math.Abs(bears - 90) < 30) abeam++; }
                    least = Math.Min(least, range);
                    farthest = Math.Max(farthest, Math.Sqrt(h.X * h.X + h.Z * h.Z));
                }
            }
            double P(int n) => 100.0 * n / ticks;
            Console.WriteLine($"  {code}, wind {strength}: {P(inRange):0}% at 20-40 blocks, {P(inGunshot):0}% in gunshot ({P(abeam):0}% abeam), least {least:0.0}, farthest out {farthest:0} of {field:0}, {tacks} tacks, {wears} wears, {missed} missed, {P(aback):0.0}% aback outside a tack");
            Check(P(inGunshot) > 50 && P(abeam) > 25, $"{code}: they keep in gunshot and mostly abeam");
            Check(tacks + wears > 0 && missed == 0, $"{code}: they cross the wind, none missed");
            Check(P(aback) < 1, $"{code}: never in the no-go but for a tack");
            Check(farthest < field + 2 * radius, $"{code}: they turn back at the edge of the field");
        }

        static void DuelTurns(ShipDefinition def, string code)
        {
            var w = Hansa.Wind.FromCompass(0, 0.6);
            double eye = DuelHelm.WindEye(w.X, w.Z), off = DuelHelm.Rad(def.Sailing.NoGo + DuelHelm.Margin);
            (string Did, double Seconds, double Error) Go(double speedShare)
            {
                var h = new DuelHull { Def = def, Yaw = eye + off, Sail = 1, Speed = def.MaxSpeed * 1.5 * speedShare };
                var helm = new DuelHelm(h.Yaw);
                string did = "";
                double took = 0;
                helm.Turned = (turn, how, s) => { did += $"{turn} {how};"; took = s; };
                helm.Order(eye - off);
                for (double t = 0; t < 200; t += 0.05) h.Step(helm.Steer(h.Yaw, h.YawRate, h.Share, w.X, w.Z, def.Sailing, def.TurnRate, 0.05), h.Steps.Full, w.X, w.Z, 0.05);
                return (did, took, Math.Abs(DuelHelm.Wrap(h.Yaw - (eye - off))) * 180 / Math.PI);
            }
            var fast = Go(0.5);
            var slow = Go(0.05);
            Console.WriteLine($"  {code}: with way on {fast.Did} {fast.Seconds:0.0} s; with none {slow.Did} {slow.Seconds:0.0} s");
            Check(fast.Did == "Tack started;Tack finished;" && fast.Error < 2, $"{code}: with way on she tacks and holds her new course ({fast.Error:0.0} degrees off)");
            Check(slow.Did == "Wear started;Wear finished;" && slow.Error < 2, $"{code}: with none she wears and holds it ({slow.Error:0.0} degrees off)");
        }

        /// <summary>Caught in irons or just out of them with no way on, a helm held hard over to bear away gets her sailing again on either side.</summary>
        static void DuelFreed(ShipDefinition def, string code)
        {
            double slowest = 0;
            string stuck = "";
            foreach (double strength in new[] { 0.25, 0.6, 1.1 })
                foreach (int side in new[] { 1, -1 })
                    foreach (double off in new double[] { -20, -1, 0, 0.5 })
                        foreach (double speed in new[] { 0, -0.3 })
                        {
                            var w = Hansa.Wind.FromCompass(0, strength);
                            double eye = DuelHelm.WindEye(w.X, w.Z), t = 0;
                            var h = new DuelHull { Def = def, Yaw = eye + side * DuelHelm.Rad(def.Sailing.NoGo + off), Sail = 1, Speed = speed };
                            while (t < 120 && Math.Abs(DuelHelm.Wrap(h.Yaw - eye)) < DuelHelm.Rad(def.Sailing.NoGo + 10)) { h.Step(-side, h.Steps.Full, w.X, w.Z, 0.05); t += 0.05; }
                            if (t >= 120) stuck += $" wind {strength}, {off} off the limit, {Math.Abs(DuelHelm.Wrap(h.Yaw - eye)) * 180 / Math.PI:0.0} still at {h.Speed:0.00};";
                            slowest = Math.Max(slowest, t);
                        }
            Check(stuck == "", $"{code}: out of irons with the helm hard over in {slowest:0} s at most{stuck}");
        }

        static void DuelLaid(ShipDefinition def, string code)
        {
            var guns = def.Fixtures.Where(f => f.Type == "gun" && !f.Swivel && Math.Abs(f.Out?[2] ?? 0) > 0.7).ToArray();
            var cannon = def.Cannon ?? new CannonDef();
            if (guns.Length == 0) { Console.WriteLine($"  {code}: no guns over her sides"); return; }
            double worst = 0;
            int bear = 0;
            foreach (var gun in guns)
            {
                const double yaw = 0.7, pitch = 0.02, roll = -0.05;
                var ship = new Vec3d(1000, 110, 2000);
                ShipFrame.ToWorld(yaw, 0, 0, 30 * Math.Sign(gun.Out[2]), out double tx, out _, out double tz);
                Vec3d target = new(ship.X + tx, 110.6, ship.Z + tz), shipGoes = new(Math.Sin(yaw) * 5, 0, Math.Cos(yaw) * 5), targetGoes = new(-2, 0, 3);
                var lay = new GunLay(0, gun.Elevation);
                for (int i = 0; i < 4; i++) lay = DuelAim.Lay(gun, lay, yaw, pitch, roll, ship, shipGoes, target, targetGoes, cannon);
                // (as the gunner does: at whichever part of a ship lying alongside it trains least for, both upright)
                var along = DuelAim.AlongHull(def).ConvertAll(q =>
                {
                    ShipFrame.ToWorld(yaw, q.X, q.Y, 30 * Math.Sign(gun.Out[2]), out double qx, out double qy, out double qz);
                    return new Vec3d(ship.X + qx, ship.Y + qy, ship.Z + qz);
                });
                if (DuelAim.Bears(gun, new GunLay(0, gun.Elevation), yaw, 0, 0, ship, shipGoes, along, shipGoes, cannon, false, out _)) bear++;
                // her shot flown as CannonShots does: gravity and drag
                GunLaying.Muzzle(gun, lay, yaw, pitch, roll, out var muzzle, out var dir);
                Vec3d p = ship + muzzle, v = dir * cannon.MuzzleVelocity + shipGoes;
                double miss = double.MaxValue;
                for (double t = 0; t < 2; t += 0.0005)
                {
                    miss = Math.Min(miss, (p - (target + targetGoes * t)).Length());
                    double k = cannon.AirDrag * v.Length();
                    v = new Vec3d(v.X * (1 - k * 0.0005), v.Y * (1 - k * 0.0005) - cannon.Gravity * 0.0005, v.Z * (1 - k * 0.0005));
                    p += v * 0.0005;
                }
                worst = Math.Max(worst, miss);
            }
            Console.WriteLine($"  {code}: {guns.Length} guns at 30 blocks, worst miss {worst:0.00}, {bear} bear on a ship alongside");
            Check(worst < 0.25, $"{code}: every gun laid on a moving ship hits the point aimed at");
            Check(bear * 2 >= guns.Length, $"{code}: most of her guns bear on a ship alongside");
        }

        static void DuelVerdicts()
        {
            var t = new DuelTally();
            t.Count("tack started");
            t.Count("sails ordered");
            t.Measure("sail", 1);
            var v = t.Verdicts().ToDictionary(x => x.Mechanic, x => x.Says);
            Check(v["tacking"] == "DOES NOT WORK" && v["sails"] == "works" && v["sinking"] == "not tried", "a run's counts say what works, what does not and what was not tried");
        }
    }
}
