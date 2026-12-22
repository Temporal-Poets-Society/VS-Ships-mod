using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace TarBurning
{
    /// <summary>What a pit still lacks for its tar to be caught.</summary>
    public enum PitLack
    {
        None,
        /// <summary>Neither a slab nor a drain under its lowest wood.</summary>
        Floor,
        /// <summary>A drain, but no pipe leads from its way out to an open end with nothing solid before it.</summary>
        Pipe,
        /// <summary>Nothing that can take tar stands where it comes out.</summary>
        Vessel,
        /// <summary>What stands there is full, or holds something else.</summary>
        Room
    }

    /// <summary>
    /// The way out of a pit. Tar gathers at its lowest wood and leaves through the floor right under that: through a plank slab
    /// (its solid side up) straight into what stands below it, or through a clay drain into pipes, to their open ends. Tar runs
    /// out of an end into what stands before it, one lower; of an end that points down into what stands below.
    /// </summary>
    public class TarDrain
    {
        const int MaxPipes = 256;

        /// <summary>The slabs the wood lies on: part of the pit, and used up with it.</summary>
        public readonly List<BlockPos> Slabs = new();
        /// <summary>Where a vessel catches the tar: under the slabs, then at the pipes' ends, nearest first.</summary>
        public readonly List<BlockPos> Places = new();
        /// <summary>False: part of the way is in a chunk that is not loaded, so not known now.</summary>
        public bool Known { get; private set; } = true;
        bool drain;

        /// <summary>What is missing, but for the vessel.</summary>
        public PitLack Lack => Slabs.Count == 0 && !drain ? PitLack.Floor : Places.Count == 0 ? PitLack.Pipe : PitLack.None;

        /// <summary>The game's plank slab lying in the upper half of its space.</summary>
        static bool IsSlabFloor(Block block) => block.Code?.Domain == "game" && block.FirstCodePart() == "plankslab" && block.Variant["rot"] == "up";

        /// <param name="wood">The pit's stacks.</param>
        public TarDrain(IWorldAccessor world, IReadOnlyCollection<BlockPos> wood)
        {
            if (wood.Count == 0) return;
            var ba = world.BlockAccessor;
            bool Loaded(BlockPos p) => ba.GetChunkAtBlockPos(p) != null || (Known = false);

            int lowest = wood.Min(p => p.Y);
            var seen = new HashSet<BlockPos>();
            var next = new Queue<BlockPos>();
            foreach (var p in wood.Where(p => p.Y == lowest))
            {
                var floor = p.DownCopy();
                if (!Loaded(floor) || !Loaded(floor.DownCopy())) return;
                var block = ba.GetBlock(floor);
                if (IsSlabFloor(block))
                {
                    Slabs.Add(floor);
                    Places.Add(floor.DownCopy());
                }
                else if (block is BlockTarDrain clay)
                {
                    drain = true;
                    var pipe = floor.AddCopy(clay.WayOut);
                    if (!Loaded(pipe)) return;
                    if (ba.GetBlock(pipe) is BlockTarPipe && seen.Add(pipe)) next.Enqueue(pipe);
                }
            }
            while (next.Count > 0)
            {
                var at = next.Dequeue();
                if (!BlockFacing.ALLFACES.All(f => Loaded(at.AddCopy(f)))) return;
                foreach (var face in BlockFacing.ALLFACES)
                {
                    var n = at.AddCopy(face);
                    if (face != BlockFacing.UP && seen.Count < MaxPipes && ba.GetBlock(n) is BlockTarPipe && seen.Add(n)) next.Enqueue(n);
                }
                if (PipeJoins.At(ba, at).OpenEnd is not { } end) continue;
                var before = at.AddCopy(end);
                if (end.IsHorizontal)
                {
                    if (ba.GetBlock(before).SideSolid[end.Opposite.Index]) continue;
                    before.Down();
                    if (!Loaded(before)) return;
                }
                Places.Add(before);
            }
        }
    }
}
