using System;
using System.IO;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.GameContent;
using Vintagestory.Server;

namespace Hansa
{
    /// <summary>
    /// (SH-0061) On a launched ship of this build: a hull panel taken off with nearly full bags loses none of its planks (a
    /// headless player with the game's own hotbar slots); an item over a world block above her deck isn't hers; an item and an
    /// elk aboard keep their places when her chunk is unloaded before theirs, and are hers again when she's loaded.
    /// Part of the group "security" and of the full run.
    /// </summary>
    public partial class SelfTest
    {
        void BagsAndPlaces(HansaMod mod, ShipDefinition def, BlockPos spawn, double wy, Action then)
        {
            EntityShip Launch()
            {
                var s = (EntityShip)sapi.World.ClassRegistry.CreateEntity(sapi.World.GetEntityType(new AssetLocation("ships", def.Code)));
                s.Pos.SetPos(spawn.X - 25.5, wy, spawn.Z + .5);
                s.Pos.Yaw = (float)(Math.PI / 2);
                sapi.World.SpawnEntity(s);
                return s;
            }
            var ship = Launch();
            try { NearlyFullBags(ship); }
            catch (Exception e) { Check(false, "SH-0061 bags: " + e); }
            ship.Die(EnumDespawnReason.Removed);
            PlacesKept(def, Launch(), then);
        }

        void NearlyFullBags(EntityShip ship)
        {
            var l = ship.HullLayout;
            // a panel of more than one plank that can be taken off
            var panels = l == null ? Array.Empty<int>() : Enumerable.Range(0, l.Count).Where(i => ship.HullTakeProblem(i) == null && ship.HullPanels[i] == SlotState.Filled &&
                l.Slots[i].Mat.Count > 1 && Material(l.Slots[i].Mat.Block) != null).Take(1).ToArray();
            Check(panels.Length == 1, "SH-0061: she has a hull panel of several planks that can be taken off");
            if (panels.Length == 0) return;
            int n = panels[0], count = l.Slots[n].Mat.Count;
            var plank = Material(l.Slots[n].Mat.Block);

            var ep = new TetherTestEntity { Api = sapi, World = sapi.World };
            ep.LocalEyePos.Set(0, 1.62, 0);
            ship.LocalToWorld(0, ship.Def.DeckY, 0, out var x, out var y, out var z);
            ep.Pos.SetPos(x, y, z);
            var player = new HearthTestPlayer((ServerMain)sapi.World, ep);
            var bags = new TetherTestHotbar(player.PlayerUID, sapi);
            ((HearthTestInventories)player.InventoryManager).Inventories[bags.InventoryID] = bags;
            bags.Open(player);
            var stick = sapi.World.GetItem(new AssetLocation("game:stick"));
            void Fill(CollectibleObject what, int have)
            {
                foreach (var slot in bags) slot.Itemstack = new ItemStack(stick, stick.MaxStackSize);
                bags[3].Itemstack = new ItemStack(what, have);
            }
            EntityItem[] AtFeet(CollectibleObject what) => sapi.World.GetEntitiesAround(ep.Pos.XYZ, 4, 4, e => e is EntityItem i && i.Alive && i.Itemstack?.Collectible == what).Cast<EntityItem>().ToArray();

            int max = plank.MaxStackSize;
            Fill(plank, max);
            string full = ship.TakeHull(n, player);
            Check(full == "ships:piece-inventory-full" && ship.HullPanels[n] == SlotState.Filled && AtFeet(plank).Length == 0 && bags[3].StackSize == max,
                $"SH-0061: with full bags {l.Slots[n].Id} isn't taken off ({full ?? "taken"})");

            Fill(plank, max - 1);
            string err = ship.TakeHull(n, player);
            int got = bags[3].StackSize - (max - 1), fell = AtFeet(plank).Sum(i => i.Itemstack.StackSize);
            Check(err == null && ship.HullPanels[n] == SlotState.Empty && got == 1 && fell == count - 1,
                $"SH-0061: with room for one plank in the bags, {l.Slots[n].Id} gives all its {count}: {got} in the bags, {fell} at the player's feet ({err ?? "taken"})");
            foreach (var i in AtFeet(plank)) i.Die(EnumDespawnReason.Removed);

            Fill(plank, max - count);
            Check(ship.LayHull(n, false) == null && ship.TakeHull(n, player) == null && bags[3].StackSize == max && AtFeet(plank).Length == 0,
                $"SH-0061: with room for all {count} they all go into the bags ({bags[3].StackSize} of {max} there, {AtFeet(plank).Length} stacks dropped)");
            foreach (var i in AtFeet(plank)) i.Die(EnumDespawnReason.Removed);
            ship.LayHull(n, false);

            // a hatch over several cells: a trapdoor a cell
            var hatch = ship.Pieces.All.FirstOrDefault(p => p.Role == PieceRole.Hatch && p.Stack?.StackSize > 1);
            Check(hatch != null, "SH-0061: she has a hatch over several cells");
            if (hatch == null) return;
            var (door, doors) = (hatch.Stack.Collectible, hatch.Stack.StackSize);
            Fill(door, door.MaxStackSize - 1);
            var lay = AtFeet(door).Select(i => i.EntityId).ToHashSet();       // (what earlier tests' ships here left)
            string off = ship.RemovePiece(hatch, player);
            got = bags[3].StackSize - (door.MaxStackSize - 1);
            fell = AtFeet(door).Where(i => !lay.Contains(i.EntityId)).Sum(i => i.Itemstack.StackSize);
            Check(off == null && got == 1 && fell == doors - 1,
                $"SH-0061: with room for one trapdoor in the bags, her hatch gives all its {doors}: {got} in the bags, {fell} at the player's feet ({off ?? "taken up"}; {lay.Count} stacks lay there before)");
            foreach (var i in AtFeet(door)) i.Die(EnumDespawnReason.Removed);
        }

