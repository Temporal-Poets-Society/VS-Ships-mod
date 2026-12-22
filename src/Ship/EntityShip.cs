using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Client;
using Vintagestory.API.Common;
using Vintagestory.API.Common.Entities;
using Vintagestory.API.Config;
using Vintagestory.API.Datastructures;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>
    /// A ship. The server sails it (sails, rudder, anchor, grounding); clients smooth its motion between position
    /// packets. Everyone aboard is mounted on one of its seats: a free deck seat per player, the helm and the bunks.
    ///
    /// It rides Sea's waves. Its height is the still-water level (<see cref="BaseY"/>) plus the heave, on the server
    /// and on every client, all worked out from the same waves and wave clock (<see cref="ShipMotion"/>). Pitch, roll
    /// and the lean in the wind are only drawn (clients): walking and collision stay level in the ship's own frame.
    /// </summary>
    public partial class EntityShip : Entity, IMountable
    {
        public ShipDefinition Def;
        public HansaMod Mod;

        // ---- sailing state (server-authoritative, synced in WatchedAttributes "ships")
        public int SailSet;           // 0 furled, then her sail steps (SailSteps), or 1 half, 2 full ((0.3.25) the sweeps astern, -1 till 0.3.24, are Crawl now)
        /// <summary>
        /// (0.3.25) Under the sweeps (<see cref="Hansa.Crawl"/>): the sails furled, she creeps ahead or astern at a walk while
        /// W or S is held at the wheel and A/D turn her directly; synced.
        /// </summary>
        public bool Crawl;
        /// <summary>(0.3.25) Under the sweeps: which way they pull now (+1 ahead, -1 astern, 0 holding her); synced, for the HUD.</summary>
        public int CrawlDrive;
        /// <summary>(0.3.25, the self-test) The sweeps' keys as if held at the wheel (ahead -1..1, turn -1 A .. +1 D), or null: the helmsman's.</summary>
        public (int Ahead, float Turn)? CrawlTestInput;
        public float SailFraction;    // 0..1 how far the sails are set (visual + drive)
        /// <summary>Her drift sideways from the wind on her hull and rig (blocks/s, + to starboard), server.</summary>
        public float Leeway;
        /// <summary>Why her sails give her little way now (a lang key for the helm's HUD), or null; synced.</summary>
        public string WhySlow;
        public float Rudder;          // -1 port .. 1 starboard
        /// <summary>Client: the rudder as drawn (the wheel, the tiller): follows the synced value smoothly at the helm's own rate.</summary>
        public float RudderShown;
        public float Speed;           // blocks/s along the heading (negative = astern)
        public float YawRate;         // rad/s
        /// <summary>Sailing by the wind (config SailByWind); off, the sails are a throttle.</summary>
        public bool SailByWind = true;
        /// <summary>Her top speed now (the design's, the server's SpeedMultiplier, copper sheathing).</summary>
        public float MaxSpeedNow;
        /// <summary>The server's PointCloser (degrees closer to the wind than her design; synced).</summary>
        public float PointCloser;
        SailingDef sails, sailsOf;
        float sailsCloser;
        (int Key, SailSteps Steps, SailingDef Def) under;
        /// <summary>Her sail's steps, and how far each of her sails is set.</summary>
        public SailSteps Steps => Outfit?.Sails ?? SailSteps.Of(Def);
        /// <summary>How she would sail with this much set (a SailFraction).</summary>
        public SailingDef SailingUnder(float fraction) => Sailing.Tuned(Steps.Under(fraction), PointCloser);
        /// <summary>How she sails under what she has set: her design's <see cref="ShipDefinition.Sailing"/> or her sail step's, tuned by <see cref="PointCloser"/>.</summary>
        public SailingDef SailingNow
        {
            get
            {
                if (Def?.Sailing == null) return null;
                int key = Steps.Any ? (int)Math.Round(SailFraction * 240) : 0;
                if (under.Def == null || under.Key != key || under.Steps != Steps) under = (key, Steps, Steps.Under(key / 240f));
                var d = under.Def;
                if (sails == null || sailsOf != d || sailsCloser != PointCloser)
                {
                    sails = Sailing.Tuned(d, PointCloser);
                    sailsOf = d;
                    sailsCloser = PointCloser;
                }
                return sails;
            }
        }
        public bool Anchored = true;
        public bool Aground;
        /// <summary>A boat's oars: +1 pulling ahead, -1 backing, 0 at rest (synced, for the stroke drawn).</summary>
        public int Rowing;
        /// <summary>A boat's rowing thwarts.</summary>
        public readonly List<RowSeat> RowSeats = new();
        /// <summary>A boat's mast that folds (its fixture's code), or null.</summary>
        string mastFixture;
        /// <summary>Her mast is up (or doesn't fold): the sail can be set.</summary>
        public bool MastUp => mastFixture == null || !OpenFittings.Contains(mastFixture);

        readonly Dictionary<string, ShipSeat> seats = new();
        IMountableSeat[] seatArray = Array.Empty<IMountableSeat>();
        public HelmSeat Helm;
        public readonly Dictionary<string, InventoryGeneric> Storages = new();
        public readonly HashSet<string> LitStoves = new();

        // ---- fittings (synced in WatchedAttributes "hansaFit")
        /// <summary>This ship's collision: the design's voxels plus closed doors and gates, and the chests and beds aboard.</summary>
        public VoxelGrid Grid;
        /// <summary>Her collision without the partitions and shut doors put aboard: what a new piece is checked against (it may stand right up to a partition).</summary>
        public VoxelGrid PlaceGrid;
        /// <summary>Doors and gates standing open (all closed on a new ship).</summary>
        public readonly HashSet<string> OpenFittings = new();
        /// <summary>Vanilla lanterns, chests and beds put on attachment points, by fixture code.</summary>
        public readonly Dictionary<string, ItemStack> Attached = new();
        /// <summary>Copper plates nailed on so far (sheathed once it reaches Def.CladdingPlates).</summary>
        public int CladPlates;
        /// <summary>(1 November 2026) What they are: "copper", "brass" or "lead" (<see cref="ShipFittings.CladdingMetals"/>).</summary>
        public string CladMetal = "copper";
        /// <summary>Her name, painted on the name board (null until someone names her).</summary>
        public string ShipName;
        /// <summary>The figurehead she carries (one of the figurehead fixture's options; null = the first).</summary>
        public string Figurehead;
        /// <summary>How her name is painted on the board: colours, size, italic (the user's note 68).</summary>
        public NameStyle NameStyle = new();
        public const int MaxNameLength = 24;
        /// <summary>Bumped whenever her collision is rebuilt (fittings, pieces, doors opened or shut).</summary>
        public int FitVersion;
        /// <summary>
        /// (review H1-17) Bumped when what the renderer builds for her fittings and pieces may have changed: not for a door, gate
        /// or hatch only opened or shut (the renderer swings those as they are).
        /// </summary>
        public int DecorVersion;
        // (client: her fittings' and pieces' trees as last loaded, to tell a door opened from anything else)
        ITreeAttribute lastFitTree, lastPiecesTree;
        /// <summary>
        /// The players whose spawn is bound to her (at the plate by the helm), by uid; synced in WatchedAttributes
        /// "hansaSpawn". The bindings themselves are the server's (<see cref="ShipSpawns"/>).
        /// </summary>
        public readonly HashSet<string> SpawnBound = new();
        public bool Clad => Def != null && CladPlates >= Def.CladdingPlates;

        // server bookkeeping
        bool prevFwd, prevBack, prevJump, prevCtrl;
        float lastCrawlYaw;
        float unmannedFor, syncAccum, waterCheckAccum, passengerCheckAccum, weedAccum;
        /// <summary>(0.1.0-dev.10) Server: loaded from the save (her chunk), till her first tick looks for anyone aboard.</summary>
        bool loadedFromSave;
        readonly HashSet<long> hitsAhead = new(), hitsHere = new();
        readonly OpenWater openWater = new();
        /// <summary>Ice one block thick in her way at the pose PoseToward last tried (BreakIce on): broken as she moves there.</summary>
        readonly List<BlockPos> iceAhead = new();
        float stillSweepAccum;
        double weedX = double.NaN, weedZ, weedYaw;
        double targetY = double.NaN;
        readonly Dictionary<string, PendingPassenger> pendingPassengers = new();

        // ---- riding the waves
        /// <summary>The still-water level the ship floats at (world y of its waterline). Pos.Y is this plus the heave.</summary>
        public double BaseY = double.NaN;
        /// <summary>
        /// The wave motion now. Server: the heave (real), pitch and roll 0. Client: what's drawn, scaled by the
        /// player's SeaMotion setting; Roll includes the lean in the wind (Heel).
        /// </summary>
        public double Heave, Pitch, Roll, Heel;
        readonly WaveTrains waves = new();
        IWaveTrainSource seaWaves;
        ISeaLink seaWavesOf;
        ContractWaves contractWaves;
        ShipWaveHull waveHull;
        ShipDefinition waveHullOf;
        public ShipWaveHull WaveHull => waveHullOf == Def && waveHull != null ? waveHull :
            (waveHull = new ShipWaveHull(waveHullOf = Def));
        /// <summary>Sea's typed API through Ships' bridge when Sea is installed (<see cref="HansaMod.SeaLink"/>), else null.</summary>
        public ISeaLink SeaLink;
        double writtenY = double.NaN;
        double renderBaseY = double.NaN, fullHeave;
        long jumpMs;

        // client smoothing
        public double RenderYaw;
        public readonly Vec3d RenderPos = new Vec3d();
        readonly Vec3d targetPos = new Vec3d();
        double targetYaw;
        long targetMs;
        bool smoothInit;
        readonly Vec3d lastWritten = new Vec3d();

        class PendingPassenger
        {
            public string Uid;
            public string SeatId;
            public double X, Y, Z;
            public double Since;
        }

        public EntityShip()
        {
            SimulationRange = 256;
        }

        // The crosshair catches her on clients (IntersectsRay, and Patches' postfix on the game's selection ray trace adds
        // the ships its chunk walk misses). On the server it stays false: arrows (EntityProjectile) and creature AI take an
        // interactable entity for a target, as the box round her middle.
        public override bool IsInteractable => Api?.Side == EnumAppSide.Client;
        public override bool ApplyGravity => false;
        public override bool ShouldReceiveDamage(DamageSource damageSource, float damage) => false;
        public override double FrustumSphereRadius => 40;
        public override bool CanStepPitch => false;
        // Stay known to (and drawn on) clients even while the chunk under the ship hasn't reached them yet, e.g. for a
        // moment after the Cylinder World seam jump; otherwise the ship is dropped and re-sent (it "pops in").
        public override bool AllowOutsideLoadedRange => true;
        public override bool CanSwivel => false;

        // ------------------------------------------------------------------ setup

        public override void Initialize(EntityProperties properties, ICoreAPI api, long InChunkIndex3d)
        {
            base.Initialize(properties, api, InChunkIndex3d);
            Mod = api.ModLoader.GetModSystem<HansaMod>();
            SeaLink = Mod?.SeaLink;
            string code = properties.Attributes?["ship"].AsString(HansaMod.DefaultShip) ?? HansaMod.DefaultShip;
            Def = Mod.GetShip(code);
            if (Def == null)
            {
                api.Logger.Error("[ships] Entity {0}: no ship definition '{1}'", Code, code);
                return;
            }

            SetCollisionBox(6, 4);
            SetSelectionBox(6, 4);
            // Clients: what the crosshair meets is her hull (IntersectsRay), not a box. Vanilla still measures the reach of
            // an attack by the selection box (the red "in reach" crosshair, the attack packet), and a 6 x 4 box round her
            // middle would light it up for anyone amidships: a speck far below her keel is never in reach.
            if (api.Side == EnumAppSide.Client) SelectionBox = new Cuboidf(-0.01f, -256f, -0.01f, 0.01f, -255.98f, 0.01f);
            Grid = Def.Grid.Clone();

            foreach (var f in Def.Fixtures)
            {
                switch (f.Type)
                {
                    case "helm":
                        Helm = new HelmSeat(this, f);
                        seats[Helm.SeatId] = Helm;
                        break;
                    case "bed":
                        var b = new BunkSeat(this, f);
                        seats[b.SeatId] = b;
                        break;
                    case "oars":
                        var rs = new RowSeat(this, f);
                        seats[rs.SeatId] = rs;
                        RowSeats.Add(rs);
                        break;
                    case "gun":
                        // the gun captain's place, behind the breech
                        var gs = new GunSeat(this, f);
                        seats[gs.SeatId] = gs;
                        break;
                    case "mast":
                        mastFixture ??= f.Code;
                        break;
                    case "attach" when f.Kind == "bed":
                        var ab = new BunkSeat(this, f);
                        seats[ab.SeatId] = ab;
                        break;
                    case "seat":
                        // a seat built into her (the heads): sat on as a chair put aboard is
                        var ss = new PieceSeat(this, f);
                        seats[ss.SeatId] = ss;
                        break;
                    case "storage":
                        var inv = new InventoryGeneric(f.Slots, "ships-" + f.Code, EntityId.ToString(), api);
                        Storages[f.Code] = inv;
                        if (api.Side == EnumAppSide.Server)
                        {
                            string fcode = f.Code;
                            inv.SlotModified += _ => SaveInventory(fcode);
                        }
                        break;
                }
            }
            RebuildSeatArray();

            LoadState();
            InitOutfit();
            decorStarts=Outfit==null && WatchedAttributes.GetTreeAttribute("hansaPieces")==null && WatchedAttributes.GetTreeAttribute("hansaFit")==null;
            // (0.3.20, step B) her deck cells, before her collision is first built
            InitSlots();
            // (0.3.21, step C) her gun places: which have their gun
            InitGunPlaces();
            LoadFittings();
            // her pieces (vanilla blocks put aboard) and her paint (ShipDecor)
            InitDecor();
            // ((0.3.27, note 207) where balls struck her)
            InitScars();
            // ((0.3.27, note 219) her brows run out to a quay
            InitBrows();
            LoadInventories();
            LoadSpawnBound();
            // her crew list and whether she's laid up (ShipCrew)
            LoadCrew();
            LoadLaidUp();
            LoadGunLays();
            InitDamage();
            InitLaunch();
            // ((0.3.30, note 234) an older save's shot scars: cracked slots now)
            if (api.Side == EnumAppSide.Server) ScarsToCracks();
            // her firehearth: vanilla's firepit inventory and fire (ShipHearth); her clay oven likewise (ShipOven)
            InitHearth();
            InitOven();

            if (api.Side == EnumAppSide.Server)
            {
                LoadPendingPassengers();
                // a new ship's lanterns, an older ship's things from places her design no longer has (ShipDecor)
                MigrateDecor();
                RescueOrphanedCargo();
            }
            else
            {
                WatchedAttributes.RegisterModifiedListener("ships", LoadState);
                WatchedAttributes.RegisterModifiedListener("hansaInv", LoadInventories);
                WatchedAttributes.RegisterModifiedListener("hansaFit", () => { LoadFittings(); LoadInventories(); });
                WatchedAttributes.RegisterModifiedListener("hansaSpawn", LoadSpawnBound);
                WatchedAttributes.RegisterModifiedListener(CrewKey, LoadCrew);
                WatchedAttributes.RegisterModifiedListener("hansaLaidUp", LoadLaidUp);
                WatchedAttributes.RegisterModifiedListener("hansaGuns", LoadGunLays);
                WatchedAttributes.RegisterModifiedListener("hansaHearth", LoadHearth);
                WatchedAttributes.RegisterModifiedListener("hansaOven", LoadOven);
                RenderPos.Set(Pos.X, Pos.Y, Pos.Z);
                RenderYaw = Pos.Yaw;
                renderBaseY = double.IsNaN(BaseY) ? Pos.Y : BaseY;
                targetPos.Set(RenderPos);
                targetYaw = RenderYaw;
                lastWritten.Set(RenderPos);
                smoothInit = true;
                Mod.Client?.OnShipLoaded(this);
            }
        }

        public override void OnEntityDespawn(EntityDespawnData despawn)
        {
            base.OnEntityDespawn(despawn);
            if (Api is ICoreClientAPI) Mod?.Client?.OnShipUnloaded(this);
            if (Api is ICoreServerAPI sapi)
            {
                foreach (var inv in Storages.Values.Cast<InventoryBase>().Append(HearthInv))
                {
                    if (inv == null) continue;
                    foreach (string uid in inv.openedByPlayerGUIds.ToArray())
                    {
                        sapi.World.PlayerByUid(uid)?.InventoryManager.CloseInventoryAndSync(inv);
                    }
                }
                if (despawn?.Reason == EnumDespawnReason.Removed || despawn?.Reason == EnumDespawnReason.Death)
                {
                    foreach (var s in seatArray.ToArray())
                    {
                        if (s.Passenger is EntityAgent a) a.TryUnmount();
                    }
                    foreach (var inv in Storages.Values) inv.DropAll(Pos.XYZ.Add(0, Def?.DeckY ?? 3, 0));
                    HearthInv?.DropAll(Pos.XYZ.Add(0, Def?.DeckY ?? 3, 0));
                    OvenInv?.DropAll(Pos.XYZ.Add(0, Def?.DeckY ?? 3, 0));
                    foreach (var stack in Attached.Values) World.SpawnItemEntity(stack, Pos.XYZ.Add(0, Def?.DeckY ?? 3, 0));
                    Attached.Clear();
                    DropPieces();
                }
            }
        }

        // ------------------------------------------------------------------ frame

        // Ship-local <-> world, as the ship is drawn: with its pitch and roll on clients (so seats, lights and clicks
        // follow the tilted deck), level on the server. Walking itself is in the level ship-local frame.

        public void LocalToWorld(double lx, double ly, double lz, out double wx, out double wy, out double wz)
        {
            ShipFrame.ToWorld(Pos.Yaw, Pitch, Roll, lx, ly, lz, out wx, out wy, out wz);
            wx += Pos.X;
            wy += Pos.Y;
            wz += Pos.Z;
        }

        public Vec3d WorldToLocal(double wx, double wy, double wz)
        {
            ShipFrame.ToLocal(Pos.Yaw, Pitch, Roll, wx - Pos.X, wy - Pos.Y, wz - Pos.Z, out double lx, out double ly, out double lz);
            return new Vec3d(lx, ly, lz);
        }

        /// <summary>(review H1-20) The same without a new Vec3d: for loops over many points.</summary>
        public void WorldToLocal(double wx, double wy, double wz, out double lx, out double ly, out double lz) =>
            ShipFrame.ToLocal(Pos.Yaw, Pitch, Roll, wx - Pos.X, wy - Pos.Y, wz - Pos.Z, out lx, out ly, out lz);

        public Vec3d LocalDirToWorld(double lx, double ly, double lz)
        {
            ShipFrame.ToWorld(Pos.Yaw, Pitch, Roll, lx, ly, lz, out double x, out double y, out double z);
            return new Vec3d(x, y, z);
        }

        public Vec3d WorldDirToLocal(double dx, double dy, double dz)
        {
            ShipFrame.ToLocal(Pos.Yaw, Pitch, Roll, dx, dy, dz, out double lx, out double ly, out double lz);
            return new Vec3d(lx, ly, lz);
        }

        /// <summary>
        /// The motion the waves give the ship at this place and heading now, at full strength. Every side gets the
        /// same answer from the same inputs (the waves are Sea's shared ones, the wave clock is shared).
        /// </summary>
        public ShipAttitude WaveMotion(double x, double z, double yaw) => WaveMotion(x, z, yaw, out _);

        /// <summary>
        /// The same, and (Sea 0.6.0) over coastal water the beach's surf under her (<see cref="ShipMotion.Surf"/>, not yet
        /// eased or added); default off the coast. A contract surface with no trains but a pose: the pose (ShipMotion.Ride).
        /// </summary>
        public ShipAttitude WaveMotion(double x, double z, double yaw, out ShipAttitude surf) => WaveMotion(x, z, yaw, out surf, out _, true);

        /// <summary>(SH-0034, for the self-test's timing) A ride without the surf plane fitted, as the ticks between fits are.</summary>
        public ShipAttitude WaveMotionNoSurfFit(double x, double z, double yaw) => WaveMotion(x, z, yaw, out _, out _, false);

        ShipAttitude WaveMotion(double x, double z, double yaw, out ShipAttitude surf, out bool surfHere, bool fitSurf)
        {
            surf = default;
            surfHere = false;
            var source = WaveSource;
            if (source == null || Def == null) return default;
            Def.Waterplane(out double halfLength, out double halfBeam, out double centreX);
            centreX = WaveHull.FlotationCentre;
            double steady = ShipMotion.SailSteadiness(SailsPressing, WindHere(x, z).Strength);
            // (the water in her slows her roll: MotionNow; the heave and pitch are the design's, alike everywhere)
            return ShipMotion.Ride(source, waves, x, z, yaw, Speed, halfLength, halfBeam, centreX, MotionNow, steady, out surf, out surfHere, fitSurf);
        }

        /// <summary>Her surf attitude, eased (<see cref="ShipMotion.EaseSurf"/>); each side its own. Zero off the coast.</summary>
        ShipAttitude surfEased;

        /// <summary>
        /// (SH-0034, review M5) How often the surf plane under her is fitted again (ms), each side for itself: it's 18 of Sea's
        /// inverse surface solves (0.12-0.23 ms a fit over a beach), and <see cref="ShipMotion.EaseSurf"/> smooths what she rides
        /// toward it over 0.4 s anyway. Off the coast nothing is fitted.
        /// </summary>
        public const long SurfFitEveryMs = 100;
        ShipAttitude surfTarget;
        /// <summary>When the surf plane was last fitted (ms); far back: fit at the next ride (half of MinValue: no overflow in now - it).</summary>
        long surfFitMs = NeverFitted;
        const long NeverFitted = long.MinValue / 2;

        /// <summary>
        /// <see cref="WaveMotion(double, double, double)"/> with the beach's surf eased over dt and added: what she rides
        /// each server tick and client frame. Off the coast exactly the waves' motion. (SH-0034) The surf she eases toward is
        /// fitted every <see cref="SurfFitEveryMs"/>, not every tick and frame.
        /// </summary>
        ShipAttitude RideNow(double x, double z, double yaw, double dt)
        {
            long now = World?.ElapsedMilliseconds ?? 0;
            bool fit = now - surfFitMs >= SurfFitEveryMs;
            var mo = WaveMotion(x, z, yaw, out var surf, out bool surfHere, fit);
            if (!surfHere) { surfTarget = default; surfFitMs = NeverFitted; }
            else if (fit) { surfTarget = surf; surfFitMs = now; }
            surfEased = ShipMotion.EaseSurf(surfEased, surfTarget, dt);
            return ShipMotion.AddSurf(mo, surfEased);
        }

        /// <summary>The waves at the ship as of the last sample (<see cref="WaveMotion"/>, the wave yaw), for reports and tests.</summary>
        public WaveTrains Waves => waves;

        /// <summary>
        /// Where her waves come from, picked at every sample: Sea's typed API whenever Sea is loaded (as before the
        /// contracts), otherwise the open sea contracts' <c>seacontracts:surface</c> on this side (calm if none).
        /// </summary>
        public IWaveTrainSource WaveSource
        {
            get
            {
                var sea = SeaLink;
                if (sea != null)
                {
                    if (seaWavesOf != sea || seaWaves == null) { seaWaves = sea.NewWaveSource(); seaWavesOf = sea; }
                    return seaWaves;
                }
                var api = Api;
                if (api == null) return null;
                return contractWaves ??= new ContractWaves(api.ObjectCache, m => api.Logger.Warning(m));
            }
        }

        /// <summary>The share of the open sea's waves that reaches (x, z): Sea's wave factor, the contract's shelter, or 1.</summary>
        public double WaveShelter(double x, double z) => WaveSource?.Shelter(x, z) ?? 1;

        public RoomDef RoomAtLocal(Vec3d l) => Def?.RoomAt(l.X, l.Y + 0.5, l.Z);

        // ------------------------------------------------------------------ looking at her (the crosshair)

        /// <summary>
        /// Where a ray (world, as the game's selection ray: dir of any length, range along it) first meets her: her hull,
        /// decks and everything of her collision, or a fixture's selection box in front of it (an empty place only while
        /// holding what goes there, as with clicking). Tilted with her drawn pitch and roll on clients, like
        /// <see cref="WorldToLocal"/>; level on the server.
        /// </summary>
        public bool RayHit(Vec3d origin, Vec3d dir, double range, ItemStack held, out ShipRayHit hit, bool aboard = true)
        {
            hit = default;
            if (Def == null || Grid == null) return false;
            bool got = ShipParts.Ray(Def, Grid, Pos.X, Pos.InternalY, Pos.Z, Pos.Yaw, Pitch, Roll, origin, dir, range,
                f => !ShipMounts.IsLegacyHook(f) && (f.Type != "attach" || f.Shown || Attached.ContainsKey(f.Code) || CoveredBy(f) != null || ShipFittings.Accepts(f, held)),
                f => OpenFittings.Contains(f.Code), f => Attached.TryGetValue(f.Code, out var st) ? st : null, out hit, Absent, GunPick);
            // a piece put aboard in front of it (ShipDecor)
            got = PieceRay(origin, dir, range, got, ref hit);
            // a sail in front of that (ShipFlooding: to look at it and mend it)
            got = SailRay(origin, dir, range, got, ref hit);
            // with something in hand that mends a panel: through what's aboard and her inside planking to it (RepairPick)
            RepairPicked = -1;
            string code = held?.Collectible?.Code?.ToString();
            if (code != null && PartDamage != null && DamageOn)
            {
                int already = got ? DamagePartFor(hit.Part) : -1;
                // ((0.3.28) a cracked piece (a partition, a door...) with what mends it in hand: that piece)
                bool pieceMends = got && hit.Part.Kind == ShipPartKind.Piece && PieceRepairFor(hit.Part.Index, code) != null;
                if (!pieceMends && (already < 0 || ShipRepairs.For(DamageParts, PartDamage, already, code) == null))
                {
                    RayToLocal(origin, dir, out var o, out var d);
                    double len = Math.Max(1e-9, dir.Length());
                    int part = RepairPick(o, d, range * len, code, aboard, out double t);
                    if (part >= 0)
                    {
                        var face = got ? hit.Face : BlockFacing.FromVector(-dir.X, -dir.Y, -dir.Z);
                        hit = default;
                        hit.Distance = t;
                        hit.Local = o.AddCopy(d.X * t, d.Y * t, d.Z * t);
                        ShipFrame.ToWorld(Pos.Yaw, Pitch, Roll, hit.Local.X, hit.Local.Y, hit.Local.Z, out double wx, out double wy, out double wz);
                        hit.World = new Vec3d(Pos.X + wx, Pos.InternalY + wy, Pos.Z + wz);
                        hit.LocalNormal = new Vec3d(-d.X, -d.Y, -d.Z);
                        hit.Face = face;
                        hit.Part = DamageParts.Parts[part].Part;
                        RepairPicked = part;
                        got = true;
                    }
                }
            }
            return got;
        }

        /// <summary>
        /// The game's selection ray: her voxels in her own frame (vanilla tests one box round her middle). Sets where the
        /// ray meets her and the face, returns the real distance to it, and the part of her it meets as the selection box
        /// index (<see cref="ShipPart"/>).
        /// </summary>
        public override bool IntersectsRay(Ray ray, AABBIntersectionTest interesectionTester, out double intersectionDistance, ref int selectionBoxIndex)
        {
            intersectionDistance = 0;
            var player = (Api as ICoreClientAPI)?.World.Player;
            var held = player?.InventoryManager?.ActiveHotbarSlot?.Itemstack;
            bool aboard = player?.Entity?.MountedOn is ShipSeat seat && seat.Ship == this;
            if (ray == null || !RayHit(ray.origin, ray.dir, ray.Length, held, out var hit, aboard)) return false;
            interesectionTester.hitPosition.Set(hit.World);
            interesectionTester.hitOnBlockFace = hit.Face;
            intersectionDistance = hit.Distance;
            selectionBoxIndex = hit.Part.Encode();
            return true;
        }

        /// <summary>How far a world point is from her (the box round her collision, in her frame; 0 inside it).</summary>
        public double DistanceToHull(double x, double y, double z)
        {
            if (Grid == null) return Pos.DistanceTo(new Vec3d(x, y, z));
            var l = WorldToLocal(x, y, z);
            double dx = Math.Max(0, Math.Max(Grid.OX - l.X, l.X - Grid.MaxX));
            double dy = Math.Max(0, Math.Max(Grid.OY - l.Y, l.Y - Grid.MaxY));
            double dz = Math.Max(0, Math.Max(Grid.OZ - l.Z, l.Z - Grid.MaxZ));
            return Math.Sqrt(dx * dx + dy * dy + dz * dz);
        }

        /// <summary>Vanilla's clicks on her do nothing: hers go through Hansa's own packets (ShipClientSystem).</summary>
        public override void OnInteract(EntityAgent byEntity, ItemSlot itemslot, Vec3d hitPosition, EnumInteractMode mode) { }

        /// <summary>The look-at box: what she is (her name is its title) and the part of her you look at.</summary>
        public override string GetInfoText()
        {
            var sb = new System.Text.StringBuilder();
            if (Def != null && Api is ICoreClientAPI capi)
            {
                if (ShipName != null) sb.AppendLine(Def.Name);
                // her crew offline: laid up (ShipCrew)
                if (LaidUp) sb.AppendLine(Lang.Get("ships:info-laidup"));
                var sel = capi.World.Player?.CurrentEntitySelection;
                if (sel?.Entity == this)
                {
                    var part = ShipPart.Decode(sel.SelectionBoxIndex);
                    string text = PartText(part);
                    if (!string.IsNullOrEmpty(text)) sb.AppendLine(text);
                    // the part's state, its leak, what mends it (the damage model)
                    DamageInfo(part, sb);
                    // a gun: ready, or reloading; how it's laid
                    if (part.Kind == ShipPartKind.Fixture && part.Index < Def.Fixtures.Length && Def.Fixtures[part.Index].Type == "gun" && GunMounted(Def.Fixtures[part.Index]))
                    {
                        var gf = Def.Fixtures[part.Index];
                        string gun = GunText(gf) + " · " + GunLaying.Text(GunLayNow(gf), gf);
                        sb.AppendLine(gun.Length > 0 ? char.ToUpperInvariant(gun[0]) + gun.Substring(1) : gun);
                    }
                    // the firehearth: burning or cold, what's cooking
                    if (part.Kind == ShipPartKind.Fixture && part.Index < Def.Fixtures.Length && Def.Fixtures[part.Index] == HearthFixture) HearthInfo(sb);
                    // the clay oven: its heat, what's in it
                    if (part.Kind == ShipPartKind.Fixture && part.Index < Def.Fixtures.Length && Def.Fixtures[part.Index] == OvenFixture) OvenInfo(sb);
                    if (part.Kind == ShipPartKind.Fixture && part.Index < Def.Fixtures.Length && Def.Fixtures[part.Index].Kind == "plate" &&
                        Attached.ContainsKey(Def.Fixtures[part.Index].Code))
                    {
                        int bound = SpawnBound.Count;
                        bool mine = capi.World.Player != null && SpawnBound.Contains(capi.World.Player.PlayerUID);
                        sb.AppendLine(mine ? Lang.Get("ships:plate-info-yours", bound) : Lang.Get("ships:plate-info", bound));
                    }
                }
            }
            sb.Append(OutfitText());
            sb.Append(base.GetInfoText());
            return sb.ToString().TrimEnd();
        }

        /// <summary>What a part of her is called: "Hull, port side, forward, below the waterline", "Main deck", a fixture's name.</summary>
        public string PartText(ShipPart part)
        {
            var map = Def?.PartMap;
            if (map == null) return null;
            string text = null;
            switch (part.Kind)
            {
                case ShipPartKind.Hull:
                {
                    var panel=Def.Hull?.Slots.FirstOrDefault(s=>s.Side==part.Side && s.Station==part.Station && s.Band==part.Band && s.HalfIndex==(part.Index&1));
                    if(panel?.Cell!=null) {text=Lang.Get(HullPanels?[panel.Index]==SlotState.Glazed?"ships:part-hull-window-cell":"ships:part-hull-cell",panel.Cell[0],panel.Cell[1],panel.Cell[2]);break;}
                    // ((0.3.26) a hull panel's height from its middle, not a whole block's band)
                    string height = Def.Hull?.Get($"hull:{(part.Side > 0 ? "s" : "p")}:{part.Station}:{part.Band}") is HullSlotDef hs
                        ? map.HeightZoneAt(part.Station, hs.Centre.Y) : map.HeightZone(part.Station, part.Band);
                    text = Lang.Get(part.InnerLayer ? "ships:part-ceiling" : "ships:part-hull", Lang.Get(part.Side > 0 ? "ships:part-side-starboard" : "ships:part-side-port"),
                        Lang.Get("ships:part-at-" + map.LengthZone(part.Station)), Lang.Get("ships:part-height-" + height),
                        part.Station + 1, part.Station + 2);
                    break;
                }
                case ShipPartKind.Deck when part.Index < Def.Decks.Length:
                {
                    string deck = Lang.Get("ships:deck-" + Def.Decks[part.Index].Code);
                    text = Lang.Get(part.Band != 0 ? "ships:part-deck-under" : "ships:part-deck", deck);
                    // in a cabin (the rooms below the main deck are the decks' own)
                    if (map.RoomOf(part) is RoomDef room && room.Min[1] >= Def.DeckY - 0.01)
                        text = Lang.Get("ships:part-in", text, Lang.Get("ships:room-" + room.Code));
                    break;
                }
                case ShipPartKind.Mast when part.Index < Def.Masts.Length:
                    text = Lang.Get("ships:mast-" + Def.Masts[part.Index].Code);
                    break;
                case ShipPartKind.Structure:
                    text = map.RoomOf(part) is RoomDef r
                        ? Lang.Get("ships:part-structure", Lang.Get("ships:room-" + r.Code))
                        : Lang.Get("ships:part-structure", Lang.Get("ships:part-at-" + map.LengthZone(part.Station)));
                    break;
                case ShipPartKind.Fixture when part.Index < Def.Fixtures.Length:
                    text = ShipHud.FixtureName(this, Def.Fixtures[part.Index]);
                    break;
                case ShipPartKind.Piece:
                    text = PieceText(part.Index);
                    break;
                case ShipPartKind.Cell:
                    // ((0.3.28, step D2) a deck cell's planking: its deck, where along her)
                    text = CellText(part);
                    break;
            }
            if (string.IsNullOrEmpty(text)) return text;
            return char.ToUpperInvariant(text[0]) + text.Substring(1);
        }

        // ------------------------------------------------------------------ IMountable

        public IMountableSeat[] Seats => seatArray;
        public EntityPos Position => Pos;
        public double StepPitch => 0;
        public Entity Controller => null;
        public Entity OnEntity => this;
        // Null on purpose: the engine copies "mount controls" from every position packet into these, which would
        // fight the helmsman's own keys. The server reads the helm seat's controls directly.
        public EntityControls ControllingControls => null;
        public bool AnyMounted() => seatArray.Any(s => s.Passenger != null);

        void RebuildSeatArray() => seatArray = seats.Values.Cast<IMountableSeat>().ToArray();

        public ShipSeat GetSeat(string seatId) => seatId != null && seats.TryGetValue(seatId, out var s) ? s : null;

        public DeckSeat GetOrCreateDeckSeat(string playerUid, double x, double y, double z)
        {
            string id = "deck:" + playerUid;
            if (seats.TryGetValue(id, out var existing) && existing is DeckSeat ds)
            {
                if (ds.Passenger == null) ds.SetLocal(x, y, z, ds.Flags);
                return ds;
            }
            ds = new DeckSeat(this, playerUid, x, y, z);
            seats[id] = ds;
            RebuildSeatArray();
            return ds;
        }

        public IMountableSeat SeatFromTree(TreeAttribute tree)
        {
            string id = tree.GetString("seatId");
            var s = GetSeat(id);
            if (s != null) return s;
            if (id != null && id.StartsWith("deck:"))
            {
                return GetOrCreateDeckSeat(id.Substring(5), tree.GetDouble("lx"), tree.GetDouble("ly", Def?.DeckY ?? 3.5), tree.GetDouble("lz"));
            }
            return null;
        }

        public void OnSeatChanged(ShipSeat seat, EntityAgent agent, bool mounted)
        {
            if (!mounted && seat is DeckSeat && seat.Passenger == null)
            {
                seats.Remove(seat.SeatId);
                RebuildSeatArray();
            }
            if (Api.Side == EnumAppSide.Server)
            {
                // leaving the helm under sail: it's lashed (ShipWatch)
                if (!mounted && seat is HelmSeat) HelmLeft(agent);
                if (agent is EntityPlayer ep)
                {
                    if (mounted) RecordPassenger(ep.PlayerUID, seat);
                    else if (seat.DoTeleportOnUnmount) ForgetPassenger(ep.PlayerUID);
                }
            }
        }

        // ------------------------------------------------------------------ passengers across save / relog

        void RecordPassenger(string uid, ShipSeat seat)
        {
            var tree = Attributes.GetOrAddTreeAttribute("hansaCrew");
            var t = tree.GetOrAddTreeAttribute(uid);
            t.SetString("seat", seat.SeatId);
            var l = seat.LocalPos;
            t.SetDouble("x", l.X);
            t.SetDouble("y", l.Y);
            t.SetDouble("z", l.Z);
            pendingPassengers.Remove(uid);
        }

        void ForgetPassenger(string uid)
        {
            Attributes.GetTreeAttribute("hansaCrew")?.RemoveAttribute(uid);
        }

        void UpdateCrewPositions()
        {
            var tree = Attributes.GetTreeAttribute("hansaCrew");
            if (tree == null) return;
            foreach (var s in seatArray)
            {
                if (s is ShipSeat ss && s.Passenger is EntityPlayer ep && tree.GetTreeAttribute(ep.PlayerUID) is ITreeAttribute t)
                {
                    t.SetString("seat", ss.SeatId);
                    var l = ss.LocalPos;
                    t.SetDouble("x", l.X);
                    t.SetDouble("y", l.Y);
                    t.SetDouble("z", l.Z);
                }
            }
        }

        void LoadPendingPassengers()
        {
            var tree = Attributes.GetTreeAttribute("hansaCrew");
            if (tree == null) return;
            foreach (var kv in tree)
            {
                if (kv.Value is not ITreeAttribute t) continue;
                pendingPassengers[kv.Key] = new PendingPassenger
                {
                    Uid = kv.Key, SeatId = t.GetString("seat"), X = t.GetDouble("x"), Y = t.GetDouble("y"), Z = t.GetDouble("z"),
                    Since = World.Calendar.TotalHours
                };
            }
        }

        /// <summary>
        /// Players still attached to an older copy of this ship (the entity was unloaded and loaded again) are moved
        /// onto this copy's matching seat.
        /// </summary>
        void AdoptStalePassengers()
        {
            foreach (IServerPlayer plr in ((ICoreServerAPI)Api).World.AllOnlinePlayers)
            {
                if (plr.Entity?.MountedOn is ShipSeat old && old.Ship != this && old.Ship.EntityId == EntityId && plr.Entity.Alive)
                {
                    var tree = new TreeAttribute();
                    old.MountableToTreeAttributes(tree);
                    if (SeatFromTree(tree) is IMountableSeat seat) plr.Entity.TryMount(seat);
                }
            }
        }

        /// <summary>Players whose ship wasn't loaded yet when they logged in get put back aboard.</summary>
        void CheckPendingPassengers()
        {
            AdoptStalePassengers();
            if (pendingPassengers.Count == 0) return;
            var sapi = (ICoreServerAPI)Api;
            foreach (var p in pendingPassengers.Values.ToArray())
            {
                var plr = sapi.World.PlayerByUid(p.Uid) as IServerPlayer;
                if (plr?.Entity == null || plr.ConnectionState != EnumClientState.Playing) continue;
                var ep = plr.Entity;
                if (ep.MountedOn != null)
                {
                    if (ep.MountedOn.Entity?.EntityId == EntityId) pendingPassengers.Remove(p.Uid);
                    continue;
                }
                pendingPassengers.Remove(p.Uid);
                if (!ep.Alive) continue;
                var seat = (p.SeatId?.StartsWith("bunk:") == true ? null : GetSeat(p.SeatId)) ?? GetOrCreateDeckSeat(p.Uid, p.X, p.Y, p.Z);
                if (seat is FixtureSeat fs && fs.Passenger != null) seat = GetOrCreateDeckSeat(p.Uid, p.X, p.Y, p.Z);
                var sp = seat.SeatPosition;
                if (ep.Pos.DistanceTo(sp.XYZ) > 64)
                {
                    ep.TeleportToDouble(sp.X, sp.Y, sp.Z, () => ep.TryMount(seat));
                }
                else ep.TryMount(seat);
            }
        }

        // ------------------------------------------------------------------ boarding and standing up (server)

        /// <summary>Is there room aboard for this player (a boat takes so many)?</summary>
        public bool HasRoomFor(Entity ep)
        {
            if (Def == null || Def.MaxAboard <= 0) return true;
            int aboard = 0;
            foreach (var s in seatArray)
            {
                if (s.Passenger == null) continue;
                if (s.Passenger.EntityId == ep.EntityId) return true;
                aboard++;
            }
            return aboard < Def.MaxAboard;
        }

        /// <summary>
        /// Pick the boat up (Shift + right-click, nobody aboard, no cargo in her): it goes into the player's inventory as
        /// the item she was put in the water from. Returns an error lang code or null.
        /// </summary>
        public string TryPickUp(IServerPlayer player)
        {
            if (Def?.PickUpItem == null) return "ships:pickup-cannot";
            if (AnyMounted()) return "ships:pickup-aboard";
            if (Attached.Count > 0 || Pieces.Count > 0) return "ships:pickup-cargo";
            foreach (var inv in Storages.Values) if (!inv.Empty) return "ships:pickup-cargo";
            if (HearthInv != null && !HearthInv.Empty) return "ships:pickup-cargo";
            if (OvenInv != null && !OvenInv.Empty) return "ships:pickup-cargo";
            var item = World.GetItem(new AssetLocation(Def.PickUpItem));
            if (item == null) return "ships:pickup-cannot";
            var stack = new ItemStack(item);
            if (ShipName != null)
            {
                stack.Attributes.SetString("shipName", ShipName);
                var style = new TreeAttribute();
                NameStyle.ToTree(style);
                stack.Attributes["shipNameStyle"] = style;
            }
            if (!player.InventoryManager.TryGiveItemstack(stack, true)) World.SpawnItemEntity(stack, player.Entity.Pos.XYZ.Add(0, 0.5, 0));
            World.Logger.Audit("{0} picked up a {1} at {2}.", player.PlayerName, Code, Pos);
            Die(EnumDespawnReason.PickedUp);
            return null;
        }

        /// <param name="unstick">lifted out of her collision if it's in it (not at a ladder's foot, review H3-5: that's outside her)</param>
        public bool Board(EntityPlayer ep, Vec3d local, bool unstick = true)
        {
            if (Def == null || !ep.Alive || !HasRoomFor(ep) || GoneDown) return false;
            var mover = new DeckMover(local.X, local.Y, local.Z);
            if (unstick) mover.Unstick(Grid);
            var seat = GetOrCreateDeckSeat(ep.PlayerUID, mover.X, mover.Y, mover.Z);
            return ep.TryMount(seat);
        }

        /// <summary>
        /// (review H1-1, H2-2, H2-3) May this player board her at this ship-local point (feet), as the server has them? The foot
        /// of one of her outside ladders (her brows' quay ends too) beside them or, for a boat, one of her boarding points
        /// within reach; or, not swimming, a free spot with floor right beside them that nothing of hers stands between
        /// (stepping or jumping aboard from a dock or another deck). Never a point inside her that a wall or her hull stands
        /// between, nor a ship in another dimension.
        /// </summary>
        /// <param name="spot">where they're put aboard: on a ladder its foot as she has it (review H3-5), else the point asked for</param>
        /// <param name="ladder">at a ladder's foot</param>
        public bool MayBoardAt(EntityPlayer ep, double x, double y, double z, out Vec3d spot, out bool ladder)
        {
            spot = new Vec3d(x, y, z);
            ladder = false;
            var g = Grid;
            if (g == null || ep == null || ep.Pos.Dimension != Pos.Dimension) return false;
            if (!double.IsFinite(x) || !double.IsFinite(y) || !double.IsFinite(z)) return false;
            LocalToWorld(x, y, z, out double wx, out double wy, out double wz);
            if (ep.Pos.SquareDistanceTo(wx, wy, wz) > 12 * 12) return false;
            var me = WorldToLocal(ep.Pos.X, ep.Pos.Y, ep.Pos.Z);
            double lag = Math.Abs(Speed) * 0.5;
            // (before her bounds: a brow's quay end lies beyond them, review H2-3)
            foreach (var l in Ladders)
            {
                if (!l.Outside || l.Bottom == null) continue;
                double dx = l.Bottom[0] - x, dy = l.Bottom[1] - y, dz = l.Bottom[2] - z;
                if (dx * dx + dy * dy + dz * dz >= 0.5 * 0.5) continue;
                // (review H2-2) from beside its foot, (review H3-3) as far as their client lets it be clicked, their lag allowed for
                double fx = l.Bottom[0] - me.X, fz = l.Bottom[2] - me.Z, fy = l.Bottom[1] - me.Y, near = Boarding.LadderReach + 0.5 + lag;
                spot = new Vec3d(l.Bottom[0], l.Bottom[1], l.Bottom[2]);
                ladder = true;
                return fx * fx + fz * fz <= near * near && fy > -3.5 && fy < 3;
            }
            if (Def.BoardFromWater)
            {
                foreach (var b in Def.BoardPoints)
                {
                    double dx = b[0] - x, dy = b[1] - y, dz = b[2] - z;
                    if (dx * dx + dy * dy + dz * dz < 0.5 * 0.5) return true;
                }
            }
            if (x < g.OX - 2 || x > g.MaxX + 2 || y < g.OY - 2 || y > g.MaxY + 2 || z < g.OZ - 2 || z > g.MaxZ + 2) return false;
            // stepped or jumped aboard: not from the water (only her ladders take a swimmer up), onto a spot with room and a
            // floor under it, close to where they are (her way and their lag allowed for)
            if (Swimmer(ep) || StandsFree(new Vec3d(x, y, z)) == null) return false;
            double hx = x - me.X, hz = z - me.Z, reach = 3 + lag;
            if (hx * hx + hz * hz > reach * reach || y - me.Y > 2.0 || me.Y - y > 1.5) return false;
            // nothing of hers between: from the spot back toward them, waist or head high (over her rail, which the server may
            // still have them on the far side of; her hull's side stops both). Only what's within a quarter block of them is
            // let pass (they themselves stand free of her: a wall between is farther from them than that, review H2-2)
            var d = new Vec3d(me.X - x, me.Y - y, me.Z - z);
            double len = d.Length();
            if (len < 1e-6) return true;
            d.Mul(1 / len);
            return g.Raycast(new Vec3d(x, y + 1, z), d, len) >= len - 0.25 || g.Raycast(new Vec3d(x, y + 1.6, z), d, len) >= len - 0.25;
        }

        /// <summary>
        /// (review H2-2) Is the water up to their waist, as the server has them (it doesn't run players' physics)? Not in a
        /// hull's dry inside (review H3-3: standing in a skiff, her floor under the sea outside).
        /// </summary>
        bool Swimmer(EntityPlayer ep)
        {
            double wy = ep.Pos.Y + 0.8;
            var bp = new BlockPos((int)Math.Floor(ep.Pos.X), (int)Math.Floor(wy), (int)Math.Floor(ep.Pos.Z), ep.Pos.Dimension);
            return World.BlockAccessor.GetBlock(bp, BlockLayersAccess.Fluid)?.IsLiquid() == true && Mod?.Dry.IsDry(ep.Pos.X, wy, ep.Pos.Z) != true;
        }

        public void StandUp(EntityAgent agent, FixtureDef near)
        {
            if (!(agent is EntityPlayer ep) || !ep.Alive) return;
            // from a gun: where the gun captain stood, behind the breech, if there's room
            // (from the heads: the deck spot in front of the seat, if there's room)
            var spot = near.Type == "gun" && StandsFree(GunSeatLocal(near)) is Vec3d at ? at
                : near.Feet?.Length == 3 && StandsFree(new Vec3d(near.Feet[0], near.Feet[1], near.Feet[2])) is Vec3d feet ? feet
                : FindStandSpot(near.PosVec, near.SelBox);
            var seat = GetOrCreateDeckSeat(ep.PlayerUID, spot.X, spot.Y, spot.Z);
            seat.SetLocal(spot.X, spot.Y, spot.Z, DeckSeat.FlagOnGround);
            ep.TryMount(seat);
        }

        /// <summary>This spot (feet, ship-local) if someone can stand there (room, and a floor under it), else null.</summary>
        public Vec3d StandsFree(Vec3d p)
        {
            var g = Grid;
            if (g == null || p == null) return null;
            if (g.Collides(p.X - DeckMover.HalfWidth, p.Y + 0.01, p.Z - DeckMover.HalfWidth, p.X + DeckMover.HalfWidth, p.Y + DeckMover.Height, p.Z + DeckMover.HalfWidth)) return null;
            return DeckMover.HasFloor(g, p.X, p.Y, p.Z) ? p : null;
        }

        /// <summary>A free spot with floor near a fixture, searched in rings around it.</summary>
        public Vec3d FindStandSpot(Vec3d near, Cuboidd avoid)
        {
            var g = Grid;
            double baseY = avoid != null ? avoid.Y1 : near.Y;
            for (double r = 0.75; r <= 3.01; r += 0.25)
            {
                for (int a = 0; a < 16; a++)
                {
                    double ang = a * Math.PI / 8;
                    double x = near.X + Math.Cos(ang) * r, z = near.Z + Math.Sin(ang) * r;
                    if (avoid != null && x + DeckMover.HalfWidth > avoid.X1 && x - DeckMover.HalfWidth < avoid.X2 &&
                        z + DeckMover.HalfWidth > avoid.Z1 && z - DeckMover.HalfWidth < avoid.Z2) continue;
                    for (double dy = 0; dy <= 1.01; dy += 0.25)
                    {
                        foreach (double y in new[] { baseY + dy, baseY - dy })
                        {
                            if (g.Collides(x - DeckMover.HalfWidth, y, z - DeckMover.HalfWidth, x + DeckMover.HalfWidth, y + DeckMover.Height, z + DeckMover.HalfWidth)) continue;
                            if (!DeckMover.HasFloor(g, x, y, z)) continue;
                            return new Vec3d(x, y, z);
                        }
                    }
                }
            }
            var b = Def.BoardPoints.Length > 0 ? Def.BoardPoints[0] : new double[] { 0, Def.DeckY, 0 };
            return new Vec3d(b[0], b[1], b[2]);
        }

        // ------------------------------------------------------------------ fixtures (server)

        public void Interact(IServerPlayer player, FixtureDef f, bool sneak = false, bool ctrl = false)
        {
            var ep = player.Entity;
            // gone down: a diver can still open what's stowed in her (the hearth too), nothing else
            if (GoneDown && !(f.Type == "storage" || f.Type == "hearth" || f.Type == "attach" && (f.Kind == "chest" || f.Kind == "cargo") && !sneak))
            {
                Notify(player, "ships:gone-down");
                return;
            }
            switch (f.Type)
            {
                case "hitch":
                    ShipTethers.TakeLead(this,f,player);
                    break;
                case "gate" when ShipSlotsBoards(player):
                {
                    // ((0.3.27, note 219) boards in hand at an entry port: run her brow out to the quay, or take it in)
                    string berr = ToggleBrow(player, f);
                    if (berr != null) Notify(player, berr);
                    break;
                }
                case "door":
                case "gate":
                    ToggleFitting(player, f);
                    break;
                case "pump":
                    // Held work, refreshed while right-click stays on the pump.
                    PumpStroke(player, f);
                    break;
                case "gun":
                {
                    // (0.3.21, step C) a gun place without its gun: nothing to work
                    if (GunAbsent(f)) { Notify(player, "ships:gunplace-no-gun"); return; }
                    // Left-click fires along its lay. The client's right-click sends Ctrl to stand behind the breech.
                    // Shift: run it in and shut its port
                    if (sneak && !ctrl && f.Lid != null)
                    {
                        string herr = ToggleGunRun(f);
                        if (herr != null) player.SendIngameError("ships-gun", Lang.GetL(player.LanguageCode, herr));
                        break;
                    }
                    if (ctrl)
                    {
                        string mountError = ManGun(f, ep);
                        if (mountError != null) player.SendIngameError("ships-gun", Lang.GetL(player.LanguageCode, mountError));
                        break;
                    }
                    // ((0.1.0-dev.7) by it: within reach of its breech, or its gun captain)
                    if (!ByGun(f, ep, LayReach)) { player.SendIngameError("ships-gun", Lang.GetL(player.LanguageCode, "ships:gun-far")); break; }
                    string err = FireGun(f, ep, player);
                    if (err == "ships:gun-reloading") player.SendIngameError("ships-gun", Lang.GetL(player.LanguageCode, err, Math.Ceiling(GunReloading(f))));
                    else if (err != null) player.SendIngameError("ships-gun", Lang.GetL(player.LanguageCode, err));
                    break;
                }
                case "hatch":
                    // a hatch onto a storage still holding something (the hold of an older ship, one big storage before
                    // it had places for chests): using it opens the hatch and the storage, Shift shuts it
                    if (f.Storage != null && !sneak && Storages.TryGetValue(f.Storage, out var held) && !held.Empty &&
                        Def.Fixture(f.Storage) is FixtureDef sf)
                    {
                        if (!OpenFittings.Contains(f.Code)) ToggleFitting(player, f);
                        player.InventoryManager.OpenInventory(held);
                        Mod.SendOpenStorage(player, this, sf.Index);
                    }
                    else ToggleFitting(player, f);
                    break;
                case "figurehead":
                    NextFigurehead(f);
                    LocalToWorld(f.Pos[0], f.Pos[1], f.Pos[2], out double fx, out double fy, out double fz);
                    World.PlaySoundAt(new AssetLocation("sounds/block/planks"), fx, fy, fz, null, true, 16);
                    break;
                case "attach":
                    InteractAttach(player, f, sneak);
                    break;
                case "helm":
                    if (Helm.Passenger != null && Helm.Passenger != ep) { Notify(player, "ships:helm-taken"); return; }
                    if (!HasRoomFor(ep)) { Notify(player, "ships:boat-full"); return; }
                    ep.TryMount(Helm);
                    break;
                case "oars":
                    // sit down at the oars: they come out while you're there
                    if (GetSeat("row:" + f.Code) is not RowSeat row) return;
                    if (row.Passenger != null && row.Passenger != ep) { Notify(player, "ships:oars-taken"); return; }
                    if (!HasRoomFor(ep)) { Notify(player, "ships:boat-full"); return; }
                    ep.TryMount(row);
                    break;
                case "mast":
                    // raise or lower the mast; lowered, her sail comes in
                    ToggleFitting(player, f);
                    if (!MastUp && SailSet != 0) { SailSet = 0; SaveState(true); }
                    break;
                case "bed":
                    TrySleep(player, f);
                    break;
                case "seat":
                    // the heads: sit down (Shift, or a step away, gets up)
                    if (GoneDown || GetSeat("sit:" + f.Code) is not PieceSeat sit) return;
                    if (sit.Passenger != null && sit.Passenger != ep) { Notify(player, "ships:piece-seat-taken"); return; }
                    ep.TryMount(sit);
                    break;
                case "storage":
                    if (!Storages.TryGetValue(f.Code, out var inv)) return;
                    player.InventoryManager.OpenInventory(inv);
                    Mod.SendOpenStorage(player, this, f.Index);
                    break;
                case "stove":
                    if (!LitStoves.Remove(f.Code)) LitStoves.Add(f.Code);
                    SaveState(true);
                    break;
                case "hearth":
                    // vanilla's firepit: open it, or put fuel or food in with Shift, a pot in, serve a bowl (ShipHearth)
                    if (f == HearthFixture) UseHearth(player, f, sneak);
                    break;
                case "oven":
                {
                    // vanilla's clay oven: firewood in, something to bake in, take out, light it (ShipOven)
                    string oerr = UseOven(player, f);
                    if (oerr != null) player.SendIngameError("ships-oven", Lang.GetL(player.LanguageCode, oerr));
                    break;
                }
                case "anchor":
                    if (TurnAnchor(player)) Notify(player, Anchored ? "ships:anchor-dropped" : "ships:anchor-weighed");
                    break;
                case "pinrail":
                {
                    // (0.3.13, note 131) the pin rails by the main shrouds: the crew belays or casts off the sheets and
                    // halyards there, as W/S at the helm (right-click more sail, Shift less)
                    string serr = WorkSails(!sneak);
                    if (serr != null) player.SendIngameError("ships-sails", Lang.GetL(player.LanguageCode, serr));
                    break;
                }
            }
        }

        /// <summary>
        /// (0.3.13, note 131) Sail set or taken in from a pin rail, a step at a time as with W and S at the helm: furled →
        /// half → full (or through her sail steps), and back (from the sweeps, more sail is half sail). The fixture packet has already checked that
        /// it's her crew. Null, or why not (laid up, her mast lowered, no more to set or take in).
        /// </summary>
        /// <summary>
        /// (0.3.25) Server: put her under the sweeps (<see cref="Hansa.Crawl"/>: only with her sails furled; the anchor is
        /// weighed), or take her off them. Not for a boat with oars, a ship laid up or gone down. False: refused.
        /// </summary>
        public bool SetCrawl(bool on)
        {
            if (on && (Def == null || Def.RowSpeed > 0 || LaidUp || GoneDown || SailSet > 0 || OnHawser)) return false;
            if (on == Crawl) return true;
            Crawl = on;
            if (on) Anchored = false;
            else CrawlDrive = 0;
            SaveState(true);
            return true;
        }

        public string WorkSails(bool more)
        {
            if (LaidUp) return "ships:laidup-closed";
            if (!MastUp) return "ships:pinrail-mast-down";
            int to = PinRailStep(SailSet, more, Steps.Full);
            if (to == SailSet) return more ? "ships:pinrail-full" : "ships:pinrail-furled";
            SailSet = to;
            SaveState(true);
            LocalToWorld(0, Def.DeckY + 1, 0, out double x, out double y, out double z);
            World.PlaySoundAt(new AssetLocation("sounds/block/cloth"), x, y, z, null, true, 24);
            return null;
        }

        /// <summary>The sail a pin rail's step leaves her with: one more (up to all; from the sweeps, the first), or one less (down to furled).</summary>
        public static int PinRailStep(int sailSet, bool more, int full = 2) =>
            more ? Math.Min(full, Math.Max(0, sailSet) + 1) : sailSet <= 0 ? sailSet : sailSet - 1;

        void TrySleep(IServerPlayer player, FixtureDef f)
        {
            var ep = player.Entity;
            if (GetSeat("bunk:" + f.Code) is not BunkSeat bunk) return;
            if (bunk.Passenger != null && bunk.Passenger != ep) { Notify(player, "ships:bunk-taken"); return; }
            if (ep.GetBehavior("tiredness") is Vintagestory.GameContent.EntityBehaviorTiredness t && t.Tiredness <= 8)
            {
                player.SendIngameError("not-tired-enough", Lang.GetL(player.LanguageCode, "not-tired-enough"));
                return;
            }
            if (World.Config.GetString("temporalStormSleeping", "0") == "0" &&
                Api.ModLoader.GetModSystem<Vintagestory.GameContent.SystemTemporalStability>()?.StormStrength > 0)
            {
                player.SendIngameError("cantsleep-tempstorm", Lang.GetL(player.LanguageCode, "cantsleep-tempstorm"));
                return;
            }
            ep.TryMount(bunk);
        }

        // ------------------------------------------------------------------ fittings (server)

        /// <summary>
        /// Is this room closed right now: a cabin or the lower deck, with nothing standing open that lets the weather in
        /// (the waist hatch opens the lower deck).
        /// </summary>
        public bool RoomEnclosed(RoomDef r)
        {
            if (r == null || !r.Enclosed) return false;
            foreach (string code in OpenFittings)
            {
                if (Def.Fixture(code)?.Unseals == r.Code) return false;
            }
            // (0.3.20, step B) an open deck cell in its ceiling or floor onto the open deck
            if (Slots != null && CellLeaks(r).Count > 0) return false;
            // (0.3.26, step D1) a hull panel of its side out
            if (HullPanels != null && HullLeaks(r).Count > 0) return false;
            // (0.3.22, step C) a lidded gun port of the room standing open (the gun run out)
            foreach (var f in ShipCompartments.LiddedPorts(Def))
                if (PortOpen(f) && ShipCompartments.PortRoom(Def, f) == r) return false;
            return true;
        }

        /// <summary>
        /// (0.3.22, step C) Is this lidded gun's port open now (its gun run out)? Shut while it's housed, and always on an empty
        /// gun place (docs/slots.md §7: the lid is her side's). A shut lid seals its port (cut in her collision or not) for
        /// her rooms (<see cref="RoomEnclosed"/>, <see cref="SealedAt"/>), an open one lets the weather in, and the sea once
        /// it's under (ShipDamage's downflood points).
        /// </summary>
        public bool PortOpen(FixtureDef f) => f?.Type == "gun" && f.Lid != null && !GunAbsent(f) && OpenFittings.Contains(f.Code);

        readonly Dictionary<(string, int, int, int), bool> sealedCache = new();

        /// <summary>
        /// Is this place (ship-local) in a closed room right now: a design room with nothing open that unseals it
        /// (<see cref="RoomEnclosed"/>), or, within one that's open, a space closed off by partitions and shut doors put
        /// aboard (<see cref="ShipCompartments"/>; worked out again when her pieces or fittings change, by block).
        /// </summary>
        public bool SealedAt(double x, double y, double z)
        {
            var r = Def?.RoomAt(x, y, z);
            if (r == null || !r.Enclosed) return false;
            // (0.3.16, note 154) a room whose walls are (partly) placed pieces is sealed only when they close it
            if (!r.Pieces && RoomEnclosed(r)) return true;
            if (Grid == null || Mounts == null) return false;
            if (!r.Pieces && !Pieces.All.Any(p => p.OnBorder || p.Role is PieceRole.Shelf or PieceRole.Hatch) && (HullPanels == null || HullLeaks(r).Count == 0)) return false;
            var key = (r.Code, (int)Math.Floor(x), (int)Math.Floor(y), (int)Math.Floor(z));
            if (sealedCache.TryGetValue(key, out bool sealedNow)) return sealedNow;
            var leaks = OpenFittings.Select(c => Def.Fixture(c)).Where(f => f?.Unseals == r.Code).Select(f => f.Sel ?? f.Box).ToList();
            // (0.3.16) a well in its ceiling open to the deck above, not panelled over
            leaks.AddRange(ShipCompartments.WellLeaks(Def, r, Pieces.All));
            // (0.3.20, step B) and her open deck cells over or under it
            leaks.AddRange(CellLeaks(r));
            // (0.3.26, step D1) and her hull panels of its side that are out
            leaks.AddRange(HullLeaks(r));
            sealedNow = ShipCompartments.Sealed(Mounts, Grid, Pieces.All, r, leaks, x, y, z, PortOpen);
            if (sealedCache.Count > 512) sealedCache.Clear();
            sealedCache[key] = sealedNow;
            return sealedNow;
        }

        /// <summary>Open or close a door, gate or hatch; it won't close on someone standing in it.</summary>
        public bool ToggleFitting(IServerPlayer player, FixtureDef f)
        {
            bool open = OpenFittings.Contains(f.Code);
            if (open && f.Box != null && BoxOccupied(f.Box))
            {
                if (player != null) Notify(player, "ships:doorway-blocked");
                return false;
            }
            // an entry port's gate swings in where the gun next to it would be, trained that way (ShipGuns)
            if (!open && GunInGateway(f) != null)
            {
                if (player != null) Notify(player, "ships:gate-gun");
                return false;
            }
            if (open) OpenFittings.Remove(f.Code);
            else OpenFittings.Add(f.Code);
            // ((0.3.27) the gate shut: her brow there comes in)
            if (open && f.Type == "gate" && Brows.ContainsKey(f.Code)) TakeInBrow(f.Code);
            FittingsChanged();
            LocalToWorld(f.Pos[0], f.Pos[1] + 1, f.Pos[2], out double x, out double y, out double z);
            World.PlaySoundAt(new AssetLocation("sounds/block/door"), x, y, z, null, true, 16);
            return true;
        }

        void InteractAttach(IServerPlayer player, FixtureDef f, bool sneak)
        {
            if (CoveredBy(f) is FixtureDef trunk) f = trunk;     // a spot a trunk on the next one lies across
            var slot = player.InventoryManager.ActiveHotbarSlot;
            if (!Attached.ContainsKey(f.Code))
            {
                if (slot?.Itemstack == null || !ShipFittings.Accepts(f, slot.Itemstack))
                {
                    Notify(player, "ships:attach-needs-" + f.Kind);
                    return;
                }
                string err = TryAttach(f, slot.Itemstack);
                if (err != null) { Notify(player, err); return; }
                slot.TakeOut(1);
                slot.MarkDirty();
                LocalToWorld(f.Pos[0], f.Pos[1], f.Pos[2], out double x, out double y, out double z);
                World.PlaySoundAt(new AssetLocation("sounds/block/planks"), x, y, z, null, true, 16);
                return;
            }
            switch (f.Kind)
            {
                case "lantern":
                case "boat":
                    TakeBack(player, f);      // like vanilla: right-click picks a lantern up; the boat comes off its chocks
                    break;
                case "chest":
                case "cargo":
                    if (sneak) TakeBack(player, f);
                    else if (Storages.TryGetValue(f.Code, out var inv))
                    {
                        player.InventoryManager.OpenInventory(inv);
                        Mod.SendOpenStorage(player, this, f.Index);
                    }
                    break;
                case "bed":
                    if (sneak) TakeBack(player, f);
                    else TrySleep(player, f);
                    break;
                case "plate":
                    // right-click with an empty hand: bind your spawn to her, or unbind it; Shift: take the plate back
                    // (every spawn bound to her ends)
                    if (sneak) TakeBack(player, f);
                    else if (slot?.Itemstack != null) Notify(player, "ships:plate-empty-hand");
                    else Mod.Spawns?.Toggle(player, this, f);
                    break;
            }
        }

        /// <summary>Put a copy of one of these items on the attachment point; returns an error lang code or null.</summary>
        public string TryAttach(FixtureDef f, ItemStack from)
        {
            if (Attached.ContainsKey(f.Code) || CoveredBy(f) != null) return "ships:attach-taken";
            if (!ShipFittings.Accepts(f, from)) return "ships:attach-needs-" + f.Kind;
            if (ShipFittings.IsTrunk(from))
            {
                // a trunk lies across this spot and the next: that one must be free too
                var pair = f.Pair != null ? Def.Fixture(f.Pair) : null;
                if (pair == null || Attached.ContainsKey(pair.Code) || CoveredBy(pair) != null) return "ships:attach-trunk-room";
            }
            if (ShipFittings.AttachBox(f, from, Def) is double[] box && BoxOccupied(box)) return "ships:attach-blocked";
            var one = from.Clone();
            one.StackSize = 1;
            Attached[f.Code] = one;
            FittingsChanged();
            return null;
        }

        /// <summary>Take an attached item back (a chest has to be empty, a bed unoccupied).</summary>
        public bool TakeBack(IServerPlayer player, FixtureDef f)
        {
            if (!Attached.TryGetValue(f.Code, out var stack)) return false;
            if ((f.Kind == "chest" || f.Kind == "cargo") && Storages.TryGetValue(f.Code, out var inv) && !inv.Empty)
            {
                if (player != null) Notify(player, "ships:chest-not-empty");
                return false;
            }
            if (f.Kind == "bed" && GetSeat("bunk:" + f.Code)?.Passenger != null)
            {
                if (player != null) Notify(player, "ships:bunk-taken");
                return false;
            }
            Attached.Remove(f.Code);
            FittingsChanged();
            if (player != null && !player.InventoryManager.TryGiveItemstack(stack, true))
            {
                World.SpawnItemEntity(stack, player.Entity.Pos.XYZ.Add(0, 0.5, 0));
            }
            // without the plate she's no one's spawn any more
            if (f.Kind == "plate" && Api.Side == EnumAppSide.Server) Mod.Spawns?.EndShip(EntityId, ShipSpawns.EndPlate);
            return true;
        }

        /// <summary>Server: note a player's spawn bound to her or not (for the plate's look-at text on clients).</summary>
        public void SetSpawnBound(string uid, string name, bool bound)
        {
            var t = WatchedAttributes.GetOrAddTreeAttribute("hansaSpawn");
            if (bound) t.SetString(uid, name ?? uid);
            else t.RemoveAttribute(uid);
            WatchedAttributes.MarkPathDirty("hansaSpawn");
            LoadSpawnBound();
        }

        void LoadSpawnBound()
        {
            SpawnBound.Clear();
            if (WatchedAttributes.GetTreeAttribute("hansaSpawn") is ITreeAttribute t)
                foreach (var kv in t) SpawnBound.Add(kv.Key);
        }

        /// <summary>The cargo spot whose trunk lies across this one (its pair), or null.</summary>
        public FixtureDef CoveredBy(FixtureDef f)
        {
            if (f.Kind != "cargo" || f.Pair == null || Attached.ContainsKey(f.Code)) return null;
            return Attached.TryGetValue(f.Pair, out var s) && ShipFittings.IsTrunk(s) ? Def.Fixture(f.Pair) : null;
        }

        /// <summary>The mesh group of the figurehead she carries ("" for none).</summary>
        public string FigureheadGroup(FixtureDef f)
        {
            if (f.Options == null || f.Groups == null || f.Options.Length == 0) return null;
            int i = Math.Max(0, Array.IndexOf(f.Options, Figurehead ?? f.Options[0]));
            return i < f.Groups.Length ? f.Groups[i] : null;
        }

        /// <summary>Carve her the next figurehead there is.</summary>
        public void NextFigurehead(FixtureDef f)
        {
            if (f.Options == null || f.Options.Length == 0) return;
            int i = Array.IndexOf(f.Options, Figurehead ?? f.Options[0]);
            Figurehead = f.Options[(i + 1) % f.Options.Length];
            FittingsChanged();
        }

        /// <summary>Paint her name on the board (blank rubs it off), in a style (null: as it was). Returns an error lang code or null.</summary>
        public string SetName(string name, NameStyle style = null)
        {
            name = new string((name ?? "").Where(c => !char.IsControl(c)).ToArray()).Trim();
            if (name.Length > MaxNameLength) return "ships:name-too-long";
            var newName = name.Length == 0 ? null : name;
            var newStyle = style?.Clean();
            // ((SH-0059) the same name again changes nothing, and rebuilds nothing)
            if (newName == ShipName && (newStyle == null || newStyle.Same(NameStyle))) return null;
            ShipName = newName;
            if (newStyle != null) NameStyle = newStyle;
            FittingsChanged();
            return null;
        }

        /// <summary>
        /// Nail copper plates (or sheets, two a plate) from the player's hand onto the bottom. Returns the plates used. In
        /// creative a click sheathes her whole bottom and nothing is used up (as paint is: note 101, one plate went on and
        /// none was left in hand).
        /// </summary>
        public int AddCladding(IServerPlayer player)
        {
            var slot = player?.InventoryManager.ActiveHotbarSlot;
            if (slot?.Itemstack == null) return 0;
            int per = ShipFittings.CladdingItemsPerPlate(slot.Itemstack);
            if (per == 0)
            {
                Notify(player, "ships:cladding-needs-copper");
                return 0;
            }
            // ((1 November 2026) one metal: a bottom begun in copper is finished and renewed in copper
            string metal = ShipFittings.CladdingMetal(slot.Itemstack);
            if (CladPlates > 0 && metal != CladMetal)
            {
                player.SendIngameError("ships-cladding", Lang.GetL(player.LanguageCode, "ships:cladding-other-metal", Lang.GetL(player.LanguageCode, "ships:cladmetal-" + CladMetal)));
                return 0;
            }
            // ((1 November 2026) sheathed: her worn plates renewed, none if it's whole)
            bool renew = Clad;
            if (renew && RenewPlates == 0)
            {
                Notify(player, "ships:cladding-whole");
                return 0;
            }
            CladMetal = metal;
            bool creative = player.WorldData?.CurrentGameMode == EnumGameMode.Creative;
            if (!creative && slot.Itemstack.StackSize < per)
            {
                Notify(player, "ships:cladding-sheets-pair");
                return 0;
            }
            int have = creative ? Def.CladdingPlates : slot.Itemstack.StackSize / per;
            int take = renew ? RenewCladding(have) : AddCladdingPlates(have);
            if (!creative)
            {
                slot.TakeOut(take * per);
                slot.MarkDirty();
            }
            string m = Lang.GetL(player.LanguageCode, "ships:cladmetal-" + CladMetal);
            player.SendMessage(GlobalConstants.InfoLogChatGroup, renew
                ? Lang.GetL(player.LanguageCode, "ships:cladding-renewed", m, take, (int)Math.Round(CladWear * 100))
                : Clad
                ? Lang.GetL(player.LanguageCode, "ships:cladding-done", m) + " " + Lang.GetL(player.LanguageCode, "ships:cladding-note-" + CladMetal)
                : Lang.GetL(player.LanguageCode, "ships:cladding-progress", CladPlates, Def.CladdingPlates, Lang.GetL(player.LanguageCode, "ships:cladmetal-" + CladMetal)), EnumChatType.Notification);
            return take;
        }

        /// <summary>(1 November 2026) Plates her worn sheathing needs to be whole again.</summary>
        public int RenewPlates => Clad && CladWear > 1e-4f ? (int)Math.Ceiling(CladWear * Def.CladdingPlates - 1e-6) : 0;

        /// <summary>(1 November 2026) Renew worn sheathing with up to this many plates. Returns the plates used.</summary>
        public int RenewCladding(int plates)
        {
            int take = Math.Max(0, Math.Min(RenewPlates, plates));
            if (take == 0) return 0;
            CladWear = Math.Max(0, CladWear - (float)take / Def.CladdingPlates);
            if (CladWear < 1e-4f) CladWear = 0;
            SaveState(true);
            return take;
        }

        public int AddCladdingPlates(int plates)
        {
            int take = Math.Max(0, Math.Min(Def.CladdingPlates - CladPlates, plates));
            if (take == 0) return 0;
            CladPlates += take;
            // her bottom is scraped clean for the sheathing (and stays clean under copper)
            if (Clad) { Fouling = 0; CladWear = 0; SaveState(true); }
            FittingsChanged();
            return take;
        }

        /// <summary>Is anyone aboard standing in this box (ship-local)?</summary>
        public bool BoxOccupied(double[] box)
        {
            foreach (var s in seatArray)
            {
                if (s.Passenger == null || s is not ShipSeat ss) continue;
                var l = ss.LocalPos;
                if (l.X + DeckMover.HalfWidth > box[0] && l.X - DeckMover.HalfWidth < box[3] &&
                    l.Y + DeckMover.Height > box[1] && l.Y < box[4] &&
                    l.Z + DeckMover.HalfWidth > box[2] && l.Z - DeckMover.HalfWidth < box[5]) return true;
            }
            return false;
        }

        /// <summary>Ladders whose top can't be passed: the entry port gate is shut.</summary>
        public bool LadderTopClosed(LadderDef l) => l.Gate != null && (l.Gate == "opening" ? !OpeningAt(l.Top) : !OpenFittings.Contains(l.Gate)) ||
                                                    !double.IsNaN(LadderCover(l));

        /// <summary>
        /// (0.3.23, note 169: "can climb through a closed hatch, then open it and leave") The underside of a shut hatch piece
        /// over a ladder's top (its way up comes out under the hatch's cells), or NaN: the climber's head stops under it
        /// (<see cref="DeckMover.CoverUnder"/>) and nobody steps onto the ladder from above through it.
        /// </summary>
        public double LadderCover(LadderDef l) => HatchCover.Under(Pieces.All, l);
        public bool LadderThroughClosed(LadderDef l) => l.Through != null && (l.Through == "opening" ? !OpeningAt(new[] { l.Top[0], l.ThroughY, l.Top[2] }) : !OpenFittings.Contains(l.Through));

        void FittingsChanged()
        {
            SyncChestStorages();
            SaveFittings();
            RebuildGrid();
        }

        void RebuildGrid(bool openingsOnly = false)
        {
            if (!openingsOnly) DecorVersion++;
            if (Def == null || Grid == null) return;
            ShipFittings.ApplySolids(Def, Grid, f => OpenFittings.Contains(f.Code), f => Attached.TryGetValue(f.Code, out var st) ? st : null, GunAbsent);
            Outfit?.Def.Empty(Grid, Outfit.Done);
            // (0.3.20, step B) her deck cells as they are: one taken up is an opening
            ApplySlots(Grid);
            // the pieces put aboard (ShipDecor): the partitions and shut doors last, after PlaceGrid is taken
            FillPieceSolids(Grid, walls: false);
            if (PlaceGrid == null) PlaceGrid = Grid.Clone(); else PlaceGrid.CopyFrom(Grid);
            FillPieceSolids(Grid, walls: true);
            FitVersion++;
            sealedCache.Clear();
        }

        /// <summary>A storage for every chest, trunk, vessel and crate aboard (sized like it), none for spots left empty.</summary>
        void SyncChestStorages()
        {
            foreach (var f in Def.Fixtures)
            {
                if (f.Type != "attach" || (f.Kind != "chest" && f.Kind != "cargo")) continue;
                if (Attached.TryGetValue(f.Code, out var stack))
                {
                    int slots = ShipFittings.ContainerSlots(stack);
                    if (Storages.TryGetValue(f.Code, out var existing) && existing.Count == slots) continue;
                    var inv = new InventoryGeneric(slots, "ships-" + f.Code, EntityId.ToString(), Api);
                    if (Api.Side == EnumAppSide.Server)
                    {
                        string fcode = f.Code;
                        inv.SlotModified += _ => SaveInventory(fcode);
                    }
                    Storages[f.Code] = inv;
                }
                else if (Storages.Remove(f.Code) && Api.Side == EnumAppSide.Server)
                {
                    WatchedAttributes.GetTreeAttribute("hansaInv")?.RemoveAttribute(f.Code);
                }
            }
        }

        void SaveFittings()
        {
            var t = WatchedAttributes.GetOrAddTreeAttribute("hansaFit");
            t.SetString("open", string.Join(",", OpenFittings));
            t.SetInt("clad", CladPlates);
            t.SetString("cladMetal", CladMetal);
            if (ShipName != null) t.SetString("name", ShipName); else t.RemoveAttribute("name");
            NameStyle.ToTree(t);
            if (Figurehead != null) t.SetString("figurehead", Figurehead); else t.RemoveAttribute("figurehead");
            var at = new TreeAttribute();
            foreach (var kv in Attached) at.SetItemstack(kv.Key, kv.Value);
            t["attach"] = at;
            WatchedAttributes.MarkPathDirty("hansaFit");
        }

        void LoadFittings()
        {
            if (Def == null) return;
            var t = WatchedAttributes.GetTreeAttribute("hansaFit");
            OpenFittings.Clear();
            Attached.Clear();
            CladPlates = 0;
            CladMetal = "copper";
            ShipName = null;
            Figurehead = null;
            NameStyle = NameStyle.FromTree(t);
            if (t == null)
            {
                // a new ship: what starts open (a boat's mast starts lowered)
                foreach (var f in Def.Fixtures) if (f.StartOpen && f.Opens) OpenFittings.Add(f.Code);
            }
            if (t != null)
            {
                foreach (string s in (t.GetString("open") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries)) OpenFittings.Add(s);
                CladPlates = t.GetInt("clad");
                CladMetal = Array.IndexOf(ShipFittings.CladdingMetals, t.GetString("cladMetal")) >= 0 ? t.GetString("cladMetal") : "copper";
                ShipName = PacketChecks.Clean(t.GetString("name"), MaxNameLength);
                Figurehead = t.GetString("figurehead");
                if (t.GetTreeAttribute("attach") is ITreeAttribute at)
                {
                    foreach (var kv in at)
                    {
                        var stack = at.GetItemstack(kv.Key);
                        if (stack == null || !stack.ResolveBlockOrItem(World)) continue;
                        if (Def.Fixture(kv.Key) is FixtureDef f && f.Type == "attach") Attached[kv.Key] = stack;
                    }
                }
            }
            SyncChestStorages();
            RebuildGrid(OnlyOpeningsChanged(t, ref lastFitTree));
            // (clients: a lidded gun's port opened or shut runs it out or in from now)
            NotePorts();
        }

        /// <summary>
        /// (review H1-17, clients) Is this tree as it was last time (kept in last) but for what's open? Then only a door, gate
        /// or hatch was opened or shut.
        /// </summary>
        bool OnlyOpeningsChanged(ITreeAttribute t, ref ITreeAttribute last)
        {
            if (Api?.Side != EnumAppSide.Client) return false;
            bool same = last != null && t != null && SameButOpen(t, last);
            last = t?.Clone() as ITreeAttribute;
            return same;
        }

        bool SameButOpen(ITreeAttribute a, ITreeAttribute b)
        {
            foreach (var kv in a)
                if (kv.Key != "open" && !b.HasAttribute(kv.Key)) return false;
            foreach (var kv in b)
            {
                if (kv.Key == "open") continue;
                var av = a[kv.Key];
                if (av == null) return false;
                if (av is ITreeAttribute at && kv.Value is ITreeAttribute bt) { if (!SameButOpen(at, bt)) return false; }
                else if (!av.Equals(World, kv.Value)) return false;
            }
            return true;
        }

        internal void Notify(IServerPlayer player, string langCode)
        {
            player.SendMessage(GlobalConstants.InfoLogChatGroup, Lang.GetL(player.LanguageCode, langCode), EnumChatType.Notification);
        }

        public override void OnReceivedClientPacket(IServerPlayer player, int packetid, SerializedData data, ref CachedAccessPerms perms)
        {
            // (review H1-26: a ship whose design is gone has no fixtures to answer for)
            if (Def == null) { base.OnReceivedClientPacket(player, packetid, data, ref perms); return; }
            // storage dialogs: packet id = (fixture index + 1) << 11 | inventory packet
            int fi = (packetid >> 11) - 1;
            int inner = packetid & 2047;
            // a piece's storage (ShipDecor)
            if (PieceInventoryPacket(player, fi, inner, data)) return;
            if (fi >= 0 && fi < Def.Fixtures.Length && Storages.TryGetValue(Def.Fixtures[fi].Code, out var inv))
            {
                InventoryPacket(inv, player, inner, data);
                return;
            }
            // the hearth's dialog (vanilla's firepit inventory)
            if (fi >= 0 && fi < Def.Fixtures.Length && Def.Fixtures[fi] == HearthFixture && HearthInv != null)
            {
                InventoryPacket(HearthInv, player, inner, data);
                return;
            }
            base.OnReceivedClientPacket(player, packetid, data, ref perms);
        }

        // ------------------------------------------------------------------ persistence

        void SaveInventory(string code)
        {
            var tree = WatchedAttributes.GetOrAddTreeAttribute("hansaInv");
            bool known = tree.HasAttribute(code);
            var t = new TreeAttribute();
            Storages[code].ToTreeAttributes(t);
            tree[code] = t;
            // Only this storage goes out again (the hold is big); clients' listener on "hansaInv" still fires. A partial
            // update for a path a client doesn't have yet would land as a top-level key named "hansaInv/<code>", so a
            // storage saved for the first time sends the whole tree.
            WatchedAttributes.MarkPathDirty(known ? "hansaInv/" + code : "hansaInv");
        }

        /// <summary>
        /// Chests an older version of the design had (and whatever was in them) are gone from the design: move their
        /// contents into the hold, or onto the deck if it's full, so nothing is lost. Likewise what was put on a place
        /// the design no longer has (since 0.3.6 the hold's ladder comes down where two pairs of cargo places were): the
        /// chest, vessel, crate or trunk itself goes into the hold.
        /// </summary>
        void RescueOrphanedCargo()
        {
            Storages.TryGetValue("hold", out var hold);
            void Stow(ItemStack stack) => StowInHold(stack);

            var orphaned = new List<string>();
            var tree = WatchedAttributes.GetTreeAttribute("hansaInv");
            if (tree != null) foreach (var kv in tree) if (!Storages.ContainsKey(kv.Key)) orphaned.Add(kv.Key);
            RescueOrphanedCargoRest(hold, orphaned, tree, Stow);
        }

        /// <summary>Into the hold (stacked onto what's like it), or onto her deck where it's full or she has none: nothing is lost. The hold is saved by the caller.</summary>
        public void StowInHold(ItemStack stack)
        {
            Storages.TryGetValue("hold", out var hold);
            {
                if (hold != null)
                {
                    foreach (var target in hold)
                    {
                        if (stack == null || stack.StackSize <= 0) break;
                        if (target.Empty) { target.Itemstack = stack; stack = null; target.MarkDirty(); break; }
                        int moved = target.Itemstack.Equals(World, stack, GlobalConstants.IgnoredStackAttributes)
                            ? Math.Min(stack.StackSize, target.Itemstack.Collectible.MaxStackSize - target.Itemstack.StackSize) : 0;
                        if (moved > 0)
                        {
                            target.Itemstack.StackSize += moved;
                            stack.StackSize -= moved;
                            target.MarkDirty();
                        }
                    }
                }
                if (stack != null && stack.StackSize > 0) World.SpawnItemEntity(stack, Pos.XYZ.Add(0, (Def?.DeckY ?? 3) + 1, 0));
            }
        }

        void RescueOrphanedCargoRest(InventoryBase hold, List<string> orphaned, ITreeAttribute tree, Action<ItemStack> Stow)
        {
            foreach (string code in orphaned)
            {
                if (tree.GetTreeAttribute(code) is ITreeAttribute t)
                {
                    var old = new InventoryGeneric(Math.Max(1, t.GetInt("qslots", 64)), "ships-old-" + code, EntityId.ToString(), Api);
                    old.FromTreeAttributes(t);
                    old.AfterBlocksLoaded(World);
                    foreach (var slot in old)
                    {
                        if (!slot.Empty) Stow(slot.Itemstack);
                    }
                    Api.Logger.Notification("[ships] Moved the contents of the old {0} into the hold", code);
                }
                tree.RemoveAttribute(code);
            }

            var gone = new List<string>();
            var attached = WatchedAttributes.GetTreeAttribute("hansaFit")?.GetTreeAttribute("attach");
            if (attached != null && Def != null)
                foreach (var kv in attached) if (!(Def.Fixture(kv.Key) is FixtureDef f && f.Type == "attach")) gone.Add(kv.Key);
            foreach (string code in gone)
            {
                var stack = attached.GetItemstack(code);
                attached.RemoveAttribute(code);
                if (stack == null || !stack.ResolveBlockOrItem(World)) continue;
                Api.Logger.Notification("[ships] Moved the {0} from the old place {1} into the hold", stack.Collectible.Code, code);
                Stow(stack);
            }

            if (orphaned.Count > 0 || gone.Count > 0)
            {
                if (hold != null) SaveInventory("hold");
                if (orphaned.Count > 0) WatchedAttributes.MarkPathDirty("hansaInv");
                if (gone.Count > 0) WatchedAttributes.MarkPathDirty("hansaFit");
            }
        }

        void LoadInventories()
        {
            var tree = WatchedAttributes.GetTreeAttribute("hansaInv");
            if (tree == null) return;
            foreach (var kv in Storages)
            {
                if (tree.GetTreeAttribute(kv.Key) is ITreeAttribute t)
                {
                    kv.Value.FromTreeAttributes(t);
                    kv.Value.AfterBlocksLoaded(World);
                }
            }
        }

        public void SaveState(bool force)
        {
            // (review H1-14) written when it's sent: forced, or a fifth of a second on when anything the clients see has
            // changed (what changes smoothly, by more than a little), else every few seconds
            if (!force && syncAccum < 0.2f) return;
            syncAccum = 0;
            var t = WatchedAttributes.GetOrAddTreeAttribute("ships");
            long now = World.ElapsedMilliseconds;
            if (!force && now - stateSentMs < StateHeartbeatMs && now >= stateSentMs && !WriteState(t, false)) return;
            WriteState(t, true);
            stateSentMs = now;
            WatchedAttributes.MarkPathDirty("ships");
        }

        const long StateHeartbeatMs = 3000;
        long stateSentMs;
        readonly StateWriter stateWriter = new();

        /// <summary>Her sailing state into her "ships" tree (write), or only whether it differs from what's in it (review H1-14).</summary>
        bool WriteState(ITreeAttribute t, bool write)
        {
            var w = stateWriter;
            w.Reset(t, write);
            w.Int("sailSet", SailSet);
            w.Bool("crawl", Crawl);
            w.Int("crawlDrive", CrawlDrive);
            w.Float("sail", SailFraction, Steps.Any ? 0.01f / Def.Sails.Length : 0.01f);
            w.Float("leeway", Leeway, 0.01f);
            w.Str("whySlow", WhySlow);
            w.Float("rudder", Rudder, 0.01f);
            w.Float("speed", Speed, 0.01f);
            w.Float("yawRate", YawRate, 0.0005f);
            w.Bool("anchored", Anchored);
            w.Bool("aground", Aground);
            w.Int("rowing", Rowing);
            w.Bool("waiting", Waiting);
            w.Bool("byWind", SailByWind);
            w.Float("maxSpeed", MaxSpeedNow, 0.01f);
            w.Float("pointCloser", PointCloser);
            w.Str("stoves", string.Join(",", LitStoves));
            w.Bool("guns", CannonsOn);
            w.Bool("gunsNeedShot", CannonsNeedShot);
            w.Bool("hearth", HearthOn);
            w.Bool("oven", OvenOn);
            w.Int("lee", Lee);
            w.Double("brace", Brace, 0.004);
            w.Double("sheet", Sheet, 0.004);
            w.Double("lateenSheet", LateenSheet, 0.004);
            w.Float("leeShown", LeeShown, 0.01f);
            w.Saved("targetY", targetY);
            // (review H2-4: the height clients draw her at)
            if (!double.IsNaN(BaseY)) w.Double("baseY", BaseY, 0.01);
            SaveFloodState(w);
            return w.Changed;
        }

        /// <summary>
        /// (review H1-14) Writes her state into a tree, or (not writing) only finds whether it differs from what's there: what
        /// changes smoothly by more than its "near".
        /// </summary>
        sealed class StateWriter
        {
            ITreeAttribute t;
            bool write;
            public bool Changed;

            public void Reset(ITreeAttribute tree, bool w) { t = tree; write = w; Changed = false; }

            public void Int(string k, int v) { if (write) t.SetInt(k, v); else if (!Changed && (!t.HasAttribute(k) || t.GetInt(k) != v)) Changed = true; }
            public void Bool(string k, bool v) { if (write) t.SetBool(k, v); else if (!Changed && (!t.HasAttribute(k) || t.GetBool(k) != v)) Changed = true; }
            public void Float(string k, float v, float near = 0) { if (write) t.SetFloat(k, v); else if (!Changed && (!t.HasAttribute(k) || Math.Abs(t.GetFloat(k) - v) > near)) Changed = true; }
            public void Double(string k, double v, double near = 0) { if (write) t.SetDouble(k, v); else if (!Changed && (!t.HasAttribute(k) || Math.Abs(t.GetDouble(k) - v) > near)) Changed = true; }

            public void Str(string k, string v)
            {
                if (write) { if (v != null) t.SetString(k, v); else t.RemoveAttribute(k); }
                else if (!Changed && t.GetString(k) != v) Changed = true;
            }

            /// <summary>Kept for her save, not for the clients: written (when it's a number), never compared.</summary>
            public void Saved(string k, double v) { if (write && !double.IsNaN(v)) t.SetDouble(k, v); }
        }

        /// <summary>
        /// Why her set sails give her little way (a lang key for the helm's HUD), or null: taken aback (the wind right
        /// ahead: sternway), in irons (closer to it than she can sail), her rig too hurt to draw, or the water in her.
        /// </summary>
        string SlowReason(float target, float maxSpeed)
        {
            if (SailSet <= 0 || Anchored || OnBottom || !SailByWind || Def == null) return null;
            var w = WindHere(Pos.X, Pos.Z);
            double angle = Sailing.WindAngle(w.X, w.Z, Pos.Yaw, out _);
            if (angle < SailingNow.NoGo) return angle < SailingNow.NoGo / 2 ? "ships:why-aback" : "ships:why-irons";
            if (SailDrive < 0.35) return "ships:why-rig";
            if (SpeedFactorNow < 0.5) return "ships:why-water";
            return null;
        }

        void LoadState()
        {
            var t = WatchedAttributes.GetTreeAttribute("ships");
            if (t == null)
            {
                foreach (var f in Def.Fixtures) if (f.Type == "stove") LitStoves.Add(f.Code);
                return;
            }
            SailSet = t.GetInt("sailSet");
            Crawl = t.GetBool("crawl");
            CrawlDrive = t.GetInt("crawlDrive");
            // ((0.3.25) a ship saved under the sweeps astern (-1, till 0.3.24) is under the sweeps now)
            if (SailSet < 0) { SailSet = 0; Crawl = true; }
            SailFraction = t.GetFloat("sail");
            Leeway = t.GetFloat("leeway");
            WhySlow = t.GetString("whySlow");
            Rudder = t.GetFloat("rudder");
            Speed = t.GetFloat("speed");
            YawRate = t.GetFloat("yawRate");
            Anchored = t.GetBool("anchored", true);
            Aground = t.GetBool("aground");
            Rowing = t.GetInt("rowing");
            Waiting = t.GetBool("waiting");
            SailByWind = t.GetBool("byWind", true);
            MaxSpeedNow = t.GetFloat("maxSpeed", Def.MaxSpeed);
            PointCloser = t.GetFloat("pointCloser");
            LitStoves.Clear();
            foreach (string s in (t.GetString("stoves") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries)) LitStoves.Add(s);
            CannonsOn = t.GetBool("guns", true);
            CannonsNeedShot = t.GetBool("gunsNeedShot");
            HearthOn = t.GetBool("hearth", true);
            OvenOn = t.GetBool("oven", true);
            Lee = t.GetInt("lee");
            Brace = t.GetDouble("brace");
            Sheet = t.GetDouble("sheet");
            LateenSheet = t.GetDouble("lateenSheet");
            LeeShown = t.GetFloat("leeShown", Lee);
            if (t.HasAttribute("targetY")) targetY = t.GetDouble("targetY");
            if (t.HasAttribute("baseY")) BaseY = t.GetDouble("baseY");
            LoadFloodState(t);
        }

        // ------------------------------------------------------------------ server sailing

        public override void OnGameTick(float dt)
        {
            base.OnGameTick(dt);
            if (Def == null) return;
            if (Api.Side == EnumAppSide.Server) ServerTick(dt);
        }

        /// <summary>Anyone online aboard her (leaving: a player logging out, not counted; -1 for none).</summary>
        public bool Manned(long leaving = -1)
        {
            foreach (IServerPlayer sp in ((ICoreServerAPI)Api).World.AllOnlinePlayers)
            {
                if (sp.ConnectionState == EnumClientState.Playing && sp.Entity is EntityPlayer ep && ep.Alive && ep.EntityId != leaving &&
                    ep.MountedOn?.Entity?.EntityId == EntityId) return true;
            }
            return false;
        }

        /// <summary>
        /// (0.1.0-dev.10) Server: nobody aboard (<see cref="Unmanned"/>): her anchor down, her sails furled, off the sweeps;
        /// loaded from the save: and no way on her at all (nobody saw her come to).
        /// </summary>
        public void StopUnmanned(bool loaded)
        {
            Anchored = true;
            SailSet = 0;
            Crawl = false;
            CrawlDrive = 0;
            if (loaded)
            {
                Speed = 0;
                YawRate = 0;
                Leeway = 0;
                SailFraction = 0;
            }
            SaveState(true);
        }

        public override void OnEntityLoaded()
        {
            base.OnEntityLoaded();
            if (Api?.Side == EnumAppSide.Server) loadedFromSave = true;
        }

        void ServerTick(float dt)
        {
            dt = Math.Min(dt, 0.2f);
            syncAccum += dt;
            var cfg = Mod.Config;

            // something else moved the ship up or down (a teleport): that's its still-water level now
            if (double.IsNaN(BaseY) || !double.IsNaN(writtenY) && Math.Abs(Pos.Y - writtenY) > 1e-4)
            {
                BaseY = Pos.Y + Sinkage;
                targetY = double.NaN;
                waterCheckAccum = 99;
                // (review H2-4) clients' height for her at once
                SaveState(true);
            }

            passengerCheckAccum += dt;
            if (passengerCheckAccum > 1)
            {
                passengerCheckAccum = 0;
                if (!GoneDown) CheckPendingPassengers();
                UpdateCrewPositions();
            }

            // going down, or on the bottom: no sailing, no waves (ShipFlooding)
            if (GoneDown)
            {
                if (!double.IsNaN(BaseY)) SinkTick(dt);
                SaveState(false);
                return;
            }

            // on the ways of her launch (ShipLaunching)
            if (Launching != null) { LaunchTick(dt); return; }

            // laid up while none of her crew is online (ShipCrew): anchored, furled, no water, damage or wear
            LaidUpTick(dt);
            // the watch over anyone asleep aboard (ShipWatch)
            WatchTick(dt);
            // ((0.3.27, note 219) a brow comes in when she leaves)
            BrowTick(dt);
            bool manned = Manned();
            unmannedFor = manned ? 0 : unmannedFor + dt;
            // ((0.1.0-dev.10) loaded from the save with nobody aboard: stopped where she lies, before anyone's put back
            // aboard; she may have been saved under way after her people's places were, Unmanned)
            bool loaded = loadedFromSave;
            loadedFromSave = false;
            if (cfg.StopWhenUnmanned && !manned && (loaded || unmannedFor > cfg.UnmannedStopSeconds) &&
                Unmanned.UnderWay(Anchored, SailSet, Crawl, Speed, YawRate, Leeway, loaded))
                StopUnmanned(loaded);

            // helm input
            // ((SH-0058) not from someone at her helm who may not use her fittings: put off it within a second, KeepAccess)
            var c = Helm?.Passenger != null && !(Helm.Passenger is EntityPlayer helmsman && !MayUse(helmsman.PlayerUID)) ? Helm.Controls : null;
            float rudderIn = 0;
            // ((0.3.25) the sweeps: Ctrl (the sprint key) at the wheel puts her under them with her sails furled, or takes
            // her off them; under them W/S held creep her ahead/astern and A/D turn her; S with the sails furled mans them too,
            // as the sweeps astern did till 0.3.24. A boat has her oars instead)
            bool mayCrawl = Def.RowSpeed <= 0;
            int crawlAhead = 0;
            float crawlTurn = 0;
            if (c != null)
            {
                bool ctrl = c.Sprint || c.CtrlKey;
                if (ctrl && !prevCtrl && mayCrawl && !SetCrawl(!Crawl) && Helm.Passenger is EntityPlayer hp && hp.Player is IServerPlayer hsp)
                    Notify(hsp, OnHawser ? "ships:hawser-holds" : "ships:sweeps-furl-first");
                if (Crawl)
                {
                    crawlAhead = (c.Forward ? 1 : 0) - (c.Backward ? 1 : 0);
                    crawlTurn = HelmMath.RudderInput(c.Left, c.Right);
                }
                else
                {
                    if (c.Forward && !prevFwd) { SailSet = Math.Min(Steps.Full, SailSet + 1); SaveState(true); }
                    if (c.Backward && !prevBack)
                    {
                        if (SailSet > 0) { SailSet--; SaveState(true); }
                        else if (mayCrawl) { SetCrawl(true); crawlAhead = -1; }
                    }
                }
                if (c.Jump && !prevJump) TurnAnchor((Helm.Passenger as EntityPlayer)?.Player as IServerPlayer);
                rudderIn = HelmMath.RudderInput(c.Left, c.Right);
                prevFwd = c.Forward; prevBack = c.Backward; prevJump = c.Jump; prevCtrl = ctrl;
            }
            else prevFwd = prevBack = prevJump = prevCtrl = false;
            if (CrawlTestInput is (int ta, float tt))
            {
                crawlAhead = ta;
                crawlTurn = tt;
                rudderIn = tt;
            }
            if (SailSet < 0) SailSet = 0;
            if (!MastUp && SailSet > 0) { SailSet = 0; SaveState(true); }
            // (under the sweeps only furled, at anchor never, afloat; setting sail or letting go the anchor ends it)
            if (Crawl && !Hansa.Crawl.Holds(SailSet, Anchored, GoneDown, Def.RowSpeed)) { Crawl = false; SaveState(true); }
            if (!Crawl) crawlAhead = 0;
            if (crawlAhead != CrawlDrive) { CrawlDrive = crawlAhead; SaveState(true); }

            // the oars: everyone at a rowing thwart pulls (W) or backs (S); A/D pull one side harder, which turns her when
            // nobody has the tiller. Rowing off weighs the grapnel.
            int pulling = 0, rowers = 0;
            float rowTurn = 0;
            foreach (var rs in RowSeats)
            {
                if (rs.Passenger == null) continue;
                rowers++;
                var rc = rs.Controls;
                pulling += (rc.Forward ? 1 : 0) - (rc.Backward ? 1 : 0);
                rowTurn += HelmMath.RudderInput(rc.Left, rc.Right);
            }
            if (pulling != 0 && Anchored) { Anchored = false; SaveState(true); }
            if (c == null && rowers > 0) rudderIn = GameMath.Clamp(rowTurn, -1, 1);
            if (Math.Sign(pulling) != Rowing) { Rowing = Math.Sign(pulling); SaveState(true); }

            float rudderRate = Def.RudderSpeed / 45f;
            Rudder += GameMath.Clamp(rudderIn - Rudder, -rudderRate * dt, rudderRate * dt);

            SailFraction = Steps.Work(SailFraction, SailSet, dt);
            ServerLateens(dt);
            TrimRig(dt);

            float maxSpeed = Def.MaxSpeed * cfg.SpeedMultiplier * (Clad && ShipFittings.SheathingOf(CladMetal).Fast ? 1 + Def.CladdingSpeedBonus : 1) * (float)SpeedFactorNow;
            if (maxSpeed != MaxSpeedNow || cfg.SailByWind != SailByWind || cfg.Cannons != CannonsOn || cfg.CannonsNeedShot != CannonsNeedShot || cfg.PointCloser != PointCloser)
            {
                MaxSpeedNow = maxSpeed;
                PointCloser = cfg.PointCloser;
                SailByWind = cfg.SailByWind;
                CannonsOn = cfg.Cannons;
                CannonsNeedShot = cfg.CannonsNeedShot;
                SaveState(true);
            }
            // under sail the wind decides how fast she can go (the helmsman sets sail and steers, the crew trims)
            bool tacking = false;
            float sailTarget = maxSpeed * (float)SailsDrawing;
            double leeway = 0;
            if (SailByWind)
            {
                var w = WindHere(Pos.X, Pos.Z);
                // (torn sails, a sprung mast or parted rigging drive her less: SailDrive)
                sailTarget = (float)Sailing.TargetSpeed(w.X, w.Z, Pos.Yaw, SailsDrawing, maxSpeed, SailingNow);
                tacking = Sailing.HeadSailsBacked(w.X, w.Z, Pos.Yaw, SailFraction, Speed, SailingNow);
                // the wind on her hull and rig (0.3.10): she drifts downwind under bare poles, makes leeway beam-on
                // (not on the bottom or at anchor: then she lies to it)
                if (!Anchored && !OnBottom && !Crawl && Def.RowSpeed <= 0)
                {
                    Sailing.Windage(w.X, w.Z, Pos.Yaw, SailsDrawing, SailingNow, cfg.Windage, out double wAhead, out leeway);
                    double slow = SpeedFactorNow;
                    sailTarget += (float)(wAhead * slow);
                    leeway *= slow;
                }
            }
            Leeway += (float)((leeway - Leeway) * Math.Min(1, dt / 3));
            float target = Anchored || OnBottom ? 0 : Crawl ? Hansa.Crawl.Target(crawlAhead, cfg.CrawlSpeed, cfg.CrawlAsternSpeed) : sailTarget;
            WhySlow = Crawl ? null : SlowReason(target, maxSpeed);
            float rowTarget = Oars.Target(pulling, Def.RowSpeed * cfg.SpeedMultiplier);
            if (!Anchored && rowTarget != 0) target = Oars.Combine(target, rowTarget, maxSpeed);
            if (SailSet == 0 && !Anchored && Math.Abs(Speed) < 0.05f && Math.Abs(target) < 0.05f && rowTarget == 0) target = 0;
            float decel = Def.Deceleration * (Anchored ? 3 : 1);
            if (Crawl) Speed = Hansa.Crawl.StepSpeed(Speed, target, Math.Max(cfg.CrawlSpeed, cfg.CrawlAsternSpeed), cfg.CrawlRampSeconds, decel, dt);
            else Speed += GameMath.Clamp(target - Speed, -decel * dt, Def.Acceleration * dt);

            float steer = (float)Sailing.Steer(Speed, maxSpeed, tacking, SailingNow);
            // pulling one side harder turns a boat even with no way on
            if (c == null && rowers > 0 && rowTurn != 0) steer = Math.Max(steer, 0.7f);
            // (a damaged rudder answers less, water in her makes her less handy)
            // (HelmMath.YawRate: the helm to starboard swings her bow to starboard with way on; the offline tests pin it)
            YawRate = (float)HelmMath.YawRate(Rudder, Def.TurnRate, steer * (Anchored ? 0.3f : 1f) * RudderAnswers * ShipFlood.Sluggish(DamageParts, DamageOn ? Water : 0));
            // ((0.3.25) under the sweeps A/D turn her directly about her middle, with way on or none)
            if (Crawl) YawRate = Hansa.Crawl.StepYaw(lastCrawlYaw, Hansa.Crawl.YawTarget(crawlTurn, cfg.CrawlTurn), cfg.CrawlTurn, dt);
            lastCrawlYaw = Crawl ? YawRate : 0;

            // Waves supply a small yaw moment, resisted by the hull and rudder. Anchored or under the sweeps,
            // the chain/oars hold her heading. All yaw (helm and sea) is authoritative and synced together.
            if (!Anchored && !OnBottom && !Crawl && WaveSource is { } waveSource && waveSource.Sample(waves, Pos.X, Pos.Z))
                YawRate += (float)ShipMotion.WaveYawRate(waves, waveSource.Shelter(Pos.X, Pos.Z), waves.Time,
                    Pos.X, Pos.Z, Pos.Yaw, Speed, WaveHull, RudderAnswers);

            double newYaw = Pos.Yaw + YawRate * dt;
            // (Sea 0.6.0) she goes with the water: a beach's longshore current carries her (not at anchor, aground or on
            // the bottom; here on the server only, clients follow her position)
            var current = !Anchored && !OnBottom && !Aground && WaveSource is { } currentSource ? currentSource.Current(Pos.X, Pos.Z) : (X: 0.0, Z: 0.0);
            HelmMath.Advance(Pos.X, Pos.Z, Pos.Yaw, newYaw, Speed, Leeway, dt, WaveHull.LateralCentre, current.X, current.Z, out double nx, out double nz);

            // (review H1-8: leeway alone moves her too, as clients reckon it; and the current)
            if (Math.Abs(Speed) + Math.Abs(Leeway) > 1e-4 || Math.Abs(YawRate) > 1e-5 || Math.Abs(current.X) + Math.Abs(current.Z) > 1e-4)
            {
                var pose = PoseToward(nx, nz, newYaw);
                // (SH-0033, review M4) the current pressing her on the shore: one blow on the first contact, then she lies
                // against it moved by her own way only (CurrentPush), not aground and set on again every other tick
                bool hasCurrent = Math.Abs(current.X) + Math.Abs(current.Z) > 1e-4;
                if (pose != PoseState.Unloaded && !(pose == PoseState.Blocked && blockedByShip))
                {
                    double cx = nx, cz = nz, ox = nx, oz = nz;
                    var withoutPose = pose;
                    bool blockedWithout = true;
                    if (hasCurrent && pose == PoseState.Blocked)
                    {
                        // her own pose, without the current's displacement
                        HelmMath.Advance(Pos.X, Pos.Z, Pos.Yaw, newYaw, Speed, Leeway, dt, WaveHull.LateralCentre, out ox, out oz);
                        withoutPose = PoseToward(ox, oz, newYaw);
                        blockedWithout = withoutPose == PoseState.Blocked || withoutPose == PoseState.Unloaded;
                    }
                    var outcome = CurrentPush.Decide(hasCurrent, pose == PoseState.Blocked, blockedWithout, ref currentHeld, out bool currentBlow);
                    if (outcome == CurrentPush.Outcome.Held)
                    {
                        // the blow of the current's contact (its pose's contacts, at the current's speed), then her own move
                        if (currentBlow) { PoseToward(cx, cz, newYaw); Grounded(cx, cz, newYaw, dt); PoseToward(ox, oz, newYaw); }
                        nx = ox; nz = oz; pose = withoutPose;
                    }
                    else if (outcome == CurrentPush.Outcome.Grounded && hasCurrent) { nx = ox; nz = oz; pose = withoutPose; }
                }
                if (pose == PoseState.Unloaded)
                {
                    // the sea ahead isn't loaded yet (just after a teleport or the seam jump): wait for it, keep way on
                    RequestChunksAround(nx, nz);
                    Waiting = true;
                }
                else if (pose == PoseState.Blocked && blockedByShip)
                {
                    // against another ship or a boat: she stops there (no "aground"), and both take the blow
                    Waiting = false;
                    Rammed(shipContact, shipContactAt, nx, nz, newYaw, dt);
                    Speed = Math.Sign(Speed) * -0.05f;
                    // (review H1-8: and her drift sideways stops there, building up again as the wind presses her)
                    Leeway = 0;
                    YawRate = 0;
                    // (review H2-9: sent with the next sync, a fifth of a second at most, not every bump)
                    SaveState(false);
                }
                else if (pose == PoseState.Blocked)
                {
                    Waiting = false;
                    if (!Aground)
                    {
                        Aground = true;
                        // she bumps off and drives on again with the sails set: say it once, not at every bump
                        if (World.ElapsedMilliseconds - lastAgroundNoticeMs > 20000)
                        {
                            lastAgroundNoticeMs = World.ElapsedMilliseconds;
                            foreach (var s in seatArray)
                                if (s.Passenger is EntityPlayer ep && ep.Player is IServerPlayer sp) Notify(sp, "ships:aground");
                        }
                    }
                    // where she touched takes the blow (ShipFlooding)
                    Grounded(nx, nz, newYaw, dt);
                    Speed = Math.Sign(Speed) * -0.1f;
                    Leeway = 0;
                    YawRate = 0;
                    SaveState(false);
                }
                else
                {
                    Waiting = false;
                    // (review H3-9: as running aground, with the next sync)
                    // (review H4-7: not while she's on the bottom, where she's aground all the same)
                    if (Aground && !OnBottom) { Aground = false; SaveState(false); }
                    // (2 November 2026, BreakIce) thin ice in her way breaks, and takes some of her way from her
                    if (iceAhead.Count > 0)
                    {
                        foreach (var ice in iceAhead) ThawIce(World, ice, true);
                        Speed *= Math.Max(0.3f, 1 - 0.08f * iceAhead.Count);
                        iceAhead.Clear();
                    }
                    Pos.X = nx;
                    Pos.Z = nz;
                    Pos.Yaw = GameMath.Mod((float)newYaw, GameMath.TWOPI);
                }
            }

            if (Waiting != wasWaiting) { wasWaiting = Waiting; SaveState(true); }

            // follow the water surface, and ride the waves on it
            waterCheckAccum += dt;
            if (waterCheckAccum > 2)
            {
                waterCheckAccum = 0;
                double wy = WaterSurfaceY(Pos.X, BaseY, Pos.Z);
                if (!double.IsNaN(wy)) targetY = wy;
            }
            if (!double.IsNaN(targetY) && Math.Abs(targetY - BaseY) > 0.01)
            {
                BaseY += GameMath.Clamp(targetY - BaseY, -0.5 * dt, 0.5 * dt);
            }
            seaAttitude = RideNow(Pos.X, Pos.Z, Pos.Yaw, dt);
            Heave = seaAttitude.Heave;
            // her lean in the wind, following it as slowly as clients draw it
            {
                var hw = WindHere(Pos.X, Pos.Z);
                double heel = ShipMotion.Heel(hw.X, hw.Z, Pos.Yaw, Speed, SailsPressing, Def.Motion, SailingNow);
                ServerHeel += (heel - ServerHeel) * (1 - Math.Exp(-dt / Math.Max(0.1, Def.Motion.HeelResponse)));
            }
            ClearPlantsInHull(dt);
            // leaks, pumps, wear, foundering (ShipFlooding); water in her floats her deeper (Sinkage)
            if (!LaidUp) FloodTick(dt);
            else { PumpedRate = 0; WaterRate = 0; }
            FloatLighter(dt);
            // her guns laid where their gun captains look (ShipGuns)
            GunsTick(dt);
            // her firehearth's fire: vanilla's firepit burn tick (ShipHearth); her oven's (ShipOven)
            HearthTick(dt);
            OvenTick(dt);
            if (OnBottom && !Aground) { Aground = true; SaveState(false); }
            if (!GoneDown)
            {
                Pos.Y = BaseY - Sinkage + Heave;
                writtenY = Pos.Y;
            }

            SaveState(false);
        }

        public enum PoseState { Clear, Blocked, Unloaded }

        /// <summary>Waiting for chunks ahead to load (not aground).</summary>
        public bool Waiting;
        long lastChunkRequestMs;
        bool wasWaiting;
        long lastAgroundNoticeMs = -100000;

        /// <summary>
        /// Hull sample points hitting solid blocks (Blocked) or reaching into chunks that aren't loaded yet (Unloaded).
        /// hits: if given, every block hit goes in it (not just the first).
        /// </summary>
        /// <remarks>
        /// (2 November 2026, the user: "break 1 block ice or not") Ice lies in the fluid layer (vanilla's lake ice, Cylinder
        /// World's sea ice): it stops her as a shore does. thinIce: if given (she may break ice), ice one block thick she
        /// meets goes in it instead, not blocking her.
        /// </remarks>
        public static PoseState CheckPose(IWorldAccessor world, ShipDefinition def, double x, double y, double z, double yaw, int dim,
            HashSet<long> hits = null, List<(int sample, long block)> sampleHits = null, List<BlockPos> thinIce = null, bool withIce = true)
        {
            var ba = world.BlockAccessor;
            var bp = new BlockPos(dim);
            bool unloaded = false, blocked = false;
            // (review H1-20: ShipFrame.ToWorld's turn, worked out once for every sample)
            double sy = Math.Sin(yaw), cy = Math.Cos(yaw);
            for (int n = 0; n < def.HullSamples.Length; n++)
            {
                var s = def.HullSamples[n];
                double px = x + s[0] * sy - s[2] * cy, py = y + s[1], pz = z + s[0] * cy + s[2] * sy;
                bp.Set((int)Math.Floor(px), (int)Math.Floor(py), (int)Math.Floor(pz));
                if (ba.GetChunkAtBlockPos(bp) == null) { unloaded = true; continue; }
                var block = ba.GetBlock(bp, BlockLayersAccess.Solid);
                bool hit = block != null && block.Id != 0 && block.CollisionBoxes != null && block.CollisionBoxes.Length > 0 &&
                    InCollision(block.GetCollisionBoxes(ba, bp), px - bp.X, py - bp.Y, pz - bp.Z);
                if (!hit && withIce && IsIce(ba.GetBlock(bp, BlockLayersAccess.Fluid)) && InCollision(WholeBlock, px - bp.X, py - bp.Y, pz - bp.Z))
                {
                    if (thinIce != null && ThinIce(ba, bp)) { if (!thinIce.Contains(bp)) thinIce.Add(bp.Copy()); }
                    else hit = true;
                }
                if (hit)
                {
                    if (hits == null) return PoseState.Blocked;
                    blocked = true;
                    long key = ((long)bp.X << 38) ^ ((long)bp.Y << 26) ^ (bp.Z & 0x3FFFFFF);
                    hits.Add(key);
                    sampleHits?.Add((n, key));
                }
            }
            return blocked ? PoseState.Blocked : unloaded ? PoseState.Unloaded : PoseState.Clear;
        }

        /// <summary>
        /// (review H1-10) Is a hull sample (its place in the block, 0..1) in one of the block's collision boxes, with a little
        /// to spare: over a slab, beside a fence post or above a low stone she doesn't touch it.
        /// </summary>
        static bool InCollision(Cuboidf[] boxes, double fx, double fy, double fz)
        {
            if (boxes == null) return false;
            const double spare = 0.15;
            foreach (var b in boxes)
                if (b != null && fx > b.X1 - spare && fx < b.X2 + spare && fy > b.Y1 - spare && fy < b.Y2 + spare && fz > b.Z1 - spare && fz < b.Z2 + spare)
                    return true;
            return false;
        }

        static readonly Cuboidf[] WholeBlock = { new Cuboidf(0, 0, 0, 1, 1, 1) };

        /// <summary>Ice on the water: a fluid-layer block of ice (vanilla's lake ice, Cylinder World's sea ice).</summary>
        public static bool IsIce(Block fluid) => fluid != null && fluid.Id != 0 && fluid.BlockMaterial == EnumBlockMaterial.Ice;

        /// <summary>Ice one block thick: no ice over or under it (a glacier's or a second layer's).</summary>
        public static bool ThinIce(IBlockAccessor ba, BlockPos at)
        {
            foreach (int dy in new[] { -1, 1 })
            {
                var p = at.AddCopy(0, dy, 0);
                if (IsIce(ba.GetBlock(p, BlockLayersAccess.Fluid)) || ba.GetBlock(p, BlockLayersAccess.Solid)?.BlockMaterial == EnumBlockMaterial.Ice) return false;
            }
            return true;
        }

        /// <summary>
        /// Ice turned back to the water under it (still water of its kind: salt under sea ice; fresh if there's none to
        /// copy), with its breaking sound and specks if broken. Not vanilla's own breaking: that drops items and wants a player.
        /// </summary>
        public static void ThawIce(IWorldAccessor world, BlockPos at, bool broken)
        {
            var ba = world.BlockAccessor;
            var ice = ba.GetBlock(at, BlockLayersAccess.Fluid);
            if (!IsIce(ice)) return;
            var under = ba.GetBlock(at.DownCopy(), BlockLayersAccess.Fluid);
            var water = under != null && under.IsLiquid() && under.LiquidCode != null
                ? world.GetBlock(new AssetLocation(under.Code.Domain, under.LiquidCode + "-still-7")) : null;
            water ??= world.GetBlock(new AssetLocation("game:water-still-7"));
            ba.SetBlock(water?.Id ?? 0, at, BlockLayersAccess.Fluid);
            ba.TriggerNeighbourBlockUpdate(at);
            if (!broken) return;
            if (ice.Sounds?.Break.Location is AssetLocation sound) world.PlaySoundAt(sound, at.X + 0.5, at.Y + 0.5, at.Z + 0.5, (IPlayer)null, true, 24);
            ice.SpawnBlockBrokenParticles(at, null);
        }

        /// <summary>
        /// Whether she can go from where she lies to this pose (at her still-water level): Blocked if a hull sample would
        /// be in a solid block. If she's already lying against something (the water fell under her, she was turned into
        /// a bank, someone built there), she may still move as long as she touches nothing she doesn't touch already, so
        /// she can be worked off with the sweeps or the helm, or dug free.
        /// </summary>
        public PoseState PoseToward(double nx, double nz, double newYaw)
        {
            hitsAhead.Clear();
            contactsAhead.Clear();
            iceAhead.Clear();
            blockedByShip = false;
            // (at the level she floats at now: water in her puts her deeper)
            double floatY = FloatY;
            var pose = openWater.Still(World.BlockAccessor, Def, nx, floatY, nz, newYaw, Pos.Dimension) ? PoseState.Clear :
                CheckPose(World, Def, nx, floatY, nz, newYaw, Pos.Dimension, hitsAhead, contactsAhead, Mod?.Config?.BreakIce == true ? iceAhead : null);
            if (pose != PoseState.Clear) openWater.Forget();
            if (pose != PoseState.Blocked)
            {
                // ships and boats don't pass through each other (unless they're already tangled: then they may part)
                if (HitsShip(nx, nz, newYaw, out shipContact, out shipContactAt) && !HitsShip(Pos.X, Pos.Z, Pos.Yaw))
                {
                    blockedByShip = true;
                    openWater.Forget();
                    return PoseState.Blocked;
                }
                return pose;
            }
            hitsHere.Clear();
            if (CheckPose(World, Def, Pos.X, floatY, Pos.Z, Pos.Yaw, Pos.Dimension, hitsHere) == PoseState.Blocked && hitsHere.IsSupersetOf(hitsAhead))
                return PoseState.Clear;
            // only the places she didn't touch already take a blow
            contactsAhead.RemoveAll(c => hitsHere.Contains(c.block));
            return PoseState.Blocked;
        }

        bool blockedByShip;

        /// <summary>(SH-0033) The current has pressed her against the shore since she last went freely with it (<see cref="CurrentPush"/>).</summary>
        bool currentHeld;

        /// <summary>
        /// Is this ship-local point in her hull: inside its planking below the main deck (the dry mask: the hold and the
        /// lower deck count, not only the planks), or in her collision anywhere? What another hull or a swimmer can't be in.
        /// </summary>
        public bool HullAt(double x, double y, double z) => Def.DryMask?.SolidAt(x, y, z) == true || Grid.SolidAt(x, y, z);

        /// <summary>
        /// Would she, at this pose (at her still-water level), touch another ship: one of her hull samples inside its
        /// hull, or one of its samples inside hers?
        /// </summary>
        public bool HitsShip(double x, double z, double yaw) => HitsShip(x, z, yaw, out _, out _);

        /// <summary>The same, and which ship and where they meet (world).</summary>
        public bool HitsShip(double x, double z, double yaw, out EntityShip hit, out Vec3d at)
        {
            hit = null;
            at = null;
            var others = Mod?.ServerShips;
            if (others == null) return false;
            double baseY = FloatY;     // (a ship not yet ticked floats where she was put)
            foreach (var other in others)
            {
                if (other == this || other.Def == null || !other.Alive || other.Pos.Dimension != Pos.Dimension) continue;
                double reach = (Def.Length + other.Def.Length) / 2 + 3;
                double dx = other.Pos.X - x, dz = other.Pos.Z - z;
                if (dx * dx + dz * dz > reach * reach || Math.Abs(other.Pos.Y - Pos.Y) > 30) continue;
                double sy = Math.Sin(yaw), cy = Math.Cos(yaw);
                // (review H2-11) her turn worked out once too: on the server she's level (no pitch or roll), else as ShipFrame has it
                bool level = other.Pitch == 0 && other.Roll == 0;
                double so = Math.Sin(other.Pos.Yaw), co = Math.Cos(other.Pos.Yaw);
                foreach (var s in Def.HullSamples)
                {
                    double wx = s[0] * sy - s[2] * cy, wy = s[1], wz = s[0] * cy + s[2] * sy;
                    double lx, ly, lz;
                    if (level)
                    {
                        double ox = x + wx - other.Pos.X, oz = z + wz - other.Pos.Z;
                        lx = ox * so + oz * co; ly = baseY + wy - other.Pos.Y; lz = -ox * co + oz * so;
                    }
                    else other.WorldToLocal(x + wx, baseY + wy, z + wz, out lx, out ly, out lz);
                    if (other.HullAt(lx, ly, lz)) { hit = other; at = new Vec3d(x + wx, baseY + wy, z + wz); return true; }
                }
                foreach (var s in other.Def.HullSamples)
                {
                    double wx, wy, wz;
                    if (level) { wx = other.Pos.X + s[0] * so - s[2] * co; wy = other.Pos.Y + s[1]; wz = other.Pos.Z + s[0] * co + s[2] * so; }
                    else other.LocalToWorld(s[0], s[1], s[2], out wx, out wy, out wz);
                    double dx2 = wx - x, dz2 = wz - z;
                    double lx = dx2 * sy + dz2 * cy, ly = wy - baseY, lz = -dx2 * cy + dz2 * sy;
                    if (HullAt(lx, ly, lz)) { hit = other; at = new Vec3d(wx, wy, wz); return true; }
                }
            }
            return false;
        }

        /// <summary>
        /// Plants inside the hull go: seaweed, sea grass, corals, water lilies (blocks you walk through) the ship sails
        /// into would show through her bottom in the hold, the water being cut out there but not the plants. She pushes
        /// through them as a real ship would. Only the solid block layer is cleared; the water stays.
        /// </summary>
        void ClearPlantsInHull(float dt)
        {
            weedAccum += dt;
            stillSweepAccum += dt;
            if (weedAccum < 0.5f || Def.DryMask == null) return;
            weedAccum = 0;
            // only when she has moved (or turned) since the last sweep; lying still, every 10 s for ice freezing in her
            if (!double.IsNaN(weedX) && Math.Abs(Pos.X - weedX) + Math.Abs(Pos.Z - weedZ) < 0.3 &&
                Math.Abs(GameMath.AngleRadDistance((float)weedYaw, Pos.Yaw)) < 0.02 && stillSweepAccum < 10) return;
            stillSweepAccum = 0;
            weedX = Pos.X; weedZ = Pos.Z; weedYaw = Pos.Yaw;
            SweepPlants();
        }

        /// <summary>Clear the plants inside the hull where she is now; returns how many went.</summary>
        public int SweepPlants()
        {
            int cleared = 0;
            var g = Def.DryMask;
            if (g == null) return 0;
            var ba = World.BlockAccessor;
            var bp = new BlockPos(Pos.Dimension);
            // the hull's extent in the world, below the main deck
            double r = Math.Max(Math.Max(Math.Abs(g.OX), Math.Abs(g.MaxX)), Math.Max(Math.Abs(g.OZ), Math.Abs(g.MaxZ))) + 1;
            int y0 = (int)Math.Floor(Pos.Y + g.OY), y1 = (int)Math.Floor(Pos.Y + Def.DeckY);
            int x0 = (int)Math.Floor(Pos.X - r), x1 = (int)Math.Floor(Pos.X + r), z0 = (int)Math.Floor(Pos.Z - r), z1 = (int)Math.Floor(Pos.Z + r);
            // ice where she lies now: her pose was clear of it when she came here, so it froze (or was put) in her place.
            // Ice she is pressed against isn't in it: thawing that would let her creep through ice, a block every sweep
            HashSet<long> lying = null;
            for (int bx = x0; bx <= x1; bx++)
                for (int bz = z0; bz <= z1; bz++)
                {
                    // well outside the hull's plan: skip the column
                    var c = WorldToLocal(bx + 0.5, Pos.Y, bz + 0.5);
                    if (c.X < g.OX - 1 || c.X > g.MaxX + 1 || c.Z < g.OZ - 1 || c.Z > g.MaxZ + 1) continue;
                    for (int by = y0; by <= y1; by++)
                    {
                        bp.Set(bx, by, bz);
                        // ((2 November 2026) ice freezing where her hull is, lying still on a freezing lake or sea: her
                        // hull keeps the water out there, so it can't freeze; it would show in her hold and stop her crew.
                        // Round her it freezes on: she is frozen in until it's cut away or BreakIce lets her break out)
                        if (IsIce(ba.GetBlock(bp, BlockLayersAccess.Fluid)) && IceInHull(g, bx, by, bz, ref lying))
                        {
                            ThawIce(World, bp.Copy(), false);
                            cleared++;
                            continue;
                        }
                        var block = ba.GetBlock(bp, BlockLayersAccess.Solid);
                        if (block == null || block.Id == 0 || block.CollisionBoxes?.Length > 0) continue;
                        if (block.BlockMaterial != EnumBlockMaterial.Plant && !(ba.GetBlock(bp, BlockLayersAccess.Fluid)?.IsLiquid() ?? false)) continue;
                        if (!BlockInHull(g, bx, by, bz)) continue;
                        ba.SetBlock(0, bp, BlockLayersAccess.Solid);
                        cleared++;
                    }
                }
            return cleared;
        }

        /// <summary>Is this ice where her hull is: overlapping her shell as she lies now, or its centre inside her?</summary>
        bool IceInHull(VoxelGrid inside, int bx, int by, int bz, ref HashSet<long> lying)
        {
            if (lying == null)
            {
                lying = new HashSet<long>();
                CheckPose(World, Def, Pos.X, FloatY, Pos.Z, Pos.Yaw, Pos.Dimension, lying);
            }
            if (lying.Contains(((long)bx << 38) ^ ((long)by << 26) ^ (bz & 0x3FFFFFF))) return true;
            WorldToLocal(bx + 0.5, by + 0.5, bz + 0.5, out double lx, out double ly, out double lz);
            return inside.SolidAt(lx, ly, lz);
        }

        /// <summary>Does any corner or the centre of this world block lie inside the hull (the design's inside mask)?</summary>
        bool BlockInHull(VoxelGrid inside, int bx, int by, int bz)
        {
            for (int i = 0; i < 9; i++)
            {
                double x = bx + (i == 8 ? 0.5 : (i & 1) * 0.9 + 0.05);
                double y = by + (i == 8 ? 0.5 : ((i >> 1) & 1) * 0.9 + 0.05);
                double z = bz + (i == 8 ? 0.5 : ((i >> 2) & 1) * 0.9 + 0.05);
                WorldToLocal(x, y, z, out double lx, out double ly, out double lz);
                if (inside.SolidAt(lx, ly, lz)) return true;
            }
            return false;
        }

        public static bool PoseBlocked(IWorldAccessor world, ShipDefinition def, double x, double y, double z, double yaw, int dim)
            => CheckPose(world, def, x, y, z, yaw, dim) != PoseState.Clear;

        void RequestChunksAround(double x, double z)
        {
            if (!(Api is ICoreServerAPI sapi) || World.ElapsedMilliseconds - lastChunkRequestMs < 1000) return;
            lastChunkRequestMs = World.ElapsedMilliseconds;
            int cx = (int)Math.Floor(x / GlobalConstants.ChunkSize), cz = (int)Math.Floor(z / GlobalConstants.ChunkSize);
            for (int dx = -1; dx <= 1; dx++)
                for (int dz = -1; dz <= 1; dz++)
                    sapi.WorldManager.LoadChunkColumnPriority(cx + dx, cz + dz);
        }

        /// <summary>Top of the water column near y, as the height of the visible surface; NaN if there's no water.</summary>
        public double WaterSurfaceY(double x, double y, double z)
        {
            var ba = World.BlockAccessor;
            var bp = new BlockPos((int)Math.Floor(x), (int)Math.Floor(y) + 3, (int)Math.Floor(z), Pos.Dimension);
            for (int i = 0; i < 12; i++, bp.Y--)
            {
                if (ba.GetChunkAtBlockPos(bp) == null) return double.NaN;
                var fluid = ba.GetBlock(bp, BlockLayersAccess.Fluid);
                // ((2 November 2026) ice is the water's top block frozen: the water stands as high under it)
                if (fluid != null && (fluid.IsLiquid() || IsIce(fluid))) return bp.Y + 0.875;
            }
            return double.NaN;
        }

        public static double FindWaterSurface(IWorldAccessor world, BlockPos around, int searchUp = 4, int searchDown = 12)
        {
            var ba = world.BlockAccessor;
            var bp = around.Copy();
            bp.Y += searchUp;
            for (int i = 0; i < searchUp + searchDown; i++, bp.Y--)
            {
                var fluid = ba.GetBlock(bp, BlockLayersAccess.Fluid);
                if (fluid != null && (fluid.IsLiquid() || IsIce(fluid))) return bp.Y + 0.875;
            }
            return double.NaN;
        }

        // ------------------------------------------------------------------ client smoothing

        public override void OnReceivedServerPos(bool isTeleport)
        {
            base.OnReceivedServerPos(isTeleport);
            if (Api.Side != EnumAppSide.Client) return;
            ReceiveMotionPose(Pos.X, Pos.Y, Pos.Z, Pos.Yaw, World.ElapsedMilliseconds, isTeleport);
        }

        // Also used by the headless pose replay: exactly the client's packet and frame paths, without a GPU.
        internal void ReceiveMotionPose(double x, double y, double z, double yaw, long ms, bool isTeleport = false)
        {
            targetPos.Set(x, y, z);
            targetYaw = yaw;
            targetMs = ms;
            if (!smoothInit || isTeleport || RenderPos.SquareDistanceTo(targetPos) > 20 * 20)
            {
                RenderPos.Set(targetPos);
                RenderYaw = targetYaw;
                renderBaseY = targetPos.Y - fullHeave;
                jumpMs = ms;
                smoothInit = true;
            }
            Pos.SetPos(RenderPos);
            Pos.Yaw = (float)RenderYaw;
            lastWritten.Set(Pos.X, Pos.Y, Pos.Z);
        }

        /// <summary>Called every frame on the client before player physics: dead-reckon and blend toward the server pose.</summary>
        public void ClientFrame(float dt)
            => ClientMotionFrame(dt, World.ElapsedMilliseconds);

        internal void ClientMotionFrame(float dt, long ms)
        {
            if (!smoothInit) return;
            dt = Math.Min(dt, 0.1f);

            // Something other than a position packet moved us (e.g. the engine moves the mount when a passenger is
            // teleported, which is how Cylinder World's seam jump reaches the client first): take it as the truth.
            bool jumped = false;
            if (Math.Abs(Pos.X - lastWritten.X) + Math.Abs(Pos.Y - lastWritten.Y) + Math.Abs(Pos.Z - lastWritten.Z) > 1e-6)
            {
                targetPos.Set(Pos.X, Pos.Y, Pos.Z);
                targetMs = ms;
                if (RenderPos.SquareDistanceTo(targetPos) > 8 * 8)
                {
                    RenderPos.Set(targetPos);
                    renderBaseY = targetPos.Y - fullHeave;
                    jumpMs = ms;
                    jumped = true;
                }
            }
            double pivot = Def == null ? 0 : WaveHull.LateralCentre;
            HelmMath.Advance(RenderPos.X, RenderPos.Z, RenderYaw, RenderYaw + YawRate * dt, Speed, Leeway, dt,
                pivot, out RenderPos.X, out RenderPos.Z);
            RenderYaw += YawRate * dt;

            double age = Math.Clamp((ms - targetMs) / 1000.0, 0, 0.5);
            double tyaw = targetYaw + YawRate * age;
            HelmMath.Advance(targetPos.X, targetPos.Z, targetYaw, tyaw, Speed, Leeway, age, pivot, out double tx, out double tz);
            double k = 1 - Math.Exp(-dt * 3);
            // Blend the hull's centre, then recover its origin at the blended heading. Blending origins
            // independently makes correction turns orbit a different point from authoritative turns.
            double rcx = RenderPos.X + Math.Sin(RenderYaw) * pivot, rcz = RenderPos.Z + Math.Cos(RenderYaw) * pivot;
            rcx += (tx + Math.Sin(tyaw) * pivot - rcx) * k;
            rcz += (tz + Math.Cos(tyaw) * pivot - rcz) * k;
            RenderYaw += GameMath.AngleRadDistance((float)RenderYaw, (float)tyaw) * k;
            RenderPos.X = rcx - Math.Sin(RenderYaw) * pivot;
            RenderPos.Z = rcz - Math.Cos(RenderYaw) * pivot;

            // height: the still-water level the server floats her at, plus the waves (worked out here from the same
            // waves and clock as the server's, so no lag behind the drawn water)
            if (double.IsNaN(renderBaseY)) renderBaseY = double.IsNaN(BaseY) ? targetPos.Y : BaseY;
            if (!double.IsNaN(BaseY))
            {
                // right after a teleport the synced level may still be the old one: wait a moment for the new one
                double gap = BaseY - renderBaseY;
                if (Math.Abs(gap) < 2 || ms - jumpMs > 1500) renderBaseY += gap * k;
            }
            RideWaves(dt);
            RenderPos.Y = renderBaseY - sinkShown + Heave;

            // the rudder arrives a few times a second: the wheel and the tiller follow it at the helm's own rate (a
            // little quicker, so they never fall behind), without steps
            if (Def != null)
            {
                float rate = Def.RudderSpeed / 45f * 1.3f;
                RudderShown += GameMath.Clamp(Rudder - RudderShown, -rate * dt, rate * dt);
            }

            Pos.SetPos(RenderPos);
            Pos.Yaw = (float)RenderYaw;
            lastWritten.Set(Pos.X, Pos.Y, Pos.Z);
            // her guns as drawn, and the gun this player is captain of laid from their view (ShipGuns)
            GunsFrame(dt);
            if (jumped) Mod.Client?.OnShipJumped(this);
        }

        /// <summary>Client: this frame's drawn heave, pitch and roll (with the lean in the wind), scaled by SeaMotion.</summary>
        void RideWaves(float dt)
        {
            EaseFlood(dt);
            // on the bottom the waves don't reach her; going down they let go of her
            var mo = Stage == SinkStage.Sunk ? default : RideNow(RenderPos.X, RenderPos.Z, RenderYaw, dt);
            if (Stage == SinkStage.Sinking) mo = mo.Scaled(Math.Max(0, 1 - sinkShown / 6));
            double onWays = 0;
            if (Launching != null) RideWays(ref mo, out onWays);
            fullHeave = mo.Heave;
            double heel = 0;
            if (Def != null)
            {
                var w = WindHere(RenderPos.X, RenderPos.Z);
                heel = ShipMotion.Heel(w.X, w.Z, RenderYaw, Speed, SailsPressing, Def.Motion, SailingNow);
                // Rig trim comes from the server snapshot. Drawing and placement use that same pose.
            }
            // her lean follows the wind in her sails slowly (a heavy hull, sails steadying her, the crew easing the sheets
            // in a gust: MotionDef.HeelResponse), as on the server (ServerHeel)
            heelNow += (heel - heelNow) * (1 - Math.Exp(-dt / Math.Max(0.1, Def?.Motion.HeelResponse ?? 4)));
            double k = Mod.Client?.SeaMotion ?? 1;
            Heave = mo.Heave * k;
            // (her trim and list from the water in her, with the lean in the wind)
            Pitch = mo.Pitch * k + trimShown * k + onWays;
            Heel = heelNow * k;
            Roll = mo.Roll * k + Heel + listShown * k;
            // as she really lies, whatever this player's SeaMotion (her guns are laid in it, as on the server)
            TruePitch = mo.Pitch + trimShown + onWays;
            TrueRoll = mo.Roll + heelNow + listShown;
        }

        double heelNow;
        /// <summary>Server: her lean in the wind (radians, starboard down +), eased as clients ease theirs (<see cref="MotionDef.HeelResponse"/>).</summary>
        public double ServerHeel;

        /// <summary>
        /// Authoritative sail trim (radians about the ship's up axis, + turns the starboard end forward
        /// and the after end to starboard): the square yards' brace and a fore-and-aft sail's sheet (see
        /// <see cref="Sailing.Trim"/>). For drawing the yards round.
        /// </summary>
        public double Brace, Sheet;

        /// <summary>
        /// (note 64) The lee her dipping lateens lie to (<see cref="LateenRig"/>; +1 starboard, -1 port, 0 not known yet): the
        /// server's, synced. It changes when the wind is well over on her other side (past <see cref="LateenRig.BowMargin"/>
        /// of her bow, <see cref="LateenRig.SternMargin"/> of her stern) for <see cref="LateenRig.HoldSeconds"/>, with sail set,
        /// and not while a dip is still under way.
        /// </summary>
        public int Lee;
        /// <summary>Authoritative eased lateen sheet (radians), synced for both drawing and placement.</summary>
        public double LateenSheet;
        double lateenSheetGoal = double.NaN;

        void TrimRig(float dt)
        {
            if (!SailByWind) return;
            var w = WindHere(Pos.X, Pos.Z);
            Sailing.Apparent(w.X, w.Z, Pos.Yaw, Speed, out double ax, out double az);
            double angle = Sailing.WindAngle(ax, az, Pos.Yaw, out int side);
            Sailing.Trim(angle, side, SailingNow, out double brace, out double sheet);
            double k = 1 - Math.Exp(-dt * 0.6);
            Brace += (brace - Brace) * k;
            Sheet += (sheet - Sheet) * k;
            if (!LateenRig.Any(Def)) return;
            double goal = Lee != 0 ? LateenRig.Sheet(angle, Lee, SailingNow) : sheet;
            lateenSheetGoal = LateenRig.SheetGoal(lateenSheetGoal, goal);
            LateenSheet += (lateenSheetGoal - LateenSheet) * k;
        }
        /// <summary>
        /// Client (note 104): where a ray (ship-local) meets a dipping lateen's sail as it's drawn now (the renderer's): the
        /// ship, the sail's index, the ray and its range give t along it, -1 if it misses, NaN if it isn't drawn yet.
        /// </summary>
        public static Func<EntityShip, int, Vec3d, Vec3d, double, double> SailMeshRay;
        float leeWantFor;
        /// <summary>The authoritative eased dip pose, synced to clients; NaN at first.</summary>
        public float LeeShown = float.NaN;

        /// <summary>Server: which side her lateens are to lie, from the wind her sails feel, and the dip toward it.</summary>
        void ServerLateens(float dt)
        {
            if (!LateenRig.Any(Def)) return;
            var w = WindHere(Pos.X, Pos.Z);
            Sailing.Apparent(w.X, w.Z, Pos.Yaw, Speed, out double ax, out double az);
            int want = LateenRig.LeeOf(Sailing.WindAngle(ax, az, Pos.Yaw, out int side), side);
            bool settled = !float.IsNaN(LeeShown) && Math.Abs(LeeShown - Lee) < 1e-3;
            if (Lee == 0)
            {
                // (a new ship, or one saved before her lateens dipped: set to the lee as it is, no dip)
                Lee = want != 0 ? want : -side;
                LeeShown = Lee;
                SaveState(true);
            }
            else
            {
                int lee = LateenRig.Decide(Lee, want, settled && SailFraction > 0.05f, ref leeWantFor, dt);
                if (lee != Lee)
                {
                    Lee = lee;
                    SaveState(true);
                }
            }
            LeeShown = LateenRig.Ease(LeeShown, Lee, LateenRig.DipSeconds(Def), dt);
        }

        /// <summary>
        /// Sea's wind at a place (the same on every side); without Sea the open sea contracts' <c>seacontracts:weather</c>
        /// wind, else vanilla's wind (<see cref="HansaMod.FallbackWind"/>).
        /// </summary>
        public Wind WindHere(double x, double z) => SeaLink != null ? SeaLink.WindAt(x, z) : Mod?.FallbackWind(x, z) ?? default;

        public override string GetName() => ShipName ?? Def?.Name ?? base.GetName();
    }
}
