"""
World — состояние игры, поддерживаемое из снапшотов сервера.

units/players — словари id -> сырой dict сущности (поля из writeSync, см. entities.py).
Удобные поля юнита: id, _class, _class_id, team, x, y, health, rotation, isShooting,
aimX, aimY, vel (tuple), type (UnitType id), controller (dict).
"""
from __future__ import annotations

import math

CLASS_PLAYER = 12


class World:
    def __init__(self) -> None:
        self.units: dict[int, dict] = {}
        self.players: dict[int, dict] = {}
        self.wave = 0
        self.enemies_left = 0
        self.game_over = False
        self.my_player_id: int | None = None

    # ---------- обновление ----------
    def update_from_entities(self, ents: list[dict]) -> None:
        for e in ents:
            if e.get("_class_id") == CLASS_PLAYER:
                self.players[e["id"]] = e
            else:
                self.units[e["id"]] = e

    def remove(self, entity_id: int) -> None:
        self.units.pop(entity_id, None)
        self.players.pop(entity_id, None)

    def set_state(self, wave: int, enemies: int, game_over: bool) -> None:
        self.wave = wave
        self.enemies_left = enemies
        self.game_over = game_over

    # ---------- запросы ----------
    @property
    def my_player(self) -> dict | None:
        return self.players.get(self.my_player_id)

    @property
    def my_unit_id(self) -> int:
        p = self.my_player
        if p and isinstance(p.get("unit"), tuple) and p["unit"][0] != 0:
            return p["unit"][1]
        return -1

    @property
    def me(self) -> dict | None:
        return self.units.get(self.my_unit_id)

    @property
    def my_team(self) -> int | None:
        p = self.my_player
        return p["team"] if p else None

    def enemies(self) -> list[dict]:
        t = self.my_team
        return [u for u in self.units.values() if t is not None and u.get("team") != t]

    def allies(self) -> list[dict]:
        t = self.my_team
        mu = self.my_unit_id
        return [u for u in self.units.values()
                if u.get("team") == t and u["id"] != mu]

    def nearest_enemy(self, x: float, y: float) -> dict | None:
        es = self.enemies()
        if not es:
            return None
        return min(es, key=lambda u: (u["x"] - x) ** 2 + (u["y"] - y) ** 2)

    @staticmethod
    def dist(a: dict, x: float, y: float) -> float:
        return math.hypot(a["x"] - x, a["y"] - y)
