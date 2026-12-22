using System.Text;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Config;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>The pegs and line of a ship's slip: in hand they show where she would stand (SlipOutline); right-click at the water's edge, facing the water, begins her site.</summary>
    public class ItemSlip : Item
    {
        public string ShipCode => Attributes["ship"].AsString();

        public SitePlan Plan => api.ModLoader.GetModSystem<Shipyard>().Plans.Get(ShipCode);

        public SiteGround GroundAt(EntityAgent by, BlockSelection at)
        {
            if (Plan == null || at?.Position == null) return null;
            var look = by.Pos.GetViewVector();
            return SiteGround.At(api.World, Plan, at.Position, look.X, look.Z);
        }

        public override void OnHeldInteractStart(ItemSlot slot, EntityAgent byEntity, BlockSelection blockSel, EntitySelection entitySel, bool firstEvent, ref EnumHandHandling handling)
        {
            if (!firstEvent || blockSel == null) return;
            handling = EnumHandHandling.PreventDefault;
            if (api.Side != EnumAppSide.Server || (byEntity as EntityPlayer)?.Player is not IServerPlayer player) return;
            string error = Lay(slot, byEntity, blockSel, player);
            if (error != null) player.SendIngameError("ships-slip", Lang.GetL(player.LanguageCode, error, SiteGround.Depth(Plan)));
        }

        string Lay(ItemSlot slot, EntityAgent by, BlockSelection at, IServerPlayer player)
        {
            var ground = GroundAt(by, at);
            if (ground == null) return "ships:no-such-ship";
            if (ground.Error != null) return ground.Error;
            var yard = api.ModLoader.GetModSystem<Shipyard>();
            foreach (var p in ground.Outline())
                if (!api.World.Claims.TryAccess(player, p, EnumBlockAccessFlags.BuildOrBreak)) return "ships:slip-claimed";
            yard.Begin(ground);
            api.World.Logger.Audit("[ships] {0} laid the slip of a {1} at {2}", player.PlayerName, ShipCode, at.Position);
            if (player.WorldData.CurrentGameMode != EnumGameMode.Creative) { slot.TakeOut(1); slot.MarkDirty(); }
            return null;
        }

        public override void GetHeldItemInfo(ItemSlot inSlot, StringBuilder dsc, IWorldAccessor world, bool withDebugInfo)
        {
            base.GetHeldItemInfo(inSlot, dsc, world, withDebugInfo);
            if (Plan is SitePlan p) dsc.AppendLine(Lang.Get("ships:slip-help", p.InlandX - p.ShoreX, 2 * p.HalfWidth, SiteGround.Depth(p)));
        }

        public override WorldInteraction[] GetHeldInteractionHelp(ItemSlot inSlot) =>
            new[] { new WorldInteraction { ActionLangCode = "ships:slip-help-lay", MouseButton = EnumMouseButton.Right } };
    }
}