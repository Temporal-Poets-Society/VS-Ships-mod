using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;
using Vintagestory.GameContent;

namespace Hansa
{
    public partial class SelfTest
    {
        /// <summary>A builder for the self-test: a hand, a bag, and what they were given and told.</summary>
        sealed class TestHand : IYardHand
        {
            readonly DummySlot held = new();
            public readonly Dictionary<string, int> Got = new();
            public string Said;

            public string Name { get; init; }
            public Vec3d At { get; init; }
            public bool Free => false;
            public ItemSlot Held => held;
            public ItemSlot OffHand { get; } = new DummySlot();
            public IEnumerable<ItemSlot> Bags => new[] { held };
            public void Give(ItemStack stack) => Got[stack.Collectible.Code.ToString()] = Got.GetValueOrDefault(stack.Collectible.Code.ToString()) + stack.StackSize;
            public void Tell(string code, params object[] args) => Said = code;

            public TestHand Take(IWorldAccessor world, string code, int count)
            {
                var at = new AssetLocation(code);
                held.Itemstack = new ItemStack((CollectibleObject)world.GetItem(at) ?? world.GetBlock(at), count);
                Said = null;
                return this;
            }

            public TestHand Empty() { held.Itemstack = null; Said = null; return this; }
        }

        const int SlipLevel = 190, ShoreOut = 120;

        /// <summary>
        /// (SH-0052) A ship built on a slip, at a shore made in the sky: the ground that is refused and the ground that will do, materials
        /// from two players, the scaffold underfoot, a save in the middle of a step, the yard struck, and the whole taken apart.
        /// </summary>
        void SlipRun()
        {
            var yard = sapi.ModLoader.GetModSystem<Shipyard>();
            var plan = yard.Plans.Get("nao");
            Check(plan != null, "the nao can be built: her plan and its .bin are loaded");
            if (plan == null) { Finish(); return; }
            var spawn = sapi.World.DefaultSpawnPosition.AsBlockPos;
            int pending = 0;
            for (int cx = spawn.X - 128 >> 5; cx <= spawn.X + 80 >> 5; cx++)
                for (int cz = spawn.Z - 64 >> 5; cz <= spawn.Z + 64 >> 5; cz++)
                {
                    pending++;
                    sapi.WorldManager.LoadChunkColumnPriority(cx, cz, new ChunkLoadOptions { KeepLoaded = true, OnLoaded = () => pending-- });
                }
            WaitFor(() => pending <= 0, 60, loaded =>
            {
                Check(loaded, "the shore's chunks are loaded");
                Shore(spawn, 6);
                var ground = SlipGround(plan, spawn);
                yard.Begin(ground);
                WaitFor(() => yard.Sites.Count > 0, 5, _ => SlipBuild(yard, yard.Sites.First(), spawn));
            });
        }

        /// <summary>Land to the east of the spawn, level with the block under SlipLevel; water to the west, its surface a block lower.</summary>
        void Shore(BlockPos spawn, int depth)
        {
            var ba = sapi.World.GetBlockAccessorBulkUpdate(true, true);
            int stone = sapi.World.GetBlock(new AssetLocation("game:rock-granite")).Id, water = sapi.World.GetBlock(new AssetLocation("game:water-still-7")).Id;
            for (int x = -ShoreOut; x <= 50; x++)
                for (int z = -20; z <= 20; z++)
                    for (int y = -8; y < 26; y++)
                    {
                        var p = new BlockPos(spawn.X + x, SlipLevel + y, spawn.Z + z, 0);
                        bool wall = x == -ShoreOut || Math.Abs(z) == 20, land = x >= 0;
                        bool solid = y < 0 && (land || y < -1 - depth || wall);
                        ba.SetBlock(solid ? stone : 0, p);
                        ba.SetBlock(!solid && !land && y < -1 ? water : 0, p, BlockLayersAccess.Fluid);
                    }
            ba.Commit();
        }

