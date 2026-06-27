"""
mindustry-sdk — asyncio client for the Mindustry multiplayer protocol.

Connect to a Mindustry server as a player and control a unit programmatically:
move, aim, shoot, command units, build, chat — plus a live ``World`` view of units,
players and game state.

Example:
    import asyncio
    from mindustry_sdk import MindustryClient

    bot = MindustryClient("127.0.0.1", name="PyBot")

    @bot.on("spawn")
    async def spawned(c):
        print("my unit:", c.unit_id, "at", (c.x, c.y))

    @bot.on("tick")              # ~ every 66 ms
    async def tick(c):
        enemy = c.world.nearest_enemy(c.x, c.y)
        if enemy:
            c.move_to(enemy["x"], enemy["y"]); c.aim(enemy["x"], enemy["y"]); c.shoot(True)

    asyncio.run(bot.run())

The client auto-detects the server's build (via UDP ping) and loads the matching protocol
table. If no table is bundled for that build it raises ``versions.UnsupportedBuild``; if the
bundled table does not match the server it raises ``ProtocolMismatch`` — both explain how to
generate a correct table (see README -> Versioning).
"""
from .client import MindustryClient, ProtocolMismatch
from .models import Player, Point, Team, Unit, UnitType
from .versions import UnsupportedBuild
from .versions import available as supported_builds
from .world import World

__version__ = "0.2.0"
__all__ = [
    "MindustryClient", "ProtocolMismatch", "UnsupportedBuild", "supported_builds",
    "World", "Unit", "Player", "Team", "Point", "UnitType",
]
