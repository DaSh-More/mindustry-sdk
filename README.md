# mindustry-sdk

**English** · [Русский](README.ru.md)

Asyncio SDK that connects to a [Mindustry](https://github.com/Anuken/Mindustry) multiplayer
server **as a player** and lets you **control a unit programmatically** — move, aim, shoot,
command units, build and chat — with a live `World` view of units, players and game state.

It speaks the native ArcNet protocol (TCP + UDP), so no mod is required on the server: the bot
joins like any other client.

```python
import asyncio
from mindustry_sdk import MindustryClient

bot = MindustryClient("127.0.0.1", name="PyBot")

@bot.on("spawn")
async def spawned(c):
    print("spawned, my unit:", c.unit_id, "at", (c.x, c.y))

@bot.on("tick")                  # ~ every 66 ms
async def tick(c):
    enemy = c.world.nearest_enemy(c.x, c.y)   # a Unit, or None
    if enemy:
        c.move_to(enemy)         # a positional object: Unit / Point / Player
        c.aim(enemy)
        c.shoot(True)
    else:
        c.shoot(False)

asyncio.run(bot.run())
```

## Install

```bash
uv add mindustry-sdk          # or:  pip install mindustry-sdk
```

Requires Python ≥ 3.10. The only runtime dependency is [`lz4`](https://pypi.org/project/lz4/)
(servers compress large packets with LZ4).

## Quick start

```bash
# run a bundled example against a server on localhost:6567
uv run python -m mindustry_sdk.examples.follow_circle 127.0.0.1   # fly a circle around spawn
uv run python -m mindustry_sdk.examples.chase_enemy   127.0.0.1   # hunt the nearest enemy
```

The client pings the server first, auto-detects its build, loads the matching protocol table,
then performs the join handshake.

## API

`MindustryClient(host, port=6567, name="PyBot", *, version=0, version_type="official", build=None, verbose=True)`

- `build` — force a specific protocol table (skip auto-detect). Useful when the server's build
  number doesn't uniquely identify its protocol (see [Versioning](#versioning)).
- `await bot.run()` — connect and run until disconnected; `bot.close()` to stop.

### Hooks

```python
@bot.on("spawn")    async def _(c): ...   # fired once when your unit first appears
@bot.on("tick")     async def _(c): ...   # ~every 66 ms; do your control logic here
@bot.on("packet")   def _(name, pkt): ... # every incoming game packet (name, GamePacket)
```

### Control

| method | action |
|--------|--------|
| `move_to(target)` / `move_by(dx, dy)` | set unit position (a non-strict server trusts it) |
| `aim(target)` / `shoot(on)` | aim cursor / fire weapons |
| `command_units(units, pos=…, target=…, build_target=…)` | RTS order to AI units |
| `set_unit_command(units, cmd_id)` / `set_unit_stance(units, stance_id, on)` | command / stance |
| `control_unit(unit)` / `respawn()` | possess another unit / respawn |
| `tile_config(pos, value)` / `rotate_block(pos, cw)` / `request_item(pos, item_id, n)` | blocks |
| `say(text)` | chat |

Positional arguments (`target`, `pos`) take a **native coordinate object** — only `Point`,
`Unit`, `Player` (and `Block`/`Building` later). For raw coordinates use `Point(x, y)`:
`move_to(Point(x, y))`. Tuples, separate `x, y`, and arbitrary objects with `.x`/`.y` are not
accepted on purpose — one uniform form is easier to read and debug. (The client exposes
`c.position` → `Point` for convenience.) `units`/`target` accept `Unit` objects or ids.
Coordinates are world units (1 tile = 8).

### World (`bot.world`)

Returns typed objects (`Unit`, `Player`, `Team`, `Point`). Each wrapper keeps the raw synced
dict as `.raw`.

- `world.me` — your `Unit` (or `None`); `world.my_player` — your `Player`; `world.my_team` — `Team`
- `world.units` / `world.players` — id → `Unit` / `Player`
- `world.enemies()` / `world.allies()` / `world.nearest_enemy(point | (x, y) | x, y)` → `Unit`s
- `world.wave`, `world.enemies_left`, `world.game_over`

`Unit`: `.id .x .y .pos .rotation .health .dead .shooting .aim .vel .team .type
.controlled_by_player_id .dst(other) .raw`. `Player`: `.id .name .team .admin .unit .pos`.
`UnitType.name` is filled once a content registry is added (a later phase); for now it's id-only.

## Versioning

Mindustry's wire protocol changes between builds: the set of `@Remote` methods and entity
field layouts shift, so **packet ids are version-specific**. This SDK bundles one protocol
table per game build under `mindustry_sdk/versions/build_<N>.py`.

On connect the client:
1. **pings** the server (UDP) to read its build number,
2. **loads** the table for that build and connects, or
3. raises a clear error:
   - `UnsupportedBuild` — no table bundled for that build (lists supported builds + how to add one),
   - `ProtocolMismatch` — a table exists for the build number but the server rejected the
     handshake (its packet set differs). 

> ⚠️ The build number alone is **not** always enough: two servers reporting the same build
> (e.g. a Steam release vs a source-tag build) can register a different packet set. The
> reliable fix is to generate the table directly from your target server.

### Generate a table from a live server (most reliable)

Open the host console (it evaluates JavaScript) and dump the live packet map to a file:

```javascript
var N=Packages.mindustry.net.Net,s="";for(var i=0;i<250;i++){try{s+=i+"="+N.newPacket(i).getClass().getSimpleName()+"\n"}catch(e){break}}Packages.arc.Core.files.absolute("/tmp/mind_packets.txt").writeString(s);"wrote "+s.length
```

Then build the table:

```bash
python -m mindustry_sdk.tools.dump_to_tables /tmp/mind_packets.txt <build>
```

This writes `versions/build_<build>.py` with the exact packet ids. (Entity sync layouts for
"vision" can't be dumped from a running game; they're copied from an existing build as a
best-effort — control still works.)

### Generate a table from game source

If you have the Mindustry source at the matching tag built (`./gradlew core:classes`):

```bash
python -m mindustry_sdk.tools.gen_version <…/build/generated/source/kapt/main/mindustry/gen> <build>
```

To debug a mismatch, enable debug logging on the host (its JS console):
`Log.level = Log.LogLevel.debug` — ArcNet then prints the exception that closes a connection.

## Limitations

- **Vision** (enemy positions) needs entity sync layouts that match the server's build; bundled
  tables target specific builds. Control (move/aim/shoot/commands/chat) only needs packet ids.
- Enemy visibility is subject to fog of war (`rules.fog`); fogged units arrive as "hidden".
- On a strict server (`admins.isStrict()`) movement is clamped/anti-cheated; the default
  non-strict mode trusts client positions.

## Development

```bash
uv sync                 # create venv + install dev deps
uv run pytest           # run tests
uv build                # build sdist + wheel into dist/
```

## License

MIT — see [LICENSE](LICENSE).