        SiteGround SlipGround(SitePlan plan, BlockPos spawn)
        {
            SiteGround At(int x, int z) => SiteGround.At(sapi.World, plan, new BlockPos(spawn.X + x, SlipLevel - 1, spawn.Z + z, 0), -1, 0.1);
            var ba = sapi.World.BlockAccessor;
            var good = At(0, 0);
            Check(good.Error == null && good.Water == SlipLevel - 1, $"level ground at the water's edge will do ({good.Error ?? "ok"}, {good.Bad.Count} blocks wrong; she takes {plan.InlandX - plan.ShoreX} x {2 * plan.HalfWidth} blocks)");
            Check(At(30, 0).Error != null, $"30 blocks inland will not ({At(30, 0).Error})");
            var stone = new BlockPos(spawn.X + 12, SlipLevel, spawn.Z + 2, 0);
            int rock = ba.GetBlock(stone.DownCopy()).Id;
            ba.SetBlock(rock, stone);
            Check(At(0, 0).Error == "ships:slip-in-the-way" && At(0, 0).Bad.Any(b => b.Equals(stone)), "a block where she stands is in the way, and it is the one marked");
            ba.SetBlock(0, stone);
            ba.SetBlock(0, stone.DownCopy());
            Check(At(0, 0).Error == "ships:slip-not-level", "a hole in the ground is not level");
            ba.SetBlock(rock, stone.DownCopy());
            Shore(spawn, 3);
            Check(At(0, 0).Error == "ships:slip-too-shallow", $"water 3 deep is too shallow to launch into ({At(0, 0).Error})");
            Shore(spawn, 6);
            return At(0, 0);
        }

        /// <summary>One builder puts in all the step in hand needs.</summary>
        void SlipFill(EntityShipSite site, TestHand who)
        {
            int step = site.Progress.Step;
            foreach (var i in site.Progress.Now.Items)
                while (site.Progress.Step == step && site.Progress.Missing(i) is int n && n > 0)
                    SiteWork.Use(site, who.Take(sapi.World, SiteMaterials.Code(i.Item, site.Progress.Woods), Math.Min(n, 64)), new SiteUsePacket());
        }

        void SlipBuild(Shipyard yard, EntityShipSite site, BlockPos spawn)
        {
            var plan = site.Plan;
            var state = site.Progress;
            TestHand a = new() { Name = "A", At = site.Pos.XYZ.Add(0, 1, 0) }, b = new() { Name = "B", At = site.Pos.XYZ.Add(0, 1, 0) };
            const string oak = "game:debarkedlog-oak-ud";
            int logs = state.Need(state.Now.Items[0]);
            Check(state.Step == 0 && site.Standing.All(s => !s) && logs == (int)Math.Ceiling(plan.Steps[0].Items[0].Amount / 2), $"begun: nothing stands, and half her true size is asked for ({logs} logs for the keel blocks)");

            // two builders, part by part
            SiteWork.Use(site, a.Take(sapi.World, oak, 5), new SiteUsePacket());
            int five = site.Standing.Count(s => s);
            Check(a.Held.Empty && state.Put.GetValueOrDefault("game:debarkedlog-wood-ud") == 5 && five > 0 && five < 22, $"five logs from one builder: {five} keel blocks of 22 stand");
            SiteWork.Use(site, b.Take(sapi.World, "game:debarkedlog-pine-ud", 5), new SiteUsePacket());
            Check(b.Held.StackSize == 5 && b.Said == "ships:site-not-needed", "another wood than the first put in is not taken");
            SiteWork.Use(site, b.Take(sapi.World, oak, 64), new SiteUsePacket());
            Check(b.Held.StackSize == 64 - (logs - 5) && state.Step == 1 && site.Standing.Count(s => s) == 22, $"the other builder brings the rest, and keeps what is over ({b.Held.StackSize}): the keel is next");

            // a save in the middle of a step
            SiteWork.Use(site, a.Take(sapi.World, oak, 7), new SiteUsePacket());
            var copy = SlipReload(site);
            Check(copy.Plan == plan && copy.Progress.Step == 1 && copy.Progress.Put.GetValueOrDefault("game:debarkedlog-wood-ud") == 7 && copy.Progress.Woods.GetValueOrDefault("wood") == "oak" &&
                  copy.Standing.SequenceEqual(site.Standing) && copy.Frame.Equals(site.Frame), "saved in the middle of a step and loaded again she stands as she did, with what was put in");
            copy.Solid.Remove();
            yard.Remove(copy);

            // up to the first scaffold, and something left lying on it
            var clock = Stopwatch.StartNew();
            int steps = 0;
            while (plan.Steps[state.Step].Code != "bottom") { SlipFill(site, a); steps++; }
            Check(state.Step == plan.StepOf("bottom"), $"built to the first two lifts of scaffold ({steps} steps in {clock.ElapsedMilliseconds} ms, {site.Solid.Boxes} boxes to walk on)");
            int board = Enumerable.Range(0, plan.Timbers.Count).Where(i => plan.Timbers.Kind[i] == "staging board" && site.Standing[i]).OrderByDescending(i => plan.Timbers.Box[i][4]).First();
            var box = plan.Timbers.Box[board];
            var over = site.Frame.ToWorld((box[0] + box[3]) / 2, box[4] + 1, (box[2] + box[5]) / 2);
            double boards = 0;
            for (double y = 1; y > -1 && boards == 0; y -= 0.05) if (SlipSolid(over.X, over.Y - 1 + y, over.Z)) boards = y + 0.05;
            Check(SlipSolid(over.X, over.Y - 1.02, over.Z) && Math.Abs(boards) < 0.06, $"the game's own collision meets the scaffold's boards ({boards:0.00} m from where they are drawn, {over.Y - 1 - SlipLevel:0.0} m up)");
            SlipRest(yard, site, a, b, over);
        }

