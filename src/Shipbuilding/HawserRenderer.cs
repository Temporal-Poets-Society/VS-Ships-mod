using System;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>The hawser a ship just launched lies to, from her bow to a post on the shore.</summary>
    public class HawserRenderer : IRenderer
    {
        const int Lengths = 24, Sides = 6;
        const double Radius = 0.05, Sag = 0.05, PostHeight = 1.1, PostHalf = 0.14;
        /// <summary>How much of the rope one tile of its texture covers (blocks).</summary>
        const float Tile = 0.5f;

        readonly ICoreClientAPI capi;
        readonly Matrixf model = new();
        MeshRef rope;
        MultiTextureMeshRef post;
        TextureAtlasPosition hemp;

        public double RenderOrder => 0.46;
        public int RenderRange => 999;

        public HawserRenderer(ICoreClientAPI capi)
        {
            this.capi = capi;
            capi.Event.RegisterRenderer(this, EnumRenderStage.Opaque, "ships-hawser");
        }

        public void OnRenderFrame(float dt, EnumRenderStage stage)
        {
            var player = capi.World.Player?.Entity;
            if (player == null || capi.ModLoader.GetModSystem<HansaMod>().Client is not { } client) return;
            foreach (var ship in client.Ships)
                if (ship.HawserPost is { } at && ship.Def.Outfit.Hawse is { } hawse && ship.Pos.Dimension == player.Pos.Dimension && at.DistanceTo(player.CameraPos) < 200) Draw(ship, hawse, at, player.CameraPos);
        }

        void Draw(EntityShip ship, double[] hawse, Vec3d at, Vec3d camera)
        {
            var rapi = capi.Render;
            if (post == null) Make();
            ShipFrame.ToWorld(ship.RenderYaw, ship.Pitch, ship.Roll, hawse[0], hawse[1], hawse[2], out double x, out double y, out double z);
            var run = new Vec3d(ship.RenderPos.X + x - at.X, ship.RenderPos.Y + y - at.Y, ship.RenderPos.Z + z - at.Z);
            var mesh = Rope(new Vec3d(0, PostHeight - 0.25, 0), run);
            if (rope == null) rope = rapi.UploadMesh(mesh); else rapi.UpdateMesh(rope, mesh);

            rapi.GlDisableCullFace();
            var prog = rapi.PreparedStandardShader((int)Math.Floor(at.X), (int)Math.Floor(at.Y + 1), (int)Math.Floor(at.Z));
            prog.ViewMatrix = rapi.CameraMatrixOriginf;
            prog.ProjectionMatrix = rapi.CurrentProjectionMatrix;
            prog.ModelMatrix = model.Identity().Translate(at.X - camera.X, at.Y - camera.Y, at.Z - camera.Z).Values;
            rapi.RenderMultiTextureMesh(post, "tex");
            prog.Tex2D = hemp.atlasTextureId;
            rapi.RenderMesh(rope);
            prog.Stop();
            rapi.GlEnableCullFace();
        }

        void Make()
        {
            capi.BlockTextureAtlas.GetOrInsertTexture(new AssetLocation("game:item/resource/rope"), out _, out hemp);
            capi.BlockTextureAtlas.GetOrInsertTexture(new AssetLocation("game:block/wood/bark/oak"), out _, out var bark);
            var box = CubeMeshUtil.GetCube((float)PostHalf, (float)(PostHeight + 0.5) / 2, new Vec3f(0, (float)(PostHeight - 0.5) / 2, 0));
            Array.Fill(box.Rgba, (byte)255);
            box.SetTexPos(bark);
            box.Flags = new int[box.VerticesCount];
            for (int v = 0; v < box.VerticesCount; v++) box.Flags[v] = VertexFlags.PackNormal(BlockFacing.ALLFACES[v / 4].Normalf);
            post = capi.Render.UploadMultiTextureMesh(box);
        }

        /// <summary>A rope hanging between two points.</summary>
        MeshData Rope(Vec3d from, Vec3d to)
        {
            var mesh = new MeshData(Lengths * Sides * 4, Lengths * Sides * 6, false, true, true, true);
            double run = from.DistanceTo(to), sag = run * Sag;
            Vec3d At(int n)
            {
                double t = n / (double)Lengths;
                return new Vec3d(from.X + (to.X - from.X) * t, from.Y + (to.Y - from.Y) * t - 4 * sag * t * (1 - t), from.Z + (to.Z - from.Z) * t);
            }
            var across = new Vec3d(to.Z - from.Z, 0, from.X - to.X).Normalize();
            float u2 = hemp.x1 + (hemp.x2 - hemp.x1) / Sides, v2 = hemp.y1 + (hemp.y2 - hemp.y1) * (float)Math.Min(1, run / Lengths / Tile);
            for (int n = 0; n < Lengths; n++)
            {
                Vec3d a = At(n), b = At(n + 1);
                for (int s = 0; s < Sides; s++)
                {
                    int first = mesh.VerticesCount;
                    void Corner(Vec3d p, int side, float u, float v)
                    {
                        double w = side * Math.PI * 2 / Sides, h = Math.Cos(w), up = Math.Sin(w);
                        mesh.AddWithFlagsVertex((float)(p.X + across.X * h * Radius), (float)(p.Y + up * Radius), (float)(p.Z + across.Z * h * Radius), u, v, -1,
                            VertexFlags.PackNormal(across.X * h, up, across.Z * h));
                    }
                    Corner(a, s, hemp.x1, hemp.y1);
                    Corner(a, s + 1, u2, hemp.y1);
                    Corner(b, s + 1, u2, v2);
                    Corner(b, s, hemp.x1, v2);
                    mesh.AddIndices(first, first + 1, first + 2, first, first + 2, first + 3);
                }
            }
            return mesh;
        }

        public void Dispose()
        {
            capi.Event.UnregisterRenderer(this, EnumRenderStage.Opaque);
            rope?.Dispose();
            post?.Dispose();
        }
    }
}
