using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// Server: animals aboard. They keep vanilla's AI and movement; what each physics tick did is taken against her deck
    /// (<see cref="CreatureDeckMotion"/>) before they can fall through it.
    /// </summary>
    public sealed class DeckCreatures
    {
        public const string Key = "hansaCreatureDeck", StillKey = "ground";
        /// <summary>How fast a slung animal is hoisted, swung and lowered (blocks a second).</summary>
        public const double SlingSpeed = 1.0;

        sealed class Held : DeckHold
        {
            public CreatureDeckMotion Motion;
            public float ShipYaw;
            /// <summary>In a sling through a hatch: its way (<see cref="CreatureDeckMotion.Sling"/>), the leg it's on and how far along it.</summary>
            public List<double[]> Path;
            public int Leg;
            public double Along;
            protected override DeckBody Body => Motion;
            protected override string Key => DeckCreatures.Key;
            protected override string StillKey => DeckCreatures.StillKey;
            protected override bool Still => Motion.OnGround;
        }

        /// <summary>The animals aboard, by entity id; locked while moved (vanilla's physics runs on threads of its own).</summary>
        static readonly ConcurrentDictionary<long, Held> held = new();
        /// <summary>Put on her deck (ship-local feet) by a call (<see cref="CreatureCalls"/>), to be taken aboard there at their next physics tick.</summary>
        static readonly ConcurrentDictionary<long, (EntityShip Ship, Vec3d At, long Until)> expected = new();
        static EntityShip[] ships = Array.Empty<EntityShip>();

        readonly ICoreServerAPI api;
        readonly HansaMod mod;
        long nextRestore;

        public DeckCreatures(ICoreServerAPI api, HansaMod mod)
        {
            this.api = api;
            this.mod = mod;
            held.Clear();
            expected.Clear();
            ships = Array.Empty<EntityShip>();
            api.Event.RegisterGameTickListener(Tick, 20);
        }

        static bool Eligible(Entity e) => e is EntityAgent { MountedOn: null } and not EntityPlayer && e.Alive;

        static bool Usable(EntityShip ship) => ship?.Grid != null && ship.Alive && !ship.GoneDown && ship.State != EnumEntityState.Despawned;

        public static bool IsAboard(Entity e, EntityShip ship) => ShipOf(e) is { } on && on == ship;

        /// <summary>The ship a creature stands aboard, or null.</summary>
        public static EntityShip ShipOf(Entity e) => e != null && held.TryGetValue(e.EntityId, out var h) ? h.Ship : null;

        public static void Expect(Entity e, EntityShip ship, Vec3d local) => expected[e.EntityId] = (ship, local, e.World.ElapsedMilliseconds + 3000);

        /// <summary>The creature's heading in her frame.</summary>
        internal static double LocalYaw(Entity e, EntityShip ship)
        {
            var d = ship.WorldDirToLocal(Math.Sin(e.Pos.Yaw), 0, Math.Cos(e.Pos.Yaw));
            return Math.Atan2(d.X, d.Z);
        }

        static CreatureDeckMotion Motion(Entity e, double x, double y, double z, double yaw)
        {
            var b = e.CollisionBox;
            return CreatureDeckMotion.Of(x, y, z, Math.Max(b?.XSize ?? .6, b?.ZSize ?? .6), b?.YSize ?? 1, yaw);
        }

        static Held Hold(Entity e, EntityShip ship, CreatureDeckMotion motion) =>
            held[e.EntityId] = new Held { Entity = e, Ship = ship, Motion = motion, ShipYaw = ship.Pos.Yaw };

        /// <summary>After vanilla's physics tick moved a creature from before (Patches).</summary>
        public static void AfterPhysics(Entity e, Vec3d before)
        {
            if (ships.Length == 0 && held.IsEmpty && expected.IsEmpty) return;
            if (before == null || e?.World?.Side != EnumAppSide.Server || !Eligible(e) || TakeExpected(e)) return;
            if (!held.TryGetValue(e.EntityId, out var h))
            {
                foreach (var ship in ships) if (StepAboard(e, before, ship)) return;
                return;
            }
            lock (h)
            {
                if (!Usable(h.Ship) || e.Pos.Dimension != h.Ship.Pos.Dimension || h.Path == null && !Walk(h, before)) Release(h);
                else Place(h);
            }
        }

        /// <summary>Its tick's move on her deck (in a sling it goes where the tackle takes it). False: it has left her.</summary>
        static bool Walk(Held h, Vec3d before)
        {
            var (e, g) = (h.Entity, h.Ship.Grid);
            if (e.Pos.SquareDistanceTo(before) > 36) return false;
            var d = h.Ship.WorldDirToLocal(e.Pos.X - before.X, e.Pos.Y - before.Y, e.Pos.Z - before.Z);
            h.Motion.Turn(g, LocalYaw(e, h.Ship));
            return h.Motion.Move(g, d.X, d.Y, d.Z);
        }

        static bool TakeExpected(Entity e)
        {
            if (expected.IsEmpty || !expected.TryRemove(e.EntityId, out var put) || !Usable(put.Ship) || e.World.ElapsedMilliseconds >= put.Until) return false;
            double yaw = LocalYaw(e, put.Ship);
            var motion = Motion(e, put.At.X, put.At.Y, put.At.Z, yaw);
            if (!motion.Catch(put.Ship.Grid, yaw)) return false;
            motion.Move(put.Ship.Grid, 0, -.05, 0);
            Place(Hold(e, put.Ship, motion));
            return true;
        }

        /// <summary>Stepping in at her gate: its body turned or squared to the gap, eased into it, or hopped up onto her sill.</summary>
        static bool StepAboard(Entity e, Vec3d before, EntityShip ship)
        {
            if (!Usable(ship) || ship.Pos.Dimension != e.Pos.Dimension || e.Pos.SquareDistanceTo(ship.Pos) > 1600) return false;
            ship.WorldToLocal(before.X, before.Y, before.Z, out double x, out double y, out double z);
            double yaw = LocalYaw(e, ship);
            var motion = Motion(e, x, y, z, yaw);
            if (!motion.Catch(ship.Grid, yaw, e.OnGround && !e.Swimming && !e.FeetInLiquid ? CreatureDeckMotion.Hop : 0, ship.Def.DeckY)) return false;
            var d = ship.WorldDirToLocal(e.Pos.X - before.X, e.Pos.Y - before.Y, e.Pos.Z - before.Z);
            motion.Move(ship.Grid, d.X, d.Y, d.Z);
            if (!motion.OnGround) return false;
            Place(Hold(e, ship, motion));
            return true;
        }

        void Tick(float dt)
        {
            ships = mod.ServerShips.Where(Usable).ToArray();
            if (api.World.ElapsedMilliseconds >= nextRestore)
            {
                nextRestore = api.World.ElapsedMilliseconds + 1000;
                foreach (var ship in ships) Restore(ship);
            }
            foreach (var (_, h) in held)
                lock (h)
                {
                    if (!Eligible(h.Entity) || !Usable(h.Ship) || h.Entity.State == EnumEntityState.Despawned) Release(h);
                    else Hoist(h, dt);
                }
        }

        /// <summary>Animals loaded with a place aboard her (a restart, their chunk coming back) are hers again.</summary>
        static void Restore(EntityShip ship)
        {
            foreach (var e in ship.World.GetEntitiesAround(ship.Pos.XYZ, 35, 35, e => Eligible(e) && !held.ContainsKey(e.EntityId)))
            {
                if (e.WatchedAttributes[Key] is not ITreeAttribute t || t.GetLong("ship") != ship.EntityId) continue;
                double yaw = LocalYaw(e, ship);
                var m = Motion(e, t.GetDouble("x"), t.GetDouble("y"), t.GetDouble("z"), yaw);
                if (m.Catch(ship.Grid, yaw)) Hold(e, ship, m);
                else e.WatchedAttributes.RemoveAttribute(Key);
            }
        }

        static void Place(Held h)
        {
            h.Place();
            var e = (EntityAgent)h.Entity;
            if (h.Motion.OnGround) e.Pos.Motion.Y = 0;
            float turn = h.Ship.Pos.Yaw - h.ShipYaw;
            e.Pos.Yaw += turn;
            e.BodyYaw += turn;
            h.ShipYaw = h.Ship.Pos.Yaw;
        }

        static void Release(Held h)
        {
            held.TryRemove(h.Entity.EntityId, out _);
            h.Entity.WatchedAttributes.RemoveAttribute(Key);
            h.Entity.WatchedAttributes.MarkPathDirty(Key);
        }

        // ------------------------------------------------------------------ the sling

        /// <summary>Put it where it is on her, moved along its sling's way by dt if it's in one.</summary>
        static void Hoist(Held h, double dt)
        {
            if (h.Path != null) AlongSling(h, dt * SlingSpeed);
            Place(h);
        }

        /// <summary>At its way's end it stands there, its body turned as the way says.</summary>
        static void AlongSling(Held h, double left)
        {
            var (m, path) = (h.Motion, h.Path);
            for (; h.Leg < path.Count - 1; h.Leg++, h.Along = 0)
            {
                double[] a = path[h.Leg], b = path[h.Leg + 1];
                double dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2], len = Math.Sqrt(dx * dx + dy * dy + dz * dz), rest = len * (1 - h.Along);
                if (left < rest)
                {
                    h.Along += left / len;
                    m.X = a[0] + dx * h.Along;
                    m.Y = a[1] + dy * h.Along;
                    m.Z = a[2] + dz * h.Along;
                    m.OnGround = false;
                    return;
                }
                left -= rest;
            }
            var end = path[^1];
            m.X = end[0]; m.Y = end[1]; m.Z = end[2];
            m.Body(end.Length > 3 ? end[3] : 0, out m.HalfX, out m.HalfZ);
            m.OnGround = true;
            h.Path = null;
        }

        /// <summary>
        /// Sling an animal aboard through an open hatch: down from the deck beside it, or up from under it. Null when it's in
        /// the sling, else why not (a lang key).
        /// </summary>
        public static string Sling(EntityShip ship, EntityAgent animal, ShipPiece hatch)
        {
            if (animal == null || !held.TryGetValue(animal.EntityId, out var h) || h.Ship != ship) return "ships:sling-not-aboard";
            lock (h)
            {
                if (h.Path != null) return "ships:sling-busy";
                var b = hatch.Box;
                // hoisted clear of the coaming and its leaves standing open
                double clear = hatch.Coaming + Math.Min(b[3] - b[0], b[5] - b[2]) / 2 + .25;
                var path = CreatureDeckMotion.Sling(ship.Grid, h.Motion, b[0], b[2], b[3], b[5], b[1] - hatch.Coaming, clear, out string why);
                if (path == null) return why;
                h.Path = path;
                h.Leg = 0;
                h.Along = 0;
            }
            return null;
        }

        /// <summary>(for the self-test) Its sling moved on by dt, as Tick does; true while it's still in the sling.</summary>
        internal static bool Hoisting(Entity e, double dt)
        {
            if (!held.TryGetValue(e.EntityId, out var h)) return false;
            lock (h) Hoist(h, dt);
            return h.Path != null;
        }

        /// <summary>Is the slung animal on its way down (else up)?</summary>
        public static bool SlungDown(EntityAgent animal) => held.TryGetValue(animal.EntityId, out var h) && h.Path is { } path && path[^1][1] < path[0][1];
    }
}
