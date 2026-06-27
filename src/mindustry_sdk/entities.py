"""
Разбор entity-снапшота по авто-сгенерированной спеке (_entity_spec.py) + typeio.

entitySnapshot.payload = [ s amount ][ s datalen ][ data ]
data = amount × [ i id ][ b classId ][ writeSync-поля по SPEC ]

Чтобы блоб не «съезжал», каждая сущность парсится ПОЛНОСТЬЮ. Неизвестный classId или
непортированный формат (payload/dynamic-status) -> typeio.Unsupported (снапшот пропускается).
"""
from __future__ import annotations

from .io import Reader
from . import typeio
from . import registry


def read_entity_body(class_id: int, r: Reader) -> dict:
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
    """Возвращает (список сущностей, остаток байт). Остаток != 0 => рассинхрон/непокрытый тип."""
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


# ---------- удобные представления ----------
UNIT_CLASSES = {0, 2, 3, 4, 5, 16, 17, 18, 19, 20, 21, 23, 24, 26, 29, 30, 31, 32, 33, 36, 39, 43, 45, 46}
CLASS_PLAYER = 12


def is_unit(ent: dict) -> bool:
    return "x" in ent and "team" in ent and ent.get("_class_id") != CLASS_PLAYER and "health" in ent
