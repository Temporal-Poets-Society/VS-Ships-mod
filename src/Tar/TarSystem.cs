using System;
using Newtonsoft.Json.Linq;
using Vintagestory.API.Common;

namespace TarBurning
{
    /// <summary>
    /// Pine tar burned in a covered pit (SH-0050). This folder and assets/tarburning know nothing of ships and have an asset
    /// domain of their own, so they can become a mod of their own without changing a block or item code in a world.
    ///
    /// Two pits, as the real ones were (the author, 20 December 2026): a barrel right under the pit, with the game's plank slab
    /// for a floor; and a clay drain with log pipes that lead out to a barrel. Who does what: <see cref="BlockEntityTarPit"/> stands
    /// behind the game's charcoal pit block, on vanilla's BlockEntityCharcoalPit, and burns the tar wood; <see cref="TarBurn"/>
    /// reckons the amounts; <see cref="TarDrain"/> finds the way out; <see cref="TarVessels"/> fills what stands there;
    /// <see cref="BlockTarPipe"/> joins its neighbours, <see cref="BlockTarDrain"/> has one way out. No Harmony patches. The numbers: <see cref="TarConfig"/>.
    /// </summary>
    public class TarSystem : ModSystem
    {
        public const string ConfigFile = "tarburning.json";
        public static readonly AssetLocation
            TarCode = new("game", "tarportion"), TarWoodCode = new("tarburning", "tarwood");

        /// <summary>The server's numbers (a client has the defaults and uses none).</summary>
        public TarConfig Config { get; private set; } = new();

        public static TarSystem Of(ICoreAPI api) => api.ModLoader.GetModSystem<TarSystem>();

        public override void Start(ICoreAPI api)
        {
            api.RegisterBlockClass("TarDrain", typeof(BlockTarDrain));
            api.RegisterBlockClass("TarPipe", typeof(BlockTarPipe));
            api.RegisterBlockBehaviorClass("TarPitName", typeof(BehaviorTarPitName));
            api.RegisterBlockEntityClass("TarPit", typeof(BlockEntityTarPit));
        }

        public override void AssetsFinalize(ICoreAPI api)
        {
            if (api.Side != EnumAppSide.Server) return;
            try
            {
                var read = api.LoadModConfig<TarConfig>(ConfigFile);
                if (read == null) api.StoreModConfig(read = new TarConfig(), ConfigFile);
                Config = read.Checked();
            }
            catch (Exception e)
            {
                api.Logger.Warning("[tarburning] {0} cannot be read, the default numbers are used: {1}", ConfigFile, e.Message);
            }
            // vanilla's pit reads each wood's charcoal from this attribute
            if (api.World.GetItem(TarWoodCode)?.Attributes?.Token is JObject attributes)
                attributes["efficiency"] = new JObject { ["avg"] = Config.CharcoalShare, ["var"] = Config.CharcoalSpread };
        }
    }
}
