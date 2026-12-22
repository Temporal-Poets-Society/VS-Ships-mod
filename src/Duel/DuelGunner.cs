using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// Fights one ship's great guns: opens the ports of the side the other ship is on, loads, has the crews lay (at their own
    /// rates), each on the part of her it trains least for, and fires them together once most that bear are on; the ports of a
    /// side long out of the fight are shut again. Every fourth broadside goes into the rigging.
    /// </summary>
    public sealed class DuelGunner
    {
        /// <summary>Ranges (blocks) to open the ports and to fire at; seconds till an idle side is shut, and till guns only nearly on fire too.</summary>
        const double OpenAt = 80, FireAt = 60, ShutAfter = 20, WaitFor = 4;
        /// <summary>On, and nearly on: degrees of train and elevation.</summary>
        const double OnTrain = 1.2, OnElevation = 0.7, NearTrain = 4, NearElevation = 2;

        readonly EntityShip ship;
        readonly DuelLog log;
        readonly Dictionary<int, FixtureDef[]> sides;
        readonly Dictionary<int, double> idle = new() { [-1] = 0, [1] = 0 };
        double waited;
        int broadsides;
        string lastProblem;

        /// <summary>Guns run out, loaded and laid on the other ship now.</summary>
        public int Ready { get; private set; }

        public DuelGunner(EntityShip ship, DuelLog log)
        {
            this.ship = ship;
            this.log = log;
            sides = new[] { -1, 1 }.ToDictionary(s => s, s => ship.Def.Fixtures.Where(f =>
                f.Type == "gun" && !f.Swivel && ship.GunMounted(f) && !ShipCompartments.AlongX(f) && Math.Sign(f.Out?[2] ?? 0) == s).ToArray());
        }

        public int Guns(int side) => sides[side].Length;

        public void Fight(EntityShip other, float dt)
        {
            double dx = other.Pos.X - ship.Pos.X, dz = other.Pos.Z - ship.Pos.Z, range = Math.Sqrt(dx * dx + dz * dz);
            DuelTactics.Bears(ship.Pos.Yaw, dx, dz, out int side);
            foreach (int s in sides.Keys)
            {
                idle[s] = s == side && range < OpenAt ? 0 : idle[s] + dt;
                if (idle[s] > ShutAfter) Shut(s);
            }
            Ready = 0;
            if (range >= OpenAt) return;

            var near = Lay(sides[side], other, out var on, out int bear);
            Ready = on.Count;
            waited = near.Count > 0 && range < FireAt ? waited + dt : 0;
            if (waited <= 0) return;
            if (on.Count * 3 >= bear * 2) Broadside(side, on, range);
            else if (waited > WaitFor) Broadside(side, near, range);
        }

        /// <summary>Have these guns loaded and laid on the other ship. Returns those that could fire and are nearly on; on: those well on; bear: how many can be laid on her at all.</summary>
        List<FixtureDef> Lay(FixtureDef[] guns, EntityShip other, out List<FixtureDef> on, out int bear)
        {
            bear = 0;
            on = new List<FixtureDef>();
            var near = new List<FixtureDef>();
            var points = AimAt(other);
            var goes = Goes(other, other.Leeway);
            var own = Goes(ship, 0);    // (a ball takes her way with it, not her drift: EntityShip.FireGun)
            var at = new Vec3d(ship.Pos.X, ship.Pos.InternalY, ship.Pos.Z);
            ship.RealPose(out double pitch, out double roll);
            foreach (var gun in guns)
            {
                Load(gun);
                var lay = ship.GunLayNow(gun);
                bool bears = DuelAim.Bears(gun, lay, ship.Pos.Yaw, pitch, roll, at, own, points, goes, ship.Def.Cannon, ship.GunGateOpen(gun), out var aim);
                ship.AimGun(gun, aim);
                if (!bears) continue;
                bear++;
                if (ship.GunReloading(gun) > 0 || !ship.GunOpen(gun) || ship.GunRunningOut(gun) > 0) continue;
                if (DuelAim.On(lay, aim, OnTrain, OnElevation)) on.Add(gun);
                if (DuelAim.On(lay, aim, NearTrain, NearElevation)) near.Add(gun);
            }
            return near;
        }

        void Load(FixtureDef gun)
        {
            bool shut = !ship.GunOpen(gun);
            ship.OpenGunPort(gun);
            if (shut && ship.GunOpen(gun)) log.Tally.Count("ports opened");
            bool needShot = ship.Mod.Config.CannonsNeedShot;
            var st = ship.Gun(gun.Code);
            if (GunLoading.Ready(st.Charge, needShot) || ship.GunReloading(gun) > 0) return;
            st.Charge = needShot ? GunLoading.Loaded : GunLoading.PowderIn;
            log.Tally.Count("guns loaded");
        }

        void Shut(int side)
        {
            foreach (var gun in sides[side])
                if (gun.Lid != null && ship.GunOpen(gun) && ship.HouseGun(gun) == null) log.Tally.Count("ports shut");
        }

        void Broadside(int side, List<FixtureDef> guns, double range)
        {
            bool high = AimsHigh;
            int fired = 0;
            foreach (var gun in guns)
            {
                string problem = ship.FireGun(gun, null, null);
                if (problem == null) fired++;
                else if (problem != lastProblem) log.Event(ship, "gun would not fire", new { gun = gun.Code, why = lastProblem = problem });
            }
            waited = 0;
            if (fired == 0) return;
            broadsides++;
            log.Event(ship, "broadside", new { side = side > 0 ? "starboard" : "port", guns = fired, range = Math.Round(range, 1), at = high ? "rigging" : "hull" });
            log.Tally.Count("broadsides");
        }

        bool AimsHigh => broadsides % 4 == 3;

        /// <summary>Points along her side just over the water, or the middles of her masts (world).</summary>
        List<Vec3d> AimAt(EntityShip other)
        {
            var points = AimsHigh && other.DamageParts != null ? other.DamageParts.Parts.Where(p => p.Kind == DamageKind.Mast).Select(p => p.Center).ToList() : new List<Vec3d>();
            if (points.Count == 0) points = DuelAim.AlongHull(other.Def);
            return points.ConvertAll(p =>
            {
                other.LocalToWorld(p.X, p.Y, p.Z, out double x, out double y, out double z);
                return new Vec3d(x, y, z);
            });
        }

        static Vec3d Goes(EntityShip s, double leeway)
        {
            var (bx, bz) = HelmMath.Bow(s.Pos.Yaw);
            var (sx, sz) = HelmMath.Starboard(s.Pos.Yaw);
            return new Vec3d(bx * s.Speed + sx * leeway, 0, bz * s.Speed + sz * leeway);
        }
    }
}
