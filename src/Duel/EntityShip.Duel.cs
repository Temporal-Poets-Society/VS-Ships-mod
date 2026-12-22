namespace Hansa
{
    /// <summary>What a duel's hands do aboard, as a helmsman at the wheel would (<see cref="DuelCaptain"/>).</summary>
    public partial class EntityShip
    {
        /// <summary>Server: she counts as manned this tick, whoever's aboard (config StopWhenUnmanned stays as it is for every other ship).</summary>
        public void HoldManned() => unmannedFor = -1;

        public void OrderSails(int set)
        {
            if (SailSet == set) return;
            SailSet = set;
            SaveState(true);
        }

        public void OrderAnchor(bool down)
        {
            if (Anchored == down) return;
            Anchored = down;
            SaveState(true);
        }

        /// <summary>The wheel (-1 port .. 1 starboard), or null to let it go.</summary>
        public void OrderHelm(double? rudder) => CrawlTestInput = rudder is double r ? (0, (float)r) : null;
    }
}
