"""Бот летит к ближайшему врагу, целится и стреляет. Демо «зрения» + управления.

Запуск (из protocol-research):
    pyclient/.venv/bin/python -m mindustry_sdk.examples.chase_enemy
"""
import asyncio
import sys

from mindustry_sdk import MindustryClient

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
STEP = 30.0  # макс. перемещение за тик (мировых единиц)


def main() -> None:
    bot = MindustryClient(HOST, name="Hunter")

    @bot.on("spawn")
    async def on_spawn(c):
        print(f"[spawn] unit_id={c.unit_id} pos=({c.x:.0f},{c.y:.0f}) team={c.world.my_team}")

    @bot.on("tick")
    async def on_tick(c):
        if not c.spawned:
            return
        enemy = c.world.nearest_enemy(c.x, c.y)
        if enemy is None:
            c.shoot(False)
            return
        dx, dy = enemy["x"] - c.x, enemy["y"] - c.y
        d = (dx * dx + dy * dy) ** 0.5
        if d > 1:
            step = min(d, STEP)
            c.move_by(dx / d * step, dy / d * step)
        c.aim(enemy["x"], enemy["y"])
        c.shoot(d < 900)

    asyncio.run(bot.run())


if __name__ == "__main__":
    main()
