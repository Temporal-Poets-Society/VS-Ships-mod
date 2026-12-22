using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>The client's part of the shipyard: drawing, the hands, the slip's outline, and the crosshair on sites.</summary>
    public class SiteClient
    {
        readonly ICoreClientAPI capi;
        readonly Shipyard yard;
        readonly AABBIntersectionTest tester;
        public readonly SiteRenderer Renderer;
        public readonly SiteHands Hands;
        readonly HawserRenderer hawsers;

        public SiteClient(ICoreClientAPI capi, Shipyard yard)
        {
            this.capi = capi; this.yard = yard;
            tester = new AABBIntersectionTest(capi.World as IWorldIntersectionSupplier);
            Renderer = new SiteRenderer(capi, yard);
            Hands = new SiteHands(capi);
            hawsers = new HawserRenderer(capi);
            new SlipOutline(capi);
            capi.Event.RegisterGameTickListener(_ => ReadyForLaunch(), 1000);
        }

        /// <summary>The finished ship's meshes are made while her seams are being done, so that she does not appear late on the ways.</summary>
        void ReadyForLaunch()
        {
            foreach (var site in yard.Sites)
                if (site.Plan != null && site.Progress.Now.Surface != null) capi.ModLoader.GetModSystem<ShipClientSystem>().PreloadDesign(site.Plan.Code);
        }

        public void Added(EntityShipSite site) { }

        public void Removed(EntityShipSite site) => Renderer.Forget(site);

        /// <summary>After the game's own selection ray (Patches.RayTracePostfix): a site the ray meets nearer than what it found becomes the selection.</summary>
        public void Pick(Ray ray, ref BlockSelection block, ref EntitySelection entity, EntityFilter filter)
        {
            foreach (var site in yard.Sites)
            {
                int timber = 0;
                if (!site.Alive || !filter(site) || !site.IntersectsRay(ray, tester, out double d, ref timber) || ShipClientSystem.Nearer(ray, block, entity, d)) continue;
                block = null;
                entity = new EntitySelection
                {
                    Entity = site, Position = site.Pos.XYZ, Face = tester.hitOnBlockFace, SelectionBoxIndex = timber,
                    HitPosition = tester.hitPosition.SubCopy(site.Pos.X, site.Pos.Y, site.Pos.Z)
                };
            }
        }

        public void Dispose()
        {
            Renderer.Dispose();
            hawsers.Dispose();
        }
    }
}