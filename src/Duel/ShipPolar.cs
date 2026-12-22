using System;
using System.Linq;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>One ship sailed at steady angles off the true wind, on each side of it in turn, her speed against her polar's.</summary>
    public sealed class ShipPolar : DuelRun
    {
        /// <summary>The share of a leg she's given to come to her speed before she's measured.</summary>
        const double Settling = 0.5;
        /// <summary>Seconds a turn onto a leg may add to it.</summary>
        const double TurnAllowance = 30;
        /// <summary>How far outside her no-go angle her closest leg is (degrees): nearer than a duel's, to measure her there.</summary>
        const double Nearest = 3;

        sealed class Leg
        {
            public double Angle;
            /// <summary>+1: the wind from starboard.</summary>
            public int Side;
            public bool Cut;
            public readonly DuelTally Tally = new();
        }

        readonly Leg[] legs;
        readonly double legSeconds;
        /// <summary>The sail she has set all along (SailSet).</summary>
        readonly int sails;
        DuelCaptain captain;
        int at;
        double inLeg;

        public ShipPolar(ICoreServerAPI sapi, HansaMod mod, ShipDefinition def, double seconds, double x, double z, int sails, Action<string> tell)
            : base(sapi, mod, def, seconds, x, z, 2 * KeepNear, "polar", tell)
        {
            // (her design's, or the config's PointCloser, whichever points less close: EntityShip.SailingNow)
            var steps = SailSteps.Of(def);
            this.sails = sails > 0 ? Math.Min(sails, steps.Full) : steps.Full;
            double closest = Math.Ceiling(Sailing.Tuned(steps.Under(steps.Goal(this.sails)), mod.Config.PointCloser).NoGo + Nearest);
            legs = new[] { closest, 70, 75, 80, 90, 105, 120, 145, 165, 179 }.Where(a => a >= closest).Distinct()
                .SelectMany(a => new[] { new Leg { Angle = a, Side = 1 }, new Leg { Angle = a, Side = -1 } }).ToArray();
            legSeconds = Math.Max(10, seconds / legs.Length - TurnAllowance / 2);
        }

        protected override string Launch()
        {
            var w = Mod.WindHere(Ground.X, Ground.Z);
            double yaw = DuelHelm.WindEye(w.X, w.Z) + Math.PI / 2;
            if (!Ground.Settle(KeepNear, (x, z) => Mod.FitsForDuel(Def, x, Ground.Surface(x, z), z, yaw))) return "no open water deep enough for her there";
            captain = Put("A", Ground.X, Ground.Z, yaw);
            captain.Helm.Clear = Nearest;
            return null;
        }

        protected override void Sail(float dt)
        {
            var w = captain.Wind;
            // the wind from starboard: her bow to port of its eye, a greater yaw
            captain.Helm.Order(DuelHelm.WindEye(w.X, w.Z) + legs[at].Side * DuelHelm.Rad(legs[at].Angle));
            captain.Sail(sails, dt);
            if (captain.Helm.Turn == DuelTurn.None) inLeg += dt;
        }

        protected override string EverySecond()
        {
            var ship = captain.Ship;
            var leg = legs[at];
            Log.Sample(ship, captain.Helm.Turn, 0, double.NaN);
            if (!captain.Afloat) return "she went down";
            if (inLeg >= legSeconds * Settling) Measure(leg, ship);
            leg.Cut = ship.Aground || captain.Helm.Turn == DuelTurn.None && Ground.Room(ship.Pos.X, ship.Pos.Z, ship.Pos.Yaw, 48) < 1;
            if (inLeg < legSeconds && !leg.Cut) return null;
            Log.Event(ship, leg.Cut ? "leg cut short: no room ahead" : "leg done", Row(leg));
            inLeg = 0;
            return ++at >= legs.Length ? "every leg sailed" : null;
        }

        static void Measure(Leg leg, EntityShip ship)
        {
            var w = ship.WindHere(ship.Pos.X, ship.Pos.Z);
            leg.Tally.Measure("off", Sailing.WindAngle(w.X, w.Z, ship.Pos.Yaw, out _));
            leg.Tally.Measure("wind", w.Strength);
            leg.Tally.Measure("speed", ship.Speed);
            leg.Tally.Measure("expected", DuelLog.Polar(ship, w));
            leg.Tally.Measure("of top", ship.Speed / Math.Max(0.1, ship.MaxSpeedNow));
            leg.Tally.Measure("polar", Sailing.Polar(Sailing.WindAngle(w.X, w.Z, ship.Pos.Yaw, out _), ship.SailingNow));
            leg.Tally.Measure("leeway", ship.Leeway);
            leg.Tally.Measure("brace", ship.Brace * GameMath.RAD2DEG);
            leg.Tally.Measure("heel", ship.ServerHeel * GameMath.RAD2DEG);
        }

        static object Row(Leg l)
        {
            double? Mean(string what, int digits) => l.Tally.Has(what) ? DuelLog.R(l.Tally.Mean(what), digits) : null;
            return new
            {
                off = l.Angle, windFrom = l.Side > 0 ? "starboard" : "port", cut = l.Cut, heldOff = Mean("off", 1), wind = Mean("wind", 2),
                speed = Mean("speed", 2), expected = Mean("expected", 2), ofExpected = DuelLog.R(l.Tally.Mean("speed") / l.Tally.Mean("expected"), 2),
                ofTopSpeed = Mean("of top", 2), polar = Mean("polar", 2), leeway = Mean("leeway", 2), brace = Mean("brace", 0), heel = Mean("heel", 1),
            };
        }

        protected override object Figures => new { legs = legs.Take(at).Select(Row) };
    }
}
