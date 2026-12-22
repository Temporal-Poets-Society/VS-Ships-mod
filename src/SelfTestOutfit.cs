using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;

namespace Hansa
{
    public partial class SelfTest
    {
        /// <summary>
        /// (SH-0052) A ship just launched, fitted out afloat: bare, light and on her hawser; saved in the middle of a step; under way with her
        /// first sail; and finished, the same ship as one that was never built by hand but for the guns that come later.
        /// </summary>
        void OutfitRun(EntityShip ship, Action next)
        {
            var def = ship.Def;
            var outfit = ship.Outfit;
            var state = outfit.State;
            var hand = new TestHand { Name = "D", At = ship.Pos.XYZ };
            var missing = state.Plan.Steps.SelectMany(s => s.Items.Concat(s.Back)).Select(i => i.Item).Distinct().Where(i => i != SiteSeams.Tar && SiteMaterials.Stack(sapi.World, i, state.Woods, 1) == null).ToArray();
            Check(missing.Length == 0, $"every material she is built of is an item of the game ({string.Join(", ", missing)})");

            bool Solid(double x, double y, double z) => ship.Grid.SolidAt(x, y, z);
            var main = def.Masts.First(m => m.Code == "main");
            double high = def.DeckY + 8;
            Check(state.Now.Code == "cables" && outfit.Done == 0 && !Solid(main.X, high, main.Z) && def.Grid.SolidAt(main.X, high, main.Z) && ship.Ladders.All(l => l.Kind != "ratlines") && ship.Ladders.Length > 0 && ship.HearthFixture == null && ship.Steps.Count == 0,
                "afloat she has no mast to bump into, no ratlines to climb (her side ladders she has), no sail and no hearth; her cables are next");
            Check(Math.Abs(ship.Sinkage + outfit.Lift) < 0.01 && outfit.Lift is > 0.05 and < 0.2 && Math.Abs(ship.Trim - outfit.Trim) < 1e-4, $"she floats {outfit.Lift:0.000} m light ({-ship.Sinkage:0.000}), her bow {outfit.Trim * 57.3:0.0} degrees up");
            Check(ship.OnHawser && ship.Def.Outfit.Hawse is { Length: 3 } && ship.HawserPost is { } post && post.DistanceTo(ship.Pos.XYZ) < 80 && !ship.SetCrawl(true), $"a hawser holds her to a post {ship.HawserPost?.DistanceTo(ship.Pos.XYZ):0} m off, and the sweeps cannot take her off it");

            void Fill(EntityShip to)
            {
                var s = to.Outfit.State;
                int step = s.Step;
                foreach (var i in s.Now.Items)
                    while (s.Step == step && s.Missing(i) is int n && n > 0) SitePutting.Put(to, hand.Take(sapi.World, SiteMaterials.Code(i.Item, s.Woods), Math.Min(n, 64)), false);
            }

            while (state.Now.Code != "main mast") Fill(ship);
            Check(!ship.OnHawser && ship.HawserPost == null && ship.Anchored, "with her cables and anchors aboard the hawser is cast off, and she lies to her anchor");

            // in the middle of the main mast
            var first = state.Now.Items[0];
            int some = Math.Max(1, state.Need(first) / 2);
            SitePutting.Put(ship, hand.Take(sapi.World, SiteMaterials.Code(first.Item, state.Woods), some), false);
            var bytes = ship.WatchedAttributes.ToBytes();
            var tree = new TreeAttribute();
            tree.FromBytes(bytes);
            var copy = (EntityShip)sapi.World.ClassRegistry.CreateEntity(ship.Properties);
            copy.WatchedAttributes["hansaOutfit"] = tree["hansaOutfit"];
            copy.WatchedAttributes["hansaGunPlaces"] = tree["hansaGunPlaces"];     // (her gun places, empty off the slip)
            copy.Pos.SetPos(ship.Pos.X, ship.Pos.Y + 60, ship.Pos.Z);
            sapi.World.SpawnEntity(copy);
            Check(copy.Outfit is { } same && same.Done == outfit.Done && same.State.Put.GetValueOrDefault(first.Item) == some && !copy.Grid.SolidAt(main.X, high, main.Z) && copy.Grid.CountSolid() == ship.Grid.CountSolid(),
                $"saved with {some} of {state.Need(first)} in for her main mast, and loaded so");
            copy.Die(EnumDespawnReason.Removed);

            Fill(ship);
            Check(Solid(main.X, high, main.Z) && state.Now.Code == "fore mast", "her main mast stands: it is solid, and the fore mast is next");
            while (state.Now.Code != "mizzen sail") Fill(ship);
            Check(ship.Ladders.Length == def.Ladders.Length && ship.Steps is { Count: 1, Full: 1 }, "she can be climbed, and has her fore sail to set");
            OutfitSail(ship, () =>
            {
                while (state.Now.Code != "main topsail") Fill(ship);
                Check(ship.Steps.Count == 5 && ship.Steps.Full == 3, $"with five of her six sails she sets them in {ship.Steps.Full} steps");
                while (!outfit.Finished) Fill(ship);
                var whole = def.Grid.Clone();
                def.Outfit.Empty(whole, outfit.Done);
                var left = def.Outfit.Steps.Skip(outfit.Done).Select(s => s.Code).ToArray();
                Check(ReferenceEquals(ship.Steps, SailSteps.Of(def)) && ship.HearthInv != null && ship.Ladders.Length == def.Ladders.Length && def.Fixtures.Where(ship.Lacks).All(f => f.Kind == "swivel"),
                    $"finished: all her sails, her hearth and her rigging, and only {string.Join(" and ", left)} to come");
                // (the author, 21 December 2026: "place a block") her heavy guns are no step of hers: each a gun block set on its place
                var place = def.GunPlaces?.FirstOrDefault();
                Check(place != null && def.GunPlaces.All(p => !ship.GunPlaceLaid(p)) && ship.MountGun(place, false) == null && ship.GunMounted(ship.GunOf(place)),
                    $"her {def.GunPlaces?.Length ?? 0} gun places are empty off the slip, and a gun set on one is there");
                SitePutting.Put(ship, hand.Take(sapi.World, "game:ingot-iron", 5), false);
                Check(hand.Held.StackSize == 5, "nothing more goes into her");
                WaitFor(() => Math.Abs(ship.Sinkage + outfit.Lift) < 0.002, 20, settled =>
                {
                    Check(settled, $"she has settled to {-ship.Sinkage:0.000} m above her marks, for want of her guns");
                    next();
                });
            });
        }

