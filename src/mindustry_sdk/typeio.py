"""
Port of the TypeIO readers (core/src/mindustry/io/TypeIO.java) — just enough to
parse entity writeSync and consume the EXACT number of bytes (otherwise the snapshot blob
desyncs). We return convenient values where easy, and skip cleanly otherwise.

Limitations (rare, documented) cases:
- read_status: assumes a NON-dynamic effect (id+time). Dynamic effects (rare) break parsing.
- read_payload: the full payload format (unit.write/build.writeAll) is not ported -> Unsupported.
"""
from __future__ import annotations

from .io import Reader, Writer


class Unsupported(Exception):
    """An unported format was hit (e.g. payload) — the snapshot is skipped."""


# ---------- simple ----------
def read_tile(r: Reader) -> int:        # packed pos (int), null=-1
    return r.i()

def read_building(r: Reader) -> int:    # pos (int), null=-1
    return r.i()

def read_pos_entity(r: Reader) -> int:  # id (int), null=-1
    return r.i()

def read_vec2(r: Reader) -> tuple[float, float]:
    return r.f(), r.f()

def read_team(r: Reader) -> int:
    return r.ub()

def read_color(r: Reader) -> int:
    return r.i()

def read_item(r: Reader) -> int:        # content id (short), null=-1
    return r.s()

def read_command(r: Reader) -> int:     # UnitCommand id, 255=null
    return r.ub()

def read_stance(r: Reader) -> int:
    return r.ub()

def read_string(r: Reader) -> str | None:  # TypeIO.writeString (nullable)
    return r.opt_str()


def read_unit(r: Reader) -> tuple[int, int]:
    """writeUnit: b(type) + i(id). type: 0=null,1=block,2=unit."""
    t = r.ub()
    uid = r.i()
    return t, uid


# ---------- composite ----------
def read_mounts(r: Reader) -> list[dict]:
    """b(len) + len×(b state + f aimX + f aimY)."""
    n = r.ub()
    out = []
    for _ in range(n):
        state = r.ub()
        ax, ay = r.f(), r.f()
        out.append({"shoot": bool(state & 1), "rotate": bool(state & 2), "aimX": ax, "aimY": ay})
    return out


def read_abilities(r: Reader) -> list[float]:
    """b(len) + len×f(data)."""
    n = r.ub()
    return [r.f() for _ in range(n)]


def read_status(r: Reader) -> dict:
    """s(id) + f(time). NOTE: dynamic effects are not supported (see module docstring)."""
    sid = r.s()
    time = r.f()
    return {"id": sid, "time": time}


def read_items(r: Reader) -> dict:
    """writeItem(s) + i(amount)."""
    item = r.s()
    amount = r.i()
    return {"item": item, "amount": amount}


def read_plans_queue_net(r: Reader):
    """i(count); -1 => None; otherwise count plans."""
    count = r.i()
    if count == -1:
        return None
    return [read_plan(r) for _ in range(count)]


def read_plan(r: Reader) -> dict:
    """b(type) + i(pos); if not breaking: s(block)+b(rot)+b(hasConfig)+object(config)."""
    breaking = r.b()
    pos = r.i()
    if breaking == 1:
        return {"breaking": True, "pos": pos}
    block = r.s()
    rotation = r.b()
    has_config = r.b()
    config = read_object(r)
    return {"breaking": False, "pos": pos, "block": block, "rotation": rotation, "config": config}


def read_payload(r: Reader):
    raise Unsupported("payload serialization not ported")


# ---------- controller ----------
def read_controller(r: Reader) -> dict:
    """writeController (TypeIO.java:662). Consumes the exact number of bytes per controller type."""
    t = r.ub()
    if t == 0:                      # Player
        return {"type": "player", "player_id": r.i()}
    if t == 1:                      # formation (ignored)
        r.i(); return {"type": "formation"}
    if t == 3:                      # LogicAI
        return {"type": "logic", "controller_pos": r.i()}
    if t in (4, 6, 7, 8, 9):        # CommandAI
        has_attack = r.bool()
        has_pos = r.bool()
        target_pos = None
        if has_pos:
            target_pos = (r.f(), r.f())
        attack = None
        if has_attack:
            etype = r.ub()
            attack = ("building" if etype == 1 else "unit", r.i())
        if t in (6, 7, 8, 9):
            r.b()                   # command id
        if t in (7, 8, 9):
            qn = r.ub()
            for _ in range(qn):
                ctype = r.b()
                if ctype == 0: r.i()
                elif ctype == 1: r.i()
                elif ctype == 2: r.f(); r.f()
        if t == 8:
            r.ub()                  # one stance
        elif t == 9:
            for _ in range(r.ub()):
                r.ub()              # stances
        return {"type": "command", "target_pos": target_pos, "attack": attack}
    if t == 5:                      # AssemblerAI
        return {"type": "assembler"}
    return {"type": "ai"}           # 2 and others — no data


