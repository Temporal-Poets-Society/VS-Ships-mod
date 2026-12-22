using System;

namespace Hansa
{
    public enum DuelTurn { None, Tack, Wear }

    /// <summary>
    /// A helmsman: brings her to the course ordered and holds it, never closer to the wind than she points. Across the wind
    /// she tacks (bow through it) with way enough on, else she wears (stern through it); a tack not done in time is missed,
    /// and she wears instead. Headings are yaws: bow (sin yaw, cos yaw); a growing yaw turns her to port.
    /// </summary>
    public sealed class DuelHelm
    {
        /// <summary>Least share of her top speed to tack with; how far outside her no-go angle she's kept (degrees).</summary>
        public const double TackWay = 0.3, Margin = 5;
        /// <summary>Full rudder this far off her course (degrees); how much of her swing the rudder checks (seconds).</summary>
        const double FullRudderAt = 20, Check = 5;
        /// <summary>A turn is done this near her course; running, a smaller one than LeastWear is only steering (degrees).</summary>
        const double DoneWithin = 4, LeastWear = 20;

        /// <summary>How far outside her no-go angle this helmsman keeps her (degrees).</summary>
        public double Clear = Margin;
        /// <summary>The course she steers (a yaw).</summary>
        public double Course { get; private set; }
        public DuelTurn Turn { get; private set; }
        public double TurnSeconds { get; private set; }
        /// <summary>A turn across the wind: which, "started", "finished" or "missed", its seconds.</summary>
        public Action<DuelTurn, string, double> Turned;

        // which way she goes round (+1: a growing yaw), and how long she's given
        int way;
        double limit;

        public DuelHelm(double course) { Course = course; }

        /// <summary>A new course (a yaw); not while she's crossing the wind.</summary>
        public void Order(double course) { if (Turn == DuelTurn.None) Course = course; }

        /// <summary>The rudder for now (-1 port .. 1 starboard). speedShare: her speed over her top speed; turnRate in degrees a second.</summary>
        public double Steer(double yaw, double yawRate, double speedShare, double windX, double windZ, SailingDef sailing, double turnRate, double dt)
        {
            double eye = WindEye(windX, windZ);
            Course = KeepOff(Course, eye, Rad(sailing.NoGo + Clear));
            double error = Wrap(Course - yaw);
            if (Turn == DuelTurn.None) CrossTheWind(Wrap(yaw - eye), error, speedShare, sailing, turnRate);
            if (Turn != DuelTurn.None)
            {
                TurnSeconds += dt;
                if (Math.Abs(Left(error)) < Rad(DoneWithin)) End("finished");
                else if (TurnSeconds > limit)
                {
                    var missed = Turn;
                    End("missed");
                    if (missed == DuelTurn.Tack) Begin(DuelTurn.Wear, -way, error, sailing, turnRate);
                }
                if (Turn != DuelTurn.None) error = Left(error) * way;
            }
            return Math.Clamp(-error / Rad(FullRudderAt) + yawRate * Check, -1, 1);
        }

        /// <summary>Does the short way to her course (error) cross the wind? off: her heading from the wind's eye.</summary>
        void CrossTheWind(double off, double error, double speedShare, SailingDef sailing, double turnRate)
        {
            int shortWay = Math.Sign(error);
            bool bow = off * (off + error) < 0, stern = Math.Abs(off + error) > Math.PI && Math.Abs(error) > Rad(LeastWear);
            if (bow && speedShare >= TackWay) Begin(DuelTurn.Tack, shortWay, error, sailing, turnRate);
            else if (bow) Begin(DuelTurn.Wear, -shortWay, error, sailing, turnRate);
            else if (stern) Begin(DuelTurn.Wear, shortWay, error, sailing, turnRate);
        }

        /// <summary>What's left of her turn the way she goes round (radians; negative: past it).</summary>
        double Left(double error)
        {
            double left = error * way;
            if (left < 0) left += 2 * Math.PI;
            return left > 5.5 ? left - 2 * Math.PI : left;
        }

        void Begin(DuelTurn turn, int round, double error, SailingDef s, double turnRate)
        {
            Turn = turn;
            TurnSeconds = 0;
            way = round;
            double steer = turn == DuelTurn.Tack ? s.TackSteer : s.SlowSteer;
            limit = 10 + 1.5 * Left(error) * 180 / Math.PI / Math.Max(0.1, turnRate * Math.Max(0.1, steer));
            Turned?.Invoke(turn, "started", 0);
        }

        void End(string how)
        {
            var was = Turn;
            Turn = DuelTurn.None;
            Turned?.Invoke(was, how, TurnSeconds);
        }

        /// <summary>The yaw that looks right into the wind (windX, windZ: where the air goes).</summary>
        public static double WindEye(double windX, double windZ) => Math.Atan2(-windX, -windZ);

        /// <summary>The course, or the nearest one no closer to the wind's eye than this (radians).</summary>
        public static double KeepOff(double course, double eye, double closest)
        {
            double off = Wrap(course - eye);
            return Math.Abs(off) >= closest ? course : eye + (off < 0 ? -closest : closest);
        }

        public static double Wrap(double a) => Math.IEEERemainder(a, 2 * Math.PI);
        public static double Rad(double degrees) => degrees * Math.PI / 180;
    }
}
