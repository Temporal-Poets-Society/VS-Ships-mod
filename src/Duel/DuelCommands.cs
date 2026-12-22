using System;
using Vintagestory.API.Common;
using Vintagestory.API.Config;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>The duel's switch in ModConfig/ships-dev.json (absent in play; <see cref="ShipsDevConfig"/> reads the same file).</summary>
    public class DuelDevConfig
    {
        /// <summary>True: /ships duel is there.</summary>
        public bool Duel;
    }

    /// <summary>
    /// /ships duel: ships that sail and fight by themselves (<see cref="DuelRun"/>), to see each mechanic work and what it
    /// costs. For development: only with <see cref="DuelDevConfig.Duel"/> and the controlserver privilege; a server's console
    /// may use it too.
    /// </summary>
    public partial class HansaMod
    {
        const string DuelShip = "nao";
        const float DuelSeconds = 300, PolarSeconds = 960;
        DuelRun duel;

        /// <summary>The /ships commands need a player, but for the duel's.</summary>
        static TextCommandResult PlayerOrDuel(TextCommandCallingArgs args) =>
            args.Caller.Player == null && args.RawArgs.PeekWord() != "duel" ? TextCommandResult.Error("Caller must be player") : TextCommandResult.Success();

        void RegisterDuelCommands(ICoreServerAPI api)
        {
            bool on = false;
            try { on = api.LoadModConfig<DuelDevConfig>("ships-dev.json")?.Duel == true; } catch (Exception) { }
            if (!on) return;
            api.Event.ServerRunPhase(EnumServerRunPhase.Shutdown, () => duel?.End("the server stopped"));
            var p = api.ChatCommands.Parsers;
            api.ChatCommands.GetOrCreate("ships")
                .BeginSubCommand("duel")
                    .WithDescription("(development) Ships that sail and fight by themselves, logged to Logs/ships-duel-*.log and ships-polar-*.log")
                    .RequiresPrivilege(Privilege.controlserver)
                    .BeginSubCommand("start")
                        .WithDescription("Two ships fight till one sinks: [ship] [seconds] [blocks apart] [x] [z] (absolute; without x and z ahead of you)")
                        .WithArgs(p.OptionalWord("ship"), p.OptionalDouble("seconds", DuelSeconds), p.OptionalDouble("apart", DuelTactics.Middle), p.OptionalDouble("x", double.NaN), p.OptionalDouble("z", double.NaN))
                        .HandleWith(args => StartRun(args, (double)args[3], (double)args[4], (def, x, z, tell) => new ShipDuel(sapi, this, def, (double)args[1], (double)args[2], x, z, tell)))
                    .EndSubCommand()
                    .BeginSubCommand("polar")
                        .WithDescription("One ship sails steady angles off the wind, both sides, her speed against her polar: [ship] [seconds] [x] [z] [sails: 1 up to her full sail]")
                        .WithArgs(p.OptionalWord("ship"), p.OptionalDouble("seconds", PolarSeconds), p.OptionalDouble("x", double.NaN), p.OptionalDouble("z", double.NaN), p.OptionalInt("sails", 0))
                        .HandleWith(args => StartRun(args, (double)args[2], (double)args[3], (def, x, z, tell) => new ShipPolar(sapi, this, def, (double)args[1], x, z, (int)args[4], tell)))
                    .EndSubCommand()
                    .BeginSubCommand("stop")
                        .WithDescription("End the run now; 'remove' takes its ships off the water too (also once it's over)")
                        .WithArgs(p.OptionalWord("remove"))
                        .HandleWith(StopRun)
                    .EndSubCommand()
                    .BeginSubCommand("status")
                        .WithDescription("How the run goes")
                        .HandleWith(_ => duel == null ? TextCommandResult.Error("No run.") : TextCommandResult.Success(duel.Status))
                    .EndSubCommand()
                    .BeginSubCommand("wind")
                        .WithDescription("A steady wind for the runs (needs Sea): <from, degrees> <strength, 0.6 a strong breeze>; strength 0 gives the weather back")
                        .WithArgs(p.Double("from"), p.Double("strength"))
                        .HandleWith(args => SteadyWind((double)args[0], (double)args[1]))
                    .EndSubCommand()
                .EndSubCommand();
        }

        TextCommandResult StartRun(TextCommandCallingArgs args, double x, double z, System.Func<ShipDefinition, double, double, Action<string>, DuelRun> begin)
        {
            var def = GetShip(args[0] as string ?? DuelShip);
            if (def == null) return TextCommandResult.Error(Lang.Get("ships:no-such-ship"));
            if (duel is { Over: false }) return TextCommandResult.Error("A run is on: /ships duel stop ends it.");
            var player = args.Caller.Player as IServerPlayer;
            if (double.IsNaN(x) || double.IsNaN(z))
            {
                if (player?.Entity == null) return TextCommandResult.Error("From the console give every argument, x and z too.");
                var (bx, bz) = HelmMath.Bow(player.Entity.Pos.Yaw);
                (x, z) = (player.Entity.Pos.X + bx * 48, player.Entity.Pos.Z + bz * 48);
            }
            duel = begin(def, x, z, line =>
            {
                Mod.Logger.Notification("[duel] " + line);
                player?.SendMessage(GlobalConstants.GeneralChatGroup, "Duel: " + line, EnumChatType.Notification);
            });
            return TextCommandResult.Success(duel.Status);
        }

        TextCommandResult StopRun(TextCommandCallingArgs args)
        {
            if (duel == null) return TextCommandResult.Error("No run.");
            duel.End("stopped");
            string status = duel.Status;
            if (args[0] as string == "remove") duel.Remove();
            return TextCommandResult.Success(status);
        }

        TextCommandResult SteadyWind(double from, double strength)
        {
            if (SeaLink == null) return TextCommandResult.Error("Only with Sea: without it the weather decides.");
            if (strength > 0) SeaLink.SetWindOverride(from, strength);
            else SeaLink.ClearWindOverride();
            return TextCommandResult.Success(strength > 0 ? $"Wind from {from:0} degrees, {strength:0.00}." : "The weather's own wind again.");
        }

        /// <summary>Is there room on the water for a ship of this design, at this surface (NaN: none)?</summary>
        internal bool FitsForDuel(ShipDefinition def, double x, double y, double z, double yaw) =>
            !double.IsNaN(y) && !EntityShip.PoseBlocked(sapi.World, def, x, y, z, yaw, 0) && KeelInWater(def, x, y, z, yaw, 0) && !OverlapsShip(def, x, z, yaw, 0);

        internal EntityShip SpawnForDuel(ShipDefinition def, double x, double y, double z, double yaw)
        {
            var ship = (EntityShip)sapi.World.ClassRegistry.CreateEntity(sapi.World.GetEntityType(new AssetLocation("ships", def.Code)));
            ship.Pos.SetPos(x, y, z);
            ship.Pos.Yaw = GameMath.Mod((float)yaw, GameMath.TWOPI);
            ship.PositionBeforeFalling.Set(x, y, z);
            ship.Attributes.SetString("origin", "playerplaced");
            sapi.World.SpawnEntity(ship);
            NoteLaunch(def, x, z, yaw, 0);
            return ship;
        }
    }
}
