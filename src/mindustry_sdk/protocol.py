"""
Слой сериализации пакетов Mindustry (поверх транспорта ArcNet).

Формат полезной нагрузки NetSerializer:
    [ id:1 ][ payloadLen:2 BE ][ compression:1 ][ payload ]   (раздел 2.2 README)
или служебное (framework):
    [ 0xFE ][ type:1 ][ поля... ]                              (раздел 3.2 README)

Транспорт (раздел 3.1):
    TCP: [ len:2 BE ][ <NetSerializer payload> ]
    UDP: [ <NetSerializer payload> ]   (без префикса длины)

При ОТПРАВКЕ мы всегда ставим compression=0 (сырьё) — сервер это поддерживает,
поэтому LZ4-компрессор на стороне клиента не нужен. LZ4 нужен только для ПРИЁМА.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

try:
    import lz4.block as _lz4
except ImportError:  # распаковка понадобится только для пакетов >= 36 байт
    _lz4 = None

FRAMEWORK = 0xFE  # -2

# Служебные (framework) сообщения ArcNet, раздел 3.2
FW_PING = 0
FW_DISCOVER = 1
FW_KEEPALIVE = 2
FW_REGISTER_UDP = 3
FW_REGISTER_TCP = 4

# Ручные packet id (раздел 2.2). Генерируемые (6+) — в packet_ids.py.
ID_STREAM_BEGIN = 0
ID_STREAM_CHUNK = 1
ID_WORLD_STREAM = 2
ID_CONNECT_PACKET = 3
ID_ASSET_REQ_STREAM = 4
ID_ASSET_STREAM = 5


# ---------- parsing incoming ----------

@dataclass
class Framework:
    """A low-level ArcNet framework message (Register/KeepAlive/Ping/DiscoverHost)."""
    type: int
    connection_id: int | None = None
    ping_id: int | None = None
    is_reply: bool | None = None


@dataclass
class GamePacket:
    """A decoded game packet: numeric :attr:`packet_id` and decompressed :attr:`payload` bytes.

    This is what an ``@client.on("packet")`` handler receives (as the second argument).
    """
    packet_id: int
    payload: bytes  # already decompressed


def parse_object(obj: bytes) -> Framework | GamePacket:
    """Parse one NetSerializer object (without the transport length prefix).

    :returns: a :class:`Framework` for framework messages, else a :class:`GamePacket`.
    """
    if not obj:
        raise ValueError("empty object")
    first = obj[0]
    if first == FRAMEWORK:
        return _parse_framework(obj)

    packet_id = first
    payload_len = struct.unpack_from(">H", obj, 1)[0]
    compression = obj[3]
    body = obj[4:]
    if compression == 0:
        payload = body[:payload_len]
    elif compression == 1:
        if _lz4 is None:
            raise RuntimeError("LZ4 required to decompress packet but 'lz4' not installed")
        payload = _lz4.decompress(body, uncompressed_size=payload_len)
    else:
        raise ValueError(f"unknown compression flag {compression}")
    return GamePacket(packet_id, payload)


def _parse_framework(obj: bytes) -> Framework:
    t = obj[1]
    if t in (FW_REGISTER_TCP, FW_REGISTER_UDP):
        cid = struct.unpack_from(">i", obj, 2)[0] if len(obj) >= 6 else None
        return Framework(t, connection_id=cid)
    if t == FW_PING:
        return Framework(t, ping_id=struct.unpack_from(">i", obj, 2)[0], is_reply=bool(obj[6]))
    return Framework(t)  # KEEPALIVE / DISCOVER — без полей


# ---------- building outgoing ----------

def build_game_payload(packet_id: int, body: bytes) -> bytes:
    """Build an uncompressed NetSerializer payload: ``[id][len:2 BE][0][body]``."""
    return bytes([packet_id]) + struct.pack(">H", len(body)) + b"\x00" + body


def framework_register_udp(connection_id: int) -> bytes:
    """RegisterUDP framework message (associates our UDP socket with the TCP connection)."""
    return bytes([FRAMEWORK, FW_REGISTER_UDP]) + struct.pack(">i", connection_id)


def framework_keepalive() -> bytes:
    """KeepAlive framework message (sent on idle TCP to avoid the server timeout)."""
    return bytes([FRAMEWORK, FW_KEEPALIVE])


def framework_ping(ping_id: int, is_reply: bool) -> bytes:
    """Ping framework message (``is_reply=True`` to answer a server ping)."""
    return bytes([FRAMEWORK, FW_PING]) + struct.pack(">i", ping_id) + bytes([1 if is_reply else 0])


def tcp_frame(obj: bytes) -> bytes:
    """Wrap an object in a transport TCP frame: 2-byte big-endian length prefix + object."""
    return struct.pack(">H", len(obj)) + obj
