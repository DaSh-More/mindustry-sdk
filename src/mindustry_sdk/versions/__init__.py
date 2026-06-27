"""
Registry of per-version protocol tables.

Each supported game build is a module ``build_<N>.py`` exposing:

    BUILD = <N>
    PACKET_IDS  = { "methodName": id, ... }        # packet id table for that build
    ENTITY_SPEC = { classId: (className, [(field, kind, arg), ...]) }  # entity sync layout

These tables are version-specific: the set of ``@Remote`` methods and the entity
``writeSync`` field layouts change between Mindustry builds, so packet ids shift.

IMPORTANT: the build number reported by a server (via the UDP ping) does NOT always
uniquely identify the wire protocol — two servers reporting the same build may register a
different set of packets (e.g. a Steam release vs a source tag). When in doubt, regenerate
the table directly from the target server (see ``mindustry_sdk.tools.dump_to_tables`` and
the README section "Versioning").
"""
from __future__ import annotations

import importlib
import pkgutil
import re


class UnsupportedBuild(Exception):
    """Raised when no protocol table is bundled for a server's build number."""

    def __init__(self, build: int, supported: list[int]):
        self.build = build
        self.supported = supported
        super().__init__(
            f"No protocol tables bundled for Mindustry build {build}.\n"
            f"  Supported builds: {supported or '(none)'}\n"
            f"  Why: packet ids / entity layouts are version-specific and must be generated\n"
            f"       per build.\n"
            f"  Fix (pick one):\n"
            f"    1) Dump the server's live packet table (needs host console access):\n"
            f"       see README -> Versioning -> 'Generate a table from a live server'.\n"
            f"    2) Generate from the matching source tag:\n"
            f"       python -m mindustry_sdk.tools.gen_version <gen_dir> {build}\n"
            f"    3) Force a known-compatible table explicitly:\n"
            f"       MindustryClient(..., build=<supported_build>)\n"
        )


def available() -> list[int]:
    """Build numbers that have bundled protocol tables."""
    out = []
    for mod in pkgutil.iter_modules(__path__):
        m = re.fullmatch(r"build_(\d+)", mod.name)
        if m:
            out.append(int(m.group(1)))
    return sorted(out)


def load(build: int):
    """Import the protocol table module for ``build`` or raise :class:`UnsupportedBuild`."""
    if build not in available():
        raise UnsupportedBuild(build, available())
    return importlib.import_module(f"{__name__}.build_{build}")
