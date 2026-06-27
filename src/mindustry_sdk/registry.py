"""
Активные таблицы протокола для выбранной версии игры.

Клиент после определения build сервера вызывает use(build) — это подгружает
versions/build_<N>.py и делает его таблицы активными. Остальной код читает их через
registry.active (на момент обработки пакетов build уже выбран).
"""
from __future__ import annotations

from . import versions

# ручные пакеты (Net.java) — одинаковы во всех версиях
MANUAL_NAMES = {
    0: "streamBegin", 1: "streamChunk", 2: "worldStream",
    3: "connectPacket", 4: "assetRequirementStream", 5: "assetStream",
}


class _Active:
    def __init__(self) -> None:
        self.build: int | None = None
        self.packet_ids: dict[str, int] = {}
        self.name_by_id: dict[int, str] = {}
        self.spec: dict = {}


active = _Active()


def use(build: int):
    """Сделать таблицы build активными. Бросает versions.UnsupportedBuild, если нет таблиц."""
    mod = versions.load(build)
    active.build = build
    active.packet_ids = mod.PACKET_IDS
    nbi = dict(MANUAL_NAMES)                               # запасные имена ручных пакетов
    nbi.update({v: k for k, v in mod.PACKET_IDS.items()})  # таблица версии имеет приоритет
    active.name_by_id = nbi
    active.spec = mod.ENTITY_SPEC
    return mod
