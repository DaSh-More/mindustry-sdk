"""
Parse an ``entitySnapshot`` using the active version's entity spec (``ENTITY_SPEC``) + typeio.

entitySnapshot payload = ``[ s amount ][ s datalen ][ data ]``;
data = ``amount × [ i id ][ b classId ][ writeSync fields per spec ]``.

Every entity must be parsed in full so the blob stays aligned; an unknown classId or an
unported format (payload / dynamic status) raises ``typeio.Unsupported`` and the snapshot is
skipped by the caller.
"""
from __future__ import annotations

from . import registry
from . import typeio
from .io import Reader


def read_entity_body(class_id: int, r: Reader) -> dict:
    """Read one entity's ``writeSync`` fields (per the active spec) into a dict.

    :raises typeio.Unsupported: if ``class_id`` has no spec in the active version table.
    """
    entry = registry.active.spec.get(class_id)
    if entry is None:
        raise typeio.Unsupported(f"no spec for classId {class_id}")
    name, fields = entry
    obj: dict = {"_class": name, "_class_id": class_id}
    for field, kind, arg in fields:
        if kind == "prim":
            obj[field] = getattr(r, arg)()
        elif kind == "typeio":
            obj[field] = typeio.READERS[arg](r)
        elif kind == "list":
            count = r.i()
            reader = typeio.READERS[arg]
            obj[field] = [reader(r) for _ in range(count)]
    return obj


def parse_entity_snapshot(payload: bytes) -> tuple[list[dict], int]:
    """Parse an ``entitySnapshot`` payload into a list of entity dicts.

    :returns: ``(entities, leftover_bytes)``. ``leftover_bytes != 0`` means the blob desynced
        (an entity type's layout didn't match) — treat the result as unreliable.
    """
    pr = Reader(payload)
    amount = pr.s()
    data = pr.raw(pr.us())
    r = Reader(data)
    out: list[dict] = []
    for _ in range(amount):
        ent_id = r.i()
        class_id = r.ub()
        body = read_entity_body(class_id, r)
        body["id"] = ent_id
        out.append(body)
    return out, r.remaining()


# ---------- convenience ----------
UNIT_CLASSES = {0, 2, 3, 4, 5, 16, 17, 18, 19, 20, 21, 23, 24, 26, 29, 30, 31, 32, 33, 36, 39, 43, 45, 46}
CLASS_PLAYER = 12


def is_unit(ent: dict) -> bool:
    """True if ``ent`` looks like a (non-player) unit: has position, team and health."""
    return "x" in ent and "team" in ent and ent.get("_class_id") != CLASS_PLAYER and "health" in ent
