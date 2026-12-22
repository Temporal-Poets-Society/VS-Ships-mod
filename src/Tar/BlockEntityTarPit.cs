using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Vintagestory.API.Common;
using Vintagestory.API.Config;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.GameContent;

namespace TarBurning
{
    /// <summary>
    /// What stands behind the game's own charcoal pit block (patches/charcoalpit.json), in place of vanilla's
    /// BlockEntityCharcoalPit. Without tar wood in the pile when it is lit it does nothing of its own: vanilla's pit. With tar
    /// wood vanilla still does the half hour to cover it, the gaps and the fire at them, the smoke and the charcoal; this keeps
    /// the time (<see cref="TarBurn"/>: the pit is done when it has burned long enough under cover, not 18 hours after the last
    /// gap), lets the tar out (<see cref="TarDrain"/>) and takes the slab the wood lies on for a floor, not a gap. It does
    /// nothing while any of the pit or its pipe is in a chunk that is not loaded, and catches up on those hours after.
    /// </summary>
    public class BlockEntityTarPit : BlockEntityCharcoalPit
    {
        /// <summary>There is tar wood in it; settled once the pit has been covered.</summary>
        public bool HasTar { get; private set; }
        public TarBurn Burn { get; private set; } = new();
        /// <summary>When the tar was last reckoned.</summary>
        double lastHours;
        /// <summary>For who looks at the pit (found by the server): the litres still in its wood, room for them where
        /// they come out, and what is missing.</summary>
        public float Litres { get; private set; }
        public float Room { get; private set; }
        public PitLack Lack { get; private set; }
        /// <summary>The last tar that ran was lost: black smoke over the pit.</summary>
        public bool Losing { get; private set; }

        /// <summary>Where tar ran out in the last tick: the client shows it there.</summary>
        List<BlockPos> running = new();
        /// <summary>The way out as last looked at (server).</summary>
        TarDrain drain;

        public bool IsOpen => state == EnumCharcoalPitState.Unsealed;
        TarConfig Cfg => TarSystem.Of(Api).Config;

        /// <summary>Every three seconds on the server (vanilla's tick).</summary>
        protected override void OnServerTick(float dt)
        {
            bool burning = Lit && state != EnumCharcoalPitState.Warmup;
            if (burning && !HasTar) { base.OnServerTick(dt); return; }

            float blocks = 0;
            var wood = new List<BlockPos>();
            bool known = WalkPit(p =>
                {
                    if (!p.Equals(Pos)) wood.Add(p.Copy());
                    blocks += TarWood.FullBlocks(Api.World, p);
                }, defaultCheckAction);
            drain = new TarDrain(Api.World, wood);
            known &= drain.Known;
            double now = Api.World.Calendar.TotalHours;

            if (!burning)
            {
                lastHours = now;
                if (known)
                {
                    bool had = HasTar;
                    HasTar = blocks > 0;
                    if (Show(blocks) || had != HasTar) MarkDirty();
                }
                base.OnServerTick(dt);
                return;
            }
            if (!known) return;

            Burn.Advance(now - lastHours, state == EnumCharcoalPitState.Sealed, blocks, Cfg);
            lastHours = now;
            LetOut(blocks);
            Show(blocks);
            // vanilla ends the pit at the first tick without a gap after this time
            finishedAfterTotalHours = Burn.Finished(Cfg) ? now : double.MaxValue;
            var world = Api.World;
            base.OnServerTick(dt);
            if (world.BlockAccessor.GetBlockEntity(Pos) == this) { MarkDirty(); return; }
            if (!Burn.Finished(Cfg)) return;
            foreach (var slab in drain.Slabs)
            {
                world.BlockAccessor.SetBlock(0, slab);
                world.BlockAccessor.TriggerNeighbourBlockUpdate(slab);
            }
        }

