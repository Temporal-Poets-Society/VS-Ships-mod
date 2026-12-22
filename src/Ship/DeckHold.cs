using System;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;

namespace Hansa
{
    /// <summary>
    /// Server: an animal or an item her deck holds (<see cref="DeckCreatures"/>, <see cref="DeckItems"/>). Her decks aren't
    /// world blocks, so its place on her is kept here and it's put where that is in the world every tick. The place is also
    /// in its WatchedAttributes: saved with it, and what clients draw it by (<see cref="DeckClient"/>).
    /// </summary>
    abstract class DeckHold
    {
        public Entity Entity;
        public EntityShip Ship;
        protected abstract DeckBody Body { get; }
        /// <summary>The attribute its place is under, and what that calls standing or lying still.</summary>
        protected abstract string Key { get; }
        protected abstract string StillKey { get; }
        protected abstract bool Still { get; }
        double sentX = double.NaN, sentY, sentZ;
        bool sentStill;

        /// <summary>Put it where its place on her is in the world, and tell clients if that place has changed.</summary>
        public void Place()
        {
            var (e, b) = (Entity, Body);
            Ship.LocalToWorld(b.X, b.Y, b.Z, out double x, out double y, out double z);
            e.Pos.SetPos(x, y, z);
            DeckClient.Settle(e, b.OnGround);
            if (b.OnGround) e.PositionBeforeFalling.Set(x, y, z);

            if (Math.Abs(b.X - sentX) + Math.Abs(b.Y - sentY) + Math.Abs(b.Z - sentZ) < 1e-3 && Still == sentStill) return;
            var t = new TreeAttribute();
            t.SetLong("ship", Ship.EntityId);
            t.SetDouble("x", b.X);
            t.SetDouble("y", b.Y);
            t.SetDouble("z", b.Z);
            t.SetBool(StillKey, Still);
            e.WatchedAttributes[Key] = t;
            e.WatchedAttributes.MarkPathDirty(Key);
            (sentX, sentY, sentZ, sentStill) = (b.X, b.Y, b.Z, Still);
        }
    }
}
