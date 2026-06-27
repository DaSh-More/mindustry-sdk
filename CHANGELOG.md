# Changelog

## 0.2.0 (unreleased)

Object model (phase 1). **Breaking**: the world now returns typed objects instead of dicts.

- `world.units` / `world.players` hold `Unit` / `Player` objects; `world.me` is a `Unit`,
  `world.enemies()` / `allies()` / `nearest_enemy()` return `Unit`s.
- New types: `Unit`, `Player`, `Team` (+ constants), `Point`, `UnitType` (id-only for now).
  `Unit`/`Player` expose `.position` (a `Point`). Every wrapper keeps the raw dict as `.raw`.
- Positional control args take one uniform form — a **native coordinate object**: only `Point`,
  `Unit`, `Player` (`Block`/`Building` later): `move_to(target)`, `aim(target)`,
  `command_units(units, pos=…, target=…)`, `nearest_enemy(origin)`. Tuples, separate `x, y`, and
  arbitrary objects with `.x`/`.y` are not accepted (use `Point(x, y)`) — one form is easier to
  read and debug. The client exposes `c.position` → `Point`.
- `units`/`target` accept `Unit` objects or ids.
- Migration: `unit["x"]` -> `unit.x`, `unit["team"]` -> `unit.team` (a `Team`), ids -> objects,
  `move_to(x, y)` -> `move_to(Point(x, y))`.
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
