using System;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// A ship on her way down the ways (Launch): the server moves her along the path that was worked out for her, no wind, helm or water in
    /// it, and she is an ordinary ship when she floats free. Clients draw her pitch from where she is.
    /// </summary>
    public partial class EntityShip
    {
        const string LaunchKey = "hansaLaunch";
        const int HeelMs = 1000;

        public Launch Launching { get; private set; }
        long struckMs;
        double wasAfloat = 1;

        /// <summary>A new ship set on the ways, before she is spawned.</summary>
        public static void OnTheWays(Entity ship, SitePlan plan, SiteFrame from, int drop)
        {
            var t = new TreeAttribute();
            t.SetString("ship", plan.Code);
            t.SetInt("x", (int)from.X); t.SetDouble("y", from.Y); t.SetInt("z", (int)from.Z);
            t.SetInt("turn", from.Turn);
            t.SetInt("drop", drop);
            ship.WatchedAttributes[LaunchKey] = t;
        }

        void InitLaunch()
        {
            ReadLaunch();
            if (Api.Side == EnumAppSide.Client) WatchedAttributes.RegisterModifiedListener(LaunchKey, ReadLaunch);
            else if (Launching != null) (Sinkage, Trim) = (-Lighter, Outfit?.Trim ?? 0);
        }

        void ReadLaunch()
        {
            Launching = null;
            if (WatchedAttributes.GetTreeAttribute(LaunchKey) is not ITreeAttribute t) return;
            if (Api.ModLoader.GetModSystem<Shipyard>().Plans.Get(t.GetString("ship")) is not SitePlan plan) return;
            var from = new SiteFrame(t.GetInt("x"), t.GetDouble("y"), t.GetInt("z"), t.GetInt("turn"), Pos.Dimension);
            Launching = new Launch(plan, from, Math.Min(t.GetInt("drop"), plan.Launch.MaxDrop)) { Slid = t.GetDouble("slid"), Speed = t.GetDouble("speed") };
        }

        /// <summary>Server: a tick on the ways. Where she strikes the bottom she lies until it is dug away.</summary>
        void LaunchTick(float dt)
        {
            var l = Launching;
            bool wasAground = Aground;
            if (!Aground || World.ElapsedMilliseconds - struckMs > HeelMs)
            {
                Aground = !l.Go(dt, ClearAt);
                if (Aground) struckMs = World.ElapsedMilliseconds;
            }
            var at = l.Place(l.Slid);
            double afloat = l.Pose.Afloat;
            if (wasAfloat < 0.5 && afloat >= 0.5) World.PlaySoundAt(new AssetLocation("game:sounds/environment/largesplash1"), at.X, at.Y, at.Z, null, false, 64);
            wasAfloat = afloat;
            Speed = (float)-l.Speed;
            YawRate = Leeway = 0;
            Anchored = true;
            BaseY = at.Y;
            Pos.SetPos(at.X, at.Y - Sinkage * afloat, at.Z);
            Pos.Yaw = (float)l.From.Yaw;
            writtenY = Pos.Y;
            var t = WatchedAttributes.GetTreeAttribute(LaunchKey);
            t.SetDouble("slid", l.Slid);
            t.SetDouble("speed", l.Speed);
            if (l.Over)
            {
                Launching = null;
                Speed = 0;
                targetY = double.NaN;
                waterCheckAccum = 99;
                WatchedAttributes.RemoveAttribute(LaunchKey);
                WatchedAttributes.MarkPathDirty(LaunchKey);
            }
            SaveState(l.Over || Aground != wasAground);
        }

        /// <summary>Nothing solid where her hull would be, out from the shore (on the land she is on her cradle).</summary>
        bool ClearAt(Vec3d at, double pitch)
        {
            var ba = World.BlockAccessor;
            var p = new BlockPos(Pos.Dimension);
            double yaw = Launching.From.Yaw;
            foreach (var s in Def.HullSamples)
            {
                ShipFrame.ToWorld(yaw, pitch, 0, s[0], s[1], s[2], out double x, out double y, out double z);
                x += at.X; y += at.Y; z += at.Z;
                if (Launching.From.ToLocal(x, y, z).X > Launching.Shore - 0.5) continue;
                p.Set((int)Math.Floor(x), (int)Math.Floor(y), (int)Math.Floor(z));
                var block = ba.GetBlock(p, BlockLayersAccess.Solid);
                if (block.Id != 0 && InCollision(block.GetCollisionBoxes(ba, p), x - p.X, y - p.Y, z - p.Z)) return false;
            }
            return true;
        }

        /// <summary>Client: her height and tilt on the ways, from where she is drawn; the waves reach her as she floats.</summary>
        void RideWays(ref ShipAttitude waves, out double pitch)
        {
            var l = Launching;
            var pose = l.Plan.At(l.Drop, l.SlidAt(RenderPos.X, RenderPos.Z));
            renderBaseY = l.From.Y - pose.Down + sinkShown * (1 - pose.Afloat);       // (how deep she floats, and her trim, are the water's)
            waves = waves.Scaled(pose.Afloat);
            pitch = pose.Pitch - trimShown * (1 - pose.Afloat);
        }
    }
}
