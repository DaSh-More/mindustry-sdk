#!/usr/bin/env python3
"""Extract the packet id table from Mindustry's generated Call.java.

Usage: python gen_packet_ids.py <path to Call.java> > packet_ids.py

IMPORTANT: ids are assigned by POSITION among all registerPacket() calls (id = 6 + index),
including overload packets like ...CallPacket2/3 — otherwise all later ids shift.
ids are version-specific — regenerate for your server.
"""
import re
import sys

call = sys.argv[1] if len(sys.argv) > 1 else \
    "../../core/build/generated/source/kapt/main/mindustry/gen/Call.java"

BASE = 6  # manual packets 0..5 are registered first (Net.java)
classes: list[str] = []
with open(call) as f:
    for line in f:
        m = re.search(r"registerPacket\(mindustry\.gen\.(\w+)::new\)", line)
        if m:
            classes.append(m.group(1))


def method_name(cls: str) -> str:
    """class name -> method name. Overloads FooCallPacket2 -> foo#2."""
    m = re.match(r"(\w+?)CallPacket(\d*)$", cls)
    if not m:
        return cls
    base = m.group(1)
    base = base[0].lower() + base[1:]
    return base if not m.group(2) else f"{base}#{m.group(2)}"


print('"""Packet ids extracted from Call.java (id = 6 + position). Version-specific!"""')
print("# Manual (Net.java): 0=StreamBegin 1=StreamChunk 2=WorldStream")
print("#                    3=ConnectPacket 4=AssetRequirementStream 5=AssetStream")
print("PACKET_IDS = {")
for idx, cls in enumerate(classes):
    print(f"    {method_name(cls)!r}: {BASE + idx},")
print("}")
print()
print("NAME_BY_ID = {v: k for k, v in PACKET_IDS.items()}")
print("NAME_BY_ID.update({0: 'streamBegin', 1: 'streamChunk', 2: 'worldStream',")
print("                   3: 'connectPacket', 4: 'assetRequirementStream', 5: 'assetStream'})")
