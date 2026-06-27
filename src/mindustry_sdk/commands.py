"""
Builders for outgoing commands (RTS orders, unit control, building, chat).

Each function returns a ready NetSerializer payload (see :func:`protocol.build_game_payload`)
for the active version's packet id. The leading ``Player`` argument of the in-game ``@Remote``
methods is not serialized by clients. These are the low-level building blocks behind the
``MindustryClient`` control methods; you normally call those instead.
"""
from __future__ import annotations

from typing import Any

from . import protocol as proto
from . import registry
from . import typeio
from .io import Writer


def _payload(name: str, body: bytes) -> bytes:
    """Wrap ``body`` as the game payload for packet ``name`` in the active version table."""
    return proto.build_game_payload(registry.active.packet_ids[name], body)


def command_units(unit_ids: list[int], pos: tuple[float, float] | None = None,
                  unit_target: int | None = None, build_target: int | None = None,
                  queue: bool = False, final: bool = True) -> bytes:
    """RTS order: move the given units to ``pos`` and/or attack a unit/building target."""
    w = Writer()
    typeio.write_ints(w, unit_ids)
    typeio.write_building(w, build_target)
    typeio.write_unit(w, unit_target)
    typeio.write_vec2(w, pos)
    w.bool(queue)
    w.bool(final)
    return _payload("commandUnits", w.bytes())


def set_unit_command(unit_ids: list[int], command_id: int) -> bytes:
    """Set the AI command (by ``UnitCommand`` id) for the given units."""
    w = Writer()
    typeio.write_ints(w, unit_ids)
    typeio.write_command(w, command_id)
    return _payload("setUnitCommand", w.bytes())


def set_unit_stance(unit_ids: list[int], stance_id: int, enable: bool = True) -> bytes:
    """Enable/disable a stance (by ``UnitStance`` id) for the given units."""
    w = Writer()
    typeio.write_ints(w, unit_ids)
    typeio.write_stance(w, stance_id)
    w.bool(enable)
    return _payload("setUnitStance", w.bytes())


def unit_control(unit_id: int | None) -> bytes:
    """Possess a unit by id (``None`` releases control)."""
    w = Writer()
    typeio.write_unit(w, unit_id)
    return _payload("unitControl", w.bytes())


def unit_clear() -> bytes:
    """Respawn / leave the current unit."""
    return _payload("unitClear", b"")


def tile_config(build_pos: int, value: Any) -> bytes:
    """Configure a building at packed tile ``build_pos`` with ``value`` (type depends on block)."""
    w = Writer()
    typeio.write_building(w, build_pos)
    typeio.write_object(w, value)
    return _payload("tileConfig", w.bytes())


def rotate_block(build_pos: int, clockwise: bool) -> bytes:
    """Rotate the building at packed tile ``build_pos`` (clockwise/counter-clockwise)."""
    w = Writer()
    typeio.write_building(w, build_pos)
    w.bool(clockwise)
    return _payload("rotateBlock", w.bytes())


def request_item(build_pos: int, item_id: int, amount: int) -> bytes:
    """Take ``amount`` of item ``item_id`` from the building at packed tile ``build_pos``."""
    w = Writer()
    typeio.write_building(w, build_pos)
    typeio.write_item(w, item_id)
    w.i(amount)
    return _payload("requestItem", w.bytes())


def send_chat(message: str) -> bytes:
    """Build a chat message packet."""
    w = Writer()
    w.opt_str(message)   # TypeIO.writeString
    return _payload("sendChatMessage", w.bytes())
