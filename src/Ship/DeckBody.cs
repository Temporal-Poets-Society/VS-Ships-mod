using System;

namespace Hansa
{
    /// <summary>
    /// An upright box aboard, moved against her solid cells in her level ship-local frame: a player
    /// (<see cref="DeckMover"/>), an animal (<see cref="CreatureDeckMotion"/>) or a thing lying loose
    /// (<see cref="DeckItemMover"/>). X, Y, Z is the middle of its bottom.
    /// </summary>
    public abstract class DeckBody
    {
        public double X, Y, Z;
        /// <summary>Half its size along and across her, and how tall it is.</summary>
        public double HalfX, HalfZ;
        public readonly double Tall;
        public bool OnGround;

        protected DeckBody(double x, double y, double z, double halfX, double halfZ, double tall)
        {
            X = x; Y = y; Z = z;
            HalfX = halfX; HalfZ = halfZ; Tall = tall;
        }

        /// <summary>Would it overlap her, its feet here?</summary>
        protected bool Hits(VoxelGrid g, double x, double y, double z) => g.Collides(x - HalfX, y, z - HalfZ, x + HalfX, y + Tall, z + HalfZ);

        /// <summary>Is it in her? (Feet a hair into the floor, as a saved or sent place may be, aren't.)</summary>
        public bool Stuck(VoxelGrid g) => Hits(g, X, Y + 0.001, Z);

        /// <summary>Is anything of her under it, to land on?</summary>
        public bool Over(VoxelGrid g) => g.Collides(X - HalfX, g.OY, Z - HalfZ, X + HalfX, Y + 0.01, Z + HalfZ);

        /// <summary>How far it could go along an axis (0 x, 1 y, 2 z) toward d, its feet lifted.</summary>
        protected double Reach(VoxelGrid g, int axis, double d, double lift = 0) =>
            g.Sweep(axis, d, X - HalfX, Y + lift, Z - HalfZ, X + HalfX, Y + lift + Tall, Z + HalfZ);

        protected void Shift(int axis, double d)
        {
            if (axis == 0) X += d;
            else if (axis == 1) Y += d;
            else Z += d;
        }

        /// <summary>Go along an axis as far as she lets it; how far it went.</summary>
        protected double Go(VoxelGrid g, int axis, double d)
        {
            double went = Reach(g, axis, d);
            Shift(axis, went);
            return went;
        }
    }

    /// <summary>
    /// A thing lying loose aboard, a vanilla dropped item: falls, slides and comes to rest. Speeds in blocks a second.
    /// </summary>
    public class DeckItemMover : DeckBody
    {
        public double VX, VY, VZ;
        public bool Resting => OnGround && VX == 0 && VZ == 0;

        public DeckItemMover(double x, double y, double z, double halfWidth = 0.25, double height = 0.25) : base(x, y, z, halfWidth, halfWidth, height) { }

        /// <summary>
        /// Started inside her (dropped against a bulwark, a broken block's drop in its own cell): lifted clear, at most
        /// <paramref name="up"/> blocks. False if there's no room that near.
        /// </summary>
        public bool Free(VoxelGrid g, double up = 1.0)
        {
            double y0 = Y;
            for (double d = 0; d <= up + 1e-9; d += g.V / 2)
            {
                Y = y0 + d;
                if (!Stuck(g)) return true;
            }
            Y = y0;
            return false;
        }

        /// <returns>False when it has left her: nothing of her under it any more.</returns>
        public bool Step(VoxelGrid g, double dt)
        {
            // on her deck it stops within a block or so; in the air it hardly slows
            double keep = Math.Exp(-(OnGround ? 10 : 0.5) * dt);
            VX *= keep;
            VZ *= keep;
            if (OnGround && VX * VX + VZ * VZ < 1e-4) VX = VZ = 0;
            VY = Math.Max(VY - DeckMover.Gravity * dt, -DeckMover.TerminalFall);

            OnGround = Blocked(g, 1, ref VY, dt) < 0;
            Blocked(g, 0, ref VX, dt);
            Blocked(g, 2, ref VZ, dt);
            return Over(g);
        }

        /// <summary>Go at this speed; stopped by her, the speed is lost. The way it was stopped (its sign), 0 if it wasn't.</summary>
        int Blocked(VoxelGrid g, int axis, ref double speed, double dt)
        {
            double d = speed * dt;
            if (Go(g, axis, d) == d) return 0;
            speed = 0;
            return Math.Sign(d);
        }
    }
}
