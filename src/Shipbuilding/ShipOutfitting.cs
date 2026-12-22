using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Config;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// A ship built on a slip is fitted out afloat: she has what the steps done so far have brought (<see cref="Outfit"/>), and what she
    /// has not got is neither drawn, solid, picked, hit nor weighed. Till she has her anchors a hawser holds her to a post on the shore.
    /// </summary>
    public partial class EntityShip : IBuilding
    {
        const string OutfitKey = "hansaOutfit";

        /// <summary>What she has of her fitting out; null: a ship that was not built by hand has all of it.</summary>
        public Outfit Outfit { get; private set; }

        IWorldAccessor IBuilding.World => World;
        SiteState IBuilding.Progress => Outfit.State;

        /// <summary>A new ship off the slip, before she is spawned: she goes on from the step after her launch.</summary>
        public static void FitOutFrom(Entity ship, SiteState slip, Vec3d post)
        {
            var tree = new TreeAttribute();
            slip.ToTree(tree);
            var state = new SiteState(slip.Plan, afloat: true);
            state.FromTree(tree);
            do state.Next(); while (state.Passed);
            tree = new TreeAttribute();
            state.ToTree(tree);
            tree.SetDouble("postX", post.X); tree.SetDouble("postY", post.Y); tree.SetDouble("postZ", post.Z);
            ship.WatchedAttributes[OutfitKey] = tree;
        }

        /// <summary>Before her collision is first built.</summary>
        void InitOutfit()
        {
            if (Def.Outfit == null || !WatchedAttributes.HasAttribute(OutfitKey)) return;
            if (Api.ModLoader.GetModSystem<Shipyard>().Plans.Get(Def.Code) is not SitePlan plan) return;
            Outfit = new Outfit(Def, plan);
            ReadOutfit();
            if (Api.Side == EnumAppSide.Client) WatchedAttributes.RegisterModifiedListener(OutfitKey, () => { if (ReadOutfit()) Refit(); });
        }

        bool ReadOutfit()
        {
            var tree = WatchedAttributes.GetTreeAttribute(OutfitKey);
            Outfit.State.FromTree(tree);
            post = new Vec3d(tree.GetDouble("postX"), tree.GetDouble("postY"), tree.GetDouble("postZ"));
            if (!Outfit.Follow()) return false;
            ownLadders = Def.Ladders.Where(l => Outfit.HasLadder(l.Code)).ToArray();
            return true;
        }

        /// <summary>Server: something was put in.</summary>
        void IBuilding.Changed()
        {
            Outfit.State.ToTree(WatchedAttributes.GetTreeAttribute(OutfitKey));
            WatchedAttributes.MarkPathDirty(OutfitKey);
            int had = Outfit.Sails.Count;
            if (!ReadOutfit()) return;
            if (Outfit.Sails.Count != had) SailFraction *= (float)had / Outfit.Sails.Count;            // those that are set stay so
            Refit();
            SaveState(true);
        }

        /// <summary>A step was done: what she has follows it.</summary>
        void Refit()
        {
            RebuildGrid();
            SyncPieceRuntime();
            SetHearth(DesignHearth ?? PlacedHearth);
        }

        LadderDef[] ownLadders;
        /// <summary>Her design's ladders that are rigged.</summary>
        LadderDef[] OwnLadders => ownLadders ?? Def?.Ladders ?? Array.Empty<LadderDef>();

        /// <summary>A fixture that is not there: a gun not mounted, or one she has not been given yet.</summary>
        public bool Absent(FixtureDef f) => GunAbsent(f) || Lacks(f);
        public bool Lacks(FixtureDef f) => f != null && Outfit?.HasFixture(f.Code) == false;
        FixtureDef DesignHearth => Def.Fixtures.FirstOrDefault(f => f.Type == "hearth" && !Lacks(f));

        /// <summary>A part the damage keeps a state for that she has not got.</summary>
        bool Lacks(DamagePart p) => Outfit != null && p.Kind switch
        {
            DamageKind.Mast => !Outfit.HasMast(Def.Masts[p.Mast].Code),
            DamageKind.Rigging => !Outfit.HasRigging(Def.Masts[p.Mast].Code),
            DamageKind.Sail => !Steps.Has(p.Sail),
            _ => false
        };

        /// <summary>Is a face of one of her mesh's groups there?</summary>
        bool OutfitFaceThere(string group, int quad)
        {
            if (Outfit == null || Outfit.HasPart(group)) return true;
            if (!OutfitDef.IsGroup(group) || Outfit.Finished || Def.Outfit.OfGroup(group) != Outfit.Done || VisibleStructure.OutfitQuads?.GetValueOrDefault(group) is not { } q) return false;
            return Outfit.Standing(q)[q.Of(quad)];
        }

        // ------------------------------------------------------------------ how she lies

        const double TrimRate = 0.002;

        /// <summary>How much higher than her design she floats, for what she has not got (m).</summary>
        double Lighter => Outfit?.Lift ?? 0;

        /// <summary>Server: how she lies follows what she has been given; her depth too while no water is reckoned in her (<see cref="FloodTick"/>).</summary>
        void FloatLighter(double dt)
        {
            if (Outfit == null || GoneDown || OnBottom) return;
            Trim += Math.Clamp(Outfit.Trim - Trim, -TrimRate * dt, TrimRate * dt);
            if (LaidUp || !DamageOn) Sinkage += Math.Clamp((DamageParts?.SinkageFor(Water + DeckWater) ?? 0) - Lighter - Sinkage, -0.1 * dt, 0.1 * dt);
        }

        // ------------------------------------------------------------------ her hawser

        Vec3d post;

        /// <summary>The post on the shore her hawser is made fast to, while it holds her; null once she has her anchors.</summary>
        public Vec3d HawserPost => Outfit != null && Launching == null && !GoneDown && !Outfit.HasStep("anchors") ? post : null;
        /// <summary>The hawser holds her: there is no anchor to weigh or drop yet.</summary>
        public bool OnHawser => Outfit?.HasStep("anchors") == false;

        /// <summary>Server: the anchor let go or weighed. False, and the player is told: the hawser holds her.</summary>
        bool TurnAnchor(IServerPlayer by)
        {
            if (OnHawser) { if (by != null) Notify(by, "ships:hawser-holds"); return false; }
            Anchored = !Anchored;
            SaveState(true);
            return true;
        }

        // ------------------------------------------------------------------ what she tells who looks at her

        string OutfitText() => Outfit is { Finished: false } && Launching == null && !GoneDown ? SiteWords.Info(World, Outfit.State) : "";

        public override WorldInteraction[] GetInteractionHelp(IClientWorldAccessor world, EntitySelection es, IClientPlayer player) =>
            Outfit is { Finished: false } && Launching == null && !GoneDown ? SiteWords.Help(world, Outfit.State) : base.GetInteractionHelp(world, es, player);
    }
}
