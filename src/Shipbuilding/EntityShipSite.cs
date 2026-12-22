using System;
using System.Linq;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Config;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// A ship being built on the slip. It stands still on whole blocks; its state (SiteState) is saved and sent as one tree, what stands
    /// of it can be walked on (SiteSolid), and the work on it is the server's (SiteWork).
    /// </summary>
    public class EntityShipSite : Entity, IBuilding
    {
        IWorldAccessor IBuilding.World => World;
        const string StateKey = "site", CodeKey = "siteShip", TurnKey = "siteTurn";

        public SitePlan Plan { get; private set; }
        public SiteState Progress { get; private set; }
        public SiteFrame Frame { get; private set; }
        public SiteSolid Solid { get; private set; }
        /// <summary>Which timbers stand, and a number that changes with them or with what is tarred.</summary>
        public bool[] Standing { get; private set; } = Array.Empty<bool>();
        public int Version { get; private set; }

        public override bool IsInteractable => Api?.Side == EnumAppSide.Client;
        public override bool ApplyGravity => false;
        public override bool ShouldReceiveDamage(DamageSource damageSource, float damage) => false;
        public override double FrustumSphereRadius => 40;
        public override bool AllowOutsideLoadedRange => true;

        /// <summary>A new site, not spawned yet: her bow along the turn, her ground on top of the blocks at groundY - 1.</summary>
        public static EntityShipSite Create(ICoreAPI api, SitePlan plan, BlockPos origin, int turn, BuildingShares shares)
        {
            var site = (EntityShipSite)api.World.ClassRegistry.CreateEntity(api.World.GetEntityType(new AssetLocation("ships", "shipsite")));
            site.WatchedAttributes.SetString(CodeKey, plan.Code);
            site.WatchedAttributes.SetInt(TurnKey, turn);
            var tree = new TreeAttribute();
            new SiteState(plan) { Shares = shares }.ToTree(tree);
            site.WatchedAttributes[StateKey] = tree;
            site.Pos.SetPos(origin.X, origin.Y, origin.Z);
            site.Pos.Dimension = origin.dimension;
            return site;
        }

        public override void Initialize(EntityProperties properties, ICoreAPI api, long InChunkIndex3d)
        {
            base.Initialize(properties, api, InChunkIndex3d);
            var yard = api.ModLoader.GetModSystem<Shipyard>();
            Plan = yard.Plans.Get(WatchedAttributes.GetString(CodeKey));
            if (Plan == null)
            {
                api.Logger.Error("[ships] The site of a {0} has no plan in this version; it is left as it is", WatchedAttributes.GetString(CodeKey));
                return;
            }
            Frame = new SiteFrame((int)Math.Round(Pos.X), Math.Round(Pos.Y) - Plan.Ground, (int)Math.Round(Pos.Z), WatchedAttributes.GetInt(TurnKey), Pos.Dimension);
            Progress = new SiteState(Plan);
            Solid = new SiteSolid(api.World.CollisionScene, Plan, Frame);
            WatchedAttributes.RegisterModifiedListener(StateKey, ReadState);
            ReadState();
            yard.Add(this);
        }

        void ReadState()
        {
            if (WatchedAttributes.GetTreeAttribute(StateKey) is not ITreeAttribute tree) return;
            if (Api.Side == EnumAppSide.Client || Version == 0) Progress.FromTree(tree);
            Follow();
        }

        /// <summary>Server: the state was changed; keep, send and follow it.</summary>
        public void Changed()
        {
            Progress.ToTree(WatchedAttributes.GetTreeAttribute(StateKey));
            WatchedAttributes.MarkPathDirty(StateKey);
        }

        void Follow()
        {
            Version++;
            var now = new bool[Plan.Timbers.Count];
            for (int i = 0; i < now.Length; i++) now[i] = Progress.Stands(i);
            Standing = now;
            Solid.Set(Progress.Now.Work == "launch" ? now.Select((s, i) => s && !GoesWithHer(i)).ToArray() : now);
        }

        /// <summary>The cradle: it slides with her.</summary>
        public bool GoesWithHer(int timber) => Plan.Timbers.Kind[timber] == "cradle";

        public override void OnGameTick(float dt)
        {
            base.OnGameTick(dt);
            if (Api.Side != EnumAppSide.Server || Plan == null || Progress.Now.Work != "launch") return;
            if (Progress.ShipId == 0) SiteLaunch.Go(this);
            else if (!SiteLaunch.Sliding(this, ref waited, dt)) SiteLaunch.ClearAway(this);
        }

        float waited;

        public override void OnEntityDespawn(EntityDespawnData despawn)
        {
            Solid?.Remove();
            if (Plan != null) Api.ModLoader.GetModSystem<Shipyard>().Remove(this);
            base.OnEntityDespawn(despawn);
        }

        // ------------------------------------------------------------------ aimed at

        /// <summary>Where a ray of the world meets her: a timber that stands, or the pegged-out ground before any does.</summary>
        public bool Meet(Vec3d from, Vec3d dir, double range, out double distance, out int timber, out BlockFacing face)
        {
            distance = double.MaxValue;
            timber = -1;
            face = BlockFacing.UP;
            if (Plan == null) return false;
            Vec3d f = Frame.ToLocal(from.X, from.Y, from.Z), d = Frame.DirToLocal(dir.X, dir.Y, dir.Z).Normalize();
            distance = Solid.Raycast(f, d, range, out timber, out face);
            if (Progress.Step == 0 && d.Y < -1e-3)
            {
                double t = (Plan.Ground + 0.02 - f.Y) / d.Y, x = f.X + t * d.X, z = f.Z + t * d.Z;
                if (t > 0 && t < distance && x > Plan.ShoreX && x < Plan.InlandX && Math.Abs(z) < Plan.HalfWidth) (distance, timber, face) = (t, -1, BlockFacing.UP);
            }
            return distance <= range;
        }

        public override bool IntersectsRay(Ray ray, AABBIntersectionTest interesectionTester, out double intersectionDistance, ref int selectionBoxIndex)
        {
            intersectionDistance = 0;
            if (ray == null || !Meet(ray.origin, ray.dir, ray.Length, out double d, out int timber, out var face)) return false;
            var dir = ray.dir.Clone().Normalize();
            interesectionTester.hitPosition.Set(ray.origin.X + dir.X * d, ray.origin.Y + dir.Y * d, ray.origin.Z + dir.Z * d);
            interesectionTester.hitOnBlockFace = face;
            intersectionDistance = d;
            selectionBoxIndex = Math.Max(0, timber);
            return true;
        }

        /// <summary>Vanilla's click does nothing: the work goes through SiteHands and SiteWork.</summary>
        public override void OnInteract(EntityAgent byEntity, ItemSlot itemslot, Vec3d hitPosition, EnumInteractMode mode) { }

        // ------------------------------------------------------------------ told

        public override string GetName() => Lang.Get("ships:site-name", Lang.Get("ships:entity-" + Plan?.Code));

        public override string GetInfoText() => Plan == null ? "" : SiteWords.Info(World, Progress);

        public override WorldInteraction[] GetInteractionHelp(IClientWorldAccessor world, EntitySelection es, IClientPlayer player) =>
            Plan == null ? Array.Empty<WorldInteraction>() : SiteWords.Help(world, Progress);
    }
}
