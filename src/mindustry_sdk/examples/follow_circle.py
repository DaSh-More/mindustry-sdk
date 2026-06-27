"""Бот летает по кругу вокруг точки спавна (порт v2 на SDK).

Запуск: pyclient/.venv/bin/python -m mindustry_sdk.examples.follow_circle
"""
import asyncio
import math
import sys

from mindustry_sdk import MindustryClient

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
RADIUS = 64.0   # 8 тайлов
SPEED = 48.0    # ед/сек


def main() -> None:
    bot = MindustryClient(HOST, name="Circler")
    state = {"cx": 0.0, "cy": 0.0, "a": 0.0}

    @bot.on("spawn")
    async def on_spawn(c):
        state["cx"], state["cy"] = c.x, c.y
        print(f"[spawn] кружу вокруг ({c.x:.0f},{c.y:.0f})")

    @bot.on("tick")
    async def on_tick(c):
        if not c.spawned:
            return
        state["a"] += (SPEED / RADIUS) * (66 / 1000)
        c.move_to(state["cx"] + RADIUS * math.cos(state["a"]),
                  state["cy"] + RADIUS * math.sin(state["a"]))

    asyncio.run(bot.run())


if __name__ == "__main__":
    main()
