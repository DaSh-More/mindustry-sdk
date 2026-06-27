#!/usr/bin/env python3
"""
Build a protocol table (``versions/build_<N>.py``) from a packet map dumped off a LIVE server.

This is the most reliable way to add support for a build, because the server's reported build
number does not always uniquely identify its packet set. Run this JS in the host console
(the in-game console evaluates JavaScript) to dump the live ``id=ClassName`` map to a file:

    var N=Packages.mindustry.net.Net,s="";for(var i=0;i<250;i++){try{s+=i+"="+N.newPacket(i).getClass().getSimpleName()+"\\n"}catch(e){break}}Packages.arc.Core.files.absolute("/tmp/mind_packets.txt").writeString(s);"wrote "+s.length

Then:

    python -m mindustry_sdk.tools.dump_to_tables /tmp/mind_packets.txt <build> [out.py]

The PACKET_IDS table is taken verbatim from the dump. ENTITY_SPEC (entity sync layouts, used
for "vision") cannot be dumped from a running game — it is copied from an existing bundled
build if available, otherwise left empty (control still works; entity parsing may be partial).
"""
from __future__ import annotations

import os
import re
import sys

MANUAL = {"StreamBegin": "streamBegin", "StreamChunk": "streamChunk",
          "WorldStream": "worldStream", "ConnectPacket": "connectPacket",
          "AssetRequirementStream": "assetRequirementStream", "AssetStream": "assetStream"}


def method_name(cls: str) -> str:
    if cls in MANUAL:
        return MANUAL[cls]
    m = re.match(r"(\w+?)CallPacket(\d*)$", cls)
    if not m:
        return cls[0].lower() + cls[1:]
    base = m.group(1)
    base = base[0].lower() + base[1:]
    return base if not m.group(2) else f"{base}#{m.group(2)}"


def parse_dump(path: str) -> dict[str, int]:
    ids: dict[str, int] = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or "=" not in line:
                continue
            i, cls = line.split("=", 1)
            ids[method_name(cls.strip())] = int(i)
    return ids


def _existing_entity_spec(build: int) -> str:
    """Reuse ENTITY_SPEC from any bundled build (best-effort for vision)."""
    here = os.path.dirname(__file__)
    vdir = os.path.join(here, "..", "versions")
    try:
        files = sorted(f for f in os.listdir(vdir) if re.fullmatch(r"build_\d+\.py", f))
    except OSError:
        files = []
    for fname in files:
        text = open(os.path.join(vdir, fname)).read()
        m = re.search(r"ENTITY_SPEC = \{.*\n\}", text, re.S)
        if m:
            return m.group(0)
    return "ENTITY_SPEC = {}"


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    dump, build = sys.argv[1], int(sys.argv[2])
    out = sys.argv[3] if len(sys.argv) > 3 else \
        os.path.join(os.path.dirname(__file__), "..", "versions", f"build_{build}.py")

    ids = parse_dump(dump)
    spec = _existing_entity_spec(build)

    with open(out, "w") as f:
        f.write(f'"""Protocol table for Mindustry build {build} '
                f'(PACKET_IDS dumped from a live server). Auto-generated."""\n')
        f.write(f"BUILD = {build}\n\n")
        f.write("PACKET_IDS = {\n")
        for name, pid in sorted(ids.items(), key=lambda kv: kv[1]):
            f.write(f"    {name!r}: {pid},\n")
        f.write("}\n\n")
        f.write("# entity sync layouts (best-effort; cannot be dumped from a running game)\n")
        f.write(spec + "\n")

    print(f"build_{build}.py: {len(ids)} packets -> {out}")


if __name__ == "__main__":
    main()
