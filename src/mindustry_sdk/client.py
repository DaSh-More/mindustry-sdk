"""
Asyncio Mindustry client: ArcNet transport (TCP+UDP), handshake, WorldStream,
connectConfirm, keepalive/ping, per-tick clientSnapshot, World state, control API.
"""
from __future__ import annotations

import asyncio
import math
import os
import socket
import struct
import zlib
from collections.abc import Awaitable, Callable
from typing import Any

from . import protocol as proto
from . import registry
from . import versions
from . import entities
from . import commands as cmd
from .io import Reader, Writer
from .models import Point, Unit
from .world import World

KEEPALIVE_MS = 8000
TICK_MS = 66
TILE = 8.0
#: seconds to wait after connectConfirm for the first game packet before declaring a mismatch
MISMATCH_TIMEOUT = 4.0


def _pos(obj: object) -> tuple[float, float]:
    """Extract ``(x, y)`` from a positional object.

    Accepts anything with a ``.position`` of type :class:`~mindustry_sdk.models.Point`, or with
    numeric ``.x``/``.y`` attributes (e.g. ``Point``, ``Unit``, ``Player``, the client itself).
    Raw tuples / separate ``x, y`` args are intentionally not accepted — pass a ``Point(x, y)``
    for uniformity and easier debugging.
    """
    p = getattr(obj, "position", None)
    if isinstance(p, Point):
        return float(p.x), float(p.y)
    x = getattr(obj, "x", None)
    y = getattr(obj, "y", None)
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return float(x), float(y)
    raise TypeError(
        f"expected an object with .x/.y or a .position: Point "
        f"(e.g. Point, Unit, Player), got {type(obj).__name__}")


def _to_id(v: "Unit | int | None") -> int | None:
    """Normalize a Unit/object-with-id/int into an int id (or None)."""
    if v is None:
        return None
    if isinstance(v, Unit):
        return v.id
    return getattr(v, "id", v)


def _to_ids(units: "list[Unit | int]") -> list[int]:
    """Normalize a list of Units/ints into a list of int ids."""
    return [_to_id(u) for u in units]


class ProtocolMismatch(Exception):
    """The loaded protocol table does not match the server (handshake rejected).

    Usually means the bundled table for this build number does not match the server's
    actual packet set — regenerate the table for the exact server (see README -> Versioning).
    """


class _UDPProtocol(asyncio.DatagramProtocol):
    def __init__(self, on_datagram):
        self._on_datagram = on_datagram

    def datagram_received(self, data: bytes, addr) -> None:
        if data:
            self._on_datagram(data)


