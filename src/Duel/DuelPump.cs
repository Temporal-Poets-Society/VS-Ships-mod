using System;
using System.Linq;

namespace Hansa
{
    /// <summary>Two hands at each of her pumps while there's water in her, kept at it as a player's held work is (a heartbeat).</summary>
    public sealed class DuelPump
    {
        /// <summary>Tonnes in her to start at and to stop at; seconds between heartbeats (EntityShip.PumpStroke lets one go after 450 ms).</summary>
        const double From = 0.5, Till = 0.1, Beat = 0.15;
        const int HandsEach = 2;

        readonly EntityShip ship;
        readonly DuelLog log;
        readonly FixtureDef[] pumps;
        double since = Beat;
        bool working;

        public DuelPump(EntityShip ship, DuelLog log)
        {
            this.ship = ship;
            this.log = log;
            pumps = ship.Def.Fixtures.Where(f => f.Type == "pump").ToArray();
        }

        public int Pumps => pumps.Length;

        public void Work(float dt)
        {
            bool wanted = pumps.Length > 0 && !ship.GoneDown && ship.Water > (working ? Till : From);
            if (wanted != working)
            {
                if (wanted) log.Tally.Count("pumping started");
                else Stop();
                working = wanted;
                log.Event(ship, working ? "pumping started" : "pumping stopped", new { water = Math.Round(ship.Water, 2) });
            }
            since += dt;
            if (!working || since < Beat) return;
            since = 0;
            Hands(ship.PumpStroke);
        }

        public void Stop()
        {
            if (working) Hands((hand, _) => ship.StopPumping(hand));
            working = false;
        }

        void Hands(Action<string, FixtureDef> each)
        {
            foreach (var pump in pumps)
                for (int i = 0; i < HandsEach; i++) each($"duel-{pump.Code}-{i}", pump);
        }
    }
}
