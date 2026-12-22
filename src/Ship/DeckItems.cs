using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Config;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// Server: vanilla's dropped items aboard. One that turns up over her (spawned there, or falling onto her out of the air)
    /// is hers: it falls, slides and rests on her (<see cref="DeckItemMover"/>) and rides along, and vanilla's physics skips
    /// it (Patches), till nothing of her is under it or she's gone. Items afloat that she sails over aren't taken, nor those
    /// lying on world blocks.
    /// </summary>
    public class DeckItems
    {
        public const string Key = "hansaDeck", StillKey = "rest";
        /// <summary>After a restart, how long an item waits for her to load before vanilla has it again.</summary>
        const long WaitMs = 30000;

        sealed class Held : DeckHold
        {
            public DeckItemMover Mover;
            public long ShipId, WaitUntil;
            protected override DeckBody Body => Mover;
            protected override string Key => DeckItems.Key;
            protected override string StillKey => DeckItems.StillKey;
            protected override bool Still => Mover.Resting;
        }

        /// <summary>The items aboard, by entity id (vanilla's physics threads ask <see cref="HeldOnServer"/>).</summary>
        static readonly ConcurrentDictionary<long, Held> held = new();

        readonly ICoreServerAPI sapi;
        readonly HansaMod mod;
        readonly List<EntityItem> fresh = new();
        readonly List<EntityShip> ships = new();
        readonly Vec3d middle = new();
        static readonly ActionConsumable<Entity> loose = e => e is EntityItem && e.Alive && !held.ContainsKey(e.EntityId);

        public DeckItems(ICoreServerAPI api, HansaMod mod)
        {
            sapi = api;
            this.mod = mod;
            held.Clear();
            api.Event.OnEntitySpawn += e => { if (e is EntityItem item) fresh.Add(item); };
            api.Event.OnEntityLoaded += e => { if (e is EntityItem item) Restore(item); };
            api.Event.RegisterGameTickListener(Tick, 20);
        }

        public static bool HeldOnServer(Entity e) => e is EntityItem && held.ContainsKey(e.EntityId);

        public static bool IsAboard(Entity e, EntityShip ship) => e != null && held.TryGetValue(e.EntityId, out var h) && h.Ship == ship;

        /// <summary>Its place aboard, ship-local (the middle of its bottom), and whether it's at rest; false if not aboard.</summary>
        public static bool PlaceAboard(Entity e, out Vec3d local, out bool rest)
        {
            var m = e != null && held.TryGetValue(e.EntityId, out var h) ? h.Mover : null;
            local = m == null ? null : new Vec3d(m.X, m.Y, m.Z);
            rest = m?.Resting == true;
            return m != null;
        }

        // (not her Active state: with no player within her simulation range she's Inactive, and still sails)
        static bool Usable(EntityShip ship) => ship?.Def != null && ship.Grid != null && ship.Alive && ship.State != EnumEntityState.Despawned;

        void Tick(float dt)
        {
            dt = Math.Min(dt, 0.2f);
            ships.Clear();
            foreach (var s in mod.ServerShips) if (Usable(s)) ships.Add(s);
            // new ones over her: hers even afloat in her hold (that's where they were dropped)
            foreach (var e in fresh)
                if (loose(e))
                    foreach (var ship in ships) if (Take(e, ship)) break;
            fresh.Clear();
            // falling onto her out of the air, where someone's near to drop or throw them: every tick, or one falls through her
            // deck between two looks
            foreach (var ship in ships)
            {
                var g = ship.Grid;
                double r = Math.Max(Math.Max(-g.OX, g.MaxX), Math.Max(-g.OZ, g.MaxZ)) + 1;
                if (!PlayerWithin(ship, r + 48)) continue;
                middle.Set(ship.Pos.X, ship.Pos.Y + (g.OY + g.MaxY) / 2, ship.Pos.Z);
                foreach (var e in sapi.World.GetEntitiesAround(middle, (float)r, (float)((g.MaxY - g.OY) / 2 + 2), loose))
                    if (!e.OnGround && !e.FeetInLiquid && !e.Swimming) Take((EntityItem)e, ship);
            }
            long now = sapi.World.ElapsedMilliseconds;
            foreach (var (_, h) in held) Step(h, dt, now);
        }

        bool PlayerWithin(EntityShip ship, double reach)
        {
            foreach (IServerPlayer p in sapi.World.AllOnlinePlayers)
                if (p.ConnectionState == EnumClientState.Playing && p.Entity?.Pos is { } at && at.Dimension == ship.Pos.Dimension)
                {
                    double dx = at.X - ship.Pos.X, dz = at.Z - ship.Pos.Z;
                    if (dx * dx + dz * dz <= reach * reach) return true;
                }
            return false;
        }

        /// <summary>Make it hers if she's under it.</summary>
        bool Take(EntityItem e, EntityShip ship)
        {
            ship.WorldToLocal(e.Pos.X, e.Pos.Y, e.Pos.Z, out double x, out double y, out double z);
            var m = Mover(e, x, y, z);
            if (!m.Over(ship.Grid) || !m.Free(ship.Grid)) return false;
            // thrown: vanilla's motion (blocks a 60th of a second), as she carries it
            var v = ship.WorldDirToLocal(e.Pos.Motion.X * 60, e.Pos.Motion.Y * 60, e.Pos.Motion.Z * 60);
            m.VX = v.X; m.VY = v.Y; m.VZ = v.Z;
            var h = new Held { Entity = e, ShipId = ship.EntityId, Ship = ship, Mover = m };
            held[e.EntityId] = h;
            Place(h);
            return true;
        }

        static DeckItemMover Mover(Entity e, double x, double y, double z)
        {
            var box = e.CollisionBox;
            return box == null ? new DeckItemMover(x, y, z) : new DeckItemMover(x, y, z, Math.Max(0.05, box.XSize / 2), Math.Max(0.05, box.YSize));
        }

        /// <summary>Loaded with its place aboard (a restart, its chunk coming back): hers again once she's there.</summary>
        void Restore(EntityItem e)
        {
            if (e.WatchedAttributes[Key] is not ITreeAttribute t) return;
            held[e.EntityId] = new Held
            {
                Entity = e,
                ShipId = t.GetLong("ship"),
                Mover = Mover(e, t.GetDouble("x"), t.GetDouble("y"), t.GetDouble("z")),
                WaitUntil = sapi.World.ElapsedMilliseconds + WaitMs,
            };
        }

        void Step(Held h, float dt, long now)
        {
            var e = h.Entity;
            if (!e.Alive || e.State == EnumEntityState.Despawned)
            {
                held.TryRemove(e.EntityId, out _);
                return;
            }
            if (!Usable(h.Ship))
            {
                h.Ship = sapi.World.GetEntityById(h.ShipId) as EntityShip;
                if (h.Ship == null && now < h.WaitUntil) return;
                if (!Usable(h.Ship))
                {
                    h.Ship = null;
                    Release(h);
                    return;
                }
            }
            if (h.Mover.Step(h.Ship.Grid, dt)) Place(h);
            else Release(h);
        }

        void Place(Held h)
        {
            h.Place();
            var e = h.Entity;
            e.Pos.Motion.Set(0, 0, 0);
            // into the chunk it's now over at once (vanilla catches up once a second): picking up looks by chunk
            const int cs = GlobalConstants.ChunkSize;
            long chunk = sapi.WorldManager.ChunkIndex3D((int)Math.Floor(e.Pos.X) / cs, (int)Math.Floor(e.Pos.Y) / cs, (int)Math.Floor(e.Pos.Z) / cs);
            if (chunk != e.InChunkIndex3d) sapi.World.UpdateEntityChunk(e, chunk);
        }

        /// <summary>No longer hers: vanilla has it again, going on with her way and its own (over the side into the sea).</summary>
        static void Release(Held h)
        {
            var e = h.Entity;
            held.TryRemove(e.EntityId, out _);
            e.WatchedAttributes.RemoveAttribute(Key);
            e.WatchedAttributes.MarkAllDirty();
            e.OnGround = e.CollidedVertically = false;
            if (h.Ship == null) return;
            var v = h.Ship.LocalDirToWorld(h.Mover.VX + h.Ship.Speed, h.Mover.VY, h.Mover.VZ + h.Ship.Leeway);
            e.Pos.Motion.Set(v.X / 60, v.Y / 60, v.Z / 60);
        }
    }
}
