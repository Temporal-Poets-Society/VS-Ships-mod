using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.Config;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// (SH-0058, security review 21 December 2026) What a player has open aboard her stays theirs only while they may use
    /// it. Her storages and her hearth answer a dialog's packets only from someone alive, of her crew (MayUse), in her
    /// dimension and near her; anyone else's dialog is closed. Taken off her crew list, a player's dialogs close and they
    /// are put off her helm at once; every second the same is checked for everyone (a dialog left open from far away, a
    /// helm kept some other way). Vanilla's containers check claims on every packet the same way.
    /// </summary>
    public partial class EntityShip
    {
        /// <summary>Why this player may not go on using her storage or hearth (a short reason for the log), or null.</summary>
        public string OpenAccessProblem(IServerPlayer player)
        {
            var ep = player?.Entity;
            if (ep == null || !ep.Alive) return "not alive";
            if (!MayUse(player)) return "not of her crew";
            if (ep.Pos.Dimension != Pos.Dimension) return "in another dimension";
            if (Def != null && ep.Pos.SquareDistanceTo(Pos.X, Pos.Y, Pos.Z) > Math.Pow(Def.Length / 2 + 8, 2)) return "too far from her";
            return null;
        }

        /// <summary>May the player with this uid use her fittings (her helm): her crew, admins, anyone while she has no list.</summary>
        public bool MayUse(string uid)
        {
            if (uid == null) return false;
            if (!HasCrewList || IsCrew(uid)) return true;
            return World?.PlayerByUid(uid) is IServerPlayer sp && sp.HasPrivilege(Privilege.controlserver);
        }

        /// <summary>A storage's or the hearth's dialog packet: handled while its player may use it, else their dialog closed.</summary>
        internal void InventoryPacket(InventoryBase inv, IServerPlayer player, int inner, SerializedData data)
        {
            if (inv == null || inner >= 1000 || !inv.HasOpened(player)) return;
            if (OpenAccessProblem(player) is string why) { ShutFor(inv, player, why); return; }
            inv.InvNetworkUtil.HandleClientPacket(player, inner, data);
        }

        IEnumerable<InventoryBase> OpenableInventories()
        {
            foreach (var inv in Storages.Values) yield return inv;
            if (HearthInv != null) yield return HearthInv;
        }

        /// <summary>Close one player's dialog on an inventory of hers (server); a player not online just comes off its list.</summary>
        void ShutFor(InventoryBase inv, string uid, IServerPlayer player, string why)
        {
            if (player != null)
            {
                player.InventoryManager.CloseInventory(inv);
                if (why == "not of her crew") HansaMod.CrewOnly(player, this, true);
            }
            inv.openedByPlayerGUIds.Remove(uid);
            World.Logger.Audit("[ships] {0}: {1} of {2} #{3} closed ({4}).", player?.PlayerName ?? uid, inv.InventoryID, GetName(), EntityId, why);
        }

        void ShutFor(InventoryBase inv, IServerPlayer player, string why) => ShutFor(inv, player.PlayerUID, player, why);

        /// <summary>Taken off her crew list: whatever of hers they have open closes, and they're put off her helm.</summary>
        void AccessEnded(string uid)
        {
            var player = World.PlayerByUid(uid) as IServerPlayer;
            if (player != null && MayUse(player)) return;     // (an admin keeps what they have)
            foreach (var inv in OpenableInventories().ToList())
                if (inv.openedByPlayerGUIds.Contains(uid)) ShutFor(inv, uid, player, "not of her crew");
            PutOffHelm();
        }

        /// <summary>Someone at her helm who may not use her fittings: put off it (with the error players get for crew-only things).</summary>
        void PutOffHelm()
        {
            if (Helm?.Passenger is not EntityPlayer ep || MayUse(ep.PlayerUID)) return;
            ep.TryUnmount();
            if (World.PlayerByUid(ep.PlayerUID) is IServerPlayer sp) HansaMod.CrewOnly(sp, this, true);
            World.Logger.Audit("[ships] {0} put off the helm of {1} #{2}: not of her crew.", ep.PlayerUID, GetName(), EntityId);
        }

        /// <summary>Every second (server): every open dialog of hers checked as its packets are, and her helm.</summary>
        void KeepAccess()
        {
            foreach (var inv in OpenableInventories().ToList())
                foreach (string uid in inv.openedByPlayerGUIds.ToArray())
                {
                    var player = World.PlayerByUid(uid) as IServerPlayer;
                    string why = player == null || player.ConnectionState == EnumClientState.Offline ? "offline" : OpenAccessProblem(player);
                    if (why != null) ShutFor(inv, uid, player?.ConnectionState == EnumClientState.Offline ? null : player, why);
                }
            PutOffHelm();
        }
    }
}
