# Plan: object model (v0.2.0)

Goal: replace raw numbers and dicts in the public API with typed objects — `Unit`, `Player`,
`Team`, `Block`, `Item`, `UnitType`, `Building` — so users work with `unit.team`, `unit.type`,
`Blocks.router` instead of `dict["team"]` and bare ids.

Decisions (agreed):
- **Content model:** a per-server registry + vanilla name constants (not id-based enums).
- **Scope:** phased — entities first, content/buildings second.

This is a breaking API change; since 0.1.0 is unreleased, bump to **0.2.0**.

---

## Why not id-based enums

Content ids (block/item/unit-type/team/command/stance) are **not stable**: they're indices into
the server's content registry, which depends on the loaded **mods** + vanilla — exactly like
packet ids. So a fixed `Enum(id)` is wrong across servers. Instead:

- **Objects** `Block`/`Item`/`UnitType`/… carry both `id` (server-resolved) and `name` (stable).
- A **registry** maps `id ↔ name ↔ object`, built per connection.
- **Vanilla names** are exposed as constants (`Blocks.router`, `Items.copper`, `UnitTypes.dagger`)
  for autocomplete; they're just stable name strings, resolved to ids via the registry.
- **Mods** work automatically: their content is in the server's registry by name; reference
  unknown content by string (`content.block("mod-block")`) or build one ad-hoc
  (`Block(name="mod-block")` resolved on use), and `content.register(...)` for fully custom ids.

The content `id↔name` map comes from the server's **contentHeader** (in the WorldStream:
`byte typeCount; per type: ordinal, short count, count×UTF name`; id = index) — mod-aware and
automatic — with a live-dump tool and bundled per-build tables as fallbacks (mirrors how packet
tables work today).

---

## Phase 1 — entity objects

New module `models.py` (or split). Wrappers hold the raw synced dict and expose typed members;
`.raw` stays available as an escape hatch.

```python
@dataclass(frozen=True)
class Point:
    x: float
    y: float
    def dst(self, other) -> float

class Team:
    id: int
    name: str            # "sharded","crux",… for base teams, else "team-<id>"
    # constants: Team.derelict, Team.sharded, Team.crux, Team.green, Team.blue, Team.malis…
    @classmethod
    def get(cls, id: int) -> "Team": ...
    def __eq__/__hash__  # by id

class Unit:
    id: int
    pos: Point           # x, y also exposed as .x/.y
    rotation: float
    health: float
    shooting: bool
    aim: Point
    vel: tuple[float, float]
    team: Team
    type: "UnitType"     # id-only in Phase 1 (name filled once content registry exists)
    dead: bool
    controlled_by_player_id: int | None
    raw: dict
    def dst(self, other) -> float

class Player:
    id: int
    name: str
    team: Team
    admin: bool
    unit: Unit | None    # resolved via the world by the player's unit id
    raw: dict
```

**World becomes object-returning:**
- `world.units: dict[int, Unit]`, `world.players: dict[int, Player]` (wrapped at update time).
- `world.me -> Unit | None`, `world.my_player -> Player | None`.
- `world.enemies() / allies() -> list[Unit]`, `world.nearest_enemy(point|x,y) -> Unit | None`.
- `world.wave/enemies_left/game_over` unchanged.

**Control API accepts objects (and still ints where handy):**
- `move_to(pos: Point | tuple | (x, y))`, `aim(target: Unit | Point | (x, y))`.
- `command_units(units: list[Unit] | list[int], pos=…, target: Unit | Building | None=…)`.
- `set_unit_command(units, command: UnitCommand | int | str)`,
  `set_unit_stance(units, stance: UnitStance | int | str, on=True)`.
- `control_unit(unit: Unit | int | None)`.
- Helpers normalize inputs (extract ids, unwrap Point) so both objects and primitives work.

Hooks unchanged: `on("tick"/"spawn"/"packet")`; `on("packet")` still gets the low-level
`GamePacket` (advanced).

## Phase 2 — content registry + buildings

New module `content.py`:

```python
@dataclass(frozen=True)
class Block: id: int; name: str
@dataclass(frozen=True)
class Item: id: int; name: str
@dataclass(frozen=True)
class UnitType: id: int; name: str
# also Liquid, UnitCommand, UnitStance (same shape)

class Content:
    """Per-connection registry: name <-> id <-> object, per content type."""
    def block(self, name_or_id) -> Block
    def item(self, name_or_id) -> Item
    def unit_type(self, name_or_id) -> UnitType
    def register(self, type, id, name)          # for custom/manual entries
    # populated from contentHeader / live dump / bundled per-build table
```

Vanilla name constants (generated from game source content lists):
`Blocks`, `Items`, `UnitTypes`, `Liquids`, `UnitCommands`, `UnitStances` — classes of stable
name strings (e.g. `Blocks.router = "router"`). Passing a constant to a command resolves the
id via the active `Content`; if no registry is loaded, raise a clear error suggesting how to
load one.

**Registry population (in priority order):**
1. **Server contentHeader** (auto, mod-aware) — parse it from the WorldStream. Caveat: it sits
   after the inline `player.write()` data, so reaching it needs porting enough of the player
   save-read to skip past it (bounded). Investigate; this is the ideal default.
2. **Live dump tool** — `tools/dump_content.py` + a JS one-liner (like `dump_to_tables`):
   dump `content.blocks()/items()/units()` id↔name from the host console. Reliable, mod-aware.
3. **Bundled per-build table** — generated from game source for vanilla servers (offline default).

`UnitType`/`Block` objects get `name` filled once a registry is loaded; without one they're
id-only (`name=None`) and control still works (ids are sent on the wire anyway).

**Buildings / tiles:** `Building(pos: Point, block: Block, team: Team, …)` from `blockSnapshot`
and the WorldStream map (tiles). Enables `tile_config(building, value)`,
`request_item(building, item)`, building-aware vision. Map parsing (RLE tiles) lands here.

---

## Implementation order

1. `models.py`: `Point`, `Team` (+ constants), `Unit`, `Player`; `__repr__`s.
2. Wrap in `World` (store/produce objects); update `me/enemies/allies/nearest_enemy`.
3. Control API: accept objects + primitives (normalizers).
4. Update examples (`chase_enemy`, `follow_circle`) to the object API; update README + README.ru.
5. Tests: object wrapping over a captured snapshot; command-input normalization.
6. **(Phase 2)** `content.py` + vanilla constants (generated); registry from live dump + bundled
   table; investigate contentHeader auto-parse; `Building`/tiles.
7. Bump to 0.2.0; CHANGELOG with a short migration note (dict→object).

## Risks / notes
- Breaking change — document migration (`dict["x"]` → `unit.x`, ids → objects).
- contentHeader auto-parse depends on porting the player save-read; live dump is the safe fallback.
- Content ids are per-server/mod — never hardcode ids; always resolve via the registry by name.
- Keep `.raw` on every wrapper so power users can read fields not yet surfaced.
