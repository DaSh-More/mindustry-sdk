"""Offline tests: serialization, framing, versioning. No server required."""
import struct

import lz4.block

from mindustry_sdk import io, protocol as proto, registry, versions
from mindustry_sdk.io import Reader, Writer


def test_mutf8_roundtrip():
    for s in ["PyBot", "Привет", "ab\x00c", "🤖x", ""]:
        assert io.decode_mutf8(io.encode_mutf8(s)) == s


def test_writer_str_format():
    # Writes.str = u16 big-endian length + modified UTF-8
    assert Writer().str("Hi").bytes() == struct.pack(">H", 2) + b"Hi"


def test_primitives_big_endian():
    b = Writer().i(0x01020304).s(-1).l(1).f(1.5).bool(True).bytes()
    r = Reader(b)
    assert r.i() == 0x01020304
    assert r.s() == -1
    assert r.l() == 1
    assert r.f() == 1.5
    assert r.bool() is True


def test_game_frame_roundtrip_uncompressed():
    body = Writer().i(42).f(1.5).bytes()
    payload = proto.build_game_payload(28, body)
    assert payload[0] == 28 and payload[3] == 0          # id, compression flag
    g = proto.parse_object(payload)
    assert isinstance(g, proto.GamePacket)
    assert g.packet_id == 28 and g.payload == body


def test_framework_register_tcp_parse():
    fw = proto.parse_object(bytes([proto.FRAMEWORK, proto.FW_REGISTER_TCP]) + struct.pack(">i", 12345))
    assert fw.type == proto.FW_REGISTER_TCP and fw.connection_id == 12345


def test_lz4_decompress_path():
    raw = b"x" * 200
    comp = lz4.block.compress(raw, store_size=False)
    obj = bytes([99]) + struct.pack(">H", len(raw)) + b"\x01" + comp   # compression flag = 1
    g = proto.parse_object(obj)
    assert g.payload == raw


def test_tcp_frame_prefix():
    obj = b"\x21\x00\x00\x00"
    assert proto.tcp_frame(obj) == struct.pack(">H", len(obj)) + obj


def test_versions_registry():
    builds = versions.available()
    assert 158 in builds
    mod = registry.use(158)
    assert mod.BUILD == 158
    assert registry.active.packet_ids["connectConfirm"] == 31    # build 158 (from live dump)
    assert registry.active.packet_ids["clientSnapshot"] == 26
    # name_by_id is the inverse, manual packets included
    assert registry.active.name_by_id[0] == "streamBegin"


def test_unsupported_build_raises():
    try:
        versions.load(999999)
        assert False, "expected UnsupportedBuild"
    except versions.UnsupportedBuild as e:
        assert e.build == 999999
        assert "Supported builds" in str(e)
