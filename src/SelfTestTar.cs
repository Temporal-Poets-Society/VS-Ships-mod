using System;
using System.Collections.Generic;
using System.Linq;
using TarBurning;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;
using Vintagestory.GameContent;

namespace Hansa
{
    public partial class SelfTest
    {
        /// <summary>
        /// (SH-0050, 19 December 2026) The tar pit on the server's own blocks: pits of three stacks in stone, in the sky, burned
        /// side by side with the calendar moved on. Vanilla's charcoal pit of firewood; a tar pit with a barrel, with nothing,
        /// with a bucket too small and with two buckets under its slabs, with its cover opened, on a floor of stone, with planks
        /// beside its wood; one whose chunks the server unloads and saves while it burns; and over a clay drain, with a pipe round a
        /// corner and down to barrels that are changed, with a pipe that ends over nothing, and with a pipe whose far end is unloaded. HANSA_SELFTEST_ONLY=tar runs it alone.
        /// </summary>
        sealed class TestPit
        {
            public string Name;
            /// <summary>The lower stack under the fire; the others lie above it and east of it.</summary>
            public BlockPos At;
            public BlockPos Fire => At.UpCopy(2);
            /// <summary>The earth over the east stack.</summary>
            public BlockPos Cover => At.AddCopy(1, 1, 0);
            /// <summary>The floor under the east stack, the rest is stone: a slab, or a drain with a pipe.</summary>
            public BlockPos Floor => At.AddCopy(1, -1, 0);
            /// <summary>Under that slab, or before the pipe's end and one lower.</summary>
            public BlockPos Vessel;
            public BlockPos[] Pipes = Array.Empty<BlockPos>();
            public BlockPos[] Wood => new[] { At, At.UpCopy(), At.AddCopy(1, 0, 0) };
        }

        Block B(string code) => sapi.World.GetBlock(new AssetLocation(code));
        T Be<T>(BlockPos p) where T : BlockEntity => sapi.World.BlockAccessor.GetBlockEntity(p) as T;
        void Put(BlockPos p, string code) => sapi.World.BlockAccessor.SetBlock(B(code).Id, p);

        void PutWood(BlockPos p, string code, int count)
        {
            Put(p, "game:groundstorage");
            var pile = Be<BlockEntityGroundStorage>(p);
            pile.Inventory[0].Itemstack = new ItemStack(sapi.World.GetItem(new AssetLocation(code)), count);
            pile.DetermineStorageProperties(pile.Inventory[0]);
            pile.MarkDirty(true);
        }

        const string Slab = "game:plankslab-pine-up-free", Drain = "tarburning:tardrain-east", Pipe = "tarburning:tarpipe-";

        /// <summary>Pipes, from the drain on, of one wood and another.</summary>
        void PutPipes(TestPit pit, params (int X, int Y, int Z)[] pipes)
        {
            pit.Pipes = pipes.Select(p => pit.At.AddCopy(p.X, p.Y, p.Z)).ToArray();
            for (int i = 0; i < pit.Pipes.Length; i++) Put(pit.Pipes[i], Pipe + (i % 2 == 0 ? "pine" : "birch"));
        }

        PipeJoins Joins(BlockPos p) => PipeJoins.At(sapi.World.BlockAccessor, p);
        static string Faces(int flags) => string.Concat(BlockFacing.ALLFACES.Where(f => (flags & f.Flag) != 0).Select(f => f.Code[0]));

        TestPit BuildTarPit(string name, BlockPos at, string[] wood, string vessel, string floor = Slab, params (int X, int Y, int Z)[] pipes)
        {
            var pit = new TestPit { Name = name, At = at.Copy(), Vessel = at.AddCopy(1, -2, 0) };
            for (int x = -1; x <= 2; x++)
                for (int y = -3; y <= 3; y++)
                    for (int z = -1; z <= 1; z++) Put(at.AddCopy(x, y, z), "game:rock-granite");
            Put(pit.Floor, floor);
            PutPipes(pit, pipes);
            if (pipes.Length > 0) pit.Vessel = pit.Pipes[^1].AddCopy(Joins(pit.Pipes[^1]).OpenEnd).Down();
            Put(pit.Vessel, "game:air");
            Put(pit.Vessel.DownCopy(), "game:rock-granite"); // (a barrel over nothing falls)
            for (int i = 0; i < 3; i++) PutWood(pit.Wood[i], wood[i], 32);
            if (vessel != null) Put(pit.Vessel, vessel);
            // the last step of a firepit on a pile of wood, as a player builds it
            Put(pit.Fire, "game:firepit-construct4");
            ((BlockFirepit)sapi.World.BlockAccessor.GetBlock(pit.Fire)).TryConstruct(sapi.World, pit.Fire, sapi.World.GetItem(new AssetLocation("game", "firewood")), null);
            return pit;
        }

        float LitresIn(TestPit p) => sapi.World.BlockAccessor.GetBlock(p.Vessel) is BlockLiquidContainerBase box && box.GetContent(p.Vessel)?.Collectible.Code.Path == "tarportion"
            ? box.GetCurrentLitres(p.Vessel) : 0;

