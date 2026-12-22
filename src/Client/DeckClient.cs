using System.Collections.Generic;
using HarmonyLib;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.GameContent;

namespace Hansa
{
    /// <summary>Client: the animals and items the server says are aboard, drawn on her deck as she's drawn (main thread only).</summary>
    public static class DeckClient
    {
        static readonly Dictionary<long, Entity> aboard = new();
        static readonly Dictionary<long, (EntityShip Ship, Vec3d Origin)> frameShips = new();
        static readonly List<long> gone = new();
        /// <summary>A creature's height in the world less its height on her deck, last frame.</summary>
        static readonly Dictionary<long, double> heave = new();

        static readonly AccessTools.FieldRef<EntityShapeRenderer, double> prevY = AccessTools.FieldRefAccess<EntityShapeRenderer, double>("prevY");
        static readonly AccessTools.FieldRef<EntityItemRenderer, Vec3d> lerpedPos = AccessTools.FieldRefAccess<EntityItemRenderer, Vec3d>("lerpedPos");

        public static void Clear()
        {
            aboard.Clear();
            frameShips.Clear();
            heave.Clear();
        }

        static ITreeAttribute PlaceOf(Entity e) => e.WatchedAttributes[e is EntityItem ? DeckItems.Key : DeckCreatures.Key] as ITreeAttribute;

        static bool Still(Entity e, ITreeAttribute place) => place.GetBool(e is EntityItem ? DeckItems.StillKey : DeckCreatures.StillKey);

        /// <summary>It stands or falls aboard: no water about it.</summary>
        internal static void Settle(Entity e, bool still)
        {
            e.OnGround = e.CollidedVertically = still;
            e.FeetInLiquid = e.Swimming = false;
        }

        /// <summary>From vanilla's remote physics (Patches): is it aboard, so that mustn't splash it in her hold or tumble it?</summary>
        public static bool Remote(Entity e)
        {
            if (e?.World?.Side != EnumAppSide.Client || PlaceOf(e) is not { } place) return false;
            aboard[e.EntityId] = e;
            Settle(e, Still(e, place));
            return true;
        }

        /// <summary>
        /// Each frame, once the ships and the player have moved: put on her where her hull is drawn
        /// (<see cref="ShipRenderer.RenderOrigin"/>), not at her position: for whoever is aboard she's drawn round their
        /// camera, and things would slide about on her deck as they walk.
        /// </summary>
        public static void Frame(ICoreClientAPI capi, ShipRenderer renderer, EntityPlayer player)
        {
            gone.Clear();
            frameShips.Clear();
            foreach (var (id, e) in aboard)
            {
                if (e.State == EnumEntityState.Despawned || e is EntityItem && !e.Alive || PlaceOf(e) is not { } place)
                {
                    gone.Add(id);
                    continue;
                }
                long shipId = place.GetLong("ship");
                if (!frameShips.TryGetValue(shipId, out var at))
                {
                    var found = capi.World.GetEntityById(shipId) as EntityShip;
                    at = (found, found?.Def == null ? null : renderer != null && player != null ? renderer.RenderOrigin(found, player) : found.Pos.XYZ);
                    frameShips[shipId] = at;
                }
                if (at.Origin == null) continue;
                ShipFrame.ToWorld(at.Ship.Pos.Yaw, at.Ship.Pitch, at.Ship.Roll, place.GetDouble("x"), place.GetDouble("y"), place.GetDouble("z"),
                    out double x, out double y, out double z);
                x += at.Origin.X;
                y += at.Origin.Y;
                z += at.Origin.Z;
                e.Pos.SetPos(x, y, z);
                Settle(e, Still(e, place));
                // vanilla's item renderer eases toward the place, and would leave it trailing behind a moving ship
                if (e.Properties?.Client?.Renderer is EntityItemRenderer r) lerpedPos(r).Set(x, y, z);
            }
            foreach (long id in gone)
            {
                aboard.Remove(id);
                heave.Remove(id);
            }
        }

        /// <summary>
        /// Prefix of EntityShapeRenderer.updateStepPitch: vanilla pitches a walking creature by how its height changed, and
        /// her heave and roll change it too. Her part is taken out of the height it compares with.
        /// </summary>
        public static void StepPitchBefore(EntityShapeRenderer __instance)
        {
            var e = __instance.entity;
            if (e == null) return;
            if (e.WatchedAttributes[DeckCreatures.Key] is not ITreeAttribute place)
            {
                heave.Remove(e.EntityId);
                return;
            }
            double now = e.Pos.Y - place.GetDouble("y");
            if (heave.TryGetValue(e.EntityId, out double last)) prevY(__instance) += now - last;
            heave[e.EntityId] = now;
        }
    }
}
