using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using Newtonsoft.Json;
using Vintagestory.API.Common;

namespace Hansa
{
    /// <summary>One step of a ship's fitting out afloat: what of her it brings, and how she lies without it.</summary>
    public class OutfitStepDef
    {
        public string Code;
        /// <summary>Not part of the building: added once she sails (her guns).</summary>
        public bool Later;
        /// <summary>m she floats higher without it, and radians her bow comes up.</summary>
        public double Lift, Trim;
        /// <summary>The groups of her mesh file, and the codes of her fixtures, ladders, masts, mastheads, masts' rigging and sails.</summary>
        public string[] Groups = Array.Empty<string>(), Fixtures = Array.Empty<string>(), Ladders = Array.Empty<string>(),
            Masts = Array.Empty<string>(), Heads = Array.Empty<string>(), Rigging = Array.Empty<string>(), Sails = Array.Empty<string>();
    }

    /// <summary>The faces of a group of one step, timber after timber: where each ends, and the share of which item has to be in before it stands.</summary>
    public class OutfitQuads
    {
        public string[] Items;
        public int[] Ends, Item;
        public float[] Share;

        /// <summary>The timber a quad is of.</summary>
        public int Of(int quad) => Array.BinarySearch(Ends, quad + 1) is int n && n < 0 ? ~n : n;
    }

    /// <summary>
    /// What a ship just launched has not got, step by step (ingame/outfit.py writes it into her file). The finished ship has all of it;
    /// what one ship has is her <see cref="Outfit"/>.
    /// </summary>
    public class OutfitDef
    {
        public OutfitStepDef[] Steps;
        /// <summary>For each cell of her collision the step that fills it, from 1, or 0 for the hull's own: a byte each, along z, then y, then x, packed.</summary>
        public string Cells;
        /// <summary>How she sails with the sails of some of the steps, where her own sail steps do not say.</summary>
        public SailStepDef[] Sails = Array.Empty<SailStepDef>();

        /// <summary>Where the hawser leaves her bow (ship-local).</summary>
        public double[] Hawse;

        Dictionary<string, int> groups, fixtures, ladders, masts, heads, rigging, sails;
        (int X, int Y, int Z)[][] cells;

        public void Init(ShipDefinition def)
        {
            Dictionary<string, int> Index(System.Func<OutfitStepDef, string[]> of) =>
                Steps.SelectMany((s, i) => of(s).Select(code => (code, i))).ToDictionary(p => p.code, p => p.i);
            groups = Index(s => s.Groups); fixtures = Index(s => s.Fixtures); ladders = Index(s => s.Ladders);
            foreach (bool inside in new[] { false, true }) for (int i = 0; i < Steps.Length; i++) groups[Group(Steps[i].Code, inside)] = i;
            masts = Index(s => s.Masts); heads = Index(s => s.Heads); rigging = Index(s => s.Rigging); sails = Index(s => s.Sails);
            using var unpack = new ZLibStream(new MemoryStream(Convert.FromBase64String(Cells)), CompressionMode.Decompress);
            using var unpacked = new MemoryStream();
            unpack.CopyTo(unpacked);
            Cells = null;
            byte[] owner = unpacked.ToArray();
            var by = Steps.Select(_ => new List<(int, int, int)>()).ToArray();
            int ny = def.GridSize[1], nz = def.GridSize[2];
            for (int n = 0; n < owner.Length; n++) if (owner[n] > 0) by[owner[n] - 1].Add((n / nz / ny, n / nz % ny, n % nz));
            cells = by.Select(l => l.ToArray()).ToArray();
        }

        static int In(Dictionary<string, int> of, string code) => code != null && of.TryGetValue(code, out int s) ? s : -1;

        /// <summary>The step that brings it, or -1: she has it from the slip.</summary>
        public int OfGroup(string group) => In(groups, group);
        public int OfFixture(string code) => In(fixtures, code);
        public int OfLadder(string code) => In(ladders, code);
        public int OfMast(string code) => In(masts, code);
        public int OfMasthead(string code) => In(heads, code);
        public int OfRigging(string code) => In(rigging, code);
        public int OfSail(string code) => In(sails, code);

        /// <summary>Takes out of a copy of her collision what the steps from this one on fill.</summary>
        public void Empty(VoxelGrid grid, int from)
        {
            for (int s = from; s < cells.Length; s++) foreach (var (x, y, z) in cells[s]) grid.Clear(x, y, z);
        }

        /// <summary>Names of the groups of her fixed timbers: those of a step on her outside, and within her rooms.</summary>
        public static string Group(string step, bool inside) => "outfit:" + step + (inside ? ":in" : "");
        public static bool IsGroup(string group) => group.StartsWith("outfit:");

        /// <summary>A moving part's group holds, after "@", the step that adds to it.</summary>
        public static string PartOf(string group) => group.Split('@')[0];
    }
}