        /// <summary>Charcoal left by a pit, in pieces; -1 if it has not become charcoal.</summary>
        int CharcoalOf(TestPit p)
        {
            if (Be<BlockEntityCharcoalPit>(p.Fire) != null) return -1;
            int n = 0;
            for (int y = -1; y <= 2; y++) // (a slab gone, the charcoal over it has fallen into its place)
                for (int x = 0; x <= 1; x++)
                    if (sapi.World.BlockAccessor.GetBlock(p.At.AddCopy(x, y, 0)) is { } b && b.FirstCodePart() == "charcoalpile") n += int.Parse(b.Variant["amount"]);
            return n;
        }

        void TarPits(Action then)
        {
            var spawn = sapi.World.DefaultSpawnPosition.AsBlockPos;
            var server = (Vintagestory.Server.ServerMain)sapi.World;
            int y0 = sapi.WorldManager.MapSizeY - 60;
            // (the middle of a chunk north to south: a pit waits while a chunk beside it is not loaded)
            var home = new BlockPos(((spawn.X >> 5) + 4) * 32 + 8, y0, ((spawn.Z >> 5) + 4) * 32 + 16);
            var away = new BlockPos(home.X + 320, y0, home.Z);
            int pending = 0;
            void Load(BlockPos p, bool keep)
            {
                for (int cx = (p.X - 8) >> 5; cx <= (p.X + 82) >> 5; cx++)
                {
                    pending++;
                    sapi.WorldManager.LoadChunkColumnPriority(cx, p.Z >> 5, new ChunkLoadOptions { KeepLoaded = keep, OnLoaded = () => pending-- });
                }
            }
            Load(home, true);
            Load(away, true);
            // (the far pit's pipe leads north over the chunk border)
            var farPipes = Enumerable.Range(1, 18).Select(i => (1, -1, -i)).ToArray();
            var farEnd = home.AddCopy(0, 0, -18);
            Load(farEnd, true);

            const string Tar = "tarburning:tarwood", Fire = "game:firewood", Barrel = "game:barrel", Bucket = "game:woodbucket";
            TestPit plain = null, caught = null, none = null, full = null, two = null, opened = null, stone = null, unloaded = null, pipe = null, bare = null, far = null, gap = null;
            float firstBarrel = 0;
            double farCovered = 0;
            var sys = TarSystem.Of(sapi);
            double lit = 0, inWoodOpen = 0, ranOpen = 0;
            double Hours() => sapi.World.Calendar.TotalHours - lit;
            void To(double hours) => sapi.World.Calendar.Add((float)(hours - Hours()));
            BlockEntityTarPit Pit(TestPit p) => Be<BlockEntityTarPit>(p.Fire);
            TestPit[] Tarred() => new[] { caught, none, full, two, opened, stone, unloaded, pipe, bare, far };

            // each step runs when its wait is over: seconds, or until something is so (two minutes at most)
            var steps = new Queue<(System.Func<int, bool> Ready, Action Do)>();
            void After(double seconds, Action act) => steps.Enqueue((ms => ms >= seconds * 1000, act));
            void When(Func<bool> so, Action act) => steps.Enqueue((ms => so() || ms > 120000, act));

            When(() => pending <= 0, () =>
            {
                TarAssets();
                plain = BuildTarPit("firewood", home, new[] { Fire, Fire, Fire }, Barrel, "game:packeddirt");
                caught = BuildTarPit("barrel", home.AddCopy(8, 0, 0), new[] { Tar, Fire, Tar }, Barrel);
                none = BuildTarPit("nothing", home.AddCopy(16, 0, 0), new[] { Tar, Tar, Tar }, null);
                full = BuildTarPit("bucket", home.AddCopy(24, 0, 0), new[] { Tar, Tar, Tar }, Bucket);
                opened = BuildTarPit("opened", home.AddCopy(32, 0, 0), new[] { Tar, Tar, Tar }, Barrel);
                stone = BuildTarPit("floor of stone", home.AddCopy(40, 0, 0), new[] { Tar, Tar, Tar }, Barrel, "game:rock-granite");
                two = BuildTarPit("two buckets", home.AddCopy(48, 0, 0), new[] { Tar, Tar, Tar }, Bucket);
                Put(two.At.DownCopy(), Slab);
                Put(two.At.DownCopy(2), Bucket);
                pipe = BuildTarPit("pipe", home.AddCopy(56, 0, 0), new[] { Tar, Tar, Tar }, Barrel, Drain, (2, -1, 0), (3, -1, 0), (3, -1, 1), (3, -1, 2), (3, -2, 2), (3, -2, 3));
                gap = BuildTarPit("planks beside", home.AddCopy(64, 0, 0), new[] { Tar, Tar, Tar }, Barrel);
                Put(gap.At.AddCopy(2, 0, 0), Slab);
                bare = BuildTarPit("pipe to nowhere", home.AddCopy(72, 0, 0), new[] { Tar, Tar, Tar }, null, Drain);
                far = BuildTarPit("far", home.AddCopy(79, 0, 0), new[] { Tar, Fire, Tar }, Barrel, "tarburning:tardrain-north", farPipes);
                var holes = string.Join(" ", pipe.Pipes.Select(p => Faces(Joins(p).Holes)));
                Check(holes == "ew sw ns nd su ns" && Joins(pipe.Pipes[^1]).OpenEnd == BlockFacing.SOUTH, $"SH-0050: pipes join each other and the drain by themselves (holes at {holes})");
                // the bare pit: a pipe beside its wood, and stone before the end of the pipe laid later
                Put(bare.At.AddCopy(1, 0, 1), Pipe + "oak");
                Put(bare.At.AddCopy(3, -1, 0), "game:rock-granite");
                Ducts(home.AddCopy(0, 12, 0));
                unloaded = BuildTarPit("unloaded", away, new[] { Tar, Fire, Tar }, Barrel);
                Check(Tarred().Append(plain).All(p => sapi.World.BlockAccessor.GetBlock(p.Fire).Code.ToString() == "game:charcoalpit"),
                    "SH-0050: a firepit built on a pile, of firewood or tar wood, is vanilla's charcoal pit");
            });
            After(5, () =>
            {
                string Name(TestPit q) => B("game:charcoalpit").GetPlacedBlockName(sapi.World, q.Fire);
                Check(Name(plain) == "Charcoal pit" && Tarred().All(q => Name(q) == "Tar pit"), $"SH-0050: with tar wood in it, it is named {Name(caught)}, with firewood alone {Name(plain)}");
                Check(Pit(plain)?.HasTar == false && Tarred().All(q => Pit(q)?.HasTar == true), "SH-0050: a pit knows whether there is tar wood in it");
                Check(Math.Abs(Pit(caught).Litres - 40) < 0.01 && Math.Abs(Pit(none).Litres - 60) < 0.01 && Pit(caught).Room == 50 && Pit(none).Room == 0 && Pit(full).Room == 10 &&
                      Pit(two).Room == 20 && Pit(stone).Room == 0,
                    $"SH-0050: before it is lit it tells its tar ({Pit(caught).Litres} and {Pit(none).Litres} litres) and the room under its floor (barrel {Pit(caught).Room}, nothing {Pit(none).Room}, bucket {Pit(full).Room}, two {Pit(two).Room}, a barrel under stone {Pit(stone).Room})");
                Check(Pit(stone).Lack == PitLack.Floor && Pit(none).Lack == PitLack.Vessel && Pit(bare).Lack == PitLack.Pipe && Pit(caught).Lack == PitLack.None &&
                      Pit(pipe).Lack == PitLack.None && Pit(pipe).Room == 50 && Pit(far).Lack == PitLack.None && Pit(far).Room == 50,
                    $"SH-0050: and what is missing: over stone {Pit(stone).Lack}, over nothing {Pit(none).Lack}, a drain alone {Pit(bare).Lack}; nothing with a barrel under the slab or the pipe (room {Pit(pipe).Room})");
                PutPipes(bare, (2, -1, 0));
                // the tar wood taken out again: a charcoal pit again
                PutWood(stone.At, Fire, 32); PutWood(stone.Wood[1], Fire, 32); PutWood(stone.Wood[2], Fire, 32);
            });
            After(3, () =>
            {
                Check(Pit(stone).HasTar == false, "SH-0050: the tar wood taken out before it is lit, it is an ordinary charcoal pit again");
                Check(Pit(bare).Lack == PitLack.Pipe, $"SH-0050: a pipe laid, with stone before its end: {Pit(bare).Lack} is missing still");
                Put(bare.At.AddCopy(3, -1, 0), "game:air");
                foreach (var p in stone.Wood) PutWood(p, Tar, 32);
                // (lit before the pit has looked again: it looks once more when lit)
                foreach (var q in Tarred().Append(plain).Append(gap)) Be<BlockEntityCharcoalPit>(q.Fire).IgniteNow();
                lit = sapi.World.Calendar.TotalHours;
            });
            After(4, () =>
            {
                Check(Pit(stone) is { Lit: true, HasTar: true }, "SH-0050: lit at once after its wood was laid, it is a tar pit all the same, and lit");
                To(0.6);
            });
            After(4, () =>
            {
                Check(Tarred().All(q => Pit(q) is { IsOpen: false }) && Pit(gap)?.IsOpen == true,
                    "SH-0050: the slab the wood lies on is no gap, nor is a drain, nor a pipe beside the wood; a slab beside the wood is one");
                lit = sapi.World.Calendar.TotalHours; // hours from here: since the cover counts
                To(17);
            });
            After(4, () => { Check(CharcoalOf(plain) == -1, "SH-0050: vanilla's charcoal pit still burns after 17 hours"); To(18.5); });
            After(4, () =>
            {
                int n = CharcoalOf(plain);
                Check(n >= 12 && n <= 24 && LitresIn(plain) == 0,
                    $"SH-0050: vanilla's charcoal pit is as it was: done after 18 hours, {n} charcoal of 96 firewood (12 to 24), no tar from it though a barrel stands under it");
                Check(Tarred().All(q => Pit(q) != null), "SH-0050: the tar pits burn on");
                To(23.5);
            });
            After(4, () =>
            {
                Check(Tarred().All(q => Pit(q).Burn.Caught + Pit(q).Burn.Lost == 0 && !Pit(q).Losing),
                    "SH-0050: no tar in the first day");
                To(36);
            });
            After(4, () =>
            {
                float inBarrel = LitresIn(caught), want = (float)((Hours() - 24) / 24 * 40);
                Check(Math.Abs(inBarrel - want) < 1 && Math.Abs(Pit(caught).Burn.Caught - inBarrel) < 0.011 && Pit(caught).Burn.Lost == 0 && !Pit(caught).Losing,
                    $"SH-0050: at {Hours():0.0} hours {inBarrel:0.00} litres have run into the barrel, bit by bit ({want:0.0} looked for)");
                Check(Pit(none).Burn.Caught == 0 && Pit(none).Burn.Lost > 25 && Pit(none).Losing, $"SH-0050: with nothing under the floor the tar is lost ({Pit(none).Burn.Lost:0.0} litres), and the pit shows it");
                Check(Math.Abs(LitresIn(full) - 10) < 0.011 && Math.Abs(Pit(full).Burn.Caught - 10) < 0.011 && Pit(full).Burn.Lost > 15 && Pit(full).Losing && Pit(full).Lack == PitLack.Room,
                    $"SH-0050: a bucket takes its 10 litres, the rest is lost ({Pit(full).Burn.Lost:0.0}), and the pit shows it");
                Check(Math.Abs(LitresIn(two) - 10) < 0.011 && Math.Abs(Pit(two).Burn.Caught - 20) < 0.011, $"SH-0050: two buckets take 20 ({Pit(two).Burn.Caught:0.0})");
                Check(Pit(stone).Burn.Lost > 25 && LitresIn(stone) == 0, "SH-0050: no tar comes through a floor of stone, it is lost");
                Check(Pit(bare).Burn.Caught == 0 && Pit(bare).Burn.Lost > 25 && Pit(bare).Losing && Pit(bare).Lack == PitLack.Vessel, $"SH-0050: from a pipe that ends over nothing it is lost ({Pit(bare).Burn.Lost:0.0} litres)");
                // the cover off one; the chunks of another let go, so that the server saves and unloads them itself
                Put(opened.Cover, "game:air");
                for (int cx = (away.X - 8) >> 5; cx <= (away.X + 82) >> 5; cx++)
                    server.RemoveChunkColumnFromForceLoadedList(server.WorldMap.MapChunkIndex2D(cx, away.Z >> 5));
                for (int cx = (farEnd.X - 8) >> 5; cx <= (farEnd.X + 82) >> 5; cx++)
                    server.RemoveChunkColumnFromForceLoadedList(server.WorldMap.MapChunkIndex2D(cx, farEnd.Z >> 5));
                // the barrel under the pipe taken away, full or not
                firstBarrel = LitresIn(pipe);
                Put(pipe.Vessel, "game:air");
                To(36.6);
            });
            After(4, () =>
            {
                var b = Pit(pipe).Burn;
                Check(firstBarrel > 28 && Math.Abs(b.Caught - firstBarrel) < 0.011 && b.Lost == 0 && b.Pending > 0.5 && !Pit(pipe).Losing && Pit(pipe).Lack == PitLack.Vessel,
                    $"SH-0050: the pipe's barrel ({firstBarrel:0.0} litres) taken away for half an hour: {b.Pending:0.00} litres wait in the pit, none is lost, and the pit says what is missing");
                Put(pipe.Vessel, Barrel);
            });
            After(4, () =>
            {
                Check(Pit(opened)?.IsOpen == true, "SH-0050: a block taken off the cover, the pit is open");
                inWoodOpen = Pit(opened).Litres;
                ranOpen = Pit(opened).Burn.Caught;
                To(38);
            });
            After(14, () =>
            {
                var b = Pit(opened)?.Burn;
                // (vanilla's fire in the gap; it takes minutes to burn a whole stack away)
                bool fire = sapi.World.BlockAccessor.GetBlock(opened.Cover).Code.Path == "fire" || Be<BlockEntityGroundStorage>(opened.Wood[2]) == null;
                Check(b != null && Math.Abs(b.Caught - ranOpen) < 0.011 && Pit(opened).Litres < inWoodOpen - 8 && fire,
                    $"SH-0050: while it is open fire stands in the gap, no tar runs ({b?.Caught:0.0} litres still) and what is in the wood burns away ({inWoodOpen:0.0} litres, now {Pit(opened)?.Litres:0.0})");
            });
            bool EndLoaded() => sapi.World.BlockAccessor.GetChunkAtBlockPos(far.Vessel) != null;
            When(() => sapi.World.BlockAccessor.GetChunkAtBlockPos(unloaded.Fire) == null && !EndLoaded(), () =>
            {
                farCovered = Pit(far).Burn.Covered;
                Check(sapi.World.BlockAccessor.GetChunkAtBlockPos(unloaded.Fire) == null, $"SH-0050: the server has unloaded the last pit's chunks ({Hours():0.0} hours)");
                To(42);
            });
            After(6, () =>
            {
                Check(!EndLoaded() && Pit(far).Burn.Covered == farCovered && Pit(far).Burn.Lost == 0,
                    $"SH-0050: the far end of a pipe unloaded, its pit waits at {farCovered:0.0} hours and loses nothing");
                Load(away, true);
                Load(farEnd, true);
            });
            When(() => pending <= 0 && sapi.World.BlockAccessor.GetChunkAtBlockPos(unloaded.Fire) != null && EndLoaded(), () => { });
            After(5, () =>
            {
                float got = LitresIn(unloaded), want = (float)((Hours() - 24) / 24 * 40);
                Check(Pit(unloaded) is { Lit: true } u && Math.Abs(got - want) < 1 && u.Burn.Lost == 0,
                    $"SH-0050: loaded again at {Hours():0.0} hours, saved and all, it has caught up: {got:0.00} litres in its barrel ({want:0.0} looked for)");
                float end = LitresIn(far);
                Check(Math.Abs(end - want) < 1 && Pit(far).Burn.Lost == 0, $"SH-0050: the pipe's far end loaded again, that pit has caught up too: {end:0.00} litres");
                To(49);
            });
            After(5, () =>
            {
                Check(LitresIn(caught) == 40, $"SH-0050: done: two full blocks of tar wood gave {LitresIn(caught)} litres, 20 a block");
                Check(LitresIn(unloaded) == 40, $"SH-0050: the pit unloaded meanwhile gave the same, {LitresIn(unloaded)} litres");
                string At(BlockPos p) => sapi.World.BlockAccessor.GetBlock(p).Code.Path;
                Check(!At(caught.Floor).Contains("slab") && At(caught.Vessel).Contains("barrel") && !At(two.Floor).Contains("slab") && !At(two.At.DownCopy()).Contains("slab"),
                    $"SH-0050: the slabs are used up with the pit ({At(caught.Floor)} in its place), the barrel under it is whole ({At(caught.Vessel)})");
                Check(Math.Abs(firstBarrel + LitresIn(pipe) - 60) < 0.011, $"SH-0050: the two barrels under the pipe took {firstBarrel:0.00} and {LitresIn(pipe):0.00} litres: nothing lost in changing them");
                Check(LitresIn(far) == 40, $"SH-0050: the far pit gave {LitresIn(far)}");
                Check(new[] { pipe, bare, far }.All(q => CharcoalOf(q) > 0 && At(q.Floor).StartsWith("tardrain") && q.Pipes.All(p => sapi.World.BlockAccessor.GetBlock(p) is BlockTarPipe)),
                    "SH-0050: drains and pipes are whole after the burn");
                int[] coal = { CharcoalOf(none), CharcoalOf(full), CharcoalOf(stone), CharcoalOf(caught) };
                Check(coal.Take(3).All(n => n >= 6 && n <= 18) && coal[3] >= 8 && coal[3] <= 20,
                    $"SH-0050: and charcoal: {coal[0]}, {coal[1]} and {coal[2]} of 96 tar wood (12 looked for, 6 to 18), {coal[3]} of 64 and 32 firewood");
                // thrice vanilla's reckoning: what a full stack gives on average
                var pitBlock = (BlockCharcoalPit)B("game:charcoalpit");
                double Average(string code)
                {
                    var p = home.AddCopy(0, 8, 0);
                    Put(p.DownCopy(), "game:rock-granite");
                    PutWood(p, code, 32);
                    NatFloat eff = null;
                    int n = pitBlock.GetFirewoodQuantity(sapi.World, p, ref eff);
                    double sum = 0;
                    for (int i = 0; i < 2000; i++) sum += n / 4f * eff.nextFloat(1);
                    Put(p, "game:air");
                    return sum / 2000;
                }
                double tarCoal = Average(Tar), fireCoal = Average(Fire);
                Check(Math.Abs(tarCoal - 4) < 0.15 && Math.Abs(fireCoal - 6) < 0.25, $"SH-0050: a full block gives {tarCoal:0.0} charcoal on average as tar wood, {fireCoal:0.0} as firewood");
                var o = Pit(opened);
                Check(o != null && !o.Burn.Finished(sys.Config), "SH-0050: the opened pit, never covered again, does not come to its end");
                then();
            });

            long tick = 0;
            long since = sapi.World.ElapsedMilliseconds;
            tick = sapi.Event.RegisterGameTickListener(_ =>
            {
                if (steps.Count == 0) { sapi.Event.UnregisterGameTickListener(tick); return; }
                var (ready, act) = steps.Peek();
                if (!ready((int)(sapi.World.ElapsedMilliseconds - since))) return;
                steps.Dequeue();
                try { act(); }
                catch (Exception e)
                {
                    Check(false, "SH-0050: the tar pit's test stopped: " + e);
                    steps.Clear();
                    then();
                }
                since = sapi.World.ElapsedMilliseconds;
            }, 50);
        }