        /// <summary>Does the collision scene hold anything at a point?</summary>
        bool SlipSolid(double x, double y, double z) => sapi.World.CollisionScene.IntersectsAny(new Cuboidd(x - 0.01, y - 0.01, z - 0.01, x + 0.01, y + 0.01, z + 0.01), 0);

        EntityShipSite SlipReload(EntityShipSite site)
        {
            using var bytes = new MemoryStream();
            site.ToBytes(new BinaryWriter(bytes), false);
            var copy = (EntityShipSite)sapi.World.ClassRegistry.CreateEntity(site.Properties);
            var reader = new BinarySpanReader(bytes.ToArray());
            copy.FromBytes(ref reader, false);
            copy.Initialize(site.Properties.Clone(), sapi, 0);
            return copy;
        }

        /// <summary>What a second site of her takes, and the unpacked geometry all her sites share.</summary>
        void SlipMemory(EntityShipSite site)
        {
            site.Plan.Forget();
            double none = SlipHeap();
            var geometry = site.Plan.Geometry;
            double shared = SlipHeap() - none;
            var copy = SlipReload(site);
            double own = SlipHeap() - none - shared;
            Check(shared > 0 && own > 0 && shared + own < 64, $"on the server a site with all her timber takes {own:0.0} MB, and the geometry all sites of her share {shared:0.0} MB");
            copy.Solid.Remove();
            sapi.ModLoader.GetModSystem<Shipyard>().Sites.Remove(copy);
            GC.KeepAlive(geometry);
        }

        static double SlipHeap()
        {
            GC.Collect();
            GC.WaitForPendingFinalizers();
            return GC.GetTotalMemory(true) / 1048576.0;
        }

        /// <summary>Can every seam be got at on foot, from the ground, the scaffold and her decks?</summary>
        void SlipReach(EntityShipSite site)
        {
            var clock = Stopwatch.StartNew();
            var walk = new SiteWalk(site);
            sapi.Logger.Notification("[walk] {0} places, up to {1:0.0} above the ground, {2} ms", walk.Count, walk.Highest - site.Plan.Ground, clock.ElapsedMilliseconds);
            foreach (var (surface, patches) in site.Plan.Patches)
            {
                var out_ = patches.Where(p => walk.From(p, 4.5, SiteSeams.Reach) == null).ToArray();
                foreach (var p in out_.Take(400)) sapi.Logger.Notification("[walk] {0} {1:0.0} {2:0.0} {3:0.0}", surface, p[0], p[1], p[2]);
                Check(out_.Length == 0, $"every block of her {surface} is in reach of a player on foot ({out_.Length} of {patches.Length} are not)");
            }
        }