        /// <summary>
        /// The gaps in the cover, as vanilla finds them (what burns or is not solid beside the wood; the gap and the wood at it),
        /// but that the slabs of the pit's own floor are none. Null: part of the pit is not loaded.
        /// </summary>
        protected override HashSet<BlockPos> FindHolesInPit()
        {
            if (!HasTar || drain == null || drain.Slabs.Count == 0) return base.FindHolesInPit();
            var holes = new HashSet<BlockPos>();
            bool loaded = WalkPit(null, (at, beside, face, chunk) =>
            {
                if (BlockFirepit.IsFirewoodPile(Api.World, beside)) return true;
                var block = Api.World.BlockAccessor.GetBlock(beside);
                if (block.Id == charcoalPitId)
                {
                    // (wood beside the fire burns where the fire lies open)
                    if (holes.Contains(beside)) holes.Add(at.Copy());
                }
                else if (drain.Slabs.Contains(beside)) return false;
                else if (IsCombustible(beside))
                {
                    holes.Add(beside.Copy());
                    holes.Add(at.Copy());
                }
                else if (block.GetLiquidBarrierHeightOnSide(face.Opposite, beside) != 1) holes.Add(at.Copy());
                return false;
            });
            return loaded ? holes : null;
        }

        bool Show(float blocks)
        {
            var tar = Api.World.GetItem(TarSystem.TarCode);
            float litres = blocks * Cfg.LitresPerFullBlock * (float)Burn.InWood;
            float room = blocks > 0 ? drain.Places.Sum(p => TarVessels.Room(Api.World, p, tar)) : 0;
            var lack = drain.Lack != PitLack.None ? drain.Lack : room > 0 ? PitLack.None
                : drain.Places.Any(p => TarVessels.Stands(Api.World, p)) ? PitLack.Room : PitLack.Vessel;
            bool changed = Math.Abs(litres - Litres) > 0.005f || Math.Abs(room - Room) > 0.005f || lack != Lack;
            Litres = litres;
            Room = room;
            Lack = lack;
            return changed;
        }

        /// <summary>The tar that has run, into what stands where it comes out, one after the other; what none takes waits a little, then is lost.</summary>
        void LetOut(float blocks)
        {
            var tar = Api.World.GetItem(TarSystem.TarCode);
            if (tar == null) return;
            float perLitre = BlockLiquidContainerBase.GetContainableProps(tar)?.ItemsPerLitre ?? 100;
            int left = Burn.TakePortions(perLitre);
            running = new();
            if (left <= 0)
            {
                if (IsOpen) Losing = false;
                return;
            }
            foreach (var pos in drain.Places)
            {
                if (left <= 0) break;
                int into = TarVessels.Pour(Api.World, pos, new ItemStack(tar, left), perLitre);
                left -= into;
                Burn.Caught += into / perLitre;
                if (into > 0) running.Add(pos);
            }
            Losing = Burn.NoRoom(left, perLitre, blocks, Cfg) > 0;
            if (Losing) running = drain.Places.ToList();
        }

        /// <summary>A thin stream (client) out of the mouth of the pipe whose open end this place lies before, or from the slab or the pipe over it.</summary>
        void Stream(BlockPos place)
        {
            var above = place.UpCopy();
            var from = above.ToVec3d().Add(0.5, 0.48, 0.5);
            var speed = new Vec3f();
            var ba = Api.World.BlockAccessor;
            if (ba.GetBlock(above) is BlockTarPipe) from.Y = above.Y - 0.03;
            else
                foreach (var f in BlockFacing.HORIZONTALS)
                {
                    var pipe = above.AddCopy(f);
                    if (ba.GetBlock(pipe) is not BlockTarPipe || PipeJoins.At(ba, pipe).OpenEnd != f.Opposite) continue;
                    from.Add(f.Normalf.X * 0.48, -0.12, f.Normalf.Z * 0.48);
                    speed.Set(-f.Normalf.X, 0, -f.Normalf.Z);
                    break;
                }
            from.Add(-0.04, 0, -0.04);
            Api.World.SpawnParticles(new SimpleParticleProperties(6, 8, TarColor(255), from, from.AddCopy(0.08, 0.1, 0.08), speed, speed * 1.2f, 0.4f, 1, 0.5f, 0.8f, EnumParticleModel.Cube)
                { WithTerrainCollision = false }); // (into the vessel, not onto its box)
        }

