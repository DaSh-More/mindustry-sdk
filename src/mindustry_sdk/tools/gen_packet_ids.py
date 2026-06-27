#!/usr/bin/env python3
"""Извлекает таблицу packet id из сгенерированного Mindustry Call.java.

Запуск: python gen_packet_ids.py <путь к Call.java> > packet_ids.py

ВАЖНО: id назначается по ПОЗИЦИИ среди всех вызовов registerPacket() (id = 6 + индекс),
включая пакеты-перегрузки вида ...CallPacket2/3 — иначе все последующие id съезжают.
ID зависят от версии игры — перегенерируй для своего сервера.
"""
import re
import sys

call = sys.argv[1] if len(sys.argv) > 1 else \
    "../../core/build/generated/source/kapt/main/mindustry/gen/Call.java"

BASE = 6  # ручные пакеты 0..5 регистрируются раньше (Net.java)
classes: list[str] = []
with open(call) as f:
    for line in f:
        m = re.search(r"registerPacket\(mindustry\.gen\.(\w+)::new\)", line)
        if m:
            classes.append(m.group(1))


def method_name(cls: str) -> str:
    """class name -> method name. Перегрузки FooCallPacket2 -> foo#2."""
    m = re.match(r"(\w+?)CallPacket(\d*)$", cls)
    if not m:
        return cls
    base = m.group(1)
    base = base[0].lower() + base[1:]
    return base if not m.group(2) else f"{base}#{m.group(2)}"


print('"""Packet id, извлечённые из Call.java (id = 6 + позиция). Зависят от версии игры!"""')
print("# Ручные (Net.java): 0=StreamBegin 1=StreamChunk 2=WorldStream")
print("#                    3=ConnectPacket 4=AssetRequirementStream 5=AssetStream")
print("PACKET_IDS = {")
for idx, cls in enumerate(classes):
    print(f"    {method_name(cls)!r}: {BASE + idx},")
print("}")
print()
print("NAME_BY_ID = {v: k for k, v in PACKET_IDS.items()}")
print("NAME_BY_ID.update({0: 'streamBegin', 1: 'streamChunk', 2: 'worldStream',")
print("                   3: 'connectPacket', 4: 'assetRequirementStream', 5: 'assetStream'})")
