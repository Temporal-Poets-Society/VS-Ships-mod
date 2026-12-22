using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Numerics;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// A ship's solid cells in ship-local space: cubes of side V from (OX, OY, OZ). What everything aboard stands on and
    /// bumps into. Kept as upright columns of bits: whether a standing body meets anything is one AND a column.
    /// </summary>
    public class VoxelGrid
    {
        public readonly double OX, OY, OZ, V;
        public readonly int NX, NY, NZ;
        /// <summary>Boxes this near a cell's face only touch it.</summary>
        const double Touch = 1e-6;
        /// <summary>How far past a face a ray is taken to be in the next cell.</summary>
        const double Hair = 1e-7;
        /// <summary>Words a column, and the columns one after another along z, then x; bit j of a column is the cell j up.</summary>
        readonly int words;
        readonly ulong[] columns;

        public double MaxX => OX + NX * V;
        public double MaxY => OY + NY * V;
        public double MaxZ => OZ + NZ * V;

        public VoxelGrid(double ox, double oy, double oz, int nx, int ny, int nz, double v) :
            this(ox, oy, oz, nx, ny, nz, v, new ulong[nx * nz * ((ny + 63) / 64)]) { }

        VoxelGrid(double ox, double oy, double oz, int nx, int ny, int nz, double v, ulong[] columns)
        {
            OX = ox; OY = oy; OZ = oz; NX = nx; NY = ny; NZ = nz; V = v;
            words = (ny + 63) / 64;
            this.columns = columns;
        }

        /// <summary>From a ship file: zlib-packed base64, a bit a cell, along z, then y, then x.</summary>
        public static VoxelGrid Decode(double[] origin, int[] size, double v, string b64)
        {
            using var unpack = new ZLibStream(new MemoryStream(Convert.FromBase64String(b64)), CompressionMode.Decompress);
            using var unpacked = new MemoryStream();
            unpack.CopyTo(unpacked);
            byte[] bits = unpacked.ToArray();
            var g = new VoxelGrid(origin[0], origin[1], origin[2], size[0], size[1], size[2], v);
            return g.Where((i, j, k) => { long n = ((long)i * g.NY + j) * g.NZ + k; return (bits[n >> 3] >> (int)(n & 7) & 1) != 0; });
        }

        public VoxelGrid Clone() => new(OX, OY, OZ, NX, NY, NZ, V, (ulong[])columns.Clone());

        /// <summary>Make this grid a copy of another of the same size.</summary>
        public void CopyFrom(VoxelGrid other) => other.columns.CopyTo(columns, 0);

        /// <summary>A grid of this one's place and size, solid where asked.</summary>
        VoxelGrid Where(Func<int, int, int, bool> solid)
        {
            var g = new VoxelGrid(OX, OY, OZ, NX, NY, NZ, V);
            for (int i = 0; i < NX; i++)
                for (int k = 0; k < NZ; k++)
                    for (int j = 0; j < NY; j++)
                        if (solid(i, j, k)) g.columns[(i * NZ + k) * words + (j >> 6)] |= 1UL << j;
            return g;
        }

        // ------------------------------------------------------------------ cells

        public int CellX(double x) => (int)Math.Floor((x - OX) / V);
        public int CellY(double y) => (int)Math.Floor((y - OY) / V);
        public int CellZ(double z) => (int)Math.Floor((z - OZ) / V);

        public bool Solid(int i, int j, int k) =>
            (uint)i < (uint)NX && (uint)j < (uint)NY && (uint)k < (uint)NZ && (columns[(i * NZ + k) * words + (j >> 6)] >> j & 1) != 0;

        public bool SolidAt(double x, double y, double z) => Solid(CellX(x), CellY(y), CellZ(z));

        public int CountSolid()
        {
            int n = 0;
            foreach (ulong c in columns) n += BitOperations.PopCount(c);
            return n;
        }

        /// <summary>The bits of cells j0 to j1 in word w of a column.</summary>
        static ulong Mask(int w, int j0, int j1)
        {
            int lo = Math.Max(j0 - w * 64, 0), hi = Math.Min(j1 - w * 64, 63);
            return lo > hi ? 0 : ulong.MaxValue << lo & ulong.MaxValue >> 63 - hi;
        }

        /// <summary>Is any of these cells (all inside the grid) solid?</summary>
        bool Any(int i0, int i1, int j0, int j1, int k0, int k1)
        {
            for (int w = j0 >> 6; w <= j1 >> 6; w++)
            {
                ulong mask = Mask(w, j0, j1);
                for (int i = i0; i <= i1; i++)
                    for (int c = (i * NZ + k0) * words + w, end = (i * NZ + k1) * words + w; c <= end; c += words)
                        if ((columns[c] & mask) != 0) return true;
            }
            return false;
        }

        /// <summary>Cut a run of cells to the n there are; false if it's wholly outside them.</summary>
        static bool Clip(ref int a, ref int b, int n)
        {
            if (b < 0 || a >= n) return false;
            a = Math.Max(a, 0);
            b = Math.Min(b, n - 1);
            return true;
        }

        /// <summary>The cells whose centres lie in the box (x0 y0 z0 x1 y1 z1); false if none.</summary>
        bool Centres(double[] box, out int i0, out int i1, out int j0, out int j1, out int k0, out int k1)
        {
            int First(double at, double o) => Math.Max(0, (int)Math.Ceiling((at - o) / V - 0.5));
            int Last(double at, double o, int n) => Math.Min(n - 1, (int)Math.Floor((at - o) / V - 0.5));
            i0 = First(box[0], OX); j0 = First(box[1], OY); k0 = First(box[2], OZ);
            i1 = Last(box[3], OX, NX); j1 = Last(box[4], OY, NY); k1 = Last(box[5], OZ, NZ);
            return i0 <= i1 && j0 <= j1 && k0 <= k1;
        }

        /// <summary>Set or clear every cell whose centre lies in the box (ship-local x0 y0 z0 x1 y1 z1).</summary>
        public void Fill(double[] box, bool solid = true)
        {
            if (!Centres(box, out int i0, out int i1, out int j0, out int j1, out int k0, out int k1)) return;
            for (int w = j0 >> 6; w <= j1 >> 6; w++)
            {
                ulong mask = Mask(w, j0, j1);
                for (int i = i0; i <= i1; i++)
                    for (int k = k0; k <= k1; k++)
                    {
                        ref ulong column = ref columns[(i * NZ + k) * words + w];
                        column = solid ? column | mask : column & ~mask;
                    }
            }
        }

        public void Clear(int i, int j, int k) => columns[(i * NZ + k) * words + (j >> 6)] &= ~(1UL << j);

        /// <summary>The bounds of the cells <see cref="Fill"/> sets for this box (x0 y0 z0 x1 y1 z1), or null if none.</summary>
        public double[] CellsOf(double[] box) =>
            !Centres(box, out int i0, out int i1, out int j0, out int j1, out int k0, out int k1) ? null :
                new[] { OX + i0 * V, OY + j0 * V, OZ + k0 * V, OX + (i1 + 1) * V, OY + (j1 + 1) * V, OZ + (k1 + 1) * V };

        // ------------------------------------------------------------------ boxes

        /// <summary>Does the box (ship-local) overlap any solid cell? Boxes touching a cell's face don't count.</summary>
        public bool Collides(double x0, double y0, double z0, double x1, double y1, double z1)
        {
            int i0 = CellX(x0 + Touch), i1 = CellX(x1 - Touch), j0 = CellY(y0 + Touch), j1 = CellY(y1 - Touch), k0 = CellZ(z0 + Touch), k1 = CellZ(z1 - Touch);
            return Clip(ref i0, ref i1, NX) && Clip(ref j0, ref j1, NY) && Clip(ref k0, ref k1, NZ) && Any(i0, i1, j0, j1, k0, k1);
        }

        /// <summary>Move a box along one axis (0 x, 1 y, 2 z) by delta, up to the first solid cell: how far it got.</summary>
        public double Sweep(int axis, double delta, double x0, double y0, double z0, double x1, double y1, double z1)
        {
            if (delta == 0) return 0;
            int i0 = CellX(x0 + Touch), i1 = CellX(x1 - Touch), j0 = CellY(y0 + Touch), j1 = CellY(y1 - Touch), k0 = CellZ(z0 + Touch), k1 = CellZ(z1 - Touch);
            if (axis != 0 && !Clip(ref i0, ref i1, NX) || axis != 1 && !Clip(ref j0, ref j1, NY) || axis != 2 && !Clip(ref k0, ref k1, NZ)) return delta;
            var (lo, hi, o, n, behind, ahead) = axis == 0 ? (x0, x1, OX, NX, i0, i1) : axis == 1 ? (y0, y1, OY, NY, j0, j1) : (z0, z1, OZ, NZ, k0, k1);
            bool up = delta > 0;
            int s = up ? Math.Max(ahead + 1, 0) : Math.Min(behind - 1, n - 1);
            int last = up ? Math.Min((int)Math.Floor((hi + delta - Touch - o) / V), n - 1) : Math.Max((int)Math.Floor((lo + delta + Touch - o) / V), 0);
            for (; up ? s <= last : s >= last; s += up ? 1 : -1)
                if (axis == 0 ? Any(s, s, j0, j1, k0, k1) : axis == 1 ? Any(i0, i1, s, s, k0, k1) : Any(i0, i1, j0, j1, s, s))
                    return up ? Math.Max(0, o + s * V - hi) : Math.Min(0, o + (s + 1) * V - lo);
            return delta;
        }

        // ------------------------------------------------------------------ rays

        /// <summary>A ray's way from cell to cell (Amanatides and Woo), from t along it.</summary>
        struct March
        {
            public int I, J, K;
            /// <summary>Where it came into this cell, and through which face (0 x, 1 y, 2 z).</summary>
            public double T;
            public int Axis;
            double nextX, nextY, nextZ;
            readonly double everyX, everyY, everyZ;
            readonly int stepX, stepY, stepZ;

            public March(VoxelGrid g, Vec3d from, Vec3d dir, double t)
            {
                T = t;
                Axis = -1;
                I = Start(from.X + dir.X * t - g.OX, dir.X, g.V, t, out stepX, out nextX, out everyX);
                J = Start(from.Y + dir.Y * t - g.OY, dir.Y, g.V, t, out stepY, out nextY, out everyY);
                K = Start(from.Z + dir.Z * t - g.OZ, dir.Z, g.V, t, out stepZ, out nextZ, out everyZ);
            }

            static int Start(double at, double dir, double v, double t, out int step, out double next, out double every)
            {
                int cell = (int)Math.Floor(at / v);
                step = Math.Sign(dir);
                every = step == 0 ? double.MaxValue : v / Math.Abs(dir);
                next = step == 0 ? double.MaxValue : t + ((cell + (step > 0 ? 1 : 0)) * v - at) / dir;
                return cell;
            }

            public void Next()
            {
                if (nextX < nextY && nextX < nextZ) { Axis = 0; T = nextX; nextX += everyX; I += stepX; }
                else if (nextY <= nextX && nextY < nextZ) { Axis = 1; T = nextY; nextY += everyY; J += stepY; }
                else { Axis = 2; T = nextZ; nextZ += everyZ; K += stepZ; }
            }
        }

        /// <summary>Where a ray is in the grid: from enter (through which face; -1: it starts inside) to exit. False: it misses.</summary>
        bool Within(Vec3d from, Vec3d dir, double maxDist, out double enter, out double exit, out int axis)
        {
            enter = 0; exit = maxDist; axis = -1;
            for (int a = 0; a < 3; a++)
            {
                var (p, d, lo, hi) = a == 0 ? (from.X, dir.X, OX, MaxX) : a == 1 ? (from.Y, dir.Y, OY, MaxY) : (from.Z, dir.Z, OZ, MaxZ);
                if (Math.Abs(d) < 1e-12)
                {
                    if (p < lo || p >= hi) return false;
                    continue;
                }
                double near = ((d > 0 ? lo : hi) - p) / d, far = ((d > 0 ? hi : lo) - p) / d;
                if (near > enter) { enter = near; axis = a; }
                exit = Math.Min(exit, far);
            }
            return enter <= exit;
        }

        /// <summary>Follow a ray to the first solid cell; leaving: it starts inside some, which it passes first.</summary>
        bool Meet(Vec3d from, Vec3d dir, double maxDist, bool leaving, out March m)
        {
            m = default;
            if (!Within(from, dir, maxDist, out double enter, out double exit, out int face)) return false;
            leaving &= face < 0;
            for (m = new March(this, from, dir, enter + Hair) { Axis = face }; m.T <= exit; m.Next())
            {
                bool solid = Solid(m.I, m.J, m.K);
                if (solid && !leaving) return true;
                leaving &= solid;
            }
            return false;
        }

        /// <summary>
        /// Distance along a ray (ship-local, dir normalised) to the first solid cell, a hair inside it where the ray comes in
        /// from outside the grid or starts in one (<see cref="SolidExit"/> goes on from there); or double.MaxValue.
        /// </summary>
        public double Raycast(Vec3d from, Vec3d dir, double maxDist) => Meet(from, dir, maxDist, false, out var m) ? m.T : double.MaxValue;

        /// <summary>
        /// The same to the cell's face, and which cell the ray meets and through which of its faces it came in: axis 0 (x),
        /// 1 (y) or 2 (z), the face looking back along the ray; -1 if the ray starts in that cell. skipStart: a ray that
        /// starts inside solid cells (an eye against a wall) goes on until it has left them, instead of meeting them at once.
        /// </summary>
        public double RaycastCell(Vec3d from, Vec3d dir, double maxDist, out int ci, out int cj, out int ck, out int axis, bool skipStart = false)
        {
            bool met = Meet(from, dir, maxDist, skipStart, out var m);
            (ci, cj, ck, axis) = met ? (m.I, m.J, m.K, m.Axis) : (-1, -1, -1, -1);
            return met ? Math.Max(0, m.T - Hair) : double.MaxValue;
        }

        /// <summary>
        /// Where a ray (dir normalised) that meets solid cells at t0 (<see cref="Raycast"/>) comes out of them again: t where
        /// it enters the first cell that isn't solid, or maxDist if they go on that far.
        /// </summary>
        public double SolidExit(Vec3d from, Vec3d dir, double t0, double maxDist)
        {
            var m = new March(this, from, dir, t0 + Hair);
            while (m.T < maxDist && Solid(m.I, m.J, m.K)) m.Next();
            return Math.Min(m.T, maxDist);
        }

        // ------------------------------------------------------------------ made from a grid

        /// <summary>
        /// Cells below topY that are inside the hull: flood the empty cells from the grid's sides and bottom (not its top
        /// at topY, where the hatches open), and take every cell the flood can't reach, plus the solid ones.
        /// </summary>
        public static VoxelGrid InsideMask(VoxelGrid g, double topY)
        {
            int band = Math.Clamp(g.CellY(topY), 0, g.NY);
            var outside = new VoxelGrid(g.OX, g.OY, g.OZ, g.NX, g.NY, g.NZ, g.V);
            var queue = new Queue<(int I, int J, int K)>();
            void Reach(int i, int j, int k)
            {
                if ((uint)i >= (uint)g.NX || (uint)j >= (uint)band || (uint)k >= (uint)g.NZ || g.Solid(i, j, k) || outside.Solid(i, j, k)) return;
                outside.columns[(i * g.NZ + k) * g.words + (j >> 6)] |= 1UL << j;
                queue.Enqueue((i, j, k));
            }
            for (int i = 0; i < g.NX; i++)
                for (int k = 0; k < g.NZ; k++)
                    for (int j = 0; j < band; j += i == 0 || k == 0 || i == g.NX - 1 || k == g.NZ - 1 ? 1 : band) Reach(i, j, k);
            while (queue.Count > 0)
            {
                var (i, j, k) = queue.Dequeue();
                Reach(i + 1, j, k); Reach(i - 1, j, k);
                Reach(i, j + 1, k); Reach(i, j - 1, k);
                Reach(i, j, k + 1); Reach(i, j, k - 1);
            }
            return g.Where((i, j, k) => j < band && !outside.Solid(i, j, k));
        }

        /// <summary>
        /// This grid grown by n cells every way (a cell is solid if any within n cells along each axis is), on a grid n cells
        /// bigger all round so nothing is cut off at its edges.
        /// </summary>
        public VoxelGrid Dilated(int n)
        {
            if (n <= 0) return Clone();
            var g = new VoxelGrid(OX - n * V, OY - n * V, OZ - n * V, NX + 2 * n, NY + 2 * n, NZ + 2 * n, V);
            // one axis after another: each cell spread n either way along it
            for (int i = 0; i < NX; i++)
                for (int k = 0; k < NZ; k++)
                    for (int j = 0; j < NY; j++)
                        if (Solid(i, j, k))
                            for (int w = j >> 6; w <= j + 2 * n >> 6; w++) g.columns[((i + n) * g.NZ + k + n) * g.words + w] |= Mask(w, j, j + 2 * n);
            foreach (int stride in new[] { g.words, g.NZ * g.words })
            {
                var from = (ulong[])g.columns.Clone();
                int row = stride == g.words ? g.NZ * g.words : g.columns.Length;
                for (int c = 0; c < from.Length; c++)
                    for (int d = -n; d <= n; d++)
                    {
                        int at = c + d * stride;
                        if (at >= 0 && at / row == c / row) g.columns[c] |= from[at];
                    }
            }
            return g;
        }
    }
}
