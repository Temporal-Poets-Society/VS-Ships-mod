using System;
using System.Diagnostics;
using HarmonyLib;
using Vintagestory.API.Common;
using Vintagestory.API.Server;
using Vintagestory.Server;

namespace Hansa
{
    /// <summary>
    /// What a run costs the server, in ms a tick: all ships' own ticks (measured round <see cref="EntityShip.OnGameTick"/>,
    /// patched only while this lives), the run's driver, and the whole server tick's work by the engine's own figures
    /// (whole milliseconds, its sleep left out).
    /// </summary>
    public sealed class DuelTicks : IDisposable
    {
        const string PatchId = "ships-duel-ticks";
        static long shipTime;

        readonly ServerMain server;
        readonly Harmony harmony = new(PatchId);

        public readonly DuelTally Ships = new(), Driver = new(), Server = new(), Between = new();
        public long Ticks { get; private set; }

        public DuelTicks(ICoreServerAPI sapi)
        {
            server = sapi.World as ServerMain;
            shipTime = 0;
            harmony.Patch(AccessTools.Method(typeof(EntityShip), nameof(EntityShip.OnGameTick)),
                new HarmonyMethod(typeof(DuelTicks), nameof(Before)), new HarmonyMethod(typeof(DuelTicks), nameof(After)));
        }

        static void Before(out long __state) => __state = Stopwatch.GetTimestamp();

        static void After(EntityShip __instance, long __state)
        {
            if (__instance.Api?.Side == EnumAppSide.Server) shipTime += Stopwatch.GetTimestamp() - __state;
        }

        static double Ms(long time) => time * 1000.0 / Stopwatch.Frequency;

        /// <summary>Once every server tick; since: when the driver began this one (Stopwatch.GetTimestamp).</summary>
        public void Tick(float dt, long since)
        {
            Ticks++;
            Ships.Measure("ms", Ms(shipTime));
            shipTime = 0;
            Driver.Measure("ms", Ms(Stopwatch.GetTimestamp() - since));
            Between.Measure("ms", dt * 1000);
            if (server == null) return;
            var stats = server.StatsCollector[server.StatsCollectorIndex];
            Server.Measure("ms", stats.tickTimes[(stats.tickTimeIndex + stats.tickTimes.Length - 1) % stats.tickTimes.Length]);
        }

        public void Dispose() => harmony.UnpatchAll(PatchId);
    }
}
