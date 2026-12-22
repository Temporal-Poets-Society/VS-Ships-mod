using System;
using Hansa;

namespace HansaTests
{
    static partial class Program
    {
        /// <summary>The packed grid against a cell-by-cell reference, on a small grid taller than one word of a column.</summary>
        static void VoxelGridAgainstCells()
        {
            var r = new Random(5);
            var g = new VoxelGrid(-2, -3, -1.5, 11, 90, 9, 0.25);
            var cells = new bool[11, 90, 9];
            double At(double from, int n) => from + (r.Next(5) == 0 ? r.Next(-2, n + 3) * 0.25 : (r.NextDouble() * (n + 4) - 2) * 0.25);
            void Solid(Action<int, int, int> each) { for (int i = 0; i < 11; i++) for (int j = 0; j < 90; j++) for (int k = 0; k < 9; k++) each(i, j, k); }
            for (int n = 0; n < 40; n++)
            {
                double x = At(-2, 11), y = At(-3, 90), z = At(-1.5, 9);
                var box = new[] { x, y, z, x + r.NextDouble(), y + r.NextDouble() * (n % 5 == 0 ? 20 : 1), z + r.NextDouble() };
                bool solid = n % 3 != 2;
                g.Fill(box, solid);
                Solid((i, j, k) =>
                {
                    double cx = -2 + (i + 0.5) * 0.25, cy = -3 + (j + 0.5) * 0.25, cz = -1.5 + (k + 0.5) * 0.25;
                    if (cx >= box[0] && cx <= box[3] && cy >= box[1] && cy <= box[4] && cz >= box[2] && cz <= box[5]) cells[i, j, k] = solid;
                });
            }
            int count = 0, wrong = 0;
            Solid((i, j, k) => { if (cells[i, j, k]) count++; if (g.Solid(i, j, k) != cells[i, j, k]) wrong++; });
            Check(wrong == 0 && count > 50 && g.CountSolid() == count, $"voxel grid: filled as cell by cell ({count} solid, {wrong} wrong)");

            bool Hits(double[] b)
            {
                bool hit = false;
                Solid((i, j, k) => hit |= cells[i, j, k] && b[0] < -2 + (i + 1) * 0.25 - 1e-6 && b[3] > -2 + i * 0.25 + 1e-6 && b[1] < -3 + (j + 1) * 0.25 - 1e-6 &&
                    b[4] > -3 + j * 0.25 + 1e-6 && b[2] < -1.5 + (k + 1) * 0.25 - 1e-6 && b[5] > -1.5 + k * 0.25 + 1e-6);
                return hit;
            }
            int collides = 0, sweeps = 0, stopped = 0;
            for (int n = 0; n < 4000; n++)
            {
                double x = At(-2, 11), y = At(-3, 90), z = At(-1.5, 9);
                var b = new[] { x, y, z, x + 0.1 + r.NextDouble() * 0.6, y + 0.1 + r.NextDouble() * (n % 4 == 0 ? 18 : 1), z + 0.1 + r.NextDouble() * 0.6 };
                bool hit = Hits(b);
                if (g.Collides(b[0], b[1], b[2], b[3], b[4], b[5]) != hit) collides++;
                if (hit) continue;
                int axis = r.Next(3);
                double d = r.NextDouble() * 2 - 1, went = g.Sweep(axis, d, b[0], b[1], b[2], b[3], b[4], b[5]);
                var past = (double[])b.Clone();       // all it passes over
                if (d > 0) past[axis + 3] += went; else past[axis] += went;
                bool ok = Math.Abs(went) <= Math.Abs(d) && !Hits(past);
                if (went != d)
                {
                    stopped++;
                    if (d > 0) past[axis + 3] += 1e-4; else past[axis] -= 1e-4;
                    ok &= Hits(past);
                }
                if (!ok) sweeps++;
            }
            Check(collides == 0 && sweeps == 0 && stopped > 50, $"voxel grid: boxes hit and stop as cell by cell ({collides} and {sweeps} wrong, {stopped} stopped)");
        }
    }
}
