using System;

namespace Hansa
{
    /// <summary>Sails one ship: weighs anchor, sets sail, has the helmsman steer the course, brings her to at the end.</summary>
    public sealed class DuelCaptain
    {
        public readonly EntityShip Ship;
        public readonly DuelHelm Helm;
        readonly DuelLog log;

        public DuelCaptain(EntityShip ship, DuelLog log)
        {
            Ship = ship;
            this.log = log;
            Helm = new DuelHelm(ship.Pos.Yaw) { Turned = Turned };
        }

        public bool Afloat => Ship.Alive && !Ship.GoneDown;
        public Wind Wind => Ship.WindHere(Ship.Pos.X, Ship.Pos.Z);
        /// <summary>The closest course to the wind she may be given (radians off its eye).</summary>
        public double Closest => DuelHelm.Rad(Ship.SailingNow.NoGo + DuelHelm.Margin);

        void Turned(DuelTurn turn, string how, double seconds)
        {
            string what = (turn == DuelTurn.Tack ? "tack " : "wear ") + how;
            log.Event(Ship, what, how == "started" ? null : new { seconds = Math.Round(seconds, 1) });
            log.Tally.Count(what);
        }

        public void Sail(int sails, float dt)
        {
            Ship.HoldManned();
            if (Ship.Anchored)
            {
                Ship.OrderAnchor(false);
                log.Event(Ship, "anchor weighed");
                log.Tally.Count("anchor weighed");
            }
            if (Ship.SailSet != sails)
            {
                Ship.OrderSails(sails);
                log.Event(Ship, "sails ordered", new { set = sails });
                log.Tally.Count("sails ordered");
            }
            var w = Wind;
            Ship.OrderHelm(Helm.Steer(Ship.Pos.Yaw, Ship.YawRate, Ship.Speed / Math.Max(0.1, Ship.MaxSpeedNow), w.X, w.Z, Ship.SailingNow, Ship.Def.TurnRate, dt));
        }

        public void BringTo()
        {
            Ship.OrderHelm(null);
            if (!Afloat) return;
            Ship.OrderSails(0);
            Ship.OrderAnchor(true);
            log.Event(Ship, "furled and anchored");
        }
    }
}
