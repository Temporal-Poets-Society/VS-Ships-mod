using System;

namespace TarBurning
{
    /// <summary>
    /// One burning: how long the pit has burned covered, and how much of its wood's tar has come out. No game types, so the
    /// amounts are tested offline. The clock runs only while the pit is covered; while it is open the tar burns instead. Any
    /// span of hours may be given at once (a chunk loaded again after days), with the same amounts as hour by hour.
    /// </summary>
    public class TarBurn
    {
        /// <summary>Hours burned under cover.</summary>
        public double Covered;
        /// <summary>Share of the wood's tar still in it, 1 to 0.</summary>
        public double InWood = 1;
        /// <summary>Litres out of the wood and not yet poured (less than one portion of the liquid).</summary>
        public double Pending;
        /// <summary>Litres caught in a container, and litres lost, since the pit was lit.</summary>
        public double Caught, Lost;

        static double Total(TarConfig cfg) => (double)cfg.HeatingHours + cfg.TarHours;
        public bool Finished(TarConfig cfg) => Covered >= Total(cfg) - 1e-6;
        public double HoursToTar(TarConfig cfg) => Math.Max(0, cfg.HeatingHours - Covered);

        /// <summary>
        /// Burns on for some hours and returns the litres of tar that ran out of the wood (also added to <see cref="Pending"/>).
        /// </summary>
        /// <param name="fullBlocks">The tar wood now in the pit, in full blocks.</param>
        public double Advance(double hours, bool covered, double fullBlocks, TarConfig cfg)
        {
            if (hours <= 0) return 0;
            if (!covered)
            {
                InWood = Math.Max(0, InWood - hours * cfg.OpenLossPerHour);
                return 0;
            }
            double from = Math.Max(Covered, cfg.HeatingHours), end = Total(cfg);
            Covered = Math.Min(end, Covered + hours);
            if (Covered <= from) return 0;
            // what is left in the wood runs out evenly over what is left of the time
            double share = Finished(cfg) ? InWood : InWood * (Covered - from) / (end - from);
            InWood -= share;
            double litres = share * fullBlocks * cfg.LitresPerFullBlock;
            Pending += litres;
            return litres;
        }

        /// <summary>Takes the whole portions out of <see cref="Pending"/> (100 to a litre for tar).</summary>
        public int TakePortions(double perLitre)
        {
            int n = (int)Math.Floor(Pending * perLitre + 1e-3);
            Pending = Math.Max(0, Pending - n / perLitre);
            return n;
        }

        /// <summary>
        /// Tar that found no room: some waits (<see cref="TarConfig.HoldHours"/>) and is poured later, the rest is lost, and all
        /// of it once the pit is done. Returns the portions lost now.
        /// </summary>
        public int NoRoom(int portions, double perLitre, double fullBlocks, TarConfig cfg)
        {
            double hold = Finished(cfg) ? 0 : cfg.HoldHours / cfg.TarHours * fullBlocks * cfg.LitresPerFullBlock;
            int wait = Math.Min(portions, (int)Math.Floor(hold * perLitre + 1e-3));
            Pending += wait / perLitre;
            Lost += (portions - wait) / perLitre;
            return portions - wait;
        }
    }
}
