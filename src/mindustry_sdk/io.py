"""
Low-level IO compatible with arc.util.io.Writes / Reads.

Everything is big-endian (Java ByteBuffer default). Strings use Java "modified UTF-8"
with a 2-byte unsigned length prefix (like DataOutputStream.writeUTF).
See the protocol notes (README -> Versioning).
"""
from __future__ import annotations

import struct


def encode_mutf8(s: str) -> bytes:
    """Java modified UTF-8 (over UTF-16 code units; surrogate pairs for chars > 0xFFFF)."""
    out = bytearray()
    for ch in s:
        code = ord(ch)
        if code > 0xFFFF:
            code -= 0x10000
            _emit_mutf8(out, 0xD800 + (code >> 10))
            _emit_mutf8(out, 0xDC00 + (code & 0x3FF))
        else:
            _emit_mutf8(out, code)
    return bytes(out)


def _emit_mutf8(out: bytearray, c: int) -> None:
    if 0x0001 <= c <= 0x007F:
        out.append(c)
    elif c == 0 or 0x0080 <= c <= 0x07FF:
        out.append(0xC0 | (c >> 6))
        out.append(0x80 | (c & 0x3F))
    else:
        out.append(0xE0 | (c >> 12))
        out.append(0x80 | ((c >> 6) & 0x3F))
        out.append(0x80 | (c & 0x3F))


def decode_mutf8(data: bytes) -> str:
    """Inverse of encode_mutf8. For non-ASCII it reassembles code units (joining surrogate pairs)."""
    units: list[int] = []
    i, n = 0, len(data)
    while i < n:
        b = data[i]
        if b < 0x80:
            units.append(b)
            i += 1
        elif b & 0xE0 == 0xC0:
            units.append(((b & 0x1F) << 6) | (data[i + 1] & 0x3F))
            i += 2
        else:
            units.append(((b & 0x0F) << 12) | ((data[i + 1] & 0x3F) << 6) | (data[i + 2] & 0x3F))
            i += 3
    # code units -> str (Python joins surrogate pairs via surrogatepass)
    return "".join(chr(u) for u in units).encode("utf-16", "surrogatepass").decode("utf-16", "surrogatepass") \
        if any(0xD800 <= u <= 0xDFFF for u in units) else "".join(chr(u) for u in units)


class Writer:
    """Big-endian byte writer mirroring arc ``Writes`` (chainable).

    Method names match the Arc/Mindustry API: ``b`` byte, ``s`` short, ``us`` unsigned short,
    ``i`` int, ``l`` long, ``f`` float, ``d`` double, ``bool``, ``str`` (modified UTF-8),
    ``raw`` (raw bytes, no length prefix). Each returns ``self`` for chaining; call
    :meth:`bytes` to get the result.
    """

    def __init__(self) -> None:
        self.buf = bytearray()

    def b(self, v: int) -> "Writer":          # byte (writes the low 8 bits)
        self.buf.append(v & 0xFF); return self

    def raw(self, data: bytes) -> "Writer":   # raw bytes, no length prefix (like Writes.b(byte[]))
        self.buf.extend(data); return self

    def bool(self, v: bool) -> "Writer":
        self.buf.append(1 if v else 0); return self

    def s(self, v: int) -> "Writer":          # short, big-endian
        self.buf.extend(struct.pack(">h", v)); return self

    def us(self, v: int) -> "Writer":         # unsigned short, big-endian
        self.buf.extend(struct.pack(">H", v)); return self

    def i(self, v: int) -> "Writer":          # int, big-endian
        self.buf.extend(struct.pack(">i", v)); return self

    def l(self, v: int) -> "Writer":          # long, big-endian
        self.buf.extend(struct.pack(">q", v)); return self

    def f(self, v: float) -> "Writer":        # float, big-endian
        self.buf.extend(struct.pack(">f", v)); return self

    def d(self, v: float) -> "Writer":        # double, big-endian
        self.buf.extend(struct.pack(">d", v)); return self

    def str(self, value: str) -> "Writer":
        """Write a string as ``Writes.str``: u16 big-endian length + Java modified UTF-8."""
        enc = encode_mutf8(value)
        if len(enc) > 0xFFFF:
            raise ValueError("string too long for mUTF-8")
        self.us(len(enc)); self.raw(enc); return self

    def opt_str(self, value: str | None) -> "Writer":
        """Write a nullable string as ``TypeIO.writeString``: a 0/1 flag, then the string."""
        if value is None:
            return self.b(0)
        return self.b(1).str(value)

    def bytes(self) -> bytes:
        """Return the written bytes."""
        return bytes(self.buf)


class Reader:
    """Big-endian byte reader mirroring arc ``Reads``.

    Method names match the Arc/Mindustry API: ``b`` signed byte, ``ub`` unsigned byte,
    ``s`` short, ``us`` unsigned short, ``i`` int, ``l`` long, ``f`` float, ``d`` double,
    ``bool``, ``str`` (modified UTF-8), ``raw(n)`` (n raw bytes). Reading past the end raises
    ``EOFError``; :meth:`remaining` reports bytes left.
    """

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def _take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise EOFError(f"need {n} bytes at {self.pos}, have {len(self.data) - self.pos}")
        chunk = self.data[self.pos:self.pos + n]
        self.pos += n
        return chunk

    def remaining(self) -> int:
        """Number of unread bytes left."""
        return len(self.data) - self.pos

    def b(self) -> int:    return struct.unpack(">b", self._take(1))[0]   # signed byte
    def ub(self) -> int:   return self._take(1)[0]                        # unsigned byte
    def bool(self) -> bool: return self._take(1)[0] != 0
    def s(self) -> int:    return struct.unpack(">h", self._take(2))[0]
    def us(self) -> int:   return struct.unpack(">H", self._take(2))[0]
    def i(self) -> int:    return struct.unpack(">i", self._take(4))[0]
    def l(self) -> int:    return struct.unpack(">q", self._take(8))[0]
    def f(self) -> float:  return struct.unpack(">f", self._take(4))[0]
    def d(self) -> float:  return struct.unpack(">d", self._take(8))[0]
    def raw(self, n: int) -> bytes: return self._take(n)

    def str(self) -> str:
        """Read a string as ``Reads.str``: u16 big-endian length + Java modified UTF-8."""
        return decode_mutf8(self._take(self.us()))

    def opt_str(self) -> str | None:
        """Read a nullable string as ``TypeIO.readString``: a 0/1 flag, then the string."""
        return self.str() if self.b() != 0 else None
