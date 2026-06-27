"""Bot flies to the nearest enemy, aims and shoots. Demo of vision + control.

Run:
    python -m mindustry_sdk.examples.chase_enemy [host]
"""
import asyncio
import sys

from mindustry_sdk import MindustryClient

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
STEP = 30.0  # max move per tick (world units)


def main() -> None:
    bot = MindustryClient(HOST, name="Hunter")

    @bot.on("spawn")
    async def on_spawn(c):
        me = c.world.me
        print(f"[spawn] {me!r}")

    @bot.on("tick")
    async def on_tick(c):
        if not c.spawned:
            return
        enemy = c.world.nearest_enemy(c)   # the client is positional (has .x/.y/.position)
        if enemy is None:
            c.shoot(False)
            return
        dx, dy = enemy.x - c.x, enemy.y - c.y
        d = (dx * dx + dy * dy) ** 0.5
        if d > 1:
            step = min(d, STEP)
            c.move_by(dx / d * step, dy / d * step)
        c.aim(enemy)          # aim accepts a Unit directly
        c.shoot(d < 900)

    asyncio.run(bot.run())


if __name__ == "__main__":
    main()
