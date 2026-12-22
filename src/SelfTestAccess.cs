using System;
using System.Linq;
using System.Reflection;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;
using Vintagestory.Common;
using Vintagestory.Server;

namespace Hansa
{
    /// <summary>
    /// (SH-0058, security review 21 December 2026) A player taken off her crew list loses what they had open: her storage's
    /// dialog is closed and its packets refused, and the helm is taken from them. A storage's packets are refused too from
    /// a player far from her or in another dimension, or dead. Through the real packet handlers with the headless player of
    /// the hearth's test (HearthTestPlayer).
    /// </summary>
    /// <summary>The hearth test's headless player, with no privileges (no admin: her crew list counts).</summary>
    public class AccessTestPlayer : HearthTestPlayer
    {
        public AccessTestPlayer(ServerMain server, EntityPlayer entity) : base(server, entity) { }
        public override bool HasPrivilege(string privilegeCode) => false;
    }

    public partial class SelfTest
    {
        void AccessWorks(HansaMod mod, ShipDefinition def, BlockPos spawn, double wy, Action then)
        {
            var type = sapi.World.GetEntityType(new AssetLocation("ships", def.Code));
            var ship = (EntityShip)sapi.World.ClassRegistry.CreateEntity(type);
            ship.Pos.SetPos(spawn.X - 25.5, wy, spawn.Z + .5);
            ship.Pos.Yaw = (float)(Math.PI / 2);
            sapi.World.SpawnEntity(ship);
            var storage = def.Fixtures.FirstOrDefault(f => f.Type == "storage" && f.Pos != null && ship.Storages.ContainsKey(f.Code));
            if (storage == null) { Check(false, $"SH-0058: {def.Code} has a storage fitting"); ship.Die(EnumDespawnReason.Removed); then(); return; }
            var ep = new EntityPlayer { Api = sapi };
            ep.LocalEyePos.Set(0, 1.62, 0);
            var player = new AccessTestPlayer((ServerMain)sapi.World, ep);
            ep.WatchedAttributes.SetString("playerUID", player.PlayerUID);   // (who sits at her helm)
            ep.World = sapi.World;                                             // (mounting a seat asks its world)
            typeof(Entity).GetProperty("Properties").SetValue(ep, sapi.World.GetEntityType(new AssetLocation("game:player"))?.Clone());   // (getting up asks its name)
            var codeMember = typeof(Entity).GetMember("Code", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic).FirstOrDefault();
            if (codeMember is FieldInfo cf) cf.SetValue(ep, new AssetLocation("game:player"));
            else if (codeMember is PropertyInfo cp && cp.CanWrite) cp.SetValue(ep, new AssetLocation("game:player"));
            var manager = (HearthTestInventories)player.InventoryManager;
            var hotbar = new InventoryGeneric(12, "hotbar", player.PlayerUID, sapi);
            manager.Inventories[hotbar.InventoryID] = hotbar;
            hotbar.Open(player);
            var inv = ship.Storages[storage.Code];
            bool layUp = mod.Config.LayUpWhenCrewOffline;
            mod.Config.LayUpWhenCrewOffline = false;     // (laid up, she'd put guests off her anyway: this is about her crew list)
            EntityShip.KnownPlayers = n => n == "Tester" ? (player.PlayerUID, "Tester") : null;
            void StandBy(double dx = 0)
            {
                ship.LocalToWorld(storage.Pos[0], storage.Pos[1], storage.Pos[2], out var x, out var y, out var z);
                ep.Pos.SetPos(x + dx, y, z);
                ep.Pos.Dimension = ship.Pos.Dimension;
            }
            // one item in her storage's first slot; the player's packet takes it out into their hotbar: did it come?
            bool TakeOut()
            {
                inv[0].Itemstack = new ItemStack(sapi.World.GetItem(new AssetLocation("game:firewood")), 1);
                inv[0].MarkDirty();
                hotbar[0].Itemstack = null;
                var packet = new Packet_Client { Id = 8, MoveItemstack = new Packet_MoveItemstack
                {
                    SourceInventoryId = inv.InventoryID, SourceSlot = 0, SourceLastChanged = inv.lastChangedSinceServerStart,
                    TargetInventoryId = hotbar.InventoryID, TargetSlot = 0, TargetLastChanged = hotbar.lastChangedSinceServerStart,
                    Quantity = 1, MouseButton = (int)EnumMouseButton.Left, Priority = (int)EnumMergePriority.DirectMerge
                }};
                var perms = new Entity.CachedAccessPerms(ship, player);
                ship.OnReceivedClientPacket(player, ((storage.Index + 1) << 11) | 8, new SerializedData(Packet_ClientSerializer.SerializeToBytes(packet)), ref perms);
                bool came = hotbar[0].StackSize == 1;
                inv[0].Itemstack = null; hotbar[0].Itemstack = null;
                return came;
            }
            void Done()
            {
                inv.Close(player);
                try { if (ep.MountedOn != null) ep.TryUnmount(); } catch (Exception e) { Check(false, "SH-0058 getting up: " + e.Message); }
                EntityShip.KnownPlayers = null;
                mod.Config.LayUpWhenCrewOffline = layUp;
                ship.Die(EnumDespawnReason.Removed);
                then();
            }
            try
            {
                string c1 = ship.ChangeCrew("ships-selftest-capt", "Capt", false, "claim", null);
                string c2 = ship.ChangeCrew("ships-selftest-capt", "Capt", false, "add", "Tester");
                StandBy();
                player.InventoryManager.OpenInventory(inv);
                bool crewTakes = TakeOut();
                Check(c1 == null && c2 == null && ship.IsCrew(player.PlayerUID) && crewTakes,
                    $"SH-0058: one of her crew with her {storage.Code} open takes from it ({c1 ?? "claimed"}, {c2 ?? "added"}, took {crewTakes})");
                // reach and dimension, still of her crew
                StandBy(200);
                bool farTakes = TakeOut();
                bool farOpen = inv.HasOpened(player);
                StandBy();
                ep.Pos.Dimension = ship.Pos.Dimension + 1;
                if (!inv.HasOpened(player)) player.InventoryManager.OpenInventory(inv);
                bool otherDimTakes = TakeOut();
                StandBy();
                Check(!farTakes && !farOpen && !otherDimTakes,
                    $"SH-0058: from 200 blocks away her {storage.Code} gives nothing and closes ({farTakes}, still open {farOpen}); from another dimension nothing ({otherDimTakes})");
                // taken off her crew list: the dialog closes, its packets are refused (and a stale open one too)
                if (!inv.HasOpened(player)) player.InventoryManager.OpenInventory(inv);
                bool helmMounted = ship.Helm != null && ep.TryMount(ship.Helm);
                string c3 = ship.ChangeCrew("ships-selftest-capt", "Capt", false, "remove", "Tester");
                bool openAfter = inv.HasOpened(player);
                bool helmAfter = ship.Helm?.Passenger == ep;
                if (!inv.HasOpened(player)) inv.Open(player);
                bool staleTakes = TakeOut();
                Check(c3 == null && !ship.IsCrew(player.PlayerUID) && !openAfter && !staleTakes,
                    $"SH-0058: taken off her crew ({c3 ?? "removed"}) her {storage.Code} closes for them ({!openAfter}), and a dialog kept open by their client takes nothing ({!staleTakes})");
                Check(helmMounted && !helmAfter,
                    $"SH-0058: at her helm when taken off her crew, they're put off it (at the helm {helmMounted}, still there {helmAfter})");
                // not of her crew at her helm another way (put there by hand): put off within a few seconds, her helm not theirs
                if (ep.MountedOn != null) ep.TryUnmount();
                bool again = ship.Helm != null && ep.TryMount(ship.Helm);
                sapi.Event.RegisterCallback(_ =>
                {
                    try
                    {
                        Check(again && ship.Helm.Passenger != ep, $"SH-0058: someone not of her crew at her helm is put off it within 2.5 s (mounted {again}, still there {ship.Helm.Passenger == ep})");
                    }
                    catch (Exception e) { Check(false, "SH-0058 helm: " + e); }
                    finally { Done(); }
                }, 2500);
            }
            catch (Exception e) { Check(false, "SH-0058: " + e); Done(); }
        }
    }
}
