using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// A run of ships that sail themselves (a duel, a polar): loads its water, puts its ships on it, ticks them, logs them
    /// every second, and at its end brings them to, writes the summary and lets go of everything it held.
    /// </summary>
    public abstract class DuelRun
    {
        /// <summary>Seconds the chunks are given to load (they may have to be generated).</summary>
        const double LoadWithin = 240;
        /// <summary>Chunks are kept this near a ship: farther than she looks ahead (blocks).</summary>
        protected const double KeepNear = 112;

        protected readonly HansaMod Mod;
        protected readonly ShipDefinition Def;
        protected readonly DuelGround Ground;
        protected readonly DuelLog Log;
        protected readonly List<DuelCaptain> Captains = new();
        readonly ICoreServerAPI sapi;
        readonly DuelTicks ticks;
        readonly double seconds;
        readonly Action<string> tell;
        readonly long listener;
        double waited, sailed, sinceSecond;
        bool under;

        public bool Over { get; private set; }

        protected DuelRun(ICoreServerAPI sapi, HansaMod mod, ShipDefinition def, double seconds, double x, double z, double load, string kind, Action<string> tell)
        {
            (this.sapi, Mod, Def, this.seconds, this.tell) = (sapi, mod, def, seconds, tell);
            Ground = new DuelGround(sapi, def, x, z);
            Log = new DuelLog(sapi, mod, kind);
            ticks = new DuelTicks(sapi);
            Ground.Hold(x, z, load);
            listener = sapi.Event.RegisterGameTickListener(Tick, Failed, 1);
            Log.Write(new { run = kind, ship = def.Code, seconds, x, z, speedMultiplier = mod.Config.SpeedMultiplier, pointCloser = mod.Config.PointCloser, sea = mod.SeaLink != null });
        }

        /// <summary>Put the ships on the water (its chunks are loaded). Null, or why not.</summary>
        protected abstract string Launch();
        protected abstract void Sail(float dt);
        /// <summary>Null, or how it ended.</summary>
        protected abstract string EverySecond();
        /// <summary>The run's own figures for the summary.</summary>
        protected abstract object Figures { get; }
        protected virtual void Ended() { }

        void Failed(Exception e)
        {
            Mod.Mod.Logger.Error("A run of /ships duel failed: {0}", e);
            End("failed: " + e.Message);
        }

        void Tick(float dt)
        {
            if (Over) return;
            if (!under) { GetUnderWay(dt); return; }
            long since = Stopwatch.GetTimestamp();
            sailed += dt;
            Sail(dt);
            Log.Look(Captains.Select(c => c.Ship));
            string end = null;
            if ((sinceSecond += dt) >= 1)
            {
                sinceSecond = 0;
                foreach (var c in Captains) Ground.Hold(c.Ship.Pos.X, c.Ship.Pos.Z, KeepNear);
                end = EverySecond() ?? (sailed >= seconds ? "time is up" : null);
            }
            ticks.Tick(dt, since);
            if (end != null) End(end);
        }

        void GetUnderWay(float dt)
        {
            waited += dt;
            if (Ground.Pending > 0 && waited < LoadWithin) return;
            string problem = Ground.Pending > 0 ? $"{Ground.Pending} chunk columns would not load" : Launch();
            if (problem != null) { End(problem); return; }
            under = true;
            tell($"under way: {Captains.Count} x {Def.Code} at {Ground.X:0}, {Ground.Z:0}");
        }

        protected DuelCaptain Put(string name, double x, double z, double yaw)
        {
            var ship = Mod.SpawnForDuel(Def, x, Ground.Surface(x, z), z, yaw);
            ship.AlwaysActive = true;
            Log.Watch(ship, name);
            Log.Event(ship, "launched", new { id = ship.EntityId, x = DuelLog.R(x, 1), z = DuelLog.R(z, 1) });
            var captain = new DuelCaptain(ship, Log);
            Captains.Add(captain);
            return captain;
        }

        public void End(string how)
        {
            if (Over) return;
            Over = true;
            sapi.Event.UnregisterGameTickListener(listener);
            Ended();
            foreach (var c in Captains)
            {
                c.BringTo();
                c.Ship.AlwaysActive = false;
            }
            var verdicts = Log.Summary(how, ticks, Figures);
            Log.Dispose();
            ticks.Dispose();
            Ground.Release();
            string Those(System.Func<DuelTally.Verdict, bool> which) => string.Join(", ", verdicts.Where(which).Select(v => v.Mechanic).DefaultIfEmpty("none"));
            tell($"over after {sailed:0} s: {how}. Works: {Those(v => v.Tried && v.Works)}. Does not: {Those(v => v.Tried && !v.Works)}. Not tried: {Those(v => !v.Tried)}. " +
                 $"A tick: ships {ticks.Ships.Mean("ms"):0.00} ms (most {ticks.Ships.Max("ms"):0.0}), server {ticks.Server.Mean("ms"):0.0} ms (most {ticks.Server.Max("ms"):0}). Log: {Log.File}");
        }

        /// <summary>Take the run's ships off the water.</summary>
        public void Remove()
        {
            foreach (var c in Captains)
                if (c.Ship.Alive) sapi.World.DespawnEntity(c.Ship, new EntityDespawnData { Reason = EnumDespawnReason.Removed });
        }

        public string Status
        {
            get
            {
                string state = Over ? $"over after {sailed:0} s" : under ? $"sailing, {sailed:0} of {seconds:0} s" : $"loading, {Ground.Pending} chunk columns to go";
                var ships = Captains.Select(c => $"; {c.Ship.EntityId} at {c.Ship.Pos.X:0}, {c.Ship.Pos.Z:0}: {c.Ship.Speed:0.0} blocks/s, water {c.Ship.Water:0.0} t, {c.Ship.Stage}");
                return $"{state}{string.Concat(ships)}. Log: {Log.File}";
            }
        }
    }
}
