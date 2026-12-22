using System.Collections.Generic;
using ProtoBuf;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>Client to server: the right button on a site, and every moment it is held there, or on a ship being fitted out. Where it was aimed at in her frame, at which timber, for how long.</summary>
    [ProtoContract]
    public class SiteUsePacket
    {
        [ProtoMember(1)] public long Site;
        [ProtoMember(2)] public float X;
        [ProtoMember(3)] public float Y;
        [ProtoMember(4)] public float Z;
        [ProtoMember(5)] public int Timber = -1;
        [ProtoMember(6)] public bool Shift;
        [ProtoMember(7)] public float Held;
    }

    /// <summary>
    /// Ships built by hand on a slip (docs/proposals/2026-12-20-building-and-launching.md): the plans, the sites there are, and the way
    /// from a player's hand to the server.
    /// </summary>
    public class Shipyard : ModSystem
    {
        public const string Channel = "ships-yard";

        public readonly SitePlans Plans = new();
        /// <summary>This side's sites that are loaded.</summary>
        public readonly HashSet<EntityShipSite> Sites = new();

        ICoreAPI api;
        SiteClient client;

        /// <summary>After HansaMod, whose config and ships it uses.</summary>
        public override double ExecuteOrder() => 0.21;

        public override void Start(ICoreAPI api)
        {
            this.api = api;
            api.RegisterEntity("ships.EntityShipSite", typeof(EntityShipSite));
            api.RegisterItemClass("ships.ItemSlip", typeof(ItemSlip));
            api.Network.RegisterChannel(Channel).RegisterMessageType<SiteUsePacket>();
        }

        public override void AssetsLoaded(ICoreAPI api) => Plans.Load(api, Mod.Logger);

        public override void StartServerSide(ICoreServerAPI api)
        {
            api.Network.GetChannel(Channel).SetMessageHandler<SiteUsePacket>((player, use) =>
            {
                switch (api.World.GetEntityById(use.Site))
                {
                    case EntityShipSite site: SiteWork.Use(site, player, use); break;
                    case EntityShip ship: SiteWork.Use(ship, player, use); break;
                }
            });
            SiteCommands.Register(api, this);
        }

        public override void StartClientSide(ICoreClientAPI api) => Client = client = new SiteClient(api, this);

        /// <summary>Server: a site begun on ground that was found fit; the grass on it goes.</summary>
        public EntityShipSite Begin(SiteGround ground)
        {
            var f = ground.Frame;
            var at = new BlockPos((int)f.X, ground.Level, (int)f.Z, f.Dimension);
            var site = EntityShipSite.Create(api, ground.Plan, at, f.Turn, Shares);
            for (int x = ground.Plan.ShoreX; x < ground.Plan.InlandX; x++)
                for (int z = -ground.Plan.HalfWidth; z < ground.Plan.HalfWidth; z++)
                    if (f.Block(x, ground.Level, z) is var p && api.World.BlockAccessor.GetBlock(p).Id != 0) api.World.BlockAccessor.SetBlock(0, p);
            api.World.SpawnEntity(site);
            return site;
        }

        BuildingShares Shares => api.ModLoader.GetModSystem<HansaMod>().Config.Shipbuilding;

        public void Add(EntityShipSite site)
        {
            Sites.Add(site);
            client?.Added(site);
        }

        public void Remove(EntityShipSite site)
        {
            Sites.Remove(site);
            client?.Removed(site);
            if (Sites.Count == 0) site.Plan.Forget();
        }

        public override void Dispose()
        {
            client?.Dispose();
            if (Client == client) Client = null;
        }

        /// <summary>The client's part, for the crosshair's patch.</summary>
        public static SiteClient Client { get; internal set; }
    }
}