        static int TarColor(int alpha) => ColorUtil.ToRgba(alpha, 26, 18, 12);

        /// <summary>Black smoke among vanilla's over a pit whose tar is being lost: its barrels may be out of sight under it.</summary>
        protected override void OnClientTick(float dt)
        {
            base.OnClientTick(dt);
            foreach (var place in running) Stream(place);
            if (!Losing || state != EnumCharcoalPitState.Sealed) return;
            foreach (var (column, top) in smokeLocations)
            {
                if (Api.World.Rand.NextDouble() > 0.3) continue;
                var from = new Vec3d(column.X + 0.2, top + 2, column.Z + 0.2);
                Api.World.SpawnParticles(new SimpleParticleProperties(1, 2, TarColor(200), from, from.AddCopy(0.6, 0.1, 0.6),
                    new Vec3f(-0.1f, 0.4f, -0.1f), new Vec3f(0.1f, 0.8f, 0.1f), 4, -0.02f, 0.5f, 1.2f, EnumParticleModel.Quad) { WithTerrainCollision = false });
            }
        }

        public override void GetBlockInfo(IPlayer forPlayer, StringBuilder dsc)
        {
            base.GetBlockInfo(forPlayer, dsc);
            if (!HasTar) return;
            dsc.AppendLine(Lang.Get("tarburning:pit-holds", Litres.ToString("0.#")));
            if (Litres > 0.05f)
                dsc.AppendLine(Lack != PitLack.None ? Lang.Get("tarburning:pit-no-" + Lack.ToString().ToLowerInvariant())
                    : Lang.Get(Room < Litres - 0.05f ? "tarburning:pit-little-room" : "tarburning:pit-room", Room.ToString("0.#")));
            if (Burn.Caught + Burn.Lost > 0)
                dsc.AppendLine(Lang.Get("tarburning:ran", Burn.Caught.ToString("0.#"), Burn.Lost.ToString("0.#")));
        }

        public override void ToTreeAttributes(ITreeAttribute tree)
        {
            base.ToTreeAttributes(tree);
            if (!HasTar) return;
            var t = tree.GetOrAddTreeAttribute("tar");
            t.SetDouble("covered", Burn.Covered);
            t.SetDouble("inWood", Burn.InWood);
            t.SetDouble("pending", Burn.Pending);
            t.SetDouble("caught", Burn.Caught);
            t.SetDouble("lost", Burn.Lost);
            t.SetDouble("lastHours", lastHours);
            t.SetFloat("litres", Litres);
            t.SetFloat("room", Room);
            t.SetInt("lack", (int)Lack);
            t.SetBool("losing", Losing);
            t["running"] = new IntArrayAttribute(running.SelectMany(p => new[] { p.X, p.Y, p.Z }).ToArray());
        }

        public override void FromTreeAttributes(ITreeAttribute tree, IWorldAccessor worldForResolving)
        {
            base.FromTreeAttributes(tree, worldForResolving);
            var t = tree.GetTreeAttribute("tar");
            HasTar = t != null;
            if (t == null) return;
            Burn = new TarBurn
            {
                Covered = t.GetDouble("covered"),
                InWood = t.GetDouble("inWood", 1),
                Pending = t.GetDouble("pending"),
                Caught = t.GetDouble("caught"),
                Lost = t.GetDouble("lost")
            };
            lastHours = t.GetDouble("lastHours");
            Litres = t.GetFloat("litres");
            Room = t.GetFloat("room");
            Lack = (PitLack)t.GetInt("lack");
            Losing = t.GetBool("losing");
            int[] at = (t["running"] as IntArrayAttribute)?.value ?? Array.Empty<int>();
            running = Enumerable.Range(0, at.Length / 3).Select(i => new BlockPos(at[i * 3], at[i * 3 + 1], at[i * 3 + 2], Pos.dimension)).ToList();
        }
    }
}
