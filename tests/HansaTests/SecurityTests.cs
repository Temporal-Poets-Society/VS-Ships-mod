using System;
using Hansa;
using Vintagestory.API.Datastructures;

namespace HansaTests
{
    /// <summary>
    /// (SH-0059, security review 21 December 2026) What the server makes of packets it can't trust, and saves it can't
    /// trust: dotnet run -c Release -- security
    /// </summary>
    static partial class Program
    {
        static void Security()
        {
            // a player leaving her seat falls from near where the server has them, never lower
            var low = PacketChecks.LeaveFallFrom(10, 80, 10, 10, 2, 10);
            var nan = PacketChecks.LeaveFallFrom(10, 80, 10, double.NaN, 80, 10);
            var near = PacketChecks.LeaveFallFrom(10, 80, 10, 11, 79.5, 10.5);
            var up = PacketChecks.LeaveFallFrom(10, 80, 10, 10, 81, 10);
            Check(low == (10, 80, 10) && nan == (10, 80, 10) && near == (11, 80, 10.5) && up == (10, 81, 10),
                $"SH-0059: leaving a ship, the fall is from near the server's place and never lower (client 78 below: {low}; NaN: {nan}; near: {near}; a little higher: {up})");

            // doors, names and building aboard: one a player per interval
            var pace = new PacketPace();
            bool a = pace.Allow("p", "open", 1000, 150), b = pace.Allow("p", "open", 1100, 150), c = pace.Allow("q", "open", 1100, 150),
                 d = pace.Allow("p", "name", 1100, 1000), e = pace.Allow("p", "open", 1150, 150);
            pace.Forget("p");
            Check(a && !b && c && d && e && pace.Count == 1, $"SH-0059: a packet pace per player and kind (first {a}, 100 ms later {b}, another player {c}, another kind {d}, 150 ms later {e}; forgotten: {pace.Count} left)");

            // a repair is timed on the server, from its start packet
            var r = new RepairTiming();
            bool noStart = r.Finish("p", 7, 3, 5000, 4);
            r.Start("p", 7, 3, 1000);
            bool early = r.Finish("p", 7, 3, 2000, 4);
            r.Start("p", 7, 3, 1000);
            bool otherPart = r.Finish("p", 7, 4, 9000, 4);
            r.Start("p", 7, 3, 1000);
            bool onTime = r.Finish("p", 7, 3, 4300, 4);
            bool twice = r.Finish("p", 7, 3, 9000, 4);
            Check(!noStart && !early && !otherPart && onTime && !twice && r.Count == 0,
                $"SH-0059: a repair counts only after its start, for its part, after most of its time, once (no start {noStart}, after 1 s of 4 {early}, another part {otherPart}, after 3.3 s {onTime}, again {twice})");

            // a save (or a server's tree) with a number past an int: the piece is left out, the rest loads
            var list = new ShipPieceSet();
            var t = new TreeAttribute();
            var pieces = new TreeAttribute();
            var bad = new TreeAttribute();
            bad.SetInt("id", 1); bad.SetString("mount", "f:main:0:0"); bad.SetString("block", "game:chest-east");
            bad.SetString("parts", "game:chest-east|0|1|0|99999999999");
            pieces["1"] = bad;
            t["pieces"] = pieces;
            Exception thrown = null;
            try { list.FromTree(t); } catch (Exception ex) { thrown = ex; }
            var blocks = new ShipBlockRecord();
            var bt = new TreeAttribute();
            bt.SetString("cells", "1|2|3|99999999999|game:chest-east;1|0|0|0|game:chest-east");
            bt.SetString("supports", "1|2|99999999999");
            Exception thrown2 = null;
            try { blocks.FromTree(bt); } catch (Exception ex) { thrown2 = ex; }
            Check(thrown == null && thrown2 == null && blocks.Cells.Count == 1 && blocks.Supports.Count == 0,
                $"SH-0059: numbers past an int in saved pieces and working blocks are left out, not thrown ({thrown?.GetType().Name ?? "none"}, {thrown2?.GetType().Name ?? "none"}; cells {blocks.Cells.Count} of 2)");

            // a server's strings cut to size
            Check(PacketChecks.Clean(new string('x', 10000) + "\n", 24).Length == 24 && PacketChecks.Clean("Boa\u0007 Esperança", 24) == "Boa Esperança",
                "SH-0059: names from a server cut to a ship's name, without control characters");
        }
    }
}
