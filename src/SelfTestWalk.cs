using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>
    /// Where a player can get to on foot at a site: from the ground beside her over everything that stands, stepping, jumping a block and
    /// dropping no more than three, crouched where it is low. In her frame, on the very boxes the game's collision holds for her (SiteSolid). For the self-test.
    /// </summary>
    public class SiteWalk
    {
        const double Cell = 0.25, Half = 0.3, Tall = 1.85, Eye = 1.7, Crouch = 0.8, Jump = 1.05, Drop = 3, Hair = 0.01;

        readonly EntityShipSite site;
        readonly double ground;
        /// <summary>The boxes over each cell of the ground.</summary>
        readonly Dictionary<(int X, int Z), List<double[]>> over = new();
        /// <summary>Each place (its height in hundredths over the ground) and the one before it on the way there.</summary>
        readonly Dictionary<(int X, int Y, int Z), (int X, int Y, int Z)> spots = new();

        public int Count => spots.Count;
        public double Highest => spots.Keys.Max(s => At(s).Y);
        public IEnumerable<Vec3d> Spots => spots.Keys.Select(At);

        /// <param name="from">where the player stands (null: on the ground beside her)</param>
        public SiteWalk(EntityShipSite site, Vec3d from = null)
        {
            this.site = site;
            ground = site.Plan.Ground;
            foreach (var b in site.Solid.All.ToArray())
                for (int x = (int)Math.Floor(b[0] / Cell); x <= (int)Math.Floor(b[3] / Cell); x++)
                    for (int z = (int)Math.Floor(b[2] / Cell); z <= (int)Math.Floor(b[5] / Cell); z++)
                    {
                        if (!over.TryGetValue((x, z), out var l)) over[(x, z)] = l = new();
                        l.Add(b);
                    }
            (int X, int Y, int Z) first = ((int)((site.Plan.InlandX - 1) / Cell), 0, (int)((site.Plan.HalfWidth - 1) / Cell));
            if (from != null) first = Nearest(from) ?? first;
            var todo = new Queue<(int X, int Y, int Z)>();
            spots[first] = first;
            todo.Enqueue(first);
            while (todo.TryDequeue(out var s))
                foreach (var (dx, dz) in new[] { (1, 0), (-1, 0), (0, 1), (0, -1) })
                    if (Step(s, dx, dz) is { } to && spots.TryAdd(to, s)) todo.Enqueue(to);
        }

        Vec3d At((int X, int Y, int Z) s) => new(s.X * Cell, ground + s.Y / 100.0, s.Z * Cell);

        (int X, int Y, int Z)? Nearest(Vec3d p)
        {
            int x = (int)Math.Round(p.X / Cell), z = (int)Math.Round(p.Z / Cell);
            for (int r = 0; r < 5; r++)
                for (int a = -r; a <= r; a++)
                    for (int c = -r; c <= r; c++)
                        if (Math.Max(Math.Abs(a), Math.Abs(c)) == r)
                            foreach (double y in Floors(x + a, z + c, p.Y - 1.2, p.Y + 0.6))
                                if (Free(x + a, z + c, y, y + Tall * Crouch)) return (x + a, (int)Math.Round((y - ground) * 100), z + c);
            return null;
        }

        /// <summary>The way to one of the places.</summary>
        public List<Vec3d> Way(Vec3d to)
        {
            var s = (X: (int)Math.Round(to.X / Cell), Y: (int)Math.Round((to.Y - ground) * 100), Z: (int)Math.Round(to.Z / Cell));
            var way = new List<Vec3d>();
            for (; spots.TryGetValue(s, out var before); s = before) { way.Add(At(s)); if (before == s) break; }
            way.Reverse();
            return way;
        }

        (int, int, int)? Step((int X, int Y, int Z) s, int dx, int dz)
        {
            int x = s.X + dx, z = s.Z + dz;
            if (x * Cell < site.Plan.ShoreX || x * Cell > site.Plan.InlandX || Math.Abs(z * Cell) > site.Plan.HalfWidth) return null;
            double here = ground + s.Y / 100.0;
            foreach (double y in Floors(x, z, here - Drop, here + Jump))
                if (Free(x, z, y, Math.Max(y, here) + Tall * Crouch) && (y <= here || Free(s.X, s.Z, here, y + Tall * Crouch))) return (x, (int)Math.Round((y - ground) * 100), z);
            return null;
        }

        /// <summary>How high the eyes are at one of the places.</summary>
        public double EyeAt(Vec3d at) => Low(at) ? Eye * Crouch : Eye;

        /// <summary>Is it so low at one of the places that one has to crouch?</summary>
        public bool Low(Vec3d at) => !Free((int)Math.Round(at.X / Cell), (int)Math.Round(at.Z / Cell), at.Y, at.Y + Tall);

        /// <summary>What a body at a cell's corner could stand on between two heights, highest first.</summary>
        IEnumerable<double> Floors(int x, int z, double low, double high) =>
            Round(x, z).Select(b => b[4]).Append(ground).Where(y => y >= Math.Max(low, ground) - Hair && y <= high).Distinct().OrderByDescending(y => y).ToArray();

        bool Free(int x, int z, double low, double high) => !Round(x, z).Any(b => b[1] < high - Hair && b[4] > low + Hair);

        /// <summary>The boxes a body standing at a cell's corner is over, under or in.</summary>
        IEnumerable<double[]> Round(int x, int z)
        {
            double cx = x * Cell, cz = z * Cell;
            for (int i = (int)Math.Floor((cx - Half) / Cell); i <= (int)Math.Floor((cx + Half) / Cell); i++)
                for (int k = (int)Math.Floor((cz - Half) / Cell); k <= (int)Math.Floor((cz + Half) / Cell); k++)
                    if (over.TryGetValue((i, k), out var l))
                        foreach (var b in l)
                            if (b[0] < cx + Half - Hair && b[3] > cx - Half + Hair && b[2] < cz + Half - Hair && b[5] > cz - Half + Hair) yield return b;
        }

        /// <summary>Where a patch can be worked from: the nearest place from which something within an arm's reach, near enough to it, is in sight. Null: nowhere.</summary>
        public Vec3d From(double[] patch, double arm, double near)
        {
            var p = new Vec3d(patch[0], patch[1], patch[2]);
            foreach (var s in Spots.Where(s => s.SquareDistanceTo(p.X, p.Y - Eye, p.Z) < (arm + near) * (arm + near)).OrderBy(s => s.SquareDistanceTo(p.X, p.Y - Eye, p.Z)))
            {
                var eye = s.AddCopy(0, EyeAt(s), 0);
                var dir = p.SubCopy(eye).Normalize();
                double d = site.Solid.Raycast(eye, dir, arm, out int timber, out _);
                if (timber >= 0 && d <= arm && eye.AddCopy(dir.X * d, dir.Y * d, dir.Z * d).DistanceTo(p) <= near) return s;
            }
            return null;
        }
    }
}
