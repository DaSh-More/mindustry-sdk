#!/usr/bin/env python3
"""
Генерирует версионную таблицу протокола `versions/build_<N>.py` из сгенерированного
игрой кода (Call.java + gen/*.java) конкретной версии.

Запуск:
    python gen_version.py <gen_dir> <build_number> [out_path]

где <gen_dir> = .../core/build/generated/source/kapt/main/mindustry/gen
Обычно вызывается из tools/build_version.sh.
"""
import os
import re
import sys

PRIMS = {"f", "bool", "s", "i", "l", "d", "b"}

re_reg = re.compile(r"registerPacket\(mindustry\.gen\.(\w+)::new\)")
re_id = re.compile(r"idMap\[(\d+)\]\s*=\s*mindustry\.gen\.(\w+)::new")
re_extends = re.compile(r"\bclass\s+\w+\s+extends\s+(\w+)")
re_prim = re.compile(r"^\s*write\.(\w+)\(this\.(\w+)")
re_typeio = re.compile(r"mindustry\.io\.TypeIO\.(\w+)\(write,\s*this\.(\w+)")
re_count = re.compile(r"^\s*write\.i\(this\.(\w+)\.size\)")
re_loop_call = re.compile(r"mindustry\.io\.TypeIO\.(\w+)\(write,\s*this\.\w+\.get\(")

BASE = 6  # ручные пакеты 0..5


# ---------- packet ids ----------
def method_name(cls: str) -> str:
    m = re.match(r"(\w+?)CallPacket(\d*)$", cls)
    if not m:
        return cls
    base = m.group(1)
    base = base[0].lower() + base[1:]
    return base if not m.group(2) else f"{base}#{m.group(2)}"


def packet_ids(gen: str) -> dict:
    classes = []
    with open(os.path.join(gen, "Call.java")) as f:
        for line in f:
            m = re_reg.search(line)
            if m:
                classes.append(m.group(1))
    return {method_name(c): BASE + i for i, c in enumerate(classes)}


# ---------- entity spec ----------
def class_map(gen: str) -> dict:
    out = {}
    with open(os.path.join(gen, "EntityMapping.java")) as f:
        for line in f:
            m = re_id.search(line)
            if m:
                out[int(m.group(1))] = m.group(2)
    return out


def write_sync_body(gen: str, cls: str, seen=None):
    seen = seen or set()
    if cls in seen:
        return None
    seen.add(cls)
    path = os.path.join(gen, cls + ".java")
    if not os.path.exists(path):
        return None
    lines, grab, parent = [], False, None
    with open(path) as f:
        for line in f:
            if parent is None:
                me = re_extends.search(line)
                if me:
                    parent = me.group(1)
            if "public void writeSync(Writes" in line:
                grab = True
                continue
            if grab:
                if re.match(r"^\s{2}\}", line):
                    break
                lines.append(line.rstrip("\n"))
    if grab:
        return lines
    return write_sync_body(gen, parent, seen) if parent else None


def parse_body(lines):
    spec, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        mc = re_count.match(line)
        if mc and i + 2 < n:
            ml = re_loop_call.search(lines[i + 2])
            if ml:
                spec.append((mc.group(1), "list", ml.group(1)))
                i += 4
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


def entity_spec(gen: str) -> dict:
    out = {}
    for cid, cls in class_map(gen).items():
        body = write_sync_body(gen, cls)
        if not body:
            continue
        spec = parse_body(body)
        if spec:
            out[cid] = (cls, spec)
    return out


def main() -> None:
    gen = sys.argv[1]
    build = int(sys.argv[2])
    out = sys.argv[3] if len(sys.argv) > 3 else \
        os.path.join(os.path.dirname(__file__), "..", "versions", f"build_{build}.py")

    pids = packet_ids(gen)
    spec = entity_spec(gen)

    with open(out, "w") as f:
        f.write(f'"""Авто-сгенерировано gen_version.py для Mindustry build {build}. '
                f'Не редактировать вручную."""\n')
        f.write(f"BUILD = {build}\n\n")
        f.write("PACKET_IDS = {\n")
        for name, pid in pids.items():
            f.write(f"    {name!r}: {pid},\n")
        f.write("}\n\n")
        f.write("ENTITY_SPEC = {\n")
        for cid in sorted(spec):
            cls, fields = spec[cid]
            f.write(f"    {cid}: ({cls!r}, [\n")
            for field, kind, arg in fields:
                f.write(f"        ({field!r}, {kind!r}, {arg!r}),\n")
            f.write("    ]),\n")
        f.write("}\n")

    print(f"build_{build}.py: {len(pids)} пакетов, {len(spec)} типов сущностей -> {out}")


if __name__ == "__main__":
    main()
