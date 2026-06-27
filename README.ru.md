# mindustry-sdk

[English](README.md) · **Русский**

Asyncio-SDK, который подключается к мультиплеерному серверу [Mindustry](https://github.com/Anuken/Mindustry)
**как игрок** и позволяет **программно управлять юнитом** — двигаться, целиться, стрелять,
командовать юнитами, строить и писать в чат — с живым представлением мира (`World`): юниты,
игроки, состояние игры.

Используется родной протокол ArcNet (TCP + UDP), поэтому мод на сервере не нужен: бот заходит
как обычный клиент.

```python
import asyncio
from mindustry_sdk import MindustryClient

bot = MindustryClient("127.0.0.1", name="PyBot")

@bot.on("spawn")
async def spawned(c):
    print("заспавнились, наш юнит:", c.unit_id, "в", (c.x, c.y))

@bot.on("tick")                  # ~ каждые 66 мс
async def tick(c):
    enemy = c.world.nearest_enemy(c.x, c.y)   # объект Unit или None
    if enemy:
        c.move_to(enemy)         # позиционный объект: Unit / Point / Player
        c.aim(enemy)
        c.shoot(True)
    else:
        c.shoot(False)

asyncio.run(bot.run())
```

## Установка

```bash
uv add mindustry-sdk          # или:  pip install mindustry-sdk
```

Нужен Python ≥ 3.10. Единственная зависимость — [`lz4`](https://pypi.org/project/lz4/)
(сервер сжимает крупные пакеты алгоритмом LZ4).

## Быстрый старт

```bash
# запустить встроенный пример против сервера на localhost:6567
uv run python -m mindustry_sdk.examples.follow_circle 127.0.0.1   # летать кругом вокруг спавна
uv run python -m mindustry_sdk.examples.chase_enemy   127.0.0.1   # охотиться на ближайшего врага
```

Клиент сначала пингует сервер, автоматически определяет его build, грузит подходящую таблицу
протокола и выполняет рукопожатие входа.

## API

`MindustryClient(host, port=6567, name="PyBot", *, version=0, version_type="official", build=None, verbose=True)`

- `build` — принудительно задать таблицу протокола (без автоопределения). Полезно, когда номер
  build сервера не определяет протокол однозначно (см. [Версионирование](#версионирование)).
- `await bot.run()` — подключиться и работать до отключения; `bot.close()` — остановить.

### Хуки

```python
@bot.on("spawn")    async def _(c): ...   # один раз, когда наш юнит впервые появился
@bot.on("tick")     async def _(c): ...   # ~каждые 66 мс; здесь логика управления
@bot.on("packet")   def _(name, pkt): ... # каждый входящий игровой пакет (name, GamePacket)
```

### Управление

| метод | действие |
|--------|--------|
| `move_to(target)` / `move_by(dx, dy)` | задать позицию юнита (нестрогий сервер ей доверяет) |
| `aim(target)` / `shoot(on)` | прицел / огонь |
| `command_units(units, pos=…, target=…, build_target=…)` | RTS-приказ AI-юнитам |
| `set_unit_command(units, cmd_id)` / `set_unit_stance(units, stance_id, on)` | команда / стойка |
| `control_unit(unit)` / `respawn()` | вселиться в другой юнит / респавн |
| `tile_config(pos, value)` / `rotate_block(pos, cw)` / `request_item(pos, item_id, n)` | блоки |
| `say(text)` | чат |

Позиционные аргументы (`target`, `pos`) принимают **родной объект-с-координатами** — только
`Point`, `Unit`, `Player` (и `Block`/`Building` позже). Для «голых» координат используй
`Point(x, y)`: `move_to(Point(x, y))`. Кортежи, отдельные `x, y` и произвольные объекты с `.x`/`.y`
намеренно не принимаются — одна единообразная форма проще для чтения и отладки. (У клиента есть
`c.position` → `Point` для удобства.) `units`/`target` принимают объекты `Unit` или id.
Координаты — в мировых единицах (1 тайл = 8).

### Мир (`bot.world`)

Возвращает типизированные объекты (`Unit`, `Player`, `Team`, `Point`). У каждого обёртка хранит
исходный словарь в `.raw`.

- `world.me` — наш `Unit` (или `None`); `world.my_player` — наш `Player`; `world.my_team` — `Team`
- `world.units` / `world.players` — id → `Unit` / `Player`
- `world.enemies()` / `world.allies()` / `world.nearest_enemy(point | (x, y) | x, y)` → `Unit`
- `world.wave`, `world.enemies_left`, `world.game_over`

`Unit`: `.id .x .y .pos .rotation .health .dead .shooting .aim .vel .team .type
.controlled_by_player_id .dst(other) .raw`. `Player`: `.id .name .team .admin .unit .pos`.
`UnitType.name` заполняется после добавления реестра контента (отдельный этап); пока только id.

## Версионирование

Протокол Mindustry меняется между билдами: набор `@Remote`-методов и раскладка полей сущностей
сдвигаются, поэтому **packet id зависят от версии**. SDK хранит по одной таблице протокола на
билд игры в `mindustry_sdk/versions/build_<N>.py`.

При подключении клиент:
1. **пингует** сервер (UDP) и читает номер build,
2. **грузит** таблицу под этот build и подключается, либо
3. выдаёт понятную ошибку:
   - `UnsupportedBuild` — нет таблицы под этот build (перечисляет поддерживаемые + как добавить),
   - `ProtocolMismatch` — таблица под номер build есть, но сервер отверг рукопожатие (его набор
     пакетов отличается).

> ⚠️ Одного номера build **недостаточно**: два сервера с одинаковым номером (например,
> Steam-релиз и сборка из тега) могут иметь разный набор пакетов. Надёжнее всего сгенерировать
> таблицу прямо со своего целевого сервера.

### Сгенерировать таблицу с живого сервера (самый надёжный способ)

Открой консоль хоста (она исполняет JavaScript) и выгрузи живую карту пакетов в файл:

```javascript
var N=Packages.mindustry.net.Net,s="";for(var i=0;i<250;i++){try{s+=i+"="+N.newPacket(i).getClass().getSimpleName()+"\n"}catch(e){break}}Packages.arc.Core.files.absolute("/tmp/mind_packets.txt").writeString(s);"wrote "+s.length
```

Затем собери таблицу:

```bash
python -m mindustry_sdk.tools.dump_to_tables /tmp/mind_packets.txt <build>
```

Это создаст `versions/build_<build>.py` с точными packet id. (Раскладки полей сущностей для
«зрения» нельзя выгрузить из работающей игры — они копируются из существующей таблицы как
запасной вариант; управление при этом работает.)

### Сгенерировать таблицу из исходников игры

Если у тебя собраны исходники Mindustry нужного тега (`./gradlew core:classes`):

```bash
python -m mindustry_sdk.tools.gen_version <…/build/generated/source/kapt/main/mindustry/gen> <build>
```

Чтобы отладить рассинхрон, включи debug-логи на хосте (в его JS-консоли):
`Log.level = Log.LogLevel.debug` — тогда ArcNet печатает исключение, рвущее соединение.

## Ограничения

- **Зрение** (позиции врагов) требует раскладок сущностей под билд сервера; таблицы нацелены на
  конкретные билды. Управлению (движение/прицел/стрельба/команды/чат) достаточно packet id.
- Видимость врагов зависит от тумана войны (`rules.fog`); скрытые туманом юниты приходят как «hidden».
- На строгом сервере (`admins.isStrict()`) движение клампится античитом; нестрогий режим по
  умолчанию доверяет координатам клиента.

## Разработка

```bash
uv sync                 # создать venv + установить dev-зависимости
uv run pytest           # тесты
uv build                # собрать sdist + wheel в dist/
```

## Лицензия

MIT — см. [LICENSE](LICENSE).
