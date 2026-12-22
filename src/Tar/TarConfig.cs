using System;

namespace TarBurning
{
    /// <summary>The numbers of the tar pit: ModConfig/tarburning.json on the server.</summary>
    public class TarConfig
    {
        /// <summary>Litres of tar from a full block (32 pieces) of tar wood.</summary>
        public float LitresPerFullBlock = 20;
        /// <summary>In-game hours a covered pit heats before the first tar runs.</summary>
        public float HeatingHours = 24;
        /// <summary>In-game hours the tar then runs; the pit is done at the end of them.</summary>
        public float TarHours = 24;
        /// <summary>Share of the pit's tar that burns away for each hour its cover is open (0.1: a tenth of what it began with).</summary>
        public float OpenLossPerHour = 0.1f;
        /// <summary>In-game hours' worth of tar that waits in the pit while nothing can take it, so that a barrel can be changed;
        /// what is over that is lost.</summary>
        public float HoldHours = 1;
        /// <summary>Charcoal from tar wood, as vanilla counts it for firewood (a quarter of the pieces times this): firewood
        /// gives 0.75 on average, 6 charcoal for a full block; 0.5 gives 4.</summary>
        public float CharcoalShare = 0.5f;
        /// <summary>How far one block's charcoal may be above or below its share (firewood: 0.25).</summary>
        public float CharcoalSpread = 0.15f;

        /// <summary>Puts values a hand-edited file may hold back in their range.</summary>
        public TarConfig Checked()
        {
            LitresPerFullBlock = In(LitresPerFullBlock, 0, 1000);
            HeatingHours = In(HeatingHours, 0, 10000);
            TarHours = In(TarHours, 0.1f, 10000);
            OpenLossPerHour = In(OpenLossPerHour, 0, 1);
            HoldHours = In(HoldHours, 0, 1000);
            CharcoalShare = In(CharcoalShare, 0, 1);
            CharcoalSpread = In(CharcoalSpread, 0, CharcoalShare);
            return this;
        }

        static float In(float v, float min, float max) => float.IsNaN(v) ? min : Math.Clamp(v, min, max);
    }
}