        /// <summary>
        /// The server saved, closed and started again while pits burn. HANSA_SELFTEST_ONLY=tar-restart: tools/run_selftest.sh then
        /// runs the server twice on one save; the first run leaves what it saw in the save for the second.
        /// </summary>
        void TarRestart()
        {
            const string Key = "ships-selftest-tar", Tar = "tarburning:tarwood", Fire = "game:firewood";
            var spawn = sapi.World.DefaultSpawnPosition.AsBlockPos;
            var home = new BlockPos(((spawn.X >> 5) + 4) * 32 + 8, sapi.WorldManager.MapSizeY - 60, ((spawn.Z >> 5) + 4) * 32 + 16);
            TestPit At(int x, string name, bool pipe) => new() { Name = name, At = home.AddCopy(x, 0, 0), Vessel = pipe ? home.AddCopy(x + 4, -2, 0) : home.AddCopy(x + 1, -2, 0) };
            TestPit[] pits = { At(0, "slab", false), At(8, "pipe", true), At(20, "no vessel", false), At(28, "half an hour", false) };
            BlockEntityTarPit Pit(TestPit p) => Be<BlockEntityTarPit>(p.Fire);
            double Now() => sapi.World.Calendar.TotalHours;
            void After(double seconds, Action act) => sapi.Event.RegisterCallback(_ =>
            {
                try { act(); }
                catch (Exception e) { Check(false, "SH-0050: the restart's test stopped: " + e); End(); }
            }, (int)(seconds * 1000));
            void End()
            {
                Log(failures == 0 ? "ALL OK" : $"{failures} FAILED");
                sapi.Event.RegisterCallback(_ => sapi.Server.ShutDown(), 1000);
            }

            int pending = 0;
            for (int cx = (home.X - 8) >> 5; cx <= (home.X + 40) >> 5; cx++)
            {
                pending++;
                sapi.WorldManager.LoadChunkColumnPriority(cx, home.Z >> 5, new ChunkLoadOptions { KeepLoaded = true, OnLoaded = () => pending-- });
            }
            void Loaded(Action act) { if (pending <= 0) act(); else After(0.5, () => Loaded(act)); }

            var saved = sapi.WorldManager.SaveGame.GetData<double[]>(Key);
            if (saved == null) Loaded(() =>
            {
                string[] wood = { Tar, Fire, Tar };
                BuildTarPit("slab", pits[0].At, wood, "game:barrel");
                BuildTarPit("pipe", pits[1].At, wood, "game:barrel", Drain, (2, -1, 0), (3, -1, 0));
                BuildTarPit("no vessel", pits[2].At, wood, null);
                After(5, () =>
                {
                    foreach (var p in pits.Take(3)) Pit(p).IgniteNow();
                    sapi.World.Calendar.Add(0.6f);
                    After(5, () =>
                    {
                        sapi.World.Calendar.Add(36);
                        BuildTarPit("half an hour", pits[3].At, wood, "game:barrel");
                        After(5, () =>
                        {
                            Pit(pits[3]).IgniteNow();
                            After(4, () =>
                            {
                                var b = pits.Select(p => Pit(p).Burn).ToArray();
                                Check(pits.All(p => Pit(p).Lit && !Pit(p).IsOpen) && b[0].Covered > 35 && b[1].Covered > 35 && LitresIn(pits[0]) > 15 && LitresIn(pits[1]) > 15 && b[2].Lost > 15 && b[3].Covered == 0,
                                    $"SH-0050: before the server closes: {b[0].Covered:0.00} hours burned, {LitresIn(pits[0]):0.00} and {LitresIn(pits[1]):0.00} litres in the barrels, {b[2].Lost:0.00} lost with no vessel, one pit lit a moment ago");
                                sapi.WorldManager.SaveGame.StoreData(Key, new double[] { Now(), b[0].Covered, b[1].Covered, b[2].Covered, LitresIn(pits[0]), LitresIn(pits[1]), b[2].Lost });
                                Log("the server closes and starts again");
                                sapi.Event.RegisterCallback(_ => sapi.Server.ShutDown(), 200);
                            });
                        });
                    });
                });
            });
            else Loaded(() => After(5, () =>
            {
                double passed = Now() - saved[0];
                Check(pits.All(p => Pit(p) is { Lit: true, IsOpen: false, HasTar: true }), "SH-0050: started again, all four pits are lit, covered and know their tar");
                var b = pits.Select(p => Pit(p).Burn).ToArray();
                Check(passed is > -0.05 and < 1 && Enumerable.Range(0, 3).All(i => Math.Abs(b[i].Covered - saved[i + 1] - passed) < 0.15),
                    $"SH-0050: the time left is right: {b[0].Covered:0.00}, {b[1].Covered:0.00} and {b[2].Covered:0.00} hours burned, {saved[1]:0.00} before and {Math.Abs(passed):0.00} gone by");
                double ran = 40 / 24.0 * passed;
                Check(Math.Abs(LitresIn(pits[0]) - saved[4] - ran) < 0.3 && Math.Abs(LitresIn(pits[1]) - saved[5] - ran) < 0.3 && Math.Abs(b[2].Lost - saved[6] - ran) < 0.3 &&
                      Math.Abs(b[0].Caught - LitresIn(pits[0])) < 0.011 && Math.Abs(b[1].Caught - LitresIn(pits[1])) < 0.011,
                    $"SH-0050: the tar and the barrels too: {LitresIn(pits[0]):0.00} litres ({saved[4]:0.00} before), through the pipe {LitresIn(pits[1]):0.00} ({saved[5]:0.00}), lost {b[2].Lost:0.00} ({saved[6]:0.00})");
                sapi.World.Calendar.Add(14);
                After(5, () =>
                {
                    int[] coal = pits.Select(CharcoalOf).ToArray();
                    Check(LitresIn(pits[0]) == 40 && LitresIn(pits[1]) == 40 && coal.Take(3).All(n => n >= 8 && n <= 20) && coal[3] == -1,
                        $"SH-0050: they burn out as ever: {LitresIn(pits[0])} and {LitresIn(pits[1])} litres, {string.Join(", ", coal.Take(3))} charcoal; the last pit burns on");
                    sapi.World.Calendar.Add(49); // (its first half hour was over with the last jump, its 48 hours count from there)
                    After(5, () =>
                    {
                        Check(LitresIn(pits[3]) == 40 && CharcoalOf(pits[3]) > 0, $"SH-0050: the pit lit just before the server closed gives its 40 litres too ({LitresIn(pits[3])}) and {CharcoalOf(pits[3])} charcoal");
                        End();
                    });
                });
            }));
        }

