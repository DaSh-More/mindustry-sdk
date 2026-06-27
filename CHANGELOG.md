# Changelog

## 0.2.0 (unreleased)

Object model (phase 1). **Breaking**: the world now returns typed objects instead of dicts.

- `world.units` / `world.players` hold `Unit` / `Player` objects; `world.me` is a `Unit`,
  `world.enemies()` / `allies()` / `nearest_enemy()` return `Unit`s.
- New types: `Unit`, `Player`, `Team` (+ constants), `Point`, `UnitType` (id-only for now).
  Every wrapper keeps the raw dict as `.raw`.
- Control methods accept objects and primitives: `move_to(Point|Unit|(x,y)|x,y)`,
  `aim(Unit|Point|(x,y))`, `command_units([Unit], pos=…, target=Unit)`, `control_unit(Unit)`.
- Migration: `unit["x"]` -> `unit.x`, `unit["team"]` -> `unit.team` (a `Team`), ids -> objects.
- Content names (Block/Item/UnitType with names) and Building/tiles come in a later phase
  (see `docs/object-model-plan.md`).

## 0.1.0 (unreleased)

First release.

- Asyncio client for the Mindustry multiplayer protocol (ArcNet TCP+UDP).
- Connect as a player; join handshake (ConnectPacket -> WorldStream -> connectConfirm).
- Control API: `move_to`, `move_by`, `aim`, `shoot`, `command_units`, `set_unit_command`,
  `set_unit_stance`, `control_unit`, `respawn`, `tile_config`, `rotate_block`,
  `request_item`, `say`.
- Live `World` state: units, players, `me`, `enemies()`, `allies()`, `nearest_enemy()`,
  wave / enemies / game-over from snapshots.
- Hooks: `@bot.on("tick" | "spawn" | "packet")`.
- Versioning: auto-detect server build via UDP ping and load the matching protocol table;
  `UnsupportedBuild` and `ProtocolMismatch` errors explain how to generate a correct table.
- Bundled table: build 158.
- Tools: generate tables from game source (`gen_version`) or from a live server dump
  (`dump_to_tables`).
