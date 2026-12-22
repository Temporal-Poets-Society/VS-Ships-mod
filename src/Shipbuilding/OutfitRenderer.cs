using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Client;

namespace Hansa
{
    /// <summary>
    /// Her fixed timbers fitted afloat (<see cref="Hansa.Outfit"/>): a ship that has them all draws them as one mesh; one being fitted out
    /// a mesh for each step she has, and of the step in hand the timbers that stand.
    /// </summary>
    public partial class ShipRenderer
    {
        class Fitted
        {
            public int Version = -1;
            public readonly MultiTextureMeshRef[] Standing = new MultiTextureMeshRef[2];

            public void Dispose()
            {
                foreach (var mesh in Standing) mesh?.Dispose();
                Standing[0] = Standing[1] = null;
            }
        }

        readonly Dictionary<long, Fitted> fitted = new();

        void DrawOutfit(IRenderAPI rapi, EntityShip ship, Meshes m, bool inside, bool shadow)
        {
            if (ship.Def.Outfit == null || m.File == null) return;
            foreach (var mesh in OutfitMeshes(ship, m, inside))
                if (shadow) CastShadow(rapi, mesh, null); else Draw(rapi, mesh);
        }

        IEnumerable<MultiTextureMeshRef> OutfitMeshes(EntityShip ship, Meshes m, bool inside)
        {
            var outfit = ship.Outfit;
            if (outfit == null || outfit.Finished)
            {
                yield return OutfitSteps(ship.Def, m, 0, outfit?.Done ?? ship.Def.Outfit.Steps.Length, inside);
                yield break;
            }
            for (int s = 0; s < outfit.Done; s++) yield return OutfitSteps(ship.Def, m, s, s + 1, inside);
            yield return Standing(ship, m, inside);
        }

        /// <summary>The timbers of the steps from one up to another, as one mesh of the design's (null: they have none here).</summary>
        MultiTextureMeshRef OutfitSteps(ShipDefinition def, Meshes m, int from, int to, bool inside)
        {
            string key = OutfitDef.Group($"{from}-{to}", inside);
            if (m.Skin.TryGetValue(key, out var mesh)) return mesh;
            var quads = def.Outfit.Steps[from..to].SelectMany(s => m.File.Groups.GetValueOrDefault(OutfitDef.Group(s.Code, inside)) ?? System.Array.Empty<float[]>()).ToArray();
            return m.Skin[key] = BuildSkin(quads, m.Tex);
        }

        /// <summary>What stands of the step in hand, built again as more is put in.</summary>
        MultiTextureMeshRef Standing(EntityShip ship, Meshes m, bool inside)
        {
            if (!fitted.TryGetValue(ship.EntityId, out var f)) fitted[ship.EntityId] = f = new Fitted();
            if (f.Version != ship.Outfit.Version)
            {
                f.Dispose();
                f.Version = ship.Outfit.Version;
                string step = ship.Def.Outfit.Steps[ship.Outfit.Done].Code;
                for (int side = 0; side < 2; side++)
                {
                    string group = OutfitDef.Group(step, side == 1);
                    if (!m.File.Groups.TryGetValue(group, out var quads)) continue;
                    var q = m.File.OutfitQuads[group];
                    var stands = ship.Outfit.Standing(q);
                    f.Standing[side] = BuildSkin(quads.Where((_, i) => stands[q.Of(i)]).ToArray(), m.Tex);
                }
            }
            return f.Standing[inside ? 1 : 0];
        }
    }
}