class MindustryClient:
    """Asyncio client that joins a Mindustry server as a player and controls a unit.

    Typical use: register ``@client.on("tick")`` / ``@client.on("spawn")`` handlers, then
    ``await client.run()``. Read the live game state via :attr:`world` and act with
    :meth:`move_to`, :meth:`aim`, :meth:`shoot`, :meth:`command_units`, etc.
    """

    def __init__(self, host: str, port: int = 6567, name: str = "PyBot",
                 version: int = 0, version_type: str = "official",
                 build: int | None = None, verbose: bool = True) -> None:
        """Create a client (does not connect yet — call :meth:`run`).

        :param host: server host/IP.
        :param port: server port (TCP and UDP), default 6567.
        :param name: player name shown in game.
        :param version: build sent in the ConnectPacket; ``0`` means take it from the ping.
        :param version_type: build type sent in the ConnectPacket (usually ``"official"``).
        :param build: force a specific protocol table; ``None`` auto-detects via the ping.
        :param verbose: print connection/status lines to stdout.
        """
        self.host = host
        self.port = port
        self.name = name
        self.version = version
        self.version_type = version_type
        # protocol table build: None => auto-detect via ping; otherwise force this table
        self.build = build
        self.verbose = verbose
        # pause before connectConfirm (mimics a real client loading the world)
        self.confirm_delay = 0.6

        self._tcp_reader: asyncio.StreamReader | None = None
        self._tcp_writer: asyncio.StreamWriter | None = None
        self._udp_transport: asyncio.DatagramTransport | None = None

        self.conn_id: int | None = None
        self.player_id: int | None = None
        self.in_game = False
        self._closed = False
        self._user_closed = False
        self._post_confirm = 0      # game packets received after connectConfirm
        self._mismatch = False      # set if server rejected us right after handshake

        # WorldStream reassembly
        self._stream_buf = bytearray()
        self._stream_total = 0
        self._stream_type = -1

        # control state
        self.world = World()
        self.spawned = False
        self.unit_id = -1
        self.dead = True
        self.x = 0.0
        self.y = 0.0
        self._prev_x = 0.0
        self._prev_y = 0.0
        self.aim_x = 0.0
        self.aim_y = 0.0
        self.shooting = False
        self.view_w = 6000.0   # large view (see distant units when there's no fog)
        self.view_h = 6000.0
        self._snapshot_id = 0

        # hooks
        self._hooks: dict[str, list] = {}

        # events (created in run, inside the loop)
        self._tcp_reg = None
        self._udp_reg = None

    def _log(self, msg: str) -> None:
        if self.verbose:
            print(msg)

    # ---------- hooks ----------
    def on(self, event: str) -> Callable[[Callable], Callable]:
        """Register an event handler (decorator).

        Events: ``"tick"`` (~every 66 ms while in game), ``"spawn"`` (once, when your unit first
        appears), ``"packet"`` (every incoming game packet, called as ``handler(name, pkt)``).
        Handlers may be sync or ``async`` (awaited for ``tick``/``spawn``).

        :param event: event name to subscribe to.
        :returns: a decorator that registers and returns the handler unchanged.
        """
        def deco(fn: Callable) -> Callable:
            self._hooks.setdefault(event, []).append(fn)
            return fn
        return deco

    async def _emit(self, event: str, *args) -> None:
        for fn in self._hooks.get(event, []):
            res = fn(*args)
            if asyncio.iscoroutine(res):
                await res

    # ---------- transport ----------
    def _send_tcp(self, obj: bytes) -> None:
        self._tcp_writer.write(proto.tcp_frame(obj))

    def _send_udp(self, obj: bytes) -> None:
        if self._udp_transport is not None:
            self._udp_transport.sendto(obj, (self.host, self.port))

    async def ping(self) -> dict[str, Any] | None:
        """Send a UDP DiscoverHost ping and return host data, or ``None`` if unreachable.

        :returns: dict with ``name, map, players, wave, version`` (build), ``version_type``.
        """
        loop = asyncio.get_running_loop()

        def _do():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(2.0)
            try:
                s.sendto(bytes([0xFE, 1]), (self.host, self.port))
                data, _ = s.recvfrom(4096)
                return data
            finally:
                s.close()

        try:
            data = await loop.run_in_executor(None, _do)
        except OSError:
            return None
        r = Reader(data)

        def rstr():  # NetworkIO: 1-byte length + UTF-8
            return r.raw(r.ub()).decode("utf-8", "replace")

        try:
            name = rstr(); mapn = rstr()
            players = r.i(); wave = r.i(); version = r.i(); vtype = rstr()
        except Exception:
            return None
        return {"name": name, "map": mapn, "players": players, "wave": wave,
                "version": version, "version_type": vtype}

    async def connect(self) -> None:
        """Ping the server, select the protocol table, and perform the ArcNet join handshake.

        Usually called for you by :meth:`run`. Raises :class:`versions.UnsupportedBuild` if no
        table is bundled for the server's build, or ``RuntimeError`` if the build can't be
        detected and none was forced via ``build=``.
        """
        loop = asyncio.get_running_loop()
        self._tcp_reg = asyncio.Event()
        self._udp_reg = asyncio.Event()

        # detect the server build via ping (for ConnectPacket version and table selection)
        info = await self.ping()
        if info:
            if self.version == 0:
                self.version = info["version"]
            if info.get("version_type"):
                self.version_type = info["version_type"]
            if self.build is None:
                self.build = info["version"]
            self._log(f"[i] server '{info['name']}' map='{info['map']}' "
                  f"build={info['version']} type={self.version_type} players={info['players']}")
        elif self.build is None:
            raise RuntimeError("Could not determine the server build via ping; "
                               "pass build=<N> explicitly to MindustryClient(...).")

        # select the protocol tables for this build
        try:
            registry.use(self.build)
        except versions.UnsupportedBuild as e:
            self._log(f"[!] {e}")
            raise
        self._log(f"[i] protocol tables: build {self.build} "
              f"({len(registry.active.packet_ids)} packets, {len(registry.active.spec)} entity types)")

        self._log(f"[*] TCP -> {self.host}:{self.port}")
        self._tcp_reader, self._tcp_writer = await asyncio.open_connection(self.host, self.port)
        asyncio.create_task(self._tcp_loop())

        await asyncio.wait_for(self._tcp_reg.wait(), timeout=5)
        self._log(f"[+] RegisterTCP, connectionID={self.conn_id}")

        # NOT connected: accept UDP from any address (the host may reply from a different
        # interface); send explicitly to (host, port)
        self._udp_transport, _ = await loop.create_datagram_endpoint(
            lambda: _UDPProtocol(self._on_object_udp),
            local_addr=("0.0.0.0", 0))

        deadline = loop.time() + 5
        while not self._udp_reg.is_set() and loop.time() < deadline:
            self._send_udp(proto.framework_register_udp(self.conn_id))
            try:
                await asyncio.wait_for(self._udp_reg.wait(), timeout=0.1)
            except asyncio.TimeoutError:
                pass
        if not self._udp_reg.is_set():
            raise TimeoutError("UDP registration timed out")
        self._log("[+] UDP registered")

        self._send_connect_packet()
        self._log("[*] ConnectPacket sent")

    async def _tcp_loop(self) -> None:
        try:
            while not self._closed:
                header = await self._tcp_reader.readexactly(2)
                length = struct.unpack(">H", header)[0]
                obj = await self._tcp_reader.readexactly(length)
                self._handle_object(obj, "TCP")
        except (asyncio.IncompleteReadError, ConnectionError):
            if not self._closed:
                # closed right after handshake with no game data => protocol table mismatch
                if self.in_game and self._post_confirm == 0 and not self._user_closed:
                    self._mismatch = True
                else:
                    self._log("[!] TCP closed by server")
                self._closed = True

    def _on_object_udp(self, data: bytes) -> None:
        self._handle_object(data, "UDP")

    # ---------- dispatch ----------
    def _handle_object(self, obj: bytes, transport: str) -> None:
        try:
            parsed = proto.parse_object(obj)
        except Exception as e:
            self._log(f"[!] parse {transport}: {e}")
            return
        if isinstance(parsed, proto.Framework):
            self._handle_framework(parsed)
        else:
            self._handle_packet(parsed, transport)

    def _handle_framework(self, fw: proto.Framework) -> None:
        if fw.type == proto.FW_REGISTER_TCP:
            self.conn_id = fw.connection_id
            self._tcp_reg.set()
        elif fw.type == proto.FW_REGISTER_UDP:
            self._udp_reg.set()
        elif fw.type == proto.FW_PING and not fw.is_reply:
            self._send_tcp(proto.framework_ping(fw.ping_id, True))

    def _handle_packet(self, pkt: proto.GamePacket, transport: str) -> None:
        name = registry.active.name_by_id.get(pkt.packet_id, f"#{pkt.packet_id}")
        if self.in_game:
            self._post_confirm += 1   # any game packet after handshake => server accepted us
        if pkt.packet_id == proto.ID_STREAM_BEGIN:
            self._on_stream_begin(pkt.payload)
        elif pkt.packet_id == proto.ID_STREAM_CHUNK:
            self._on_stream_chunk(pkt.payload)
        elif name == "entitySnapshot":
            self._on_entity_snapshot(pkt.payload)
        elif name == "hiddenSnapshot":
            self._on_hidden_snapshot(pkt.payload)
        elif name == "stateSnapshot":
            self._on_state_snapshot(pkt.payload)
        elif name in ("playerDisconnect", "unitDespawn", "unitRemove", "unitDestroy",
                      "removeQueueBlock"):
            self._on_remove(pkt.payload)
        for fn in self._hooks.get("packet", []):
            fn(name, pkt)

    def _on_entity_snapshot(self, payload: bytes) -> None:
        try:
            ents, _rem = entities.parse_entity_snapshot(payload)
        except Exception:
            return
        self.world.my_player_id = self.player_id
        self.world.update_from_entities(ents)
        uid = self.world.my_unit_id
        me = self.world.me
        if uid != -1 and me is not None:
            self.unit_id = uid
            if not self.spawned:
                self.spawned = True
                self.dead = False
                self.x = self._prev_x = me.x
                self.y = self._prev_y = me.y
                asyncio.create_task(self._emit("spawn", self))

    def _on_hidden_snapshot(self, payload: bytes) -> None:
        # hiddenSnapshot(IntSeq ids): writeIntSeq = i(size) + size×i
        try:
            r = Reader(payload)
            for _ in range(r.i()):
                self.world.remove(r.i())
        except Exception:
            pass

    def _on_state_snapshot(self, payload: bytes) -> None:
        try:
            r = Reader(payload)
            r.f()                       # waveTime
            wave = r.i()
            enemies = r.i()
            r.bool()                    # paused
            game_over = r.bool()
            self.world.set_state(wave, enemies, game_over)
        except Exception:
            pass

    def _on_remove(self, payload: bytes) -> None:
        try:
            self.world.remove(Reader(payload).i())
        except Exception:
            pass

    # ---------- WorldStream ----------
    def _on_stream_begin(self, payload: bytes) -> None:
        r = Reader(payload)
        r.i()
        self._stream_total = r.i()
        self._stream_type = r.b()
        self._stream_buf = bytearray()

    def _on_stream_chunk(self, payload: bytes) -> None:
        r = Reader(payload)
        r.i()
        self._stream_buf.extend(r.raw(r.us()))
        if len(self._stream_buf) >= self._stream_total:
            if self._stream_type == proto.ID_WORLD_STREAM:
                self._on_world(bytes(self._stream_buf))

    def _on_world(self, compressed: bytes) -> None:
        if self.in_game:
            return
        try:
            raw = zlib.decompress(compressed)
            self._parse_world_header(raw)
        except Exception as e:
            self._log(f"[!] world parse failed: {e}")
        # a real client loads the world (tens of ms) before connectConfirm; mimic that pause
        # so we don't outrun the server's post-stream setup on a busy (desktop) host
        asyncio.create_task(self._confirm_after_delay())

    async def _confirm_after_delay(self) -> None:
        # a real client loads the world (tens of ms) before connectConfirm; a small pause
        # avoids racing the server's post-stream setup on a busy (desktop) host
        await asyncio.sleep(self.confirm_delay)
        if self._closed:
            return
        self._send_tcp(proto.build_game_payload(registry.active.packet_ids["connectConfirm"], b""))
        self.in_game = True
        self._log(f"[+] in game (player.id={self.player_id})")
        asyncio.create_task(self._mismatch_watchdog())

    async def _mismatch_watchdog(self) -> None:
        await asyncio.sleep(MISMATCH_TIMEOUT)
        if not self._closed and self.in_game and self._post_confirm == 0:
            # accepted the handshake but never sent us any game data -> tables likely wrong
            self._mismatch = True
            self._closed = True
            if self._tcp_writer:
                self._tcp_writer.close()

    def _parse_world_header(self, data: bytes) -> None:
        r = Reader(data)
        r.str(); r.str()                      # rules, mapLocales (JSON)
        for _ in range(r.us()):               # map tags
            r.str(); r.str()
        r.i(); r.f(); r.d(); r.l(); r.l()     # wave, wavetime, tick, seed0, seed1
        self.player_id = r.i()

    # ---------- outgoing ----------
    def _send_connect_packet(self) -> None:
        # STABLE uuid/usid (derived from the name): a rapidly-changing uuid from one IP is banned
        # by the server anti-cheat (admins.checkUuidChanges). on the wire uuid = 8 bytes + 8-byte CRC.
        import base64
        import hashlib
        uuid = hashlib.sha256(("mindustry_sdk-uuid:" + self.name).encode()).digest()[:8]
        usid = base64.b64encode(hashlib.sha256(("mindustry_sdk-usid:" + self.name).encode())
                                .digest()[:8]).decode()
        w = Writer()
        w.i(self.version)
        w.opt_str(self.version_type)
        w.opt_str(self.name)
        w.opt_str("en")
        w.opt_str(usid)
        w.raw(uuid)
        w.l(zlib.crc32(uuid) & 0xFFFFFFFF)
        w.b(0)            # mobile
        w.i(0x4080FFFF)   # color
        w.b(0)            # mods
        self._send_tcp(proto.build_game_payload(proto.ID_CONNECT_PACKET, w.bytes()))

    def send_client_snapshot(self) -> None:
        """Send one ``clientSnapshot`` (the per-tick player state: position, aim, shooting…).

        Called automatically every ~66 ms from :meth:`run`; you normally don't call it directly —
        set state via :meth:`move_to`, :meth:`aim`, :meth:`shoot` and it is sent on the next tick.
        """
        # velocity for interpolation — from the position delta (a non-strict server trusts x/y
        # anyway); scaled to ~ per second
        vx = (self.x - self._prev_x) * (1000.0 / TICK_MS)
        vy = (self.y - self._prev_y) * (1000.0 / TICK_MS)
        self._prev_x, self._prev_y = self.x, self.y
        rot = math.degrees(math.atan2(vy, vx)) if (vx or vy) else 0.0
        w = Writer()
        w.i(self._snapshot_id); self._snapshot_id += 1
        w.i(self.unit_id)
        w.bool(self.dead)
        w.f(self.x); w.f(self.y)
        w.f(self.aim_x); w.f(self.aim_y)
        w.f(rot); w.f(0.0)
        w.f(vx); w.f(vy)
        w.i(-1)                                  # mining
        w.bool(False)                            # boosting
        w.bool(self.shooting and not self.dead)  # shooting
        w.bool(False); w.bool(False)             # chatting/building
        w.s(-1); w.i(0); w.i(-1)                 # selectedBlock/Rotation/plans
        w.f(self.x); w.f(self.y); w.f(self.view_w); w.f(self.view_h)  # view
        self._send_udp(proto.build_game_payload(registry.active.packet_ids["clientSnapshot"], w.bytes()))

    @property
    def position(self) -> Point:
        """The bot's current commanded position as a :class:`~mindustry_sdk.models.Point`."""
        return Point(self.x, self.y)

    # ---------- control API ----------
    def move_to(self, target: "Point | Unit | Player") -> None:
        """Set the controlled unit's target position (world units; 1 tile = 8).

        ``target`` is a positional object — anything with ``.x``/``.y`` or a ``.position``
        (``Point``, ``Unit``, ``Player``, …). For raw coordinates pass ``Point(x, y)``.
        On a non-strict server (the default) the server trusts this position, so call it every
        tick for smooth movement.
        """
        self.x, self.y = _pos(target)

    def move_by(self, dx: float, dy: float) -> None:
        """Shift the target position by ``(dx, dy)`` world units (relative :meth:`move_to`)."""
        self.x += dx
        self.y += dy

    def aim(self, target: "Point | Unit | Player") -> None:
        """Aim the unit's cursor/weapons at a positional object (``.x``/``.y`` or ``.position``)."""
        self.aim_x, self.aim_y = _pos(target)

    def shoot(self, on: bool = True) -> None:
        """Hold (``True``) or release (``False``) the fire button for the unit's weapons."""
        self.shooting = bool(on)

    def say(self, text: str) -> None:
        """Send a chat message to the server.

        Note: the server drops chat sent within the first ~500 ms after joining.
        """
        self._send_tcp(cmd.send_chat(text))

    def command_units(self, units: "list[Unit | int]", pos: "Point | Unit | None" = None,
                      target: "Unit | int | None" = None, build_target: int | None = None,
                      queue: bool = False, final: bool = True) -> None:
        """Issue an RTS-style order to friendly AI units.

        :param units: units (objects) or unit ids to command.
        :param pos: a positional object (``Point``/``Unit``/…) to move to, or ``None``.
        :param target: an enemy :class:`Unit` (or id) to attack, or ``None``.
        :param build_target: packed tile position of a building to attack, or ``None``.
        :param queue: if ``True``, append to the command queue instead of replacing it.
        :param final: ``True`` for the last batch when commanding in chunks.
        """
        xy = _pos(pos) if pos is not None else None
        self._send_tcp(cmd.command_units(_to_ids(units), xy, _to_id(target), build_target,
                                         queue, final))

    def set_unit_command(self, units: "list[Unit | int]", command_id: int) -> None:
        """Set the AI command (move/attack/…) of the given units by ``UnitCommand`` id."""
        self._send_tcp(cmd.set_unit_command(_to_ids(units), _to_id(command_id)))

    def set_unit_stance(self, units: "list[Unit | int]", stance_id: int, enable: bool = True) -> None:
        """Enable/disable a stance (stop/hold/patrol/…) on the given units by ``UnitStance`` id."""
        self._send_tcp(cmd.set_unit_stance(_to_ids(units), _to_id(stance_id), enable))

    def control_unit(self, unit: "Unit | int | None") -> None:
        """Possess the given :class:`Unit` (or unit id), or ``None`` to release control."""
        self._send_tcp(cmd.unit_control(_to_id(unit)))

    def respawn(self) -> None:
        """Request a respawn / spawn a fresh unit from the core."""
        self._send_tcp(cmd.unit_clear())

    def tile_config(self, build_pos: int, value: Any) -> None:
        """Configure a building at packed tile position ``build_pos`` with ``value``.

        ``value`` type depends on the block (int/bool/float/str/item id…).
        """
        self._send_tcp(cmd.tile_config(build_pos, value))

    def rotate_block(self, build_pos: int, clockwise: bool = True) -> None:
        """Rotate the building at packed tile position ``build_pos``."""
        self._send_tcp(cmd.rotate_block(build_pos, clockwise))

    def request_item(self, build_pos: int, item_id: int, amount: int) -> None:
        """Take ``amount`` of item ``item_id`` from the building at packed tile ``build_pos``."""
        self._send_tcp(cmd.request_item(build_pos, item_id, amount))

    # ---------- main loop ----------
    async def run(self) -> None:
        """Connect and run until the connection closes (or :meth:`close` is called).

        Raises :class:`ProtocolMismatch` if the server accepts the handshake but the loaded
        protocol table does not match it, and :class:`versions.UnsupportedBuild` if no table
        is bundled for the server's build.
        """
        await self.connect()
        loop = asyncio.get_running_loop()
        last_keep = loop.time() * 1000   # don't send KeepAlive during the handshake
        try:
            while not self._closed:
                t = loop.time() * 1000
                if self.in_game:
                    await self._emit("tick", self)
                    self.send_client_snapshot()
                if t - last_keep >= KEEPALIVE_MS:
                    last_keep = t
                    self._send_tcp(proto.framework_keepalive())
                await asyncio.sleep(TICK_MS / 1000)
        finally:
            self.close()
        if self._mismatch:
            raise ProtocolMismatch(
                f"Server (build {self.build}) accepted the handshake but sent no game data and "
                f"closed the connection — the bundled protocol table for build {self.build} does "
                f"not match this server. Regenerate the table for this exact server "
                f"(README -> Versioning)."
            )

    def close(self) -> None:
        """Stop the client and close the TCP/UDP sockets. Safe to call multiple times."""
        self._user_closed = True
        self._closed = True
        if self._tcp_writer:
            self._tcp_writer.close()
        if self._udp_transport:
            self._udp_transport.close()
