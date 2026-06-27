"""
World — live game state maintained from server snapshots.

``units`` / ``players`` map entity id -> :class:`~mindustry_sdk.models.Unit` /
:class:`~mindustry_sdk.models.Player` objects (each keeps the raw synced dict as ``.raw``).
Updated automatically from incoming snapshots; treat it as read-only.
"""
from __future__ import annotations

from .models import Player, Point, Team, Unit

CLASS_PLAYER = 12


class World:
    """Snapshot-driven view of the game: units, players, and global state."""

    def __init__(self) -> None:
        self.units: dict[int, Unit] = {}
        self.players: dict[int, Player] = {}
        self.wave: int = 0
        self.enemies_left: int = 0
        self.game_over: bool = False
        self.my_player_id: int | None = None

    # ---------- updates (called by the client) ----------
    def update_from_entities(self, ents: list[dict]) -> None:
        """Upsert parsed entities from an ``entitySnapshot`` as :class:`Unit`/:class:`Player`."""
        for e in ents:
            if e.get("_class_id") == CLASS_PLAYER:
                self.players[e["id"]] = Player(e, self)
            else:
                self.units[e["id"]] = Unit(e)

    def remove(self, entity_id: int) -> None:
        """Remove an entity by id (death, despawn or ``hiddenSnapshot``)."""
        self.units.pop(entity_id, None)
        self.players.pop(entity_id, None)

    def set_state(self, wave: int, enemies: int, game_over: bool) -> None:
        """Update global state (wave, enemies left, game-over) from a ``stateSnapshot``."""
        self.wave = wave
        self.enemies_left = enemies
        self.game_over = game_over

    # ---------- queries ----------
    @property
    def my_player(self) -> Player | None:
        """Our own :class:`Player`, or ``None`` if not seen yet."""
        return self.players.get(self.my_player_id)

    @property
    def my_unit_id(self) -> int:
        """Id of the unit our player controls, or ``-1`` if dead / unknown."""
        p = self.my_player
        return p.unit_id if p else -1

    @property
    def me(self) -> Unit | None:
        """Our controlled :class:`Unit`, or ``None`` if dead / not in view."""
        return self.units.get(self.my_unit_id)

    @property
    def my_team(self) -> Team | None:
        """Our :class:`Team`, or ``None`` if our player isn't known yet."""
        p = self.my_player
        return p.team if p else None

    def enemies(self) -> list[Unit]:
        """All visible units not on our team."""
        t = self.my_team
        return [u for u in self.units.values() if t is not None and u.team != t]

    def allies(self) -> list[Unit]:
        """All visible friendly units except our own controlled unit."""
        t = self.my_team
        mu = self.my_unit_id
        return [u for u in self.units.values() if u.team == t and u.id != mu]

    def nearest_enemy(self, point_or_x: "Point | tuple[float, float] | float",
                      y: float | None = None) -> Unit | None:
        """The visible enemy unit closest to a point, ``(x, y)`` tuple, or ``x, y`` args."""
        if y is not None:
            px, py = float(point_or_x), float(y)  # type: ignore[arg-type]
        elif isinstance(point_or_x, Point):
            px, py = point_or_x.x, point_or_x.y
        else:
            px, py = point_or_x  # type: ignore[misc]
        es = self.enemies()
        if not es:
            return None
        return min(es, key=lambda u: (u.x - px) ** 2 + (u.y - py) ** 2)
