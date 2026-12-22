using System;

namespace Hansa
{
    /// <summary>
    /// A player walking aboard: gravity, jumping, stepping up and down, not stepping off an edge while sneaking; climbing
    /// her ladders is in DeckMover.Climb.cs. Speeds are in blocks a second.
    /// </summary>
    public partial class DeckMover : DeckBody
    {
        public const double HalfWidth = 0.3;
        public const double Height = 1.85;
        public const double Gravity = 22.2;      // vanilla: 0.37 blocks/tick per second at 60 ticks/s
        public const double JumpSpeed = 8.2;     // vanilla BaseJumpForce
        public const double TerminalFall = 40;
        public const double StepHeight = 0.6;
        /// <summary>The step of a short ship's stair (a deck's 3 blocks up over 1 of run), taken over <see cref="SteepFlights"/> only.</summary>
        public const double ShipStairStep = 0.75;
        const double MinGlide = 2.5;
        static readonly double[] Steps = { 0.25, 0.5, StepHeight }, SteepSteps = { 0.25, 0.5, StepHeight, ShipStairStep };

        public double VX, VY, VZ;
        public bool Moving;
        /// <summary>
        /// Steps are taken at once by the collision, but the seat (and so the camera) glides over them: seen height = Y +
        /// SmoothOffset.
        /// </summary>
        public double SmoothOffset;
        public double SmoothY => Y + SmoothOffset;
        /// <summary>Her short ship's stairs' flights (ship-local boxes, <see cref="PiecePlanner.SteepFlightBox"/>). Null: none.</summary>
        public double[][] SteepFlights;
        double jumpCooldown;

        /// <summary>Ok; Overboard (walked or jumped off the ship); LeftShip (climbed down a rope ladder into the water).</summary>
        public enum Result { Ok, Overboard, LeftShip }

        public DeckMover(double x, double y, double z) : base(x, y, z, HalfWidth, HalfWidth, Height) { }

        bool OnSteepFlight => DeckMoveCheck.InAny(SteepFlights, X, Y, Z);

        /// <param name="wishX">desired horizontal direction (ship-local, unit length or zero)</param>
        /// <param name="climb">on ratlines: +1 up, -1 down, 0 hold</param>
        public Result Step(VoxelGrid g, double dt, double wishX, double wishZ, double speed, bool jump, bool sneak, double jumpMul = 1,
            LadderDef[] ladders = null, int climb = 0)
        {
            bool wish = wishX != 0 || wishZ != 0;
            if (Climbing != null)
                // the way you walk on it says up or down, whichever way you face; jump and sneak still climb and descend
                return StepClimb(g, dt, jump || sneak || !wish ? climb : ClimbFromWish(Climbing, wishX, wishZ, climb), ladders);
            if (rearm != null && (!wish || FarFrom(rearm.ExitBottom) && FarFrom(rearm.ExitTop))) rearm = null;
            if (wish && TryStartClimb(ladders, wishX, wishZ, g))
            {
                Glide(dt, 0);
                return Result.Ok;
            }

            double ease = 1 - Math.Exp(-(OnGround ? 14 : 2.5) * dt);
            VX += (wishX * speed - VX) * ease;
            VZ += (wishZ * speed - VZ) * ease;
            if (OnGround && !wish && VX * VX + VZ * VZ < 0.01) VX = VZ = 0;
            jumpCooldown -= dt;
            if (jump && OnGround && jumpCooldown <= 0)
            {
                VY = JumpSpeed * Math.Sqrt(Math.Max(1, jumpMul));
                OnGround = false;
                jumpCooldown = 0.5;
            }
            VY = Math.Max(VY - Gravity * dt, -TerminalFall);

            bool footed = OnGround;
            double dy = VY * dt;
            bool stopped = Go(g, 1, dy) != dy;
            OnGround = stopped && (dy < 0 || footed);
            if (stopped) VY = 0;

            double x0 = X, z0 = Z;
            Walk(g, 0, ref VX, dt, footed, sneak);
            Walk(g, 2, ref VZ, dt, footed, sneak);
            Moving = Math.Abs(X - x0) + Math.Abs(Z - z0) > 1e-4;
            if (footed && Moving && VY <= 0) StepDown(g);
            Glide(dt, Math.Sqrt(VX * VX + VZ * VZ));
            return OnGround || Over(g) ? Result.Ok : Result.Overboard;
        }

        /// <summary>Along one axis: up a step if one's in the way, and while sneaking not off an edge.</summary>
        void Walk(VoxelGrid g, int axis, ref double speed, double dt, bool footed, bool sneak)
        {
            double d = speed * dt;
            if (Math.Abs(d) < 1e-9) return;
            double free = Reach(g, axis, d);
            if (Math.Abs(free - d) > 1e-9 && footed && StepUp(g, axis, d, free)) return;
            if (sneak && OnGround && free != 0)
            {
                double x = axis == 0 ? X + free : X, z = axis == 2 ? Z + free : Z;
                if (!g.Collides(x - HalfX, Y - 0.6, z - HalfZ, x + HalfX, Y + 0.01, z + HalfZ)) free = 0;
            }
            Shift(axis, free);
            if (Math.Abs(free - d) > 1e-9) speed = 0;
        }

        /// <summary>Up the lowest step that gets further than the flat way did, then down onto it.</summary>
        bool StepUp(VoxelGrid g, int axis, double d, double flat)
        {
            foreach (double s in OnSteepFlight ? SteepSteps : Steps)
            {
                if (Hits(g, X, Y + s, Z)) continue;
                double further = Reach(g, axis, d, s);
                if (Math.Abs(further) <= Math.Abs(flat) + 1e-4) continue;
                double y0 = Y;
                Y += s;
                Shift(axis, further);
                Go(g, 1, -s);
                SmoothOffset -= Y - y0;
                return true;
            }
            return false;
        }

        /// <summary>Walking down stairs: onto the next step, instead of falling off each one.</summary>
        void StepDown(VoxelGrid g)
        {
            double reach = (OnSteepFlight ? ShipStairStep : StepHeight) + 0.05, down = Reach(g, 1, -reach);
            if (down >= -1e-6 || down <= -reach + 1e-6) return;
            Y += down;
            SmoothOffset -= down;
            OnGround = true;
            VY = 0;
        }

        /// <summary>Glide over steps at a steady rate a bit faster than we move, so stairs feel like a ramp.</summary>
        void Glide(double dt, double horizontalSpeed)
        {
            double rate = Math.Max(MinGlide, 1.25 * horizontalSpeed) * dt;
            SmoothOffset = Math.Clamp(SmoothOffset > 0 ? Math.Max(0, SmoothOffset - rate) : Math.Min(0, SmoothOffset + rate), -2.5, 2.5);
        }

        /// <summary>If it overlaps the ship, push it up until it's free (boarding, relog, ship bumped).</summary>
        public void Unstick(VoxelGrid g)
        {
            for (int i = 0; i < 16 && Hits(g, X, Y, Z); i++) Y = Math.Floor((Y - g.OY) / g.V + 1) * g.V + g.OY;
        }

        /// <summary>Is there ship floor right under these feet (within 0.3)?</summary>
        public static bool HasFloor(VoxelGrid g, double x, double y, double z) =>
            g.Collides(x - HalfWidth, y - 0.3, z - HalfWidth, x + HalfWidth, y + 0.02, z + HalfWidth);
    }
}
