# Ships

Sail, explore and make a home aboard an ocean-going ship. A code mod for Vintage Story 1.23 (this
version of the code needs 1.23.0-pre.4; the releases so far are for 1.22).

Ships brings walkable sailing ships to Vintage Story: take the helm, work the sails, carry cargo, arrange life aboard
and keep your vessel afloat when the sea turns rough. It was developed primarily for journeys across
[Earth](https://mods.vintagestory.at/earth), with [Sea](https://mods.vintagestory.at/sea) providing wind and waves.
Both are optional.

This is an early development release. The ship in it is the caravel; a larger carrack is planned.

- Mod DB: https://mods.vintagestory.at/ships
- Downloads: https://github.com/Temporal-Poets-Society/VS-Ships-mod/releases
- Changes: [CHANGELOG.md](CHANGELOG.md)
- Wiki (with and without Sea, the wind, the open sea contracts): https://github.com/Temporal-Poets-Society/VS-Ships-mod/wiki

## Requirements and install

- Vintage Story **1.23.0-pre.4**. No other mod is required. (Ships 0.1.x is for 1.22.)
- Install on the server **and** every client (the mod is required on both sides). Put `ships-<version>.zip` in your
  `Mods` folder without extracting it.
- **Sea 0.6.0 or later** is optional and strongly recommended (Ships 0.1.5 was tested with Sea 0.6.4). With an older
  Sea, Ships says Sea is too old (in chat and on the wind panel) and runs as without it until Sea is updated.
- **Earth** is optional. If you use it, install its data parts and companions as Earth's own instructions say.
- Magelan ship saves are not converted: Magelan ships do not load in Ships.

## The caravel

The caravel is inspired by the caravel *Boa Esperança*. Its hull, lateen rig and overall character are the reference
for a small ship capable of serious sea voyages. The overall target is historically accurate ocean-going ships; the
current vessel departs from its inspiration for gameplay, usable interior space, controls, equipment and Vintage
Story's building system. It is a game adaptation, not an exact reconstruction.

**Getting one.** Craft the caravel charter from five material bundles (planking, frames, spars, sails and rigging),
which stand for about the wood, sails, rigging and other materials the ship needs. Look up the charter and the bundle
recipes in the handbook. The charter is also in the creative inventory's Earth+ tab. This is the current survival
construction method; a staged shipbuilding process is planned.

**Launching.** Hold the charter, face clear open water and hold right-click for about two seconds. The water should be
at least three blocks deep across the whole hull, with room for the full ship. Launching checks both the water under
the keel and whether the hull would hit terrain. You can't launch from aboard a ship or with one in the crosshair.

**Guns.** She comes without guns. Craft bronze guns and mount them on her ten gun places: building mode (B), a gun in
hand, right-click an empty gun place by a port. Shift + right-click with an empty hand takes a gun up again (run in and
cold). A charter crafted in 0.1.0 still launches her with the guns that went into it, and a battery bundle kept from
0.1.0 unpacks into its five guns (right-click with it in hand).

## Sailing and working aboard

- **A walkable vessel:** move around the deck and below, use stairs, ladders and ratlines, hatches and doors, and work
  aboard while she sails. To board from the water, swim to a rope ladder at the entry ports amidships and right-click
  it with an empty hand.
- **Sailing by the wind:** course, wind and sail setting decide her progress. She points to 50° off the true wind and
  has a lateen sailing curve of her own: fastest from a close reach to a broad reach, slower dead downwind. Reef or
  furl sails when conditions change, steer from the helm and use the anchor when stopping. With the sails furled she can
  creep ahead or astern under the sweeps.
- **Wave motion:** she rises, pitches and rolls on the waves (Sea's, or another mod's through the open sea contracts).
  With Sea 0.6 she rides a beach's surf and the lee of land, and drifts with a beach's longshore current, except at
  anchor, aground or on the bottom.
- **Cargo and a home at sea:** the hold and storage, furnishings, bunks, a firehearth and a clay oven that cook as
  vanilla's do, lanterns. Her sides can be painted and her bottom sheathed in lead, copper or brass. Building and
  interior arrangement are still being developed.
- **Animals aboard:** lead a tamed animal on a rope through an open entry port from a quay alongside, or play the flute
  on deck to call your elk aboard; tie it to a fence post placed aboard. To get one into the hold, take up the hold
  ladder, open the hatch and use it with the rope in hand: the animal is lowered in a sling.
- **Damage, water and repairs:** grounding, collisions, wear and gunfire damage the hull, sails and rigging. Water comes
  in through leaks and open ports; work the pump to get it out. Hull panels, ribs and beams can be replaced, and
  sails, rigging, masts and the rudder mended. A ship that sinks to the bottom becomes a wreck with her cargo in and
  beside her.
- **Guns:** bronze guns and swivels; load, lay and fire from the gun.
- **Ice:** ice stops a ship as a shore does (vanilla's frozen lakes, Cylinder World's sea ice). By default she can't
  break it, as ships of her time couldn't; the server option `BreakIce` changes that for ice one block thick.
- **Shared voyages:** a crew list on her bronze plaque (her captains add and remove names), a name board, and a metal
  plate by the helm that binds your spawn to her. While anyone sleeps in a bunk aboard, the watch wakes them for land
  ahead, rising water, grounding, being hit, or a change in wind or sea.

## Controls

On-screen hints describe the fixture you are looking at. The main ones:

| Where | Keys |
|---|---|
| Helm (right-click it to take it) | W/S sails · A/D turn her bow to port/starboard · Ctrl sweeps (sails furled) · Space anchor · Shift leave the helm |
| Under the sweeps | hold W ahead / S astern · A/D turn her · Ctrl back to sail · Space anchor · Shift leave the helm |
| Ratlines, ladders, rope ladder | W / Space up · S / Shift down |
| Pin rail | right-click: set more sail · Shift + right-click: take sail in |
| Guns | hold right-click on the gun to lay it where you look (its port opened and the gun run out first) · left-click: fire · Shift + right-click: house it |
| Pump | hold right-click to work it |
| Repairs | hold right-click with the material the hint names (planks, caulk, and so on) |
| Building mode | B (rebindable in the controls) |
| Wind panel | Ctrl+U (rebindable) |

If she runs aground, back off under the sweeps (at the helm, sails furled: Ctrl, then hold S) or turn away.

## With and without Sea

Ships has no hard dependency on Sea. When Sea 0.6.0 or later is installed, Ships uses Sea's wind, waves, sea state,
surf, currents and its water cut, which keeps the sea out of her hull. Without Sea, Ships writes one note in the log
and works this way:

- **Wind:** from a mod that publishes it through the open sea contracts (such as Earth), else the wind of another mod's
  sea, so sails and waves agree, else vanilla's wind just above sea level. Vanilla gives only an east-west strength,
  so that wind always blows from the west or the east. On vanilla's wind Ships warns that there is no wind model: a
  chat line when the world is up, a warning in the logs, and an orange line on the wind panel ("No wind model: vanilla
  wind, east or west only").
- **Waves:** another mod's waves through the open sea contracts, else calm: she floats level on still water.
- **Water in her hull:** a mod that publishes hull support through the open sea contracts gets her hull registered.
  Otherwise Ships handles it itself: no drowning in her hold, no underwater fog or tint for a camera in it, and a level
  lid drawn just above the still water inside her hull, as vanilla's boats hide their water. From above you see no
  water surface inside her. With your eyes below the still-water level in her hold you still see the water's surface
  overhead, and a sea higher than the lid (another mod's waves, or her settling while she floods) shows inside her.

The changes to the vanilla raft and sailboat (riding waves, sailing by the wind, flooding and bailing) come from Sea,
not from Ships. Without Sea, vanilla boats behave as in vanilla.

## Compatibility

- **Sea** 0.6.0 or later: optional, see above.
- **Earth:** optional. Earth publishes its wind through the open sea contracts, so the caravel sails by Earth's winds
  with or without Sea.
- **Sea Monsters:** an add-on that requires Ships; it adds Kraken encounters.
- **World Map** and **Astra Terra for Earth** are recommended companions for long voyages (charts and navigation; the
  sky and daylight). Ships draws a layer of ships on the game's world map.
- **Magelan:** Ships grew out of Magelan, the author's own earlier ship mod. Magelan ships do not load in Ships, and
  there is no migration.
- **Rough Seas:** Sea and Rough Seas are not supported together at present (see Sea's page). Shared ship development
  with hoblin, the author of Rough Seas, has been discussed as a future possibility; it is not part of this release.

## Commands

Server (`/`):

- `/ships info`: the nearest ship's state (position, heading, speed, sails, rudder, anchor, crew, height, waves,
  damage).
- `/ships board` (creative mode or admins): climb aboard the nearest ship.
- `/ships spawn [ship]` (game-mode permission): put a ship (default the caravel) on the water in front of you.
- `/ships remove` (game-mode permission): remove the nearest ship; her cargo is dropped.
- Testing (game-mode permission): `/ships damage`, `/ships repairall`, `/ships flood <tonnes>`, `/ships fire`,
  `/ships target`, `/ships wreck`. Each command's help text gives its arguments.

Client (`.`, your own screen only):

- `.ships`: sea legs, a small window for how much of the ships' rolling you see.
- `.ships seamotion <0..1>`: how much ships move with the sea on your screen (0 to 1, or 0% to 100%).
- `.ships steadyhorizon [on|off]`: keep your view level on a rolling deck.
- `.ships shadows [on|off]`: ships cast shadows (the game's own shadows must be on too).
- `.ships wind [on|off]`: the wind panel aboard (true and apparent wind, force, and at the helm the point of sail).
- `.ships pennants [on|off]`: the masthead pennants.
- `.ships build [on|off]`: building mode (the hotkey is B).
- `.ships notes [show <n>|delete <n>|clear]`: the surveyor's chalk's notes. The chalk (in the creative inventory) is for
  reporting what you find: right-click makes a note about what is in the crosshair, saved to
  `ModData/ships-notes.json` and `.md`.
- `.ships damagecheck`, `.ships watercheck`: diagnostics of how the ship in the crosshair (or the nearest) draws her
  damage and her water.

## Configuration

Server: `VintagestoryData/ModConfig/ships.json`.

| Key | Default | Meaning |
|---|---|---|
| `SpeedMultiplier` | 1.5 | multiplies every ship's top speed (and her oars); 1 is real speed |
| `SailByWind` | true | ships sail by the wind and can't sail into it; off, the sails are a throttle (full sail = top speed whatever the wind) |
| `PointCloser` | 0 | degrees closer to the wind every ship points than her design (negative: less close); never closer than 35° |
| `Windage` | 1 | the wind on hull, castles and rig drives her even under bare poles (0: only sails drive her) |
| `CrawlSpeed`, `CrawlAsternSpeed`, `CrawlTurn`, `CrawlRampSeconds` | 1.5, 1, 6, 2 | under the sweeps: blocks a second ahead and astern, degrees a second turning, seconds to pick up or lose way |
| `StopWhenUnmanned`, `UnmannedStopSeconds` | true, 5 | drop anchor and furl the sails when nobody is aboard |
| `LayUpWhenCrewOffline` | true | a ship with a crew list lies laid up (anchored, furled, closed to others, no water, damage or wear) while none of her crew is online |
| `RejoinShipOnLogin` | true | a player who logged out aboard comes back aboard her wherever she is now |
| `ShipWatch`, `WatchAheadSeconds` | true, 45 | the watch wakes sleepers aboard; how many seconds of her way it looks ahead for land (16 to 96 blocks) |
| `CozyCabins` | true | cabins keep rain, hail and cold out, and stoves warm the room |
| `ProtectHulls` | true | no placing blocks inside a ship's hull |
| `ShipSpawn` | true | the plate by the helm can bind your spawn to her |
| `Damage` | true | ships take damage, leak, founder and sink; seams and sails wear and bottoms foul |
| `GroundingDamage`, `HullDamage`, `CannonDamage` | 1 | factors on damage from grounding and collisions, on any blow to hull, decks, rudder, masts and rigging, and from shot |
| `Leaks`, `Pumps` | 1 | factors on how fast water comes in and how fast the pumps get it out (200 litres a stroke) |
| `Wear`, `SailWear`, `SeamWear`, `Fouling` | 1 | factors on wear with time (0: none); the last three multiply `Wear` |
| `SailDamage` | 1 | how hard sails tear (too much sail in a gale, taken aback, shot) |
| `SailStrainForce`, `SailTearForce` | 9, 10 | the Beaufort force from which full sail strains, and from which strained sails tear |
| `BreakIce` | false | a ship under way breaks ice one block thick, losing way to it |
| `Cannons` | true | guns can be laid and fired; shot holes ships and hurts creatures and players (PvP rules) |
| `CannonsNeedShot` | false | manual run-in and powder-and-shot loading; off, automatic reload using one blasting powder per shot from the firing player's inventory |
| `CannonsBreakBlocks` | false | cannon balls break a few soft blocks (not stone, ore or metal, not in a claim the shooter may not build in) |
| `Wrecks` | true | a ship sunk to the bottom becomes a wreck of world blocks, her cargo in chests and vessels; off, she lies on the bottom as she is |
| `Hearth`, `Oven` | true | the firehearth and the clay ovens work |
| `WorkingBlocks`, `WorkingBlockCodes` | false; forge, bellows, anvil, quern, barrel, crock, bloomery* | development switch: vanilla working blocks placed aboard work as ashore. Untested; leave it off |

Client, per player: `ModConfig/ships-client.json` holds the `.ships` settings above (`SeaMotion`, `SteadyHorizon`,
`ShipShadows`, `WindPanel`, `Pennants`).

## Known limitations

- An early release: historical accuracy, construction, handling and balancing are ongoing.
- Not yet tested in game: multiplayer; without Sea, sailing on vanilla wind at length, the water lids, and the
  breathing and camera handling in the hold.
- Without Sea and without another mod's wind, the wind blows only from the east or the west.
- The experimental rowing boat is withdrawn: it can't be crafted and is not in the creative inventory or handbook.
  Rowing boats already in a world are kept.
- Working blocks aboard are behind a development switch and off.
- Placing your own stairs on a ship is still rough.

## Plans

- A carrack or nao inspired by [Nao Victoria](https://www.fundacionnaovictoria.org/history-nao-victoria/), a larger
  ocean-going vessel. It is planned, not part of this release.
- More historically accurate ships, keeping gameplay adaptations explicit.
- A staged shipbuilding process in place of the charter, removable structural parts, fittings and interior arrangement.
- Better handling, wave response, damage, flooding, performance and multiplayer behaviour.

## Reporting problems

Include the game, Ships and Sea versions, your other mods, the vessel, the wind and sea conditions, the steps to
reproduce it, and relevant logs and screenshots.

## For other mods and modders

- Mod ID and asset domain `ships`; the C# namespace is `Hansa` (the mod's development name).
- `Ships.dll` has no reference to Sea. Everything typed against Sea is in a small bridge, [sea-bridge/](sea-bridge/ShipsSea.csproj)
  (`ShipsSea.dll`, referencing `Sea.dll` and `Ships.dll`), built after `Ships.dll` and shipped in the zip as
  `native/ShipsSea.dll`. At start [src/SeaLink/SeaBridgeLoader.cs](src/SeaLink/SeaBridgeLoader.cs) looks for the mod
  `sea`; if it is new enough it loads the bridge and binds it per side.
- Without Sea's typed API, Ships reads the open sea contracts in `api.ObjectCache`: `seacontracts:weather` (wind),
  `seacontracts:seastate` (`at`, `shelter`, `current`, `surf`), `seacontracts:surface` (`trains`, `seconds`,
  `height`, `pose`), and registers its hulls and dry places with a `seacontracts:hulls` owner (`register`,
  `registerDry`). The waves reach the ship's motion through `WaveTrains` ([src/Ship/WaveTrains.cs](src/Ship/WaveTrains.cs)).
- `ModConfig/ships-dev.json` with `{ "SeaBridge": false }` makes Ships ignore an installed Sea's typed API and read it
  through the open contracts only, as another mod's boat would. For development; absent in play.
- [src/Construction](src/Construction) is a pure C# construction core (designs and a block-kind library to cells,
  geometry, collision and support rules). It is compiled into the mod but not yet connected to the game.

## Build and test

The project references the game's DLLs from `VintageStoryPath` (or the `VINTAGE_STORY` environment variable, else
`%APPDATA%\Vintagestory`); it must be game 1.23.0-pre.4. The bridge needs an existing Release build of Sea; `Ships.dll` itself doesn't. Neither
build changes Sea.

```powershell
dotnet build Hansa.csproj -c Release -p:SeaRoot="<Sea checkout>"   # release/ships-<version>.zip; refuses to overwrite an existing zip
dotnet build Hansa.csproj                                          # Debug; without a Sea build, Ships alone with a warning
dotnet run --project tests/ConstructionTests/ConstructionTests.csproj
dotnet run --project tests/HansaTests/HansaTests.csproj            # full offline pass
dotnet run --project tests/HansaTests -c Release -- sea-bridge     # after a Release build; also sea-coast, wave-trains, grid
```

`tools/run_selftest.sh` (Git Bash) runs the self-test on a local dedicated server. It reads the packages from
`SHIPS_ZIP` and `SEA_ZIP` (or `SEA_ROOT`), a server config template from `TEMPLATE_CONFIG`, and
`HANSA_SELFTEST_ONLY` to run one part (for example `grid`).

### Work in progress: the nao and the lateen caravel

The branches `nao` and `caravel-lateen` are shared work in progress, not releases. `caravel-lateen` holds everything in
`nao` and adds the new caravel's design. The simplest start, without Sea:

```powershell
$env:VINTAGE_STORY = "<folder of game 1.23.0-pre.4>"
dotnet build Hansa.csproj -c Debug -p:WithNao=true      # the mod in bin/Debug/mod
```

- **The nao** is left out of every build unless it is told `-p:WithNao=true`.
- **The lateen caravel** is only a design and a builder so far (`shipyard/ships/caravel-lateen/`); she is not in the game.
  The caravel in the game is the earlier one.
- **Ships are built from data** by Python tools (`tools/shipwright/README.md`). They need `numpy`, `scipy` and `Pillow`;
  the tests need `pytest` too and take about five minutes:

```powershell
python tools/shipwright/timber/make.py shipyard/ships/nao-sloped <out>
python -m pytest tests/shipwright -q
```

- **Changes** are welcome as pull requests to these branches. They are snapshots of a private repository, so a change is
  carried over by hand and comes back with the next snapshot.

## Credits

- Caravel inspiration: *Boa Esperança*. Carrack reference: Nao Victoria, documented by
  [Fundación Nao Victoria](https://www.fundacionnaovictoria.org/history-nao-victoria/). These are historical
  references, not an affiliation or endorsement.
- The Ships logo uses the wheel from the mod's own caravel model, with its wooden and bronze fittings.
- The guns' report is cut from Vintage Story's own recorded explosion sounds.
- Ships continues the author's earlier Magelan work: its sailing, waves, walking aboard, crew, working vanilla blocks, cooking, guns, flooding,
  repairs and persistence code came from Magelan; the ship geometry is rebuilt around a data-defined block grid.

**AI disclaimer:** AI tools are used in development. The ideas and design are mine, and I put extensive work into testing, refining and improving the mod.

## Licence

GPL-3.0. See [LICENSE](LICENSE).
