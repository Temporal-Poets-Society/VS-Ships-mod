using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// A run's log, Logs/ships-(duel or polar)-(time).log, one JSON object a line: samples of each ship, events, the summary.
    /// It watches the ships and <see cref="CannonShots.Records"/> itself for hits, flooding and sinking.
    /// </summary>
    public sealed class DuelLog : IDisposable
    {
        public readonly DuelTally Tally = new();
        public readonly string File;

        readonly ICoreServerAPI sapi;
        readonly HansaMod mod;
        readonly StreamWriter writer;
        readonly long startMs;
        readonly Dictionary<long, Watched> watched = new();
        CannonShots.ShotRecord lastShot;

        sealed class Watched
        {
            public string Name;
            public bool Flooding;
            public SinkStage Stage;
            public float Speed;
            public int SteadyFor;
        }

        public DuelLog(ICoreServerAPI sapi, HansaMod mod, string kind)
        {
            this.sapi = sapi;
            this.mod = mod;
            File = Path.Combine(sapi.GetOrCreateDataPath("Logs"), $"ships-{kind}-{DateTime.Now:yyyy-MM-dd-HH-mm-ss}.log");
            writer = new StreamWriter(File, false);
            startMs = sapi.World.ElapsedMilliseconds;
            lastShot = mod.Shots?.Records.LastOrDefault();
        }

        double Seconds => Math.Round((sapi.World.ElapsedMilliseconds - startMs) / 1000.0, 2);

        public void Watch(EntityShip ship, string name) => watched[ship.EntityId] = new Watched { Name = name, Stage = ship.Stage };

        string NameOf(EntityShip ship) => watched.TryGetValue(ship.EntityId, out var w) ? w.Name : ship.EntityId.ToString(CultureInfo.InvariantCulture);

        public void Write(object line) => writer.WriteLine(JsonConvert.SerializeObject(line, Formatting.None));

        public void Event(EntityShip ship, string what, object more = null) => Write(new { t = Seconds, ship = NameOf(ship), @event = what, more });

        /// <summary>Every tick: the shots, the water and how she floats.</summary>
        public void Look(IEnumerable<EntityShip> ships)
        {
            foreach (var shot in NewShots()) Shot(shot);
            foreach (var ship in ships)
            {
                var w = watched[ship.EntityId];
                if (ship.Flooded != w.Flooding)
                {
                    w.Flooding = ship.Flooded;
                    Event(ship, w.Flooding ? "flooding started" : "dry again", new { water = R(ship.Water, 2) });
                    if (w.Flooding) Tally.Count("flooding started");
                }
                if (ship.Stage == w.Stage) continue;
                w.Stage = ship.Stage;
                Event(ship, "now " + ship.Stage.ToString().ToLowerInvariant(), new { water = R(ship.Water, 1) });
                if (ship.Stage == SinkStage.Foundering) Tally.Count("foundering");
                if (ship.Stage == SinkStage.Sinking) Tally.Count("sunk");
            }
        }

        List<CannonShots.ShotRecord> NewShots()
        {
            var all = mod.Shots.Records;
            int from = lastShot == null ? 0 : all.LastIndexOf(lastShot) + 1;
            var got = all.GetRange(from, all.Count - from);
            if (got.Count > 0) lastShot = got[^1];
            return got;
        }

        void Shot(CannonShots.ShotRecord s)
        {
            string name = watched.TryGetValue(s.Entity, out var w) ? w.Name : null;
            if (s.What == "fired" && name != null) Tally.Count("shot fired");
            if (s.What != "ship" || name == null)
            {
                Write(new { t = Seconds, ship = name, @event = "shot " + s.What, id = s.Id });
                return;
            }
            Tally.Count("shot hit");
            if (s.Damage?.Pierced == true) Tally.Count("shot pierced");
            var parts = (sapi.World.GetEntityById(s.Entity) as EntityShip)?.DamageParts?.Parts;
            var hits = new List<object>();
            if (parts != null && s.Damage != null)
                foreach (var h in s.Damage.Hits)
                {
                    var part = parts[h.Part];
                    Tally.Count("hit " + part.Kind);
                    hits.Add(new { part = $"{part.Kind} {part.Part}", added = R(h.Added, 2), now = h.After.ToString() });
                }
            Write(new { t = Seconds, ship = name, @event = "hit", id = s.Id, energy = R(s.Energy, 0), pierced = s.Damage?.Pierced, hits, pieces = s.Damage?.PieceHits.Count });
        }

        /// <summary>Once a second: how a ship sails, floats and fights.</summary>
        public void Sample(EntityShip ship, DuelTurn turn, int gunsReady, double range)
        {
            var w = ship.WindHere(ship.Pos.X, ship.Pos.Z);
            double angle = Sailing.WindAngle(w.X, w.Z, ship.Pos.Yaw, out int side), polar = Polar(ship, w);
            double share = polar > 0.01 ? ship.Speed / polar : double.NaN;
            double heel = ship.ServerHeel * GameMath.RAD2DEG, brace = ship.Brace * GameMath.RAD2DEG, swing = ship.YawRate * GameMath.RAD2DEG;

            var was = watched[ship.EntityId];
            bool steady = turn == DuelTurn.None && polar > 0.5 && Math.Abs(ship.Speed - was.Speed) < 0.05 && Math.Abs(swing) < 0.5;
            was.SteadyFor = steady ? was.SteadyFor + 1 : 0;
            was.Speed = ship.Speed;
            if (was.SteadyFor >= 3) Tally.Measure("share steady", share);

            Tally.Measure("speed", ship.Speed);
            Tally.Measure("sail", ship.SailFraction);
            Tally.Measure("leeway", ship.Leeway);
            Tally.Measure("rudder", ship.Rudder);
            Tally.Measure("yaw rate", swing);
            Tally.Measure("brace", brace);
            Tally.Measure("heel", heel);
            Tally.Measure("water", ship.Water);
            Tally.Measure("pumpers", ship.Pumpers);
            Tally.Measure("pumped", ship.PumpedRate);
            Tally.Measure("guns ready", gunsReady);
            Tally.Measure("range", range);
            Write(new
            {
                t = Seconds, ship = was.Name, x = R(ship.Pos.X, 1), y = R(ship.Pos.Y, 2), z = R(ship.Pos.Z, 1),
                heading = R(WindCompass.Bearing(Math.Sin(ship.Pos.Yaw), Math.Cos(ship.Pos.Yaw)), 0),
                windOff = R(angle, 0), windSide = side > 0 ? "starboard" : "port", wind = R(w.Strength, 2),
                set = ship.SailSet, sail = R(ship.SailFraction, 2), drawing = R(ship.SailsDrawing, 2),
                speed = R(ship.Speed, 2), polar = R(polar, 2), share = R(share, 2), leeway = R(ship.Leeway, 2),
                rudder = R(ship.Rudder, 2), swing = R(swing, 1), turn = turn == DuelTurn.None ? null : turn.ToString(), brace = R(brace, 0), heel = R(heel, 1),
                water = R(ship.Water, 2), rate = R(ship.WaterRate, 3), pumpers = ship.Pumpers, gunsReady, range = R(range, 1),
                aground = ship.Aground, waiting = ship.Waiting, anchored = ship.Anchored,
            });
            writer.Flush();
        }

        /// <summary>The speed her polar (and the wind on her hull) gives her now.</summary>
        public static double Polar(EntityShip ship, Wind w)
        {
            double target = Sailing.TargetSpeed(w.X, w.Z, ship.Pos.Yaw, ship.SailsDrawing, ship.MaxSpeedNow, ship.SailingNow);
            Sailing.Windage(w.X, w.Z, ship.Pos.Yaw, ship.SailsDrawing, ship.SailingNow, ship.Mod.Config.Windage, out double ahead, out _);
            return target + ahead * ship.SpeedFactorNow;
        }

        /// <summary>How it ended, the run's own figures, each mechanic, and what it cost the server.</summary>
        public IReadOnlyList<DuelTally.Verdict> Summary(string end, DuelTicks ticks, object figures)
        {
            var verdicts = Tally.Verdicts();
            Write(new { t = Seconds, summary = end, figures, meanRange = Mean("range"), meanSpeed = Mean("speed"), meanLeeway = Mean("leeway") });
            foreach (var v in verdicts) Write(new { mechanic = v.Mechanic, says = v.Says, why = v.Why });
            Write(new
            {
                ticks = ticks.Ticks, msBetween = R(ticks.Between.Mean("ms"), 1),
                shipsMs = R(ticks.Ships.Mean("ms"), 3), shipsMostMs = R(ticks.Ships.Max("ms"), 2),
                driverMs = R(ticks.Driver.Mean("ms"), 3), driverMostMs = R(ticks.Driver.Max("ms"), 2),
                serverMs = R(ticks.Server.Mean("ms"), 2), serverMostMs = R(ticks.Server.Max("ms"), 0),
            });
            writer.Flush();
            return verdicts;
        }

        double? Mean(string what) => Tally.Has(what) ? R(Tally.Mean(what), 2) : null;

        public void Dispose() => writer.Dispose();

        /// <summary>Rounded for the log; null for what isn't a number.</summary>
        public static double? R(double v, int digits) => double.IsFinite(v) ? Math.Round(v, digits) : null;
    }
}
