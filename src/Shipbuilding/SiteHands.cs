using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>The player's hands at a site: the right button tells the server where it was pressed, and goes on telling it while it is held (SiteWork takes it from there).</summary>
    public class SiteHands
    {
        const float Every = 0.25f;

        readonly ICoreClientAPI capi;
        float held = -1, next;

        public SiteHands(ICoreClientAPI capi)
        {
            this.capi = capi;
            capi.Input.InWorldAction += OnAction;
            capi.Event.RegisterGameTickListener(OnTick, 50);
        }

        EntitySelection Aim => capi.World.Player?.CurrentEntitySelection is { Entity: EntityShipSite } s ? s : null;

        void OnAction(EnumEntityAction action, bool on, ref EnumHandling handled)
        {
            if (!on || Aim == null || action is not (EnumEntityAction.InWorldRightMouseDown or EnumEntityAction.InWorldLeftMouseDown)) return;
            handled = EnumHandling.PreventDefault;
            if (action == EnumEntityAction.InWorldLeftMouseDown || held >= 0) return;
            held = next = 0;
            Tell();
            next = Every;
        }

        /// <summary>
        /// A right-click on a ship being fitted out, with something in hand that her step still needs: it goes into her (with Ctrl the click is
        /// left to what else is aboard). False: it was no such click.
        /// </summary>
        public bool PutAboard(EntityPlayer by)
        {
            if (capi.World.Player.CurrentEntitySelection is not { Entity: EntityShip { Outfit: { } outfit, Launching: null } ship } aim) return false;
            var keys = by.MountedOn is ShipSeat seat ? seat.Controls : by.Controls;
            if (keys.CtrlKey || !outfit.Needs(capi.World.Player.InventoryManager.ActiveHotbarSlot?.Itemstack)) return false;
            var at = ship.WorldToLocal(ship.Pos.X + aim.HitPosition.X, ship.Pos.Y + aim.HitPosition.Y, ship.Pos.Z + aim.HitPosition.Z);
            capi.Network.GetChannel(Shipyard.Channel).SendPacket(new SiteUsePacket { Site = ship.EntityId, X = (float)at.X, Y = (float)at.Y, Z = (float)at.Z, Shift = keys.ShiftKey || keys.Sneak });
            by.AnimManager.StartAnimation("placeblock");
            return true;
        }

        void OnTick(float dt)
        {
            if (held < 0) return;
            if (!capi.Input.InWorldMouseButton.Right || Aim == null) { held = -1; return; }
            held += dt;
            if (held < next) return;
            next += Every;
            Tell();
        }

        void Tell()
        {
            var aim = Aim;
            var site = (EntityShipSite)aim.Entity;
            if (site.Plan == null) return;
            var at = site.Frame.ToLocal(site.Pos.X + aim.HitPosition.X, site.Pos.Y + aim.HitPosition.Y, site.Pos.Z + aim.HitPosition.Z);
            capi.Network.GetChannel(Shipyard.Channel).SendPacket(new SiteUsePacket
            {
                Site = site.EntityId, X = (float)at.X, Y = (float)at.Y, Z = (float)at.Z, Timber = aim.SelectionBoxIndex, Held = held,
                Shift = capi.World.Player.Entity.Controls.ShiftKey
            });
            if (held == 0) capi.World.Player.Entity.AnimManager.StartAnimation("placeblock");
            else if (site.Progress.Now.Surface != null) capi.World.Player.Entity.AnimManager.StartAnimation(SiteTar.Holds(capi.World.Player.InventoryManager.ActiveHotbarSlot?.Itemstack) ? "interactstatic" : "placeblock");
        }
    }
}