        /// <summary>Drain, pipes and vessels by themselves, without a pit: wood at a place, what is under it and where tar comes out.</summary>
        void Ducts(BlockPos at)
        {
            var ba = sapi.World.BlockAccessor;
            var floor = at.DownCopy();
            var tar = sapi.World.GetItem(TarSystem.TarCode);
            TarDrain Look() => new(sapi.World, new[] { at });
            string turned = "", led = "", behind = "";
            foreach (var side in BlockFacing.HORIZONTALS)
            {
                Put(floor, "tarburning:tardrain-" + side.Code);
                Put(floor.AddCopy(side.Opposite), Pipe + "oak");
                behind += Look().Lack == PitLack.Pipe && Joins(floor.AddCopy(side.Opposite)).Joined == 0 ? side.Code[0] : '-';
                turned += BlockTarDrain.WayOutFor(ba, floor, floor.ToVec3d()) == side.Opposite ? side.Code[0] : '-';
                Put(floor.AddCopy(side.Opposite), "game:air");
                Put(floor.AddCopy(side), Pipe + "oak");
                var d = Look();
                led += d.Lack == PitLack.None && d.Places.Count == 1 && d.Places[0].Equals(floor.AddCopy(side, 2).Down()) ? side.Code[0] : '-';
                Put(floor.AddCopy(side), "game:air");
            }
            Check(led == "nesw" && behind == "nesw", $"SH-0050: tar leaves a drain at its one way out ({led}), not into a pipe at its back ({behind})");
            var middle = floor.ToVec3d().Add(0.5, 0, 0.5);
            string away = string.Concat(BlockFacing.HORIZONTALS.Select(f => BlockTarDrain.WayOutFor(ba, floor, middle.AddCopy(f.Normalf.X * 2, 1, f.Normalf.Z * 2)).Code[0]));
            Check(turned == "nesw" && away == "swne", $"SH-0050: set down, a drain turns to a pipe beside it ({turned}), or away from who sets it ({away})");

            // a pipe that goes down and ends there; a jug, a bucket and a pot under it
            Put(floor, "tarburning:tardrain-east");
            var first = floor.AddCopy(1, 0, 0);
            Put(first, Pipe + "oak");
            Put(first.DownCopy(), Pipe + "aged");
            var place = first.DownCopy(2);
            var way = Look();
            Check(way.Places.Count == 1 && way.Places[0].Equals(place) && Faces(Joins(first.DownCopy()).Holes) == "ud", "SH-0050: a pipe that ends downwards pours into what stands below it");
            Put(place.DownCopy(), "game:rock-granite");
            string room = "";
            foreach (var code in new[] { "game:jug-red-fired", "game:woodbucket", "game:claypot-red-fired" })
            {
                Put(place, "game:groundstorage");
                var ground = Be<BlockEntityGroundStorage>(place);
                ground.Inventory[0].Itemstack = new ItemStack(B(code));
                ground.DetermineStorageProperties(ground.Inventory[0]);
                float before = TarVessels.Room(sapi.World, place, tar);
                int into = TarVessels.Pour(sapi.World, place, new ItemStack(tar, 200), 100);
                room += $"{before:0.#}/{into} ";
            }
            Check(room == "3/200 10/200 0/0 ", $"SH-0050: a jug and a bucket on the ground take tar, a cooking pot does not (room in litres/portions taken: {room.Trim()})");
            foreach (var p in new[] { floor, first, first.DownCopy(), place, place.DownCopy() }) Put(p, "game:air");
        }

        /// <summary>What the recipes give for a 3 by 3 grid laid so, whoever crafts (the game's own matching asks for a player).</summary>
        List<string> CraftedFrom(ItemStack[] grid)
        {
            bool Fits(GridRecipe r)
            {
                if (r.ResolvedIngredients == null) return false;
                if (r.Shapeless)
                {
                    var left = grid.Where(s => s != null).ToList();
                    return r.ResolvedIngredients.Where(i => i != null).All(i => left.FindIndex(s => i.SatisfiesAsIngredient(s, true)) is >= 0 and var at && left.Remove(left[at])) && left.Count == 0;
                }
                for (int dx = 0; dx <= 3 - r.Width; dx++)
                    for (int dy = 0; dy <= 3 - r.Height; dy++)
                        if (Enumerable.Range(0, 9).All(c =>
                        {
                            int x = c % 3 - dx, y = c / 3 - dy;
                            var want = x >= 0 && y >= 0 && x < r.Width && y < r.Height ? r.ResolvedIngredients[y * r.Width + x] : null;
                            return want == null ? grid[c] == null : grid[c] != null && want.SatisfiesAsIngredient(grid[c], true);
                        })) return true;
                return false;
            }
            return sapi.World.GridRecipes.Where(Fits).Select(r => $"{r.Output.Quantity} {r.Output.Code}").Distinct().ToList();
        }

        /// <summary>The game's tar shown, the recipes there, and tarred oakum made in a barrel.</summary>
        void TarAssets()
        {
            var tar = sapi.World.GetItem(TarSystem.TarCode);
            Check(tar != null && tar.Attributes["handbook"]["exclude"].AsBool() == false && sapi.World.GetItem(new AssetLocation("tarburning", "tarportion")) == null,
                "SH-0050: the tar is the game's own, in the handbook");
            string liquid = BlockLiquidContainerBase.GetContainableProps(new ItemStack(tar))?.Texture?.Base?.ToString();
            Check(liquid == "tarburning:block/liquid/tar" && sapi.Assets.Exists(new AssetLocation("tarburning", "textures/block/liquid/tar.png")), $"SH-0050: and dark in a vessel ({liquid})");
            var woods = sapi.World.Blocks.Where(b => b?.Code?.Domain == "game" && b.Code.Path.StartsWith("log-placed-") && b.Variant["rotation"] == "ud").Select(b => b.Variant["wood"]).ToList();
            var grid = sapi.World.GridRecipes.Where(r => r.Output?.Code?.Domain == "tarburning").Select(r => r.Output.Code.Path).Distinct().OrderBy(s => s).ToList();
            Check(grid.Count == woods.Count + 1 && grid.Contains("tarwood") && woods.All(w => grid.Contains("tarpipe-" + w)), $"SH-0050: recipes for the tar wood and a pipe of every log ({string.Join(", ", grid)})");
            // what comes out of a crafting grid laid so: exactly one thing each, as an axe and a log are the game's firewood too
            ItemStack axe = new(sapi.World.GetItem(new AssetLocation("game:axe-felling-copper"))), hammer = new(sapi.World.GetItem(new AssetLocation("game:hammer-copper")));
            ItemStack Log(string wood) => new(B($"game:log-placed-{wood}-ud"));
            var bare = new ItemStack(B("game:debarkedlog-pine-ud"));
            void Makes(string what, string wanted, params ItemStack[] grid9)
            {
                var got = CraftedFrom(grid9);
                Check(string.Join(" ", got) == wanted, $"SH-0050: {what} makes {(wanted == "" ? "nothing" : wanted)} ({string.Join(", ", got)})");
            }
            foreach (var wood in woods) Makes($"{wood} log, axe, {wood} log in a row", $"2 tarburning:tarpipe-{wood}", Log(wood), axe, Log(wood), null, null, null, null, null, null);
            Makes("an axe above a pine log", "4 game:firewood", axe, null, null, Log("pine"), null, null, null, null, null);
            Makes("a pine log beside an axe", "", Log("pine"), axe, null, null, null, null, null, null, null);
            Makes("axe, hammer and pine log", "1 game:debarkedlog-pine-ud", axe, hammer, Log("pine"), null, null, null, null, null, null);
            Makes("an axe above a debarked pine log", "4 tarburning:tarwood", axe, null, null, bare, null, null, null, null, null);
            var own = sapi.World.Blocks.Where(b => b?.Code?.Domain == "tarburning").ToList();
            Check(string.Join(" ", own.Select(b => b.FirstCodePart()).Distinct().OrderBy(s => s)) == "tardrain tarpipe" && own.All(b => b is BlockTarDrain or BlockTarPipe && b.CombustibleProps == null && b.SideSolid.All) &&
                  B("game:charcoalpit").EntityClass == "TarPit", "SH-0050: two new blocks, a drain and a pipe, solid on all sides, that do not burn; the pit itself is the game's charcoal pit");
            var formed = sapi.GetClayformingRecipes().Where(r => r.Output.ResolvedItemstack?.Block is BlockTarDrain).ToList();
            var clays = sapi.World.Items.Where(i => i?.Code?.Domain == "game" && i.FirstCodePart() == "clay").ToList();
            Check(clays.Count >= 3 && clays.All(c => formed.Any(r => r.Ingredient.SatisfiesAsIngredient(new ItemStack(c), false))), $"SH-0050: the drain is formed from any clay ({string.Join(", ", clays.Select(c => c.Code.Path))})");
            int clay = (int)Math.Ceiling(formed[0].Voxels.Cast<bool>().Count(v => v) / 25f);
            Check(clay is > 60 and <= 75, $"SH-0050: it costs about what the game's clay oven does, 70 ({clay} clay)");
            var resin = sapi.World.GridRecipes.Where(r => r.Output?.Code?.Domain is "ships" or "tarburning").SelectMany(r => r.ResolvedIngredients).Any(i => i?.Code?.Path == "resin");
            Check(!resin, "SH-0050: no recipe of Ships takes resin");

            ItemSlot Slot(string code, int n) => new DummySlot(n == 0 ? null : new ItemStack(sapi.World.GetItem(new AssetLocation(code)), n));
            var recipe = sapi.GetBarrelRecipes().FirstOrDefault(r => r.Code == "tarredoakum");
            var slots = new[] { Slot("game:flaxfibers", 32), Slot("game:tarportion", 5000) };
            bool early = recipe?.TryCraftNow(sapi, 1, slots) == true, made = recipe?.TryCraftNow(sapi, 7, slots) == true;
            Check(!early && made && slots[0].Itemstack.Collectible.Code.ToString() == "ships:tarredoakum" && slots[0].StackSize == 32 && slots[1].StackSize == 4200,
                $"SH-0050: 32 flax fibres sealed with 50 litres of tar make {slots[0].StackSize} {slots[0].Itemstack?.Collectible.Code} and leave {slots[1].StackSize / 100f} litres");
        }
    }
}
