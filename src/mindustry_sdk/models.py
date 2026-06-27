"""
Typed objects over the raw synced entity dicts: Point, Team, UnitType, Unit, Player.

Every wrapper keeps the original dict as ``.raw`` so power users can read fields not yet
surfaced. Content objects (Block/Item/UnitType with names) get richer in Phase 2 via the
content registry; for now ``UnitType`` is id-only.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# base team names (game/Team.java); ids 7..255 are unnamed
_TEAM_NAMES = {0: "derelict", 1: "sharded", 2: "crux", 3: "malis",
               4: "green", 5: "blue", 6: "neoplastic"}


@dataclass(frozen=True)
class Point:
    """An immutable world-space point (units; 1 tile = 8)."""
    x: float
    y: float

    def dst(self, other: "Point | Unit") -> float:
        """Euclidean distance to another point/unit (anything with ``.x``/``.y``)."""
        return math.hypot(self.x - other.x, self.y - other.y)


class Team:
    """A team. Base teams (0–6) have names; others are ``team-<id>``.

    Compare by id (``unit.team == Team.crux``). Use the module constants or :meth:`get`.
    """
    __slots__ = ("id", "name")
    _cache: dict[int, "Team"] = {}

    def __init__(self, id: int, name: str | None = None) -> None:
        self.id = id
        self.name = name or _TEAM_NAMES.get(id, f"team-{id}")

    @classmethod
    def get(cls, id: int) -> "Team":
        """Return the (cached) team for ``id``."""
        t = cls._cache.get(id)
        if t is None:
            t = cls._cache[id] = cls(id)
        return t

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Team) and other.id == self.id

    def __hash__(self) -> int:
        return self.id

    def __repr__(self) -> str:
        return f"Team({self.name})"


# team constants
derelict = Team.get(0)
sharded = Team.get(1)
crux = Team.get(2)
malis = Team.get(3)
green = Team.get(4)
blue = Team.get(5)
neoplastic = Team.get(6)


@dataclass(frozen=True)
class UnitType:
    """A unit type. ``name`` is filled once a content registry is loaded (Phase 2), else None."""
    id: int
    name: str | None = None

    def __repr__(self) -> str:
        return f"UnitType({self.name or self.id})"


class Unit:
    """A unit in the world, wrapping its synced fields (read-only)."""
    __slots__ = ("raw",)

    def __init__(self, raw: dict) -> None:
        self.raw = raw

    @property
    def id(self) -> int:
        return self.raw["id"]

    @property
    def class_name(self) -> str:
        """Generated entity class name, e.g. ``"UnitEntity"``, ``"MechUnit"``."""
        return self.raw.get("_class", "")

    @property
    def x(self) -> float:
        return self.raw.get("x", 0.0)

    @property
    def y(self) -> float:
        return self.raw.get("y", 0.0)

    @property
    def position(self) -> Point:
        return Point(self.x, self.y)

    @property
    def rotation(self) -> float:
        return self.raw.get("rotation", 0.0)

    @property
    def health(self) -> float:
        return self.raw.get("health", 0.0)

    @property
    def dead(self) -> bool:
        return self.health <= 0

    @property
    def shooting(self) -> bool:
        return bool(self.raw.get("isShooting", False))

    @property
    def aim(self) -> Point:
        return Point(self.raw.get("aimX", 0.0), self.raw.get("aimY", 0.0))

    @property
    def vel(self) -> tuple[float, float]:
        v = self.raw.get("vel")
        return v if isinstance(v, tuple) else (0.0, 0.0)

    @property
    def team(self) -> Team:
        return Team.get(self.raw.get("team", 0))

    @property
    def type(self) -> UnitType:
        return UnitType(self.raw.get("type", -1))

    @property
    def controller(self) -> dict | None:
        return self.raw.get("controller")

    @property
    def controlled_by_player_id(self) -> int | None:
        """Player id if this unit is player-controlled, else ``None``."""
        c = self.controller
        return c.get("player_id") if c and c.get("type") == "player" else None

    def dst(self, other: "Unit | Point") -> float:
        """Distance to another unit or point (anything with ``.x``/``.y``)."""
        return self.position.dst(Point(other.x, other.y))

    def __repr__(self) -> str:
        return (f"Unit(id={self.id}, {self.class_name}, team={self.team.name}, "
                f"pos=({self.x:.0f},{self.y:.0f}), hp={self.health:.0f})")


class Player:
    """A player in the world. ``unit`` is resolved through the world by the player's unit id."""
    __slots__ = ("raw", "_world")

    def __init__(self, raw: dict, world: object) -> None:
        self.raw = raw
        self._world = world

    @property
    def id(self) -> int:
        return self.raw["id"]

    @property
    def name(self) -> str:
        return self.raw.get("name") or ""

    @property
    def team(self) -> Team:
        return Team.get(self.raw.get("team", 0))

    @property
    def admin(self) -> bool:
        return bool(self.raw.get("admin", False))

    @property
    def unit_id(self) -> int:
        u = self.raw.get("unit")
        return u[1] if isinstance(u, tuple) and u[0] != 0 else -1

    @property
    def unit(self) -> Unit | None:
        return self._world.units.get(self.unit_id)  # type: ignore[attr-defined]

    @property
    def position(self) -> Point:
        return Point(self.raw.get("x", 0.0), self.raw.get("y", 0.0))

    def __repr__(self) -> str:
        return f"Player(id={self.id}, {self.name!r}, team={self.team.name})"


# native coordinate-bearing objects accepted by positional APIs (extended in later phases,
# e.g. Block/Building). Arbitrary objects with .x/.y are intentionally NOT accepted.
_POSITIONAL: tuple[type, ...] = (Point, Unit, Player)


def coords(obj: "Point | Unit | Player") -> tuple[float, float]:
    """Return ``(x, y)`` from a native positional object (``Point``/``Unit``/``Player``/…).

    Only the SDK's own coordinate types are accepted — for raw coordinates pass ``Point(x, y)``.
    Raises ``TypeError`` for anything else (tuples, bare numbers, foreign objects).
    """
    if isinstance(obj, Point):
        return float(obj.x), float(obj.y)
    if isinstance(obj, _POSITIONAL):          # Unit/Player/… expose .position: Point
        p = obj.position
        return float(p.x), float(p.y)
    raise TypeError(
        f"expected Point or a coordinate object (Unit/Player), got {type(obj).__name__}; "
        f"for raw coordinates use Point(x, y)")
