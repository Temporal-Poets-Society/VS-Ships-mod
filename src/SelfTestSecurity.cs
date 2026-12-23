using System;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// (SH-0057 to SH-0059, security review of 21 December 2026) The review's fixes on a launched ship of this build:
    /// a stair's beam planks (SelfTestBeams); what a player taken off her crew keeps (SelfTestAccess); nearly full bags and places aboard (SelfTestBags). In the full run after the hearth's interaction test; alone as the group
    /// "security".
    /// </summary>
    public partial class SelfTest
    {
        void SecurityWorks(HansaMod mod, ShipDefinition def, BlockPos spawn, double wy, Action then)
        {
            var type = sapi.World.GetEntityType(new AssetLocation("ships", def.Code));
            var ship = (EntityShip)sapi.World.ClassRegistry.CreateEntity(type);
            ship.Pos.SetPos(spawn.X - 25.5, wy, spawn.Z + .5);
            ship.Pos.Yaw = (float)(Math.PI / 2);
            sapi.World.SpawnEntity(ship);
            try { BeamPlanksOnlyWhenPlaced(ship); }
            catch (Exception e) { Check(false, "SH-0057: " + e); }
            ship.Die(EnumDespawnReason.Removed);
            AccessWorks(mod, def, spawn, wy, () => BagsAndPlaces(mod, def, spawn, wy, then));
        }
    }
}