        CollectibleObject Material(string code)
        {
            var at = new AssetLocation(code);
            return sapi.World.GetBlock(at) is { Id: > 0 } b ? b : sapi.World.GetItem(at);
        }

        void PlacesKept(ShipDefinition def, EntityShip ship, Action then)
        {
            EntityItem onDeck = null, onPier = null;
            EntityAgent elk = null;
            EntityShip again = null;
            BlockPos pier = null;
            var ba = sapi.World.BlockAccessor;
            void Done()
            {
                foreach (var e in new Entity[] { onDeck, onPier, elk, again, ship }) if (e != null && e.State != EnumEntityState.Despawned) e.Die(EnumDespawnReason.Removed);
                if (pier != null) ba.SetBlock(0, pier);
                then();
            }
            void Later(int ms, Action what) => sapi.Event.RegisterCallback(_ =>
            {
                try { what(); }
                catch (Exception e) { Check(false, "SH-0061 places: " + e); Done(); }
            }, ms);
            try
            {
                var stick = new ItemStack(sapi.World.GetItem(new AssetLocation("game:stick")), 3);
                EntityItem Drop(double lx, double lz, double up)
                {
                    ship.LocalToWorld(lx, def.DeckY + up, lz, out double x, out double y, out double z);
                    return sapi.World.SpawnItemEntity(stick.Clone(), new Vec3d(x, y, z), new Vec3d()) as EntityItem;
                }
                onDeck = Drop(-2.5, 1.25, 1.5);
                // a stone four blocks over her deck, as a pier's edge, and an item just over it
                ship.LocalToWorld(-2.5, def.DeckY + 4, -1.25, out double px, out double py, out double pz);
                pier = new BlockPos((int)Math.Floor(px), (int)Math.Floor(py), (int)Math.Floor(pz), ship.Pos.Dimension);
                ba.SetBlock(sapi.World.GetBlock(new AssetLocation("game:rock-granite")).Id, pier);
                onPier = sapi.World.SpawnItemEntity(stick.Clone(), new Vec3d(pier.X + .5, pier.Y + 1.3, pier.Z + .5), new Vec3d()) as EntityItem;
                elk = sapi.World.ClassRegistry.CreateEntity(sapi.World.GetEntityType(new AssetLocation("game:tameddeer-elk-male-adult"))) as EntityAgent;
                var hatch = ship.Pieces.All.First(p => p.Role == PieceRole.Hatch);
                ship.LocalToWorld((hatch.Box[0] + hatch.Box[3]) / 2, hatch.Box[1] - hatch.Coaming + .05, hatch.Box[5] + .75, out double ex, out double ey, out double ez);
                elk.Pos.SetPos(ex, ey, ez);
                elk.Pos.Yaw = ship.Pos.Yaw + (float)(Math.PI / 2);
                sapi.World.SpawnEntity(elk);
            }
            catch (Exception e) { Check(false, "SH-0061 places: " + e); Done(); return; }
            void Settle() { for (int i = 0; i < 40; i++) elk.GetBehavior<EntityBehaviorControlledPhysics>()?.OnPhysicsTick(.02f); }
            Vec3d Place(Entity e, string key) => e.WatchedAttributes[key] is ITreeAttribute t && t.GetLong("ship") == ship.EntityId
                ? new Vec3d(t.GetDouble("x"), t.GetDouble("y"), t.GetDouble("z")) : null;

            // (she's among the ships animals can board from her first tick on: not at once)
            Later(200, () =>
            {
                elk.State = EnumEntityState.Active;
                Settle();
            });
            Later(2000, () =>
            {
                Check(DeckItems.IsAboard(onDeck, ship) && !DeckItems.IsAboard(onPier, ship) && onPier.Pos.Y >= pier.Y + .95,
                    $"SH-0061: an item dropped over her deck is hers ({DeckItems.IsAboard(onDeck, ship)}), one over a stone above her deck isn't ({DeckItems.IsAboard(onPier, ship)}, {onPier.Pos.Y - pier.Y - 1:0.00} over the stone)");
                var itemAt = Place(onDeck, DeckItems.Key);
                var elkAt = Place(elk, DeckCreatures.Key);
                Check(itemAt != null && elkAt != null && DeckCreatures.IsAboard(elk, ship), "SH-0061: an item and an elk stand aboard her before she's unloaded");
                if (itemAt == null || elkAt == null) { Done(); return; }
                // she goes as when her chunk is unloaded, theirs staying
                using var saved = new MemoryStream();
                ship.ToBytes(new BinaryWriter(saved), false);
                var chunk = sapi.WorldManager.GetChunk(ship.Pos.AsBlockPos);
                sapi.World.DespawnEntity(ship, new EntityDespawnData { Reason = EnumDespawnReason.Unload });
                chunk?.RemoveEntity(ship.EntityId);
                var bytes = saved.ToArray();
                Later(1500, () =>
                {
                    Settle();
                    var (i2, e2) = (Place(onDeck, DeckItems.Key), Place(elk, DeckCreatures.Key));
                    Check(i2 != null && i2.DistanceTo(itemAt) < .05 && e2 != null && e2.DistanceTo(elkAt) < .05,
                        $"SH-0061: her chunk unloaded before theirs, they keep their places aboard (item {i2?.ToString() ?? "lost"}, elk {e2?.ToString() ?? "lost"})");
                    // and she's loaded again, the same ship
                    again = (EntityShip)sapi.World.ClassRegistry.CreateEntity(sapi.World.GetEntityType(new AssetLocation("ships", def.Code)));
                    again.FromBytes(new BinaryReader(new MemoryStream(bytes)), false);
                    chunk?.AddEntity(again);
                    bool loaded = sapi.World.LoadEntity(again, chunk == null ? 0 : ship.InChunkIndex3d);
                    Later(2500, () =>
                    {
                        Settle();
                        var (i3, e3) = (Place(onDeck, DeckItems.Key), Place(elk, DeckCreatures.Key));
                        Check(loaded && again.EntityId == ship.EntityId && DeckItems.IsAboard(onDeck, again) && DeckCreatures.IsAboard(elk, again) &&
                              i3 != null && i3.DistanceTo(itemAt) < .05 && e3 != null && e3.DistanceTo(elkAt) < .5,
                            $"SH-0061: loaded again, they're aboard her where they were (item {DeckItems.IsAboard(onDeck, again)}, elk {DeckCreatures.IsAboard(elk, again)}, {e3?.DistanceTo(elkAt) ?? -1:0.00} from its place)");
                        Done();
                    });
                });
            });
        }
    }
}