        /// <summary>Her seams by hand: oakum and a hammer, a torch, tar from buckets.</summary>
        void SlipSeams(EntityShipSite site, TestHand who)
        {
            var plan = site.Plan;
            var state = site.Progress;
            var hammer = new ItemStack(sapi.World.GetItem(new AssetLocation("game:hammer-copper")));
            var bucket = (BlockLiquidContainerBase)sapi.World.SearchBlocks(new AssetLocation("game:woodbucket*")).First();
            var tar = sapi.World.GetItem(new AssetLocation("game:tarportion"));
            int litres = 0, oakum = 0;
            string Work(string tool, double[] patch)
            {
                if (tool == "oakum") { if (who.Held.Itemstack?.Collectible.Code.ToString() != SiteSeams.Oakum) who.Take(sapi.World, SiteSeams.Oakum, 64); }
                else if (tool == "torch") who.Take(sapi.World, "game:torch-basic-lit-up", 1);
                else if (!SiteTar.Holds(who.Held.Itemstack) || bucket.GetCurrentLitres(who.Held.Itemstack) < 1)
                {
                    who.Take(sapi.World, bucket.Code.ToString(), 1);
                    bucket.SetContent(who.Held.Itemstack, new ItemStack(tar, (int)(10 * BlockLiquidContainerBase.GetContainableProps(new ItemStack(tar)).ItemsPerLitre)));
                }
                int had = state.Put.Values.Sum(), step = state.Step;
                string error = SiteSeams.Stroke(site, who, new Vec3d(patch[0], patch[1], patch[2]));
                if (state.Step == step) { if (tool == "tar") litres += state.Put.Values.Sum() - had; else oakum += state.Put.Values.Sum() - had; }
                return error;
            }
            double[] First() => plan.Patches[state.Now.Surface][0];
            SlipReach(site);

            who.OffHand.Itemstack = null;
            Check(Work("torch", First()) == "ships:site-work-caulk-sides" && Work("oakum", First()) == "ships:seam-needs-hammer", "her seams take oakum, not a torch, and a hammer with it");
            who.OffHand.Itemstack = hammer;
            var clock = Stopwatch.StartNew();
            foreach (var code in new[] { "caulk sides", "caulk decks", "first tar", "second tar" })
            {
                Check(state.Now.Code == code, $"next: {code}");
                int step = state.Step, strokes = 0;
                var said = new List<string>();
                int need = state.Now.Items.Sum(state.Need), before = litres + oakum;
                if (code == "first tar") Check(Work("tar", First()) == "ships:seam-first" && state.Put.Count == 0, "tar does not go on before the planks are scorched");
                foreach (var job in SiteSeams.Jobs(state.Now))
                {
                    var patches = plan.Patches[state.Now.Surface];
                    var worked = state.Worked[state.Now.Surface];
                    for (int i = 0; i < patches.Length && state.Step == step; i++)
                        while (state.Step == step && worked[i] < job.Level)
                        {
                            if (Work(job.Tool, patches[i]) is string error) { said.Add(error); break; }
                            if (++strokes == 40 && code == "caulk sides")
                            {
                                double done = SiteSeams.Done(state, job);
                                var copy = SlipReload(site);
                                Check(copy.Progress.Worked["sides"].SequenceEqual(worked) && Math.Abs(state.Put[SiteSeams.Oakum] - done * state.Need(state.Now.Items[0])) <= 1, $"after 40 strokes {done * 100:0.0}% is caulked with {state.Put[SiteSeams.Oakum]} oakum, and it is saved so");
                                copy.Solid.Remove();
                                sapi.ModLoader.GetModSystem<Shipyard>().Remove(copy);
                            }
                        }
                }
                Check(state.Step == step + 1 && said.Count == 0, $"{code}: done in {strokes} strokes, {need} of its materials ({string.Join(", ", said.Distinct())})");
            }
            Check(state.Now.Work == "strike" && state.Worked["sides"].All(w => w == SiteSeams.SecondCoat) && state.Holds[SiteSeams.Oakum] == plan.Steps.SelectMany(s => s.Items).Where(i => i.Item == SiteSeams.Oakum).Sum(state.Need) &&
                  state.Holds[SiteSeams.Tar] == plan.Steps.SelectMany(s => s.Items).Where(i => i.Item == SiteSeams.Tar).Sum(state.Need), $"all black, with {state.Holds[SiteSeams.Oakum]} oakum and {state.Holds[SiteSeams.Tar]} litres of tar ({clock.ElapsedMilliseconds} ms)");
        }

