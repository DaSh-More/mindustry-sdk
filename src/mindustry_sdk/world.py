"""
World — live game state maintained from server snapshots.

``units`` / ``players`` map entity id -> raw entity dict (fields from the entity ``writeSync``,
see ``entities.py``). Common unit fields: ``id, _class, _class_id, team, x, y, health, rotation,
isShooting, aimX, aimY, vel`` (tuple), ``type`` (UnitType id), ``controller`` (dict).
"""
from __future__ import annotations

import math

CLASS_PLAYER = 12


class World:
    """Snapshot-driven view of the game: units, players, and global state.

    An instance lives on the client as ``client.world`` and is updated automatically from
    incoming snapshots. Treat it as read-only; entities are plain dicts of synced fields.
    """

    def __init__(self) -> None:
        self.units: dict[int, dict] = {}
        self.players: dict[int, dict] = {}
        self.wave: int = 0
        self.enemies_left: int = 0
        self.game_over: bool = False
        self.my_player_id: int | None = None

    # ---------- updates (called by the client) ----------
    def update_from_entities(self, ents: list[dict]) -> None:
        """Upsert parsed entities from an ``entitySnapshot`` into :attr:`units`/:attr:`players`."""
        for e in ents:
            if e.get("_class_id") == CLASS_PLAYER:
                self.players[e["id"]] = e
            else:
                self.units[e["id"]] = e

    def remove(self, entity_id: int) -> None:
        """Remove an entity by id (e.g. on death, despawn or ``hiddenSnapshot``)."""
        self.units.pop(entity_id, None)
        self.players.pop(entity_id, None)

    def set_state(self, wave: int, enemies: int, game_over: bool) -> None:
        """Update global state (wave number, enemies left, game-over) from a ``stateSnapshot``."""
        self.wave = wave
        self.enemies_left = enemies
        self.game_over = game_over

    # ---------- queries ----------
    @property
    def my_player(self) -> dict | None:
        """Our own Player entity dict, or ``None`` if not seen yet."""
        return self.players.get(self.my_player_id)

    @property
    def my_unit_id(self) -> int:
        """Id of the unit our player controls, or ``-1`` if dead / unknown."""
        p = self.my_player
        if p and isinstance(p.get("unit"), tuple) and p["unit"][0] != 0:
            return p["unit"][1]
        return -1

    @property
    def me(self) -> dict | None:
        """Our controlled unit entity dict, or ``None`` if dead / not in view."""
        return self.units.get(self.my_unit_id)

    @property
    def my_team(self) -> int | None:
        """Our team id, or ``None`` if our player isn't known yet."""
        p = self.my_player
        return p["team"] if p else None

    def enemies(self) -> list[dict]:
        """All visible units not on our team."""
        t = self.my_team
        return [u for u in self.units.values() if t is not None and u.get("team") != t]

    def allies(self) -> list[dict]:
        """All visible friendly units except our own controlled unit."""
        t = self.my_team
        mu = self.my_unit_id
        return [u for u in self.units.values()
                if u.get("team") == t and u["id"] != mu]

    def nearest_enemy(self, x: float, y: float) -> dict | None:
        """The visible enemy unit closest to world point ``(x, y)``, or ``None``."""
        es = self.enemies()
        if not es:
            return None
        return min(es, key=lambda u: (u["x"] - x) ** 2 + (u["y"] - y) ** 2)

    @staticmethod
    def dist(a: dict, x: float, y: float) -> float:
        """Euclidean distance from entity ``a`` to world point ``(x, y)``."""
        return math.hypot(a["x"] - x, a["y"] - y)
