using System.Collections.Concurrent;
using System.Linq;
using System.Text;
using Vintagestory.API.Client;
using Vintagestory.API.Client.Tesselation;
using Vintagestory.API.Common;
using Vintagestory.API.Config;
using Vintagestory.API.MathTools;

namespace TarBurning
{
    /// <summary>On the game's charcoal pit block: one with tar wood in it is a "Tar pit" to who looks at it.</summary>
    public class BehaviorTarPitName : BlockBehavior
    {
        public BehaviorTarPitName(Block block) : base(block) { }

        public override void GetPlacedBlockName(StringBuilder sb, IWorldAccessor world, BlockPos pos)
        {
            if (world.BlockAccessor.GetBlockEntity(pos) is BlockEntityTarPit { HasTar: true }) sb.Clear().Append(Lang.Get("tarburning:pit-name"));
        }
    }

    /// <summary>
    /// The pipe pit's drain: a block of clay with slots in its top and one way out, at its side "side". Solid on every side and
    /// no fuel, so the pit's wood can stand on it and the pit is closed there without any exception.
    /// </summary>
    public class BlockTarDrain : Block
    {
        public BlockFacing WayOut { get; private set; }

        public override void OnLoaded(ICoreAPI api)
        {
            base.OnLoaded(api);
            WayOut = BlockFacing.FromCode(Variant["side"]);
        }

        /// <summary>Where a drain set here turns its way out: to a pipe that already lies beside it, else away from who sets it.</summary>
        public static BlockFacing WayOutFor(IBlockAccessor ba, BlockPos pos, Vec3d from) =>
            BlockFacing.HORIZONTALS.FirstOrDefault(f => ba.GetBlock(pos.AddCopy(f)) is BlockTarPipe)
            ?? BlockFacing.FromVector(pos.X + 0.5 - from.X, 0, pos.Z + 0.5 - from.Z);

        public override bool TryPlaceBlock(IWorldAccessor world, IPlayer byPlayer, ItemStack itemstack, BlockSelection blockSel, ref string failureCode)
        {
            var side = WayOutFor(world.BlockAccessor, blockSel.Position, byPlayer.Entity.Pos.XYZ);
            var block = world.GetBlock(CodeWithVariant("side", side.Code)) ?? this;
            return block.CanPlaceBlock(world, byPlayer, blockSel, ref failureCode) && block.DoPlaceBlock(world, byPlayer, blockSel, itemstack);
        }

        public override ItemStack OnPickBlock(IWorldAccessor world, BlockPos pos) => new(world.GetBlock(CodeWithVariant("side", "north")) ?? this);
    }

    /// <summary>
    /// What a pipe joins, and so where its holes are: to the pipes around it, and to a drain whose way out is towards it. Tar
    /// runs sideways and down through it, never up. Faces are bits (<see cref="BlockFacing.Flag"/>).
    /// </summary>
    public readonly record struct PipeJoins(int Joined)
    {
        /// <param name="beside">The block at a side of the pipe.</param>
        public static PipeJoins Of(System.Func<BlockFacing, Block> beside) => new(BlockFacing.ALLFACES
            .Where(f => beside(f) is { } b && (b is BlockTarPipe || b is BlockTarDrain drain && drain.WayOut == f.Opposite)).Sum(f => f.Flag));

        public static PipeJoins At(IBlockAccessor ba, BlockPos pos) => Of(f => ba.GetBlock(pos.AddCopy(f)));

        /// <summary>Joined at one place only, its other end is open and tar pours out there; null: no such end (or it points up).</summary>
        public BlockFacing OpenEnd
        {
            get
            {
                int joined = Joined;
                var only = BlockFacing.ALLFACES.FirstOrDefault(f => f.Flag == joined);
                return only == null || only == BlockFacing.DOWN ? null : only.Opposite;
            }
        }

        /// <summary>The sides with a hole in them. A pipe that joins nothing is bored north to south.</summary>
        public int Holes => Joined == 0 ? BlockFacing.NORTH.Flag | BlockFacing.SOUTH.Flag : Joined | (OpenEnd?.Flag ?? 0);

        /// <summary>The parts of the shape for a pipe with these holes: a holed or a whole side each way, its bark along the bore.</summary>
        public static string[] Parts(int holes)
        {
            bool eastWest = (holes & (BlockFacing.EAST.Flag | BlockFacing.WEST.Flag)) != 0;
            bool level = (holes & ~(BlockFacing.UP.Flag | BlockFacing.DOWN.Flag)) != 0;
            return BlockFacing.ALLFACES.Select(f => (holes & f.Flag) != 0 ? "hole-" + f.Code : "bark-" + f.Code + ((f.IsVertical ? eastWest : level) ? "-h" : "-v"))
                .Select(s => s + "/*").Append("tar").ToArray();
        }
    }

    /// <summary>
    /// A whole log, bored through. One block for each wood: it takes the holes it shows from the blocks around it when it is
    /// drawn, and nothing about them is kept. It is wood, but has no combustibleProps on purpose: vanilla's charcoal pit counts
    /// anything that burns beside its wood as a gap, and sets fire to it, and this pipe starts right at the pit's wall. All
    /// that it loses by it is that it is no fuel.
    /// </summary>
    public class BlockTarPipe : Block
    {
        ICoreClientAPI capi;
        Shape shape;
        readonly ConcurrentDictionary<int, MeshData> meshes = new();

        public override void OnLoaded(ICoreAPI api)
        {
            base.OnLoaded(api);
            capi = api as ICoreClientAPI;
            if (capi != null) shape = Vintagestory.API.Common.Shape.TryGet(capi, Shape.Base.CopyWithPathPrefixAndAppendixOnce("shapes/", ".json"));
        }

        // (called off the main thread, as for vanilla's fences; a block changed beside it has it drawn again)
        public override void OnJsonTesselation(ref MeshData sourceMesh, ref int[] lightRgbsByCorner, BlockPos pos, Block[] chunkExtBlocks, int extIndex3d)
        {
            if (shape == null) return;
            int holes = PipeJoins.Of(f => chunkExtBlocks[extIndex3d + TileSideEnum.MoveIndex[f.Index]]).Holes;
            sourceMesh = meshes.GetOrAdd(holes, h =>
            {
                capi.Tesselator.TesselateShape(this, shape, out var mesh, null, null, PipeJoins.Parts(h));
                return mesh;
            });
        }
    }
}