# ---------- object (plan config, etc.) ----------
def read_object(r: Reader):
    """TypeIO.writeObject (TypeIO.java:42). Type discriminator + data."""
    t = r.b()
    if t == 0: return None
    if t == 1: return r.i()
    if t == 2: return r.l()
    if t == 3: return r.f()
    if t == 4:                                  # String (nullable)
        return r.str() if r.b() != 0 else None
    if t == 5: r.b(); return r.s()              # Content: type + id
    if t == 6: return [r.i() for _ in range(r.s())]          # IntSeq
    if t == 7: return (r.i(), r.i())            # Point2
    if t == 8: return [r.i() for _ in range(r.ub())]         # Point2[]
    if t == 9: r.b(); return r.s()              # TechNode
    if t == 10: return r.bool()
    if t == 11: return r.d()
    if t == 12: return r.i()                    # Building pos
    if t == 13: return r.s()                    # LAccess
    if t == 14: return r.raw(r.i())             # byte[]
    if t == 16: return [r.bool() for _ in range(r.i())]      # boolean[]
    if t == 17: return r.i()                    # Unit id
    if t == 18: return [(r.f(), r.f()) for _ in range(r.s())]  # Vec2[]
    if t == 19: return (r.f(), r.f())           # Vec2
    if t == 20: return r.ub()                   # Team
    if t == 21: return [r.i() for _ in range(r.s())]         # int[] (writeInts)
    if t == 22: return [read_object(r) for _ in range(r.i())]  # Object[]
    if t == 23: return r.s()                    # UnitCommand id
    raise Unsupported(f"unknown object discriminator {t}")


# ---------- WRITERS (for outgoing commands) ----------
def write_ints(w: Writer, ints: list[int]) -> None:      # writeInts: s(len)+ints
    w.s(len(ints))
    for v in ints:
        w.i(v)

def write_building(w: Writer, pos: int | None) -> None:  # i(pos), null=-1
    w.i(-1 if pos is None else pos)

def write_unit(w: Writer, unit_id: int | None) -> None:  # b(type)+i(id); null=0+0, unit=2+id
    if unit_id is None:
        w.b(0); w.i(0)
    else:
        w.b(2); w.i(unit_id)

def write_vec2(w: Writer, vec: tuple[float, float] | None) -> None:
    x, y = (0.0, 0.0) if vec is None else vec
    w.f(x); w.f(y)

def write_command(w: Writer, command_id: int | None) -> None:  # b, 255=null
    w.b(255 if command_id is None else command_id)

def write_stance(w: Writer, stance_id: int | None) -> None:
    w.b(255 if stance_id is None else stance_id)

def write_item(w: Writer, item_id: int | None) -> None:  # s, -1=null
    w.s(-1 if item_id is None else item_id)

def write_object(w: Writer, value) -> None:
    """TypeIO.writeObject — common config types supported (None/int/bool/float/str)."""
    if value is None:
        w.b(0)
    elif isinstance(value, bool):
        w.b(10); w.bool(value)
    elif isinstance(value, int):
        w.b(1); w.i(value)
    elif isinstance(value, float):
        w.b(3); w.f(value)
    elif isinstance(value, str):
        w.b(4); w.opt_str(value)
    else:
        raise Unsupported(f"write_object: type {type(value)} is not supported")


# Map of TypeIO.writeX names -> our reader (used by the entity codegen)
READERS = {
    "writeTile": read_tile, "writeBuilding": read_building, "writePosEntity": read_pos_entity,
    "writeVec2": read_vec2, "writeTeam": read_team, "writeColor": read_color,
    "writeUnit": read_unit, "writeString": read_string, "writeMounts": read_mounts,
    "writeAbilities": read_abilities, "writeStatus": read_status, "writeItems": read_items,
    "writePlansQueueNet": read_plans_queue_net, "writeController": read_controller,
    "writePayload": read_payload, "writeCommand": read_command, "writeStance": read_stance,
}
