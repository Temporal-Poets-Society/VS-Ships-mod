using Hansa;

namespace HansaTests
{
    static partial class Program
    {
        /// <summary>(SH-0055) Someone got into a hull is put out of it aside of a moving ship, never ahead of her.</summary>
        static void HullWayOut()
        {
            // a hull 20 long (x -10..10) and 4 wide (z -2..2); they stand just inside her stern, 0.5 from the end and on her centre line
            bool InHer(double x, double z) => x > -10 && x < 10 && z > -2 && z < 2;
            Hansa.HullWayOut.Find(InHer, -9.5, 0.2, 0, out double bx, out double bz);
            Check(bx < -0.5 && bx > -0.7 && bz == 0, $"SH-0055: lying still, the shortest way out of her is past her stern ({bx:0.00}, {bz:0.00})");
            Hansa.HullWayOut.Find(InHer, -9.5, 0.2, -2.5, out bx, out bz);
            Check(bx == 0 && bz > 1.8 && bz < 2.0, $"SH-0055: sliding stern first, it is aside, not before her stern ({bx:0.00}, {bz:0.00})");
            Hansa.HullWayOut.Find(InHer, 9.5, -0.2, 3, out bx, out bz);
            Check(bx == 0 && bz < -1.8, $"SH-0055: under way, it is aside, not before her bow ({bx:0.00}, {bz:0.00})");
            Hansa.HullWayOut.Find(InHer, 9.5, -0.2, -2.5, out bx, out bz);
            Check(bx > 0.5 && bz == 0, $"SH-0055: going astern, it is still past her bow, behind her ({bx:0.00}, {bz:0.00})");
        }
    }
}
