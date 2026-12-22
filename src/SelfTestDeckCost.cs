using System;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.MathTools;

namespace Hansa
{
    public partial class SelfTest
    {
        /// <summary>
        /// What a ship under way, the animals and the things aboard cost the server, part by part (HANSA_SELFTEST_ONLY=
        /// deck-cost): µs and bytes a call, the best of 5 rounds. Measurements, not checks.
        /// </summary>
        void DeckCost(HansaMod mod, BlockPos spawn, int y0, Action then)
        {
            double level = EntityShip.FindWaterSurface(sapi.World, new BlockPos(spawn.X, y0 + 5, spawn.Z, 0), 2, 6);
            var ship = (EntityShip)sapi.World.ClassRegistry.CreateEntity(sapi.World.GetEntityType(new AssetLocation("ships:caravel")));
            ship.Pos.SetPos(spawn.X, level, spawn.Z);
            ship.Pos.Yaw = GameMath.PIHALF;
            sapi.World.SpawnEntity(ship);
            mod.SeaLink?.SetWindOverride(0, 0.6);
            ship.Anchored = false;
            ship.SailSet = ship.Steps.Full;
            sapi.Event.RegisterCallback(_ =>
            {
                void Job(string name, int calls, Action a)
                {
                    for (int i = 0; i < calls; i++) a();
                    double best = double.MaxValue, bytes = 0;
                    for (int round = 0; round < 5; round++)
                    {
                        long b = GC.GetAllocatedBytesForCurrentThread();
                        var w = Stopwatch.StartNew();
                        for (int i = 0; i < calls; i++) a();
                        best = Math.Min(best, w.Elapsed.TotalMilliseconds * 1000 / calls);
                        bytes = (GC.GetAllocatedBytesForCurrentThread() - b) / (double)calls;
                    }
                    Log($"cost {name,-40} {best,9:0.00} µs {bytes,8:0} bytes");
                }
                const BindingFlags any = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
                void Part(string name, object on, string method, params object[] args)
                {
                    var m = on.GetType().GetMethods(any).FirstOrDefault(q => q.Name == method && q.GetParameters().Length == args.Length);
                    if (m == null) { Log($"cost {name}: no {method}"); return; }
                    Job(name, 1000, () => m.Invoke(on, args));
                }
                double x = ship.Pos.X, z = ship.Pos.Z;
                Log($"cost: {ship.Def.HullSamples.Length} hull samples, {ship.Pieces.All.Count()} pieces, {ship.Waves.Count} wave trains, {mod.ServerShips.Count()} ships, speed {ship.Speed:0.00}");
                Job("nothing (the measuring itself)", 1000, () => { });
                Job("her whole server tick", 1000, () => { ship.OnGameTick(1e-6f); });
                Job("  the base entity's tick and all", 1000, () => ship.Manned());
                int leg = 0;
                // 5 blocks a second at 30 ticks, 10 blocks out and back, turning a little
                Job("  is her way clear, under way", 1000, () => { double at = Math.Abs(leg++ % 120 - 60) / 6.0; ship.PoseToward(x + at * 0.8, z + at * 0.6, ship.Pos.Yaw + at * 0.01); });
                Job("  another ship in the way", 1000, () => ship.HitsShip(x, z, ship.Pos.Yaw));
                Job("  the waves", 1000, () => ship.WaveMotionNoSurfFit(x, z, ship.Pos.Yaw));
                Job("  the wind, once", 1000, () => ship.WindHere(x, z));
                Part("  saving her state", ship, "SaveState", false);
                foreach (string part in new[] { "LaidUpTick", "WatchTick", "BrowTick", "ServerLateens", "TrimRig", "ClearPlantsInHull", "FloodTick", "GunsTick", "HearthTick", "OvenTick" })
                    Part("  " + part, ship, part, 1e-6f);
                Part("rebuilding her collision", ship, "RebuildGrid", false);

                var stick = new ItemStack(sapi.World.GetItem(new AssetLocation("game", "stick")), 1);
                for (int i = 0; i < 50; i++) { var at = ship.StandsFree(new Vec3d(-3 + i * 0.1, ship.Def.DeckY + 0.5, 0)) ?? new Vec3d(0, ship.Def.DeckY + 0.5, 0); ship.LocalToWorld(at.X, at.Y, at.Z, out double wx, out double wy, out double wz); sapi.World.SpawnItemEntity(stick.Clone(), new Vec3d(wx, wy, wz), new Vec3d()); }
                var elkType = sapi.World.GetEntityType(new AssetLocation("game:tameddeer-elk-male-adult"));
                var elk = (EntityAgent)sapi.World.ClassRegistry.CreateEntity(elkType);
                ship.LocalToWorld(0, ship.Def.DeckY + 0.1, 0, out double ex, out double ey, out double ez);
                elk.Pos.SetPos(ex, ey, ez);
                sapi.World.SpawnEntity(elk);
                DeckCreatures.Expect(elk, ship, new Vec3d(0, ship.Def.DeckY + 0.1, 0));
                sapi.Event.RegisterCallback(__ =>
                {
                    DeckCreatures.AfterPhysics(elk, elk.Pos.XYZ);
                    Log($"cost: elk aboard {DeckCreatures.IsAboard(elk, ship)}, {sapi.World.GetEntitiesAround(ship.Pos.XYZ, 30, 30, e => DeckItems.HeldOnServer(e)).Length} items aboard");
                    Part("things aboard, a tick", mod.DeckItems, "Tick", 0.02f);
                    Part("animals aboard, a tick", mod.DeckCreatures, "Tick", 0.02f);
                    var before = new Vec3d();
                    Job("an animal's step aboard", 1000, () => { before.Set(elk.Pos); elk.Pos.X += 0.0001; DeckCreatures.AfterPhysics(elk, before); });
                    elk.Pos.SetPos(x + 30, level, z);
                    for (int i = 0; i < 3; i++) { before.Set(x + 30 - i, level, z); DeckCreatures.AfterPhysics(elk, before); }
                    elk.Pos.SetPos(x + 12, level, z + 12);
                    Job("an animal's step ashore near her", 1000, () => { before.Set(elk.Pos); DeckCreatures.AfterPhysics(elk, before); });
                    elk.Die(EnumDespawnReason.Removed);
                    then();
                }, 2000);
            }, 4000);
        }
    }
}
