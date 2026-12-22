using System;
using System.Linq;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>Two ships of one design fight each other, nobody aboard, till one goes down or the time is up.</summary>
    public sealed class ShipDuel : DuelRun
    {
        /// <summary>The chunks loaded before they're launched, this near the middle (blocks); the rest as they sail.</summary>
        const double LoadedFirst = 200;

        sealed class Fighter
        {
            public string Name;
            public DuelCaptain Captain;
            public DuelGunner Gunner;
            public DuelPump Pump;
            /// <summary>The side she fights (+1 starboard).</summary>
            public int Side;
        }

        readonly double apart;
        Fighter[] fighters = Array.Empty<Fighter>();
        double sincePlan = 1;

        public ShipDuel(ICoreServerAPI sapi, HansaMod mod, ShipDefinition def, double seconds, double apart, double x, double z, Action<string> tell)
            : base(sapi, mod, def, seconds, x, z, LoadedFirst + KeepNear, "duel", tell)
        {
            this.apart = Math.Max(def.Beam + 4, apart);
        }

        /// <summary>Side by side with the wind abeam, one to windward of the other.</summary>
        protected override string Launch()
        {
            var w = Mod.WindHere(Ground.X, Ground.Z);
            double yaw = DuelHelm.WindEye(w.X, w.Z) + Math.PI / 2;
            var (sx, sz) = HelmMath.Starboard(yaw);
            double hx = sx * apart / 2, hz = sz * apart / 2;
            bool Fits(double x, double z) => Mod.FitsForDuel(Def, x, Ground.Surface(x, z), z, yaw);
            if (!Ground.Settle(LoadedFirst / 2, (x, z) => Fits(x + hx, z + hz) && Fits(x - hx, z - hz))) return "no open water deep enough for two ships there";
            // (they must turn back at its edge, so they cross the wind)
            Ground.Radius = DuelTactics.Field(DuelTactics.TurningRadius(Def.MaxSpeed * Mod.Config.SpeedMultiplier, Def.TurnRate));
            fighters = new[] { Fighter("A", 1), Fighter("B", -1) };
            return null;

            // (the one to starboard has the other to port)
            Fighter Fighter(string name, int to)
            {
                var captain = Put(name, Ground.X + hx * to, Ground.Z + hz * to, yaw);
                return new Fighter { Name = name, Captain = captain, Gunner = new DuelGunner(captain.Ship, Log), Pump = new DuelPump(captain.Ship, Log), Side = -to };
            }
        }

        protected override void Sail(float dt)
        {
            bool plan = (sincePlan += dt) >= 1;
            if (plan) sincePlan = 0;
            for (int i = 0; i < fighters.Length; i++)
                if (fighters[i].Captain.Afloat) Fight(fighters[i], fighters[1 - i], plan, dt);
        }

        void Fight(Fighter f, Fighter o, bool plan, float dt)
        {
            var ship = f.Captain.Ship;
            var other = o.Captain.Ship;
            double dx = other.Pos.X - ship.Pos.X, dz = other.Pos.Z - ship.Pos.Z;
            if (plan)
            {
                var w = f.Captain.Wind;
                double ahead = DuelTactics.LookAhead(DuelTactics.TurningRadius(ship.MaxSpeedNow, Def.TurnRate));
                f.Captain.Helm.Order(DuelTactics.Course(new DuelSight(ship.Pos.Yaw, ship.Speed, dx, dz, other.Pos.Yaw, other.Speed, o.Captain.Helm.Course, DuelHelm.WindEye(w.X, w.Z), f.Captain.Closest),
                    ref f.Side, h => Ground.Room(ship.Pos.X, ship.Pos.Z, h, ahead)));
            }
            double bears = DuelTactics.Bears(ship.Pos.Yaw, dx, dz, out _);
            f.Captain.Sail(DuelTactics.Sails(bears, Math.Sqrt(dx * dx + dz * dz), f.Captain.Helm.Turn != DuelTurn.None, SailSteps.Of(Def).Full), dt);
            f.Gunner.Fight(other, dt);
            f.Pump.Work(dt);
        }

        protected override string EverySecond()
        {
            var a = fighters[0].Captain.Ship.Pos;
            var b = fighters[1].Captain.Ship.Pos;
            double range = Math.Sqrt((a.X - b.X) * (a.X - b.X) + (a.Z - b.Z) * (a.Z - b.Z));
            foreach (var f in fighters) Log.Sample(f.Captain.Ship, f.Captain.Helm.Turn, f.Gunner.Ready, range);
            Log.Tally.Count(range is >= DuelTactics.Near and <= DuelTactics.Far ? "seconds in range" : "seconds out of range");
            var down = fighters.Where(f => !f.Captain.Afloat).Select(f => f.Name).ToArray();
            return down.Length == 0 ? null : string.Join(" and ", down) + " went down";
        }

        protected override object Figures => new
        {
            secondsInRange = Log.Tally.Of("seconds in range"), secondsOutOfRange = Log.Tally.Of("seconds out of range"),
            ships = fighters.Select(f => new { f.Name, gunsPort = f.Gunner.Guns(-1), gunsStarboard = f.Gunner.Guns(1), pumps = f.Pump.Pumps, water = DuelLog.R(f.Captain.Ship.Water, 1), stage = f.Captain.Ship.Stage.ToString() }),
        };

        protected override void Ended()
        {
            foreach (var f in fighters) f.Pump.Stop();
        }
    }
}
