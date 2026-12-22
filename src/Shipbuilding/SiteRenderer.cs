using System;
using System.Collections.Generic;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>Draws the sites near the player, and their shadows.</summary>
    public class SiteRenderer : IRenderer
    {
        readonly ICoreClientAPI capi;
        readonly Shipyard yard;
        readonly Dictionary<EntityShipSite, (SiteMesh Mesh, int Version)> meshes = new();
        readonly Matrixf model = new(), withHer = new();
        readonly float[] projection = new float[16], view = new float[16], mvp = new float[16];
        bool shadowsFailed;

        public double RenderOrder => 0.45;
        public int RenderRange => 999;

        public SiteRenderer(ICoreClientAPI capi, Shipyard yard)
        {
            this.capi = capi; this.yard = yard;
            foreach (var stage in new[] { EnumRenderStage.Opaque, EnumRenderStage.ShadowFar, EnumRenderStage.ShadowNear }) capi.Event.RegisterRenderer(this, stage, "ships-sites");
        }

        public void Forget(EntityShipSite site)
        {
            if (meshes.Remove(site, out var m)) m.Mesh.Dispose();
        }

        /// <summary>The faces a site draws now, for the tests of its cost.</summary>
        public int Quads(EntityShipSite site) => meshes.TryGetValue(site, out var m) ? m.Mesh.Quads : 0;

        public void OnRenderFrame(float dt, EnumRenderStage stage)
        {
            var player = capi.World.Player?.Entity;
            if (player == null || yard.Sites.Count == 0) return;
            if (stage == EnumRenderStage.Opaque) Draw(player);
            else if (!shadowsFailed) Shadows(player, stage == EnumRenderStage.ShadowFar);
        }

        SiteMesh Follow(EntityShipSite site)
        {
            meshes.TryGetValue(site, out var m);
            if (m.Mesh != null && m.Version == site.Version) return m.Mesh;
            m.Mesh ??= new SiteMesh(capi, site.Plan);
            m.Mesh.Update(site);
            meshes[site] = (m.Mesh, site.Version);
            return m.Mesh;
        }

        /// <summary>Her frame in front of the camera, and whether any of it can be seen.</summary>
        bool Place(EntityShipSite site, EntityPlayer player)
        {
            var f = site.Frame;
            var b = site.Plan.Bounds;
            var mid = f.ToWorld((b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2, 0);
            double far = capi.World.Player.WorldData.DesiredViewDistance + 64, dx = mid.X - player.CameraPos.X, dz = mid.Z - player.CameraPos.Z;
            if (dx * dx + dz * dz > far * far) return false;
            ShipFrame.ModelMatrix(model, f.X - player.CameraPos.X, f.Y - player.CameraPos.Y, f.Z - player.CameraPos.Z, f.Yaw, 0, 0);
            if (capi.World.GetEntityById(site.Progress.ShipId) is EntityShip ship)
                ShipFrame.ModelMatrix(withHer, ship.RenderPos.X - player.CameraPos.X, ship.RenderPos.Y - player.CameraPos.Y, ship.RenderPos.Z - player.CameraPos.Z, ship.RenderYaw, ship.Pitch, ship.Roll);
            else withHer.Set(model.Values);
            return site.Progress.Now.Work == "launch" || capi.Render.DefaultFrustumCuller.SphereInFrustum(mid.X, mid.Y, mid.Z, 32);
        }

        void Draw(EntityPlayer player)
        {
            var rapi = capi.Render;
            foreach (var site in yard.Sites)
            {
                if (!Place(site, player)) continue;
                var mesh = Follow(site);
                var light = site.Frame.ToWorld(0, site.Plan.Bounds[1][1], 0);
                rapi.GlToggleBlend(false);
                rapi.GlDisableCullFace();
                var prog = rapi.PreparedStandardShader((int)light.X, (int)light.Y, (int)light.Z);
                prog.ViewMatrix = rapi.CameraMatrixOriginf;
                prog.ProjectionMatrix = rapi.CurrentProjectionMatrix;
                prog.ModelMatrix = model.Values;
                foreach (var part in mesh.Meshes(false)) rapi.RenderMultiTextureMesh(part, "tex");
                prog.ModelMatrix = withHer.Values;
                foreach (var part in mesh.Meshes(true)) rapi.RenderMultiTextureMesh(part, "tex");
                prog.Stop();
                rapi.GlEnableCullFace();
            }
        }

        void Shadows(EntityPlayer player, bool far)
        {
            var rapi = capi.Render;
            if (rapi.ShaderUniforms == null || rapi.ShaderUniforms.DropShadowIntensity <= 0.01f || ShipRenderer.ShadowProgram(rapi) is not IShaderProgram prog) return;
            var before = rapi.CurrentActiveShader;
            try
            {
                if (before != prog) { before?.Stop(); prog.Use(); }
                Array.Copy(rapi.CurrentProjectionMatrix, projection, 16);
                Array.Copy(rapi.CurrentModelviewMatrix, view, 16);
                if (prog.HasUniform("origin")) prog.Uniform("origin", 0f, 0f, 0f);
                rapi.GlDisableCullFace();
                foreach (var site in yard.Sites)
                {
                    if (!meshes.TryGetValue(site, out var m) || !Place(site, player)) continue;
                    foreach (bool slides in new[] { false, true })
                    {
                        ShipShadows.ShadowMvp(mvp, projection, view, (slides ? withHer : model).Values, far ? ShipShadows.FarDepthPush : ShipShadows.NearDepthPush);
                        prog.UniformMatrix("mvpMatrix", mvp);
                        foreach (var part in m.Mesh.Meshes(slides)) rapi.RenderMultiTextureMesh(part, "tex2d");
                    }
                }
            }
            catch (Exception e)
            {
                shadowsFailed = true;
                capi.Logger.Error("[ships] A site's shadow failed; it casts none until the game is restarted: {0}", e);
            }
            finally
            {
                if (rapi.CurrentShadowProjectionMatrix is float[] chunks) prog.UniformMatrix("mvpMatrix", chunks);
                if (before != prog) { prog.Stop(); before?.Use(); }
            }
        }

        public void Dispose()
        {
            foreach (var stage in new[] { EnumRenderStage.Opaque, EnumRenderStage.ShadowFar, EnumRenderStage.ShadowNear }) capi.Event.UnregisterRenderer(this, stage);
            foreach (var (mesh, _) in meshes.Values) mesh.Dispose();
            meshes.Clear();
        }
    }
}