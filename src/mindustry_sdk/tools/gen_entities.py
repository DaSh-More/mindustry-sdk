#!/usr/bin/env python3
"""
Кодоген парсеров сущностей: из gen/*.java (writeSync) + EntityMapping.java -> _entity_spec.py.

Спека: SPEC = { classId: (className, [ (field, kind, arg), ... ]) }
  kind 'prim'   arg in {f,bool,s,i,l,d,b}        -> r.<arg>()
  kind 'typeio' arg = имя TypeIO.writeX          -> typeio.READERS[arg](r)
  kind 'list'   arg = имя TypeIO.writeX элемента -> i(count) + count×reader

ID/поля зависят от версии игры -> перезапускать при обновлении.
Запуск: python gen_entities.py <gen_dir> > ../_entity_spec.py
"""
import os
import re
import sys

GEN = sys.argv[1] if len(sys.argv) > 1 else \
    "../../../core/build/generated/source/kapt/main/mindustry/gen"

PRIMS = {"f", "bool", "s", "i", "l", "d", "b"}

re_id = re.compile(r"idMap\[(\d+)\]\s*=\s*mindustry\.gen\.(\w+)::new")
re_prim = re.compile(r"^\s*write\.(\w+)\(this\.(\w+)")          # write.f(this.x...)  / тернарники тоже
re_typeio = re.compile(r"mindustry\.io\.TypeIO\.(\w+)\(write,\s*this\.(\w+)")
re_count = re.compile(r"^\s*write\.i\(this\.(\w+)\.size\)")
re_loop_call = re.compile(r"mindustry\.io\.TypeIO\.(\w+)\(write,\s*this\.\w+\.get\(")


def class_map() -> dict[int, str]:
    out = {}
    with open(os.path.join(GEN, "EntityMapping.java")) as f:
        for line in f:
            m = re_id.search(line)
            if m:
                out[int(m.group(1))] = m.group(2)
    return out


re_extends = re.compile(r"\bclass\s+\w+\s+extends\s+(\w+)")


def write_sync_body(cls: str, _seen=None) -> list[str] | None:
    """writeSync данного класса; если своего нет — следуем за extends (наследование)."""
    _seen = _seen or set()
    if cls in _seen:
        return None
    _seen.add(cls)
    path = os.path.join(GEN, cls + ".java")
    if not os.path.exists(path):
        return None
    lines, grab, parent = [], False, None
    with open(path) as f:
        for line in f:
            if parent is None:
                m = re_extends.search(line)
                if m:
                    parent = m.group(1)
            if "public void writeSync(Writes" in line:
                grab = True
                continue
            if grab:
                if re.match(r"^\s{2}\}", line):
                    break
                lines.append(line.rstrip("\n"))
    if grab:
        return lines
    return write_sync_body(parent, _seen) if parent else None


def parse_body(lines: list[str]) -> list[tuple]:
    spec, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        mc = re_count.match(line)
        if mc and i + 2 < n:
            # паттерн списка: write.i(this.X.size); for(...) { TypeIO.writeY(... .get(I)); }
            ml = re_loop_call.search(lines[i + 2])
            if ml:
                spec.append((mc.group(1), "list", ml.group(1)))
                i += 4  # count + for + body + }
                continue
        mt = re_typeio.search(line)
        if mt:
            spec.append((mt.group(2), "typeio", mt.group(1)))
            i += 1
            continue
        mp = re_prim.match(line)
        if mp and mp.group(1) in PRIMS:
            spec.append((mp.group(2), "prim", mp.group(1)))
            i += 1
            continue
        i += 1
    return spec


def main() -> None:
    classes = class_map()
    print('"""Авто-сгенерировано gen_entities.py из gen/*.java. Зависит от версии игры!"""')
    print("SPEC = {")
    for cid in sorted(classes):
        body = write_sync_body(classes[cid])
        if body is None:
            continue
        spec = parse_body(body)
        if not spec:
            continue
        print(f"    {cid}: ({classes[cid]!r}, [")
        for field, kind, arg in spec:
            print(f"        ({field!r}, {kind!r}, {arg!r}),")
        print("    ]),")
    print("}")


if __name__ == "__main__":
    main()
