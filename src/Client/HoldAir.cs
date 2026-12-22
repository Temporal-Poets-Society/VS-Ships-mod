using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// The mist that lies on the sea in damp weather (vanilla's flat fog) thickens with the depth under sea level: a hold below
    /// the waterline was white with it from end to end. While the eyes are in the dry inside of a ship there is none.
    /// </summary>
    sealed class HoldAir
    {
        const float Seconds = 0.6f;
        readonly ICoreClientAPI capi;
        readonly ShipDrySpaces dry;
        readonly System.Func<EntityPlayer, Vec3d> eyes;
        readonly AmbientModifier air = new AmbientModifier { FlatFogDensity = WeightedFloat.New(0, 0) }.EnsurePopulated();

        public HoldAir(ICoreClientAPI capi, ShipDrySpaces dry, System.Func<EntityPlayer, Vec3d> eyes)
        {
            this.capi = capi;
            this.dry = dry;
            this.eyes = eyes;
            // (after the weather's own, which it answers)
            capi.Event.LevelFinalize += () => capi.Ambient.CurrentModifiers["ships-hold"] = air;
            capi.Event.RegisterGameTickListener(Tick, 50);
        }

        void Tick(float dt)
        {
            var ep = capi.World?.Player?.Entity;
            if (ep == null) return;
            var at = eyes(ep);
            float to = dry.Any && ep.Pos.Dimension == 0 && dry.IsDry(at.X, at.Y, at.Z) ? 1 : 0, w = air.FlatFogDensity.Weight;
            if (w != to) air.FlatFogDensity.Weight = to > w ? System.Math.Min(to, w + dt / Seconds) : System.Math.Max(to, w - dt / Seconds);
        }
    }
}