        /// <summary>Under her fore sail alone, the wind astern: the speed is the one her own numbers give for that sail, less than under all.</summary>
        void OutfitSail(EntityShip ship, Action next)
        {
            var mod = sapi.ModLoader.GetModSystem<HansaMod>();
            mod.Config.StopWhenUnmanned = false;
            double Best(SailingDef by, out int from)
            {
                double best = from = 0;
                for (int deg = 0; deg < 360; deg += 45)
                {
                    mod.SeaLink?.SetWindOverride(deg, 0.6);
                    var w = ship.WindHere(ship.Pos.X, ship.Pos.Z);
                    double v = Sailing.TargetSpeed(w.X, w.Z, ship.Pos.Yaw, 1, ship.Def.MaxSpeed, by);
                    if (v > best) (best, from) = (v, deg);
                }
                return best;
            }
            ship.Pos.Yaw += (float)Math.PI;                              // (out to sea)
            double all = Best(ship.Def.Sailing, out _), one = Best(ship.Def.Outfit.Sails[0] is var s ? ship.Steps.Under(1) : null, out int astern);
            mod.SeaLink?.SetWindOverride(astern, 0.6);
            Check(ship.Steps.Under(1).Polar == s.Polar && one > 0.2 && one < all, $"under her fore sail she is reckoned to make {one:0.00} blocks/s before a strong breeze, under all her sail {all:0.00}");
            ship.Anchored = false;
            ship.SailSet = ship.Steps.Full;
            double top = 0;
            WaitFor(() => { top = Math.Max(top, ship.Speed); return ship.SailFraction >= 1 && ship.Speed > one * 0.5; }, 25, sails =>
            {
                Check(sails && top <= one * 1.1 * mod.Config.SpeedMultiplier + 0.1, $"and she gets under way with it ({top:0.00} blocks/s)");
                ship.SailSet = 0;
                ship.Anchored = true;
                mod.SeaLink?.ClearWindOverride();
                next();
            });
        }
    }
}
