using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// What is drawn of one site. Her timbers lie in sections, each of one step and one lot of the yard and a few thousand faces at most;
    /// a section is made anew when a timber of it is set or struck or a block of it is tarred, and the rest stay as they are.
    /// </summary>
    public class SiteMesh
    {
        const int MostQuads = 3000;

        sealed class Section
        {
            public int From, To;                                 // timbers
            public int Signature;                                // of what it was last made of
            public MultiTextureMeshRef Mesh;
            public bool WithHer;                                 // slides with her at the launch
        }

        readonly ICoreClientAPI capi;
        readonly SitePlan plan;
        readonly SiteGeometry geometry;
        readonly TextureAtlasPosition[][] textures;
        readonly List<Section> sections = new();

        /// <summary>Faces drawn now.</summary>
        public int Quads { get; private set; }

        public SiteMesh(ICoreClientAPI capi, SitePlan plan)
        {
            this.capi = capi; this.plan = plan;
            geometry = plan.Geometry;
            textures = Array.ConvertAll(plan.Looks, l => Array.ConvertAll(l.Textures, name =>
            {
                capi.BlockTextureAtlas.GetOrInsertTexture(AssetLocation.Create(name), out _, out var at);
                return at;
            }));
            var t = plan.Timbers;
            for (int i = 0; i < t.Count;)
            {
                int j = i + 1;
                while (j < t.Count && t.Step[j] == t.Step[i] && t.Until[j] == t.Until[i] && plan.From[j] == plan.From[i] && geometry.FirstQuad[j + 1] - geometry.FirstQuad[i] < MostQuads) j++;
                sections.Add(new Section { From = i, To = j, WithHer = t.Kind[i] == "cradle" });
                i = j;
            }
        }

        /// <summary>Follow the site: make the sections anew that changed.</summary>
        public void Update(EntityShipSite site)
        {
            int inside = SiteSeams.InsideLook(site.Progress);
            Quads = 0;
            foreach (var s in sections)
            {
                int signature = Signature(site, s, inside);
                if (signature != s.Signature)
                {
                    s.Signature = signature;
                    s.Mesh?.Dispose();
                    var data = signature == 0 ? null : Make(site, s, inside);
                    s.Mesh = data == null ? null : capi.Render.UploadMultiTextureMesh(data);
                }
            }
        }

        /// <summary>A number for what a section shows; 0 for nothing.</summary>
        int Signature(EntityShipSite site, Section s, int inside)
        {
            int standing = 0, hash = 17;
            for (int i = s.From; i < s.To; i++)
            {
                if (!site.Standing[i]) continue;
                standing++;
                hash = hash * 31 + i;
                for (int q = geometry.FirstQuad[i]; q < geometry.FirstQuad[i + 1]; q++)
                    if (Level(site, q, inside) is int n && n > 0) hash = hash * 31 + n;
            }
            if (standing == 0) return 0;
            for (int i = s.From; i < s.To; i++) if (site.Standing[i]) Quads += geometry.FirstQuad[i + 1] - geometry.FirstQuad[i];
            return hash == 0 ? 1 : hash;
        }

        /// <summary>Which of its looks a face has now.</summary>
        int Level(EntityShipSite site, int quad, int inside)
        {
            var look = plan.Looks[geometry.Looks[quad]];
            if (look.On == null) return 0;
            int n = look.On == "inside" ? inside : SiteSeams.Look(site.Progress.Worked[look.On][geometry.Patches[quad]]);
            return Math.Min(n, look.Textures.Length - 1);
        }

        MeshData Make(EntityShipSite site, Section s, int inside)
        {
            int n = 0;
            for (int i = s.From; i < s.To; i++) if (site.Standing[i]) n += geometry.FirstQuad[i + 1] - geometry.FirstQuad[i];
            if (n == 0) return null;
            var md = new MeshData(n * 4, n * 6, false, true, true, true);
            for (int i = s.From; i < s.To; i++)
            {
                if (!site.Standing[i]) continue;
                for (int q = geometry.FirstQuad[i]; q < geometry.FirstQuad[i + 1]; q++)
                {
                    var tp = textures[geometry.Looks[q]][Level(site, q, inside)];
                    float du = (tp.x2 - tp.x1) / 16f / 1024f, dv = (tp.y2 - tp.y1) / 16f / 1024f;
                    int flags = VertexFlags.PackNormal(geometry.Normals[q * 3] / 127f, geometry.Normals[q * 3 + 1] / 127f, geometry.Normals[q * 3 + 2] / 127f), b = md.VerticesCount;
                    for (int k = 0; k < 4; k++)
                    {
                        int p = q * 12 + k * 3, u = q * 8 + k * 2;
                        md.AddWithFlagsVertex(geometry.Places[p] / 1000f, geometry.Places[p + 1] / 1000f, geometry.Places[p + 2] / 1000f,
                            tp.x1 + geometry.TexturePlaces[u] * du, tp.y1 + geometry.TexturePlaces[u + 1] * dv, -1, flags);
                    }
                    md.AddIndices(b, b + 1, b + 2, b, b + 2, b + 3);
                    md.AddTextureId(tp.atlasTextureId);
                }
            }
            return md;
        }

        /// <summary>What is drawn, on the slip or (withHer) what slides with her.</summary>
        public IEnumerable<MultiTextureMeshRef> Meshes(bool withHer)
        {
            foreach (var s in sections) if (s.Mesh != null && s.WithHer == withHer) yield return s.Mesh;
        }

        public void Dispose()
        {
            foreach (var s in sections) s.Mesh?.Dispose();
        }
    }
}