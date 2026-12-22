using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>With a slip's pegs in hand, the outline of the ground she would stand on and the water she would go into: green, or red with the blocks in the way.</summary>
    public class SlipOutline
    {
        const int Slot = 7391;
        static readonly int Good = ColorUtil.ToRgba(110, 60, 200, 60), Wrong = ColorUtil.ToRgba(110, 50, 50, 220), Block = ColorUtil.ToRgba(170, 30, 30, 255);

        readonly ICoreClientAPI capi;
        (BlockPos At, int Turn) shown;

        public SlipOutline(ICoreClientAPI capi)
        {
            this.capi = capi;
            capi.Event.RegisterGameTickListener(OnTick, 100);
        }

        void OnTick(float dt)
        {
            var player = capi.World.Player;
            var at = player?.CurrentBlockSelection;
            if (player?.InventoryManager?.ActiveHotbarSlot?.Itemstack?.Item is not ItemSlip pegs || at?.Position == null) { Clear(); return; }
            var look = player.Entity.Pos.GetViewVector();
            var now = (at.Position, SiteFrame.TurnToward(-look.X, -look.Z));
            if (shown.At != null && now.Position.Equals(shown.At) && now.Item2 == shown.Turn) return;
            if (pegs.GroundAt(player.Entity, at) is not SiteGround ground) { Clear(); return; }
            shown = (at.Position.Copy(), now.Item2);
            var blocks = ground.Outline().ToList();
            var colours = Enumerable.Repeat(ground.Error == null ? Good : Wrong, blocks.Count).ToList();
            foreach (var b in ground.Bad.Take(400)) { blocks.Add(b); colours.Add(Block); }
            capi.World.HighlightBlocks(player, Slot, blocks, colours);
        }

        void Clear()
        {
            if (shown.At == null) return;
            shown = default;
            capi.World.HighlightBlocks(capi.World.Player, Slot, new List<BlockPos>());
        }
    }
}