        /// <summary>The rest of the timber; the scaffold struck; what comes back; and a second site taken apart.</summary>
        void SlipRest(Shipyard yard, EntityShipSite site, TestHand a, TestHand b, Vec3d over)
        {
            var plan = site.Plan;
            var state = site.Progress;
            var clock = Stopwatch.StartNew();
            while (state.Now.Work == "fill") SlipFill(site, a);
            Check(state.Now.Code == "caulk sides", $"all her timber is in ({clock.ElapsedMilliseconds} ms, {site.Solid.Boxes} boxes); her seams are next. The ribbands came back: {a.Got.GetValueOrDefault("game:plank-oak")} boards");

            SlipMemory(site);
            SlipSeams(site, a);
            int lifts = 0;
            SiteWork.Use(site, b.Empty(), new SiteUsePacket());
            Check(b.Said == "ships:site-needs-hammer", "the scaffold is not struck with bare hands");
            b.Got.Clear();
            while (state.Now.Work == "strike" && lifts < 20) { SiteWork.Use(site, b.Take(sapi.World, "game:hammer-copper", 1), new SiteUsePacket()); lifts++; }
            int boards = b.Got.GetValueOrDefault("game:plank-oak"), beams = b.Got.GetValueOrDefault("game:supportbeam-oak");
            var back = plan.Steps.First(s => s.Work == "strike").Back;
            Check(lifts > 2 && state.Now.Work != "strike" && boards == state.Need(back.First(i => i.Item == "game:plank-wood")) && beams == state.Need(back.First(i => i.Item == "game:supportbeam-wood")),
                $"the scaffold comes down in {lifts} lifts and gives back {boards} boards and {beams} beams");
            Check(!Enumerable.Range(0, plan.Timbers.Count).Any(i => plan.Timbers.Kind[i] == "staging board" && site.Standing[i]), "none of it is left standing");

            int step = state.Step;
            SiteWork.Use(site, a.Empty(), new SiteUsePacket { Shift = true, Held = 1 });
            Check(site.Alive, "a second of holding does not take her apart");
            var holds = state.Holds.ToDictionary(h => h.Key, h => h.Value);
            a.Got.Clear();
            SiteWork.Use(site, a.Empty(), new SiteUsePacket { Shift = true, Held = SiteWork.ApartSeconds });
            Check(!site.Alive && a.Got.GetValueOrDefault("ships:slip-nao") == 1 && a.Got.GetValueOrDefault("game:plank-oak") == holds.GetValueOrDefault("game:plank-wood") && !a.Got.ContainsKey("game:metalnailsandstrips-iron"),
                $"taken apart: {a.Got.GetValueOrDefault("game:plank-oak")} boards, {a.Got.GetValueOrDefault("game:supportbeam-oak")} beams, {a.Got.GetValueOrDefault("game:debarkedlog-oak-ud")} logs and the slip's pegs come back, the nails do not");
            WaitFor(() => yard.Sites.Count == 0, 4, gone =>
            {
                Check(gone && !sapi.World.CollisionScene.IntersectsAny(new Cuboidd(over.X - 40, SlipLevel + 0.1, over.Z - 20, over.X + 40, SlipLevel + 20, over.Z + 20), 0), "and nothing is left to bump into");
                SlipLaunch(yard, over);
            });
        }

        /// <summary>What a player on foot hits when they aim at a timber; null: nothing of her near enough to it.</summary>
        static Vec3d SlipAim(EntityShipSite site, SiteWalk walk, int timber)
        {
            var b = site.Plan.Timbers.Box[timber];
            var middle = new[] { (b[0] + b[3]) / 2.0, Math.Min((b[1] + b[4]) / 2.0, site.Plan.Ground + 1.5), (b[2] + b[5]) / 2.0 };
            if (walk.From(middle, 4.5, SiteStriking.Past) is not { } stand) return null;
            var eye = stand.AddCopy(0, walk.EyeAt(stand), 0);
            var dir = new Vec3d(middle[0], middle[1], middle[2]).Sub(eye).Normalize();
            double d = site.Solid.Raycast(eye, dir, 4.5, out _, out _);
            return eye.Add(dir.X * d, dir.Y * d, dir.Z * d);
        }

