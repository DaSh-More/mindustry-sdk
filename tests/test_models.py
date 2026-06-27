"""Object model tests: Point, Team, Unit, Player, World wrapping, command normalization."""
import pytest

from mindustry_sdk import Player, Point, Team, Unit, UnitType
from mindustry_sdk import models
from mindustry_sdk.client import _to_id, _to_ids
from mindustry_sdk.models import coords
from mindustry_sdk.world import World


def _player_raw():
    return {"_class": "Player", "_class_id": 12, "id": 1, "name": "Me", "team": 1,
            "admin": False, "unit": (2, 5), "x": 100.0, "y": 200.0}


def _unit_raw():
    return {"_class": "UnitEntity", "_class_id": 3, "id": 5, "team": 1, "x": 100.0, "y": 200.0,
            "health": 150.0, "isShooting": True, "aimX": 10.0, "aimY": 20.0, "vel": (1.0, 2.0),
            "type": 3, "rotation": 90.0, "controller": {"type": "player", "player_id": 1}}


def _enemy_raw():
    return {"_class": "MechUnit", "_class_id": 4, "id": 9, "team": 2, "x": 300.0, "y": 200.0,
            "health": 120.0, "controller": {"type": "ai"}}


def test_point():
    assert Point(0, 0).dst(Point(3, 4)) == 5.0
    assert Point(0, 0).dst(Point(0, 10)) == 10.0


def test_team():
    assert models.sharded.id == 1 and models.sharded.name == "sharded"
    assert models.crux.id == 2
    assert Team.get(1) == models.sharded
    assert Team.get(99).name == "team-99"
    assert Team.get(1) is Team.get(1)   # cached


def test_unit():
    u = Unit(_unit_raw())
    assert u.id == 5 and u.x == 100.0 and u.y == 200.0
    assert u.team == models.sharded
    assert u.health == 150.0 and not u.dead
    assert u.shooting is True
    assert u.aim == Point(10.0, 20.0)
    assert u.vel == (1.0, 2.0)
    assert u.type == UnitType(3)
    assert u.controlled_by_player_id == 1
    assert u.class_name == "UnitEntity"
    assert u.position == Point(100.0, 200.0)
    assert u.dst(Point(103, 204)) == 5.0


def test_world_wraps_objects():
    w = World()
    w.my_player_id = 1
    w.update_from_entities([_player_raw(), _unit_raw(), _enemy_raw()])

    assert isinstance(w.my_player, Player)
    assert w.my_player.name == "Me" and w.my_player.team == models.sharded
    assert isinstance(w.me, Unit) and w.me.id == 5
    assert w.my_player.unit is w.me            # player resolves its unit via the world
    assert w.my_team == models.sharded
    assert w.my_unit_id == 5

    enemies = w.enemies()
    assert len(enemies) == 1 and enemies[0].id == 9 and enemies[0].team == models.crux
    assert w.nearest_enemy(w.me).id == 9                # any positional object
    assert w.nearest_enemy(w.me.position).id == 9       # a Point works too
    assert w.allies() == []                             # only our own unit is friendly here


def test_command_normalizers():
    u = Unit(_unit_raw())
    assert _to_id(u) == 5
    assert _to_id(7) == 7
    assert _to_id(None) is None
    assert _to_ids([u, 7]) == [5, 7]


def test_coords_only_native_types():
    # coords accepts only native coordinate objects (Point/Unit/Player), not tuples / foreigns
    assert coords(Unit(_unit_raw())) == (100.0, 200.0)
    assert coords(Point(1, 2)) == (1.0, 2.0)
    assert coords(Player(_player_raw(), World())) == (100.0, 200.0)
    with pytest.raises(TypeError):
        coords((3, 4))                       # raw tuple rejected

    class Fake:                              # arbitrary object with x/y is NOT accepted
        x = 1
        y = 2
    with pytest.raises(TypeError):
        coords(Fake())
