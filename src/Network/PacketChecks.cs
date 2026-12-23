using System;
using System.Collections.Generic;
using System.Linq;

namespace Hansa
{
    /// <summary>
    /// (SH-0059, security review 21 December 2026) What the server and the client make of packets they can't trust: the
    /// fall height a player leaves a ship at, a per-player pace for packets that rebuild her (doors, names, building), a
    /// repair timed on the server, and the sizes and numbers a client takes from a server.
    /// </summary>
    public static class PacketChecks
    {
        /// <summary>
        /// Where a player leaving her seat falls from: their client's place if it is finite and within a few blocks of the
        /// server's, never lower than the server's (a client can't wish its fall away), else the server's.
        /// </summary>
        public static (double X, double Y, double Z) LeaveFallFrom(double sx, double sy, double sz, double x, double y, double z, double near = 4)
        {
            if (!double.IsFinite(x) || !double.IsFinite(y) || !double.IsFinite(z)) return (sx, sy, sz);
            if ((x - sx) * (x - sx) + (y - sy) * (y - sy) + (z - sz) * (z - sz) > near * near) return (sx, sy, sz);
            return (x, Math.Max(y, sy), z);
        }

        public static bool Finite(double x, double y, double z) => double.IsFinite(x) && double.IsFinite(y) && double.IsFinite(z);

        /// <summary>A string from the other side cut to a length, without control characters.</summary>
        public static string Clean(string s, int max)
        {
            if (s == null) return null;
            if (s.Length > max * 4) s = s.Substring(0, max * 4);
            s = new string(s.Where(c => !char.IsControl(c)).ToArray());
            return s.Length > max ? s.Substring(0, max) : s;
        }
    }

    /// <summary>One packet of a kind per player at most every so many milliseconds (doors, names, building aboard).</summary>
    public sealed class PacketPace
    {
        readonly Dictionary<(string, string), long> last = new();

        public bool Allow(string uid, string kind, long nowMs, int minMs)
        {
            if (uid == null) return false;
            var key = (uid, kind);
            if (last.TryGetValue(key, out long t) && nowMs - t < minMs && nowMs >= t) return false;
            last[key] = nowMs;
            return true;
        }

        /// <summary>A player gone: their entries go.</summary>
        public void Forget(string uid)
        {
            foreach (var k in last.Keys.Where(k => k.Item1 == uid).ToList()) last.Remove(k);
        }

        public int Count => last.Count;
    }

    /// <summary>
    /// A repair is started and finished by packets; the server keeps when it began, and a finish counts only for the part
    /// begun, after most of its time (the client's own clock times the bar; a little slack for the lag).
    /// </summary>
    public sealed class RepairTiming
    {
        readonly Dictionary<string, (long Ship, int Part, long Since)> started = new();
        public const double Slack = 0.8;

        public void Start(string uid, long ship, int part, long nowMs)
        {
            if (uid != null) started[uid] = (ship, part, nowMs);
        }

        /// <summary>May this finish count? It ends the repair begun either way.</summary>
        public bool Finish(string uid, long ship, int part, long nowMs, double seconds)
        {
            if (uid == null || !started.Remove(uid, out var s)) return false;
            return s.Ship == ship && s.Part == part && nowMs - s.Since >= seconds * 1000 * Slack;
        }

        public void Forget(string uid) { if (uid != null) started.Remove(uid); }

        public int Count => started.Count;
    }
}
