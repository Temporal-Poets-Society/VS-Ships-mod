using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Runtime.InteropServices;
using Vintagestory.API.Common;

namespace Hansa
{
    /// <summary>What a step takes or gives back: an item ("-wood" and "-conifer" in its code stand for a kind of wood), how much of it at full size, and the setting that scales it.</summary>
    public class SiteItem
    {
        public string Item;
        public double Amount;
        public string Setting;
    }

    /// <summary>One step of the building, as tools/shipwright/timber/building.py writes it.</summary>
    public class SiteStep
    {
        public string Code, Phase, Name, Where, Surface;
        /// <summary>How it is done: fill (materials put in), caulk, tar, strike, free or launch.</summary>
        public string Work;
        public SiteItem[] Items, Back;
        /// <summary>Done on the slip, before she floats.</summary>
        public bool OnSlip => Where == null;
        /// <summary>Not part of the building: added once she sails.</summary>
        public bool Later => Where == "later";
    }

    /// <summary>What a face is drawn with, from bare wood to its last coat; On: the surface whose blocks are coated one by one, or "inside".</summary>
    public class SiteLook
    {
        public string On;
        public string[] Textures;
    }

    /// <summary>The timbers in the order they are set: the step that sets each, the step that takes it down (-1: none), its item in that step, how much of it, its box.</summary>
    public class SiteTimbers
    {
        public int[] Step, Until, Item, Quads;
        public double[] Amount;
        public string[] Kind;
        public double[][] Box;
        public int Count => Step.Length;
    }

    public class SiteGridDef
    {
        public double[] Origin;
        public int[] Size;
    }

    /// <summary>
    /// How a ship is built on the slip (config/shipbuilding/&lt;code&gt;.json), in her own frame: x to the bow, y from the
    /// water's surface, z to starboard. What is drawn and walked on lies in &lt;code&gt;.bin and is read when a site needs it.
    /// </summary>
    public class SitePlan
    {
        public const double VoxelSize = 0.25;
        /// <summary>A quad or a voxel that belongs to nothing.</summary>
        public const ushort None = ushort.MaxValue;

        public string Code;
        /// <summary>The ground's height in her frame.</summary>
        public double Ground;
        /// <summary>The level ground she and her yard stand on, whole blocks of her frame: from the water's edge inland, and to either side.</summary>
        public int[] Land;
        public LaunchPlan Launch;
        public double[][] Bounds;
        public SiteStep[] Steps;
        public SiteLook[] Looks;
        public SiteTimbers Timbers;
        /// <summary>The blocks of each surface that is caulked and tarred: x, y, z and its share of the whole.</summary>
        public Dictionary<string, double[][]> Patches;
        public SiteGridDef[] Grids;

        /// <summary>For each timber, the share of its item in its step that has to be put in before it stands.</summary>
        public double[] Share { get; private set; }
        /// <summary>For each timber, the step from which it can stand: its own, but a hatch's cover is laid on when her seams are done, so that one gets below to them.</summary>
        public int[] From { get; private set; }
        public int ShoreX => Land[0];
        public int InlandX => Land[1];
        public int HalfWidth => Land[2];
        /// <summary>How high she and her yard reach over the ground, in blocks.</summary>
        public int Height => (int)Math.Ceiling(Bounds[1][1] - Ground);
        public int Quads { get; private set; }

        byte[] packed;
        SiteGeometry geometry;

        public int StepOf(string code) => Array.FindIndex(Steps, s => s.Code == code);
        public int SlipSteps => Steps.Count(s => s.OnSlip);
        public int AfloatSteps => Steps.Count(s => !s.OnSlip && !s.Later);

        public void Init(byte[] blob)
        {
            packed = blob;
            var t = Timbers;
            Share = new double[t.Count];
            var sums = new Dictionary<(int, int), double>();
            for (int i = 0; i < t.Count; i++) sums[(t.Step[i], t.Item[i])] = Share[i] = sums.GetValueOrDefault((t.Step[i], t.Item[i])) + t.Amount[i];
            for (int i = 0; i < t.Count; i++) Share[i] /= sums[(t.Step[i], t.Item[i])];
            Quads = t.Quads.Sum();
            int seams = Array.FindLastIndex(Steps, s => s.Surface != null);
            From = t.Step.Select((s, i) => t.Kind[i] == "hatch cover" ? Math.Max(s, seams + 1) : s).ToArray();
        }

        /// <summary>What is drawn and walked on, unpacked once while any site is near.</summary>
        public SiteGeometry Geometry => geometry ??= new SiteGeometry(this, packed);

        /// <summary>Let go of the unpacked geometry when no site is left.</summary>
        public void Forget() => geometry = null;
    }

    /// <summary>The site's quads and voxels, as building.py packs them: plain little-endian numbers, one array after another.</summary>
    public class SiteGeometry
    {
        /// <summary>Four corners a quad: x y z in millimetres; a place on its texture in 1024ths of a texel; one normal in 127ths.</summary>
        public readonly short[] Places;
        public readonly ushort[] TexturePlaces;
        public readonly sbyte[] Normals;
        public readonly byte[] Looks;
        /// <summary>The block of a surface each quad belongs to, or None.</summary>
        public readonly ushort[] Patches;
        /// <summary>For each grid, the timber that fills each voxel first (along z, then y, then x), or None.</summary>
        public readonly ushort[][] Voxels;
        /// <summary>The first quad of each timber, and one more for the end.</summary>
        public readonly int[] FirstQuad;

        public SiteGeometry(SitePlan plan, byte[] packed)
        {
            using var unpack = new ZLibStream(new MemoryStream(packed), CompressionMode.Decompress);
            int n = plan.Quads;
            Places = Read<short>(unpack, n * 12);
            TexturePlaces = Read<ushort>(unpack, n * 8);
            Normals = Read<sbyte>(unpack, n * 3);
            Looks = Read<byte>(unpack, n);
            Patches = Read<ushort>(unpack, n);
            Voxels = plan.Grids.Select(g => Read<ushort>(unpack, g.Size[0] * g.Size[1] * g.Size[2])).ToArray();
            FirstQuad = new int[plan.Timbers.Count + 1];
            for (int i = 0; i < plan.Timbers.Count; i++) FirstQuad[i + 1] = FirstQuad[i] + plan.Timbers.Quads[i];
        }

        static T[] Read<T>(Stream from, int count) where T : unmanaged
        {
            var a = new T[count];
            from.ReadExactly(MemoryMarshal.AsBytes(a.AsSpan()));
            return a;
        }
    }

    /// <summary>The plans of the ships that are built on a slip, by their code.</summary>
    public class SitePlans
    {
        readonly Dictionary<string, SitePlan> plans = new();

        public SitePlan Get(string code) => code != null && plans.TryGetValue(code, out var p) ? p : null;
        public IEnumerable<SitePlan> All => plans.Values;

        public void Load(ICoreAPI api, ILogger log)
        {
            foreach (var asset in api.Assets.GetMany("config/shipbuilding/", "ships").Where(a => a.Location.Path.EndsWith(".json")))
            {
                var plan = asset.ToObject<SitePlan>();
                var blob = api.Assets.TryGet(new AssetLocation("ships", asset.Location.Path.Replace(".json", ".bin")));
                if (blob == null) { log.Error("[ships] {0} has no .bin beside it: {1} cannot be built", asset.Location, plan.Code); continue; }
                plan.Init(blob.Data);
                plans[plan.Code] = plan;
                log.Notification("[ships] {0} can be built: {1} steps, {2} timbers on the slip", plan.Code, plan.Steps.Length, plan.Timbers.Count);
            }
        }
    }
}
