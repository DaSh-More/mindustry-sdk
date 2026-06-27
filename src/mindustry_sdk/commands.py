"""
Сборка исходящих команд (RTS, управление юнитом, стройка, чат).

Все идут по TCP (reliable). На клиенте ведущий аргумент Player не сериализуется.
Возвращают готовый NetSerializer-payload (build_game_payload). См. *CallPacket.write в gen/.
"""
from __future__ import annotations

from .io import Writer
from . import typeio
from . import protocol as proto
from . import registry


def _payload(name: str, body: bytes) -> bytes:
    return proto.build_game_payload(registry.active.packet_ids[name], body)


def command_units(unit_ids: list[int], pos=None, unit_target: int | None = None,
                  build_target: int | None = None, queue: bool = False,
                  final: bool = True) -> bytes:
    """RTS-приказ юнитам: двигаться к pos и/или атаковать unit/build target."""
    w = Writer()
    typeio.write_ints(w, unit_ids)
    typeio.write_building(w, build_target)
    typeio.write_unit(w, unit_target)
    typeio.write_vec2(w, pos)
    w.bool(queue)
    w.bool(final)
    return _payload("commandUnits", w.bytes())


def set_unit_command(unit_ids: list[int], command_id: int) -> bytes:
    w = Writer()
    typeio.write_ints(w, unit_ids)
    typeio.write_command(w, command_id)
    return _payload("setUnitCommand", w.bytes())


def set_unit_stance(unit_ids: list[int], stance_id: int, enable: bool = True) -> bytes:
    w = Writer()
    typeio.write_ints(w, unit_ids)
    typeio.write_stance(w, stance_id)
    w.bool(enable)
    return _payload("setUnitStance", w.bytes())


def unit_control(unit_id: int | None) -> bytes:
    """Вселиться в юнита (None = очистить)."""
    w = Writer()
    typeio.write_unit(w, unit_id)
    return _payload("unitControl", w.bytes())


def unit_clear() -> bytes:
    """Респавн/выход из юнита."""
    return _payload("unitClear", b"")


def tile_config(build_pos: int, value) -> bytes:
    w = Writer()
    typeio.write_building(w, build_pos)
    typeio.write_object(w, value)
    return _payload("tileConfig", w.bytes())


def rotate_block(build_pos: int, clockwise: bool) -> bytes:
    w = Writer()
    typeio.write_building(w, build_pos)
    w.bool(clockwise)
    return _payload("rotateBlock", w.bytes())


def request_item(build_pos: int, item_id: int, amount: int) -> bytes:
    w = Writer()
    typeio.write_building(w, build_pos)
    typeio.write_item(w, item_id)
    w.i(amount)
    return _payload("requestItem", w.bytes())


def send_chat(message: str) -> bytes:
    w = Writer()
    w.opt_str(message)   # TypeIO.writeString
    return _payload("sendChatMessage", w.bytes())
