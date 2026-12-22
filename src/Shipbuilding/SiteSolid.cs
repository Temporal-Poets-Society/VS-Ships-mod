using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// What of a site one bumps into and stands on: the voxels of the timbers that stand, and the scaffold's boards as thick as they are, so
    /// that there is headroom between its lifts; what carries the boards is out of the way. They are given to the game's own collision
    /// scene, so players, creatures and dropped things meet them as they meet blocks, on both sides; a cube of 4 blocks at a time, and
    /// only those where something changed are given anew.
    /// </summary>
    public class SiteSolid
    {
        const int Side = 16;                                     // voxels along a cube's edge

        readonly ICollisionScene scene;
        readonly SitePlan plan;
        readonly SiteFrame frame;
        readonly VoxelGrid[] grids;
        /// <summary>By cube of a grid, or of boards (grid -1): the collider, and its boxes in her frame.</summary>
        readonly Dictionary<(int Grid, int X, int Y, int Z), (long Id, List<double[]> Boxes)> colliders = new();
        readonly bool[] board, voxels;
        bool[] stood;

        /// <summary>How many boxes the scene holds for this site (its cost).</summary>
        public int Boxes { get; private set; }

        /// <summary>They themselves, in her frame: least and greatest x, y, z.</summary>
        public IEnumerable<double[]> All => colliders.Values.SelectMany(c => c.Boxes);

        public SiteSolid(ICollisionScene scene, SitePlan plan, SiteFrame frame)
        {
            this.scene = scene; this.plan = plan; this.frame = frame;
            grids = Array.ConvertAll(plan.Grids, g => new VoxelGrid(g.Origin[0], g.Origin[1], g.Origin[2], g.Size[0], g.Size[1], g.Size[2], SitePlan.VoxelSize));
            stood = new bool[plan.Timbers.Count];
            board = Array.ConvertAll(plan.Timbers.Kind, k => k == "staging board");
            voxels = Array.ConvertAll(plan.Timbers.Kind, k => k is not ("staging board" or "bearer"));
        }

        /// <summary>Follow which timbers stand now.</summary>
        public void Set(bool[] stands)
        {
            var old = stood;
            stood = (bool[])stands.Clone();
            for (int n = 0; n < grids.Length; n++)
            {
                var g = grids[n];
                for (int i = 0; i < g.NX; i += Side)
                    for (int j = 0; j < g.NY; j += Side)
                        for (int k = 0; k < g.NZ; k += Side)
                            if (Changed(n, i, j, k, old)) Give(n, i, j, k);
            }
            double cube = Side * SitePlan.VoxelSize;
            foreach (var near in Enumerable.Range(0, stood.Length).Where(i => board[i]).GroupBy(i => (-1, (int)Math.Floor(plan.Timbers.Box[i][0] / cube), (int)Math.Floor(plan.Timbers.Box[i][1] / cube), (int)Math.Floor(plan.Timbers.Box[i][2] / cube))))
                if (near.Any(i => old[i] != stood[i])) Keep(near.Key, near.Where(i => stood[i]).Select(i => plan.Timbers.Box[i]).ToList());
        }

        bool Changed(int n, int i0, int j0, int k0, bool[] old)
        {
            var g = grids[n];
            var ids = plan.Geometry.Voxels[n];
            for (int i = i0; i < Math.Min(i0 + Side, g.NX); i++)
                for (int j = j0; j < Math.Min(j0 + Side, g.NY); j++)
                    for (int k = k0, at = (i * g.NY + j) * g.NZ + k0; k < Math.Min(k0 + Side, g.NZ); k++, at++)
                        if (ids[at] is var t && t != SitePlan.None && old[t] != stood[t]) return true;
            return false;
        }

        /// <summary>One cube's voxels as few boxes, each grown along x, then z, then up.</summary>
        void Give(int n, int i0, int j0, int k0)
        {
            var g = grids[n];
            var ids = plan.Geometry.Voxels[n];
            int nx = Math.Min(Side, g.NX - i0), ny = Math.Min(Side, g.NY - j0), nz = Math.Min(Side, g.NZ - k0);
            bool[,,] on = new bool[nx, ny, nz], seen = new bool[nx, ny, nz];
            for (int i = 0; i < nx; i++)
                for (int j = 0; j < ny; j++)
                    for (int k = 0; k < nz; k++)
                        if (ids[((i0 + i) * g.NY + j0 + j) * g.NZ + k0 + k] is var t && t != SitePlan.None && stood[t]) (seen[i, j, k], on[i, j, k]) = (true, voxels[t]);
            double v = g.V, ox = g.OX + i0 * v, oy = g.OY + j0 * v, oz = g.OZ + k0 * v;
            g.Fill(new[] { ox, oy, oz, ox + nx * v, oy + ny * v, oz + nz * v }, false);
            foreach (var b in Merge(seen, nx, ny, nz, ox, oy, oz, v)) g.Fill(b);
            Keep((n, i0, j0, k0), Merge(on, nx, ny, nz, ox, oy, oz, v));
        }

        static List<double[]> Merge(bool[,,] on, int nx, int ny, int nz, double ox, double oy, double oz, double v)
        {
            var boxes = new List<double[]>();
            for (int j = 0; j < ny; j++)
                for (int i = 0; i < nx; i++)
                    for (int k = 0; k < nz; k++)
                    {
                        if (!on[i, j, k]) continue;
                        int a = i + 1, b = k + 1, c = j + 1;
                        while (a < nx && on[a, j, k]) a++;
                        while (b < nz && Full(on, i, a, j, j + 1, b, b + 1)) b++;
                        while (c < ny && Full(on, i, a, c, c + 1, k, b)) c++;
                        for (int x = i; x < a; x++) for (int y = j; y < c; y++) for (int z = k; z < b; z++) on[x, y, z] = false;
                        boxes.Add(new[] { ox + i * v, oy + j * v, oz + k * v, ox + a * v, oy + c * v, oz + b * v });
                    }
            return boxes;
        }

        /// <summary>What is bumped into in one cube from now on.</summary>
        void Keep((int, int, int, int) key, List<double[]> boxes)
        {
            if (colliders.Remove(key, out var was))
            {
                Boxes -= was.Boxes.Count;
                scene.UnregisterCollider(was.Id);
            }
            if (boxes.Count == 0) return;
            Boxes += boxes.Count;
            colliders[key] = (scene.RegisterCollider(frame.Dimension, boxes.ConvertAll(b => frame.Box(b[0], b[1], b[2], b[3], b[4], b[5]))), boxes);
        }

        static bool Full(bool[,,] on, int i0, int i1, int j0, int j1, int k0, int k1)
        {
            for (int i = i0; i < i1; i++) for (int j = j0; j < j1; j++) for (int k = k0; k < k1; k++) if (!on[i, j, k]) return false;
            return true;
        }

        public void Remove()
        {
            foreach (var (id, _) in colliders.Values) scene.UnregisterCollider(id);
            colliders.Clear();
            Boxes = 0;
        }

        /// <summary>Where a ray of her frame first meets a standing timber; MaxValue if nowhere. timber: which.</summary>
        public double Raycast(Vec3d from, Vec3d dir, double range, out int timber, out BlockFacing face)
        {
            double best = double.MaxValue;
            timber = -1;
            face = BlockFacing.UP;
            for (int n = 0; n < grids.Length; n++)
            {
                var g = grids[n];
                double d = g.RaycastCell(from, dir, range, out int i, out int j, out int k, out int axis);
                if (d >= best) continue;
                best = d;
                timber = plan.Geometry.Voxels[n][(i * g.NY + j) * g.NZ + k];
                var normal = axis switch { 0 => frame.DirToWorld(-Math.Sign(dir.X), 0, 0), 1 => new Vec3d(0, -Math.Sign(dir.Y), 0), _ => frame.DirToWorld(0, 0, -Math.Sign(dir.Z)) };
                face = BlockFacing.FromNormal(normal.ToVec3f()) ?? BlockFacing.UP;
            }
            return best;
        }

        public bool SolidAt(double x, double y, double z) => Array.Exists(grids, g => g.SolidAt(x, y, z));
    }
}
