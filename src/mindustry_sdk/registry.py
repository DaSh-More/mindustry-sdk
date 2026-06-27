"""
Active protocol tables for the selected game version.

After detecting the server build the client calls use(build), which loads
versions/build_<N>.py and makes its tables active. The rest of the code reads them via
registry.active (the build is already selected by the time packets are handled).
"""
from __future__ import annotations

from . import versions

# manual packets (Net.java) — the same in every version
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
    """Make the tables for ``build`` active. Raises versions.UnsupportedBuild if none are bundled."""
    mod = versions.load(build)
    active.build = build
    active.packet_ids = mod.PACKET_IDS
    nbi = dict(MANUAL_NAMES)                               # fallback names for manual packets
    nbi.update({v: k for k, v in mod.PACKET_IDS.items()})  # the version table takes priority
    active.name_by_id = nbi
    active.spec = mod.ENTITY_SPEC
    return mod