        /// <summary>A second ship, ready on her cradle: the shores knocked out, the slide, the bottom she strikes where it has silted up, and afloat.</summary>
        void SlipLaunch(Shipyard yard, Vec3d over)
        {
            var plan = yard.Plans.Get("nao");
            var spawn = sapi.World.DefaultSpawnPosition.AsBlockPos;
            var ground = SiteGround.At(sapi.World, plan, new BlockPos(spawn.X, SlipLevel - 1, spawn.Z, 0), -1, 0.1);
            var site = yard.Begin(ground);
            var hand = new TestHand { Name = "C", At = over };
            WaitFor(() => yard.Sites.Contains(site), 5, _ =>
            {
                var state = site.Progress;
                SiteCommands.SetStep(site, plan.StepOf("ways"));
                state.Woods["wood"] = "oak";
                SlipFill(site, hand);
                SlipFill(site, hand);
                Check(state.Now.Work == "free", "the ways are laid and greased and the cradle is made: the shores are next");
                // a bar across her way, put there since the slip was laid
                var bar = new List<BlockPos>();
                for (int z = -5; z < 5; z++) bar.Add(site.Frame.Block(plan.ShoreX - 34, ground.Water - 3, z));
                foreach (var p in bar) sapi.World.BlockAccessor.SetBlock(sapi.World.GetBlock(new AssetLocation("game:rock-granite")).Id, p);
                hand.Got.Clear();
                int blows = 0;
                var walk = new SiteWalk(site);
                foreach (int i in Enumerable.Range(0, plan.Timbers.Count).Where(i => plan.Timbers.Until[i] == plan.StepOf("free")))
                    if (state.Now.Work == "free" && state.Stands(i) && SlipAim(site, walk, i) is { } aim) { SiteWork.Use(site, hand.Take(sapi.World, "game:hammer-copper", 1), new SiteUsePacket { X = (float)aim.X, Y = (float)aim.Y, Z = (float)aim.Z }); blows++; }
                Check(state.Now.Work == "launch" && hand.Got.GetValueOrDefault("game:supportbeam-oak") == state.Need(plan.Steps[plan.StepOf("free")].Back.First(i => i.Item == "game:supportbeam-wood")),
                    $"{blows} shores and stacks of keel blocks are knocked out, and their wood comes back ({hand.Got.GetValueOrDefault("game:supportbeam-oak")} beams)");
                EntityShip ship = null;
                WaitFor(() => (ship = sapi.World.GetEntityById(state.ShipId) as EntityShip)?.Aground == true, 40, struck =>
                {
                    Check(struck && ship.Launching is { Slid: > 5 } && site.Alive, $"she slides down and strikes the bar that has silted up ({ship?.Launching?.Slid:0.0} m down the ways)");
                    double stuck = ship.Launching.Slid;
                    using (var bytes = new MemoryStream())
                    {
                        ship.ToBytes(new BinaryWriter(bytes), false);
                        var copy = (EntityShip)sapi.World.ClassRegistry.CreateEntity(ship.Properties);
                        var reader = new BinarySpanReader(bytes.ToArray());
                        copy.FromBytes(ref reader, false);
                        copy.Initialize(ship.Properties.Clone(), sapi, 0);
                        Check(copy.Launching is { } l && Math.Abs(l.Slid - stuck) < 0.01 && l.Over == false && copy.Outfit is { Finished: false }, $"saved half way down the ways and loaded again she is still there ({copy.Launching?.Slid:0.0} m), and still bare");
                        copy.OnEntityDespawn(new EntityDespawnData { Reason = EnumDespawnReason.Unload });
                    }
                    foreach (var p in bar) sapi.World.BlockAccessor.SetBlock(0, p);
                    long dug = sapi.World.ElapsedMilliseconds;
                    double most = 0, deep = 0;
                    WaitFor(() =>
                    {
                        if (ship.Launching is { } l) { most = Math.Max(most, l.Speed); deep = Math.Max(deep, l.Pose.Pitch); }
                        return ship.Launching == null;
                    }, 60, afloat =>
                    {
                        double went = (ship.Pos.XYZ - site.Frame.ToWorld(0, 0, 0)).Length(), level = EntityShip.FindWaterSurface(sapi.World, ship.Pos.AsBlockPos, 4, 8);
                        Check(afloat && Math.Abs(went - plan.Launch.Length(ground.Level - ground.Water)) < 9 && Math.Abs(ship.BaseY - level) < 0.1 && ship.Anchored,
                            $"the bar dug away, she goes on from {stuck:0.0} m and floats free after {(sapi.World.ElapsedMilliseconds - dug) / 1000.0:0} s, {went:0} m off, {ship.BaseY - level:0.00} m from the water's level; at most {most:0.0} m/s and {deep * 57.3:0} degrees by the stern");
                        WaitFor(() => !site.Alive, 5, done =>
                        {
                            var left = sapi.World.GetEntitiesAround(site.Frame.ToWorld(plan.ShoreX + 3, plan.Ground, 0), 8, 8, e => e is EntityItem).Cast<EntityItem>().Sum(e => e.Itemstack.StackSize);
                            Check(done && left >= state.Need(state.Now.Back[0]), $"the ways are cleared away and their wood lies on the shore ({left} pieces)");
                            OutfitRun(ship, () =>
                            {
                                ship.Die(EnumDespawnReason.Removed);
                                Finish();
                            });
                        });
                    });
                });
            });
        }
    }
}
