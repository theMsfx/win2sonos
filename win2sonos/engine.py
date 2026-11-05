"""Streaming engine: capture -> encoder -> HTTP server -> Sonos, plus watchdog.

Shared by CLI (`start`) and tray app. Events go through `on_event(kind, message)`:
kind in {"started", "stopped", "error", "warning", "progress"}; "progress" carries
the ffmpeg first-run download percent as a string.
"""

import asyncio
import logging
import threading
from collections.abc import Callable

import soco

from . import capture as cap
from . import sonos as sn
from . import util
from .encoder import Encoder
from .server import StreamServer

log = logging.getLogger(__name__)

# Sonos normally fetches within ~1-3 s; zero connections by then means it can't reach us.
NO_CLIENT_TIMEOUT = 8


class Engine:
    def __init__(
        self,
        codec: str = "flac",
        bitrate: int = 320,
        port: int = 8901,
        buffer_ms: int = 200,
        mute: bool = True,
        on_event: Callable[[str, str], None] | None = None,
    ) -> None:
        self.codec = codec
        self.bitrate = bitrate
        self.port = port
        self.buffer_ms = buffer_ms
        self.mute = mute
        self.on_event = on_event or (lambda kind, msg: None)
        self.zone: soco.SoCo | None = None
        self._server: StreamServer | None = None
        self._encoder: Encoder | None = None
        self._capture: cap.LoopbackCapture | None = None
        self._muter = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stopping = threading.Event()
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        return "streaming" if self.zone else "idle"

    def start(self, zone: soco.SoCo, volume: int | None = None) -> None:
        """Start streaming to `zone`. Raises on failure; safe to call again after stop()."""
        with self._lock:
            if self.zone:
                raise RuntimeError("Engine is already running -- call stop() first.")
            pc_ip = util.get_lan_ip(zone.ip_address)
            ffmpeg = util.find_ffmpeg(progress=lambda pct: self.on_event("progress", str(pct)))

            self._stopping.clear()
            self._server = StreamServer(
                "audio/flac" if self.codec == "flac" else "audio/mpeg", self.port
            )
            self._encoder = Encoder(
                ffmpeg, codec=self.codec, bitrate=self.bitrate, sink=self._server.push
            )
            self._capture = cap.LoopbackCapture(sink=self._encoder.feed, buffer_ms=self.buffer_ms)

            self._loop = asyncio.new_event_loop()
            threading.Thread(target=self._loop.run_forever, daemon=True, name="aiohttp").start()
            try:
                asyncio.run_coroutine_threadsafe(self._server.start(), self._loop).result(
                    timeout=10
                )
                self._encoder.start()
                self._capture.start()
                sn.play(zone, pc_ip, self.port, volume=volume, codec=self.codec)
            except Exception:
                self._teardown()
                raise
            self.zone = zone
            self._pc_ip = pc_ip

            if self.mute:
                from .mute import SystemMute

                self._muter = SystemMute()
                self._muter.mute()

            threading.Thread(target=self._watchdog, daemon=True, name="watchdog").start()
            threading.Thread(target=self._check_reachable, daemon=True, name="reach").start()
            self.on_event("started", zone.player_name)

    def _check_reachable(self) -> None:
        zone, server = self.zone, self._server
        if self._stopping.wait(NO_CLIENT_TIMEOUT) or zone is not self.zone:
            return
        if server is not None and server.served == 0:
            self.on_event("warning", util.firewall_hint(self.port))

    def stop(self) -> None:
        with self._lock:
            self._stopping.set()
            if self._muter:
                self._muter.restore()
                self._muter = None
            if self.zone:
                sn.stop(self.zone)
                self.zone = None
            self._teardown()
            self.on_event("stopped", "")

    def _teardown(self) -> None:
        if self._capture:
            self._capture.stop()
            self._capture = None
        if self._encoder:
            self._encoder.stop()
            self._encoder = None
        if self._server and self._loop:
            try:
                asyncio.run_coroutine_threadsafe(self._server.stop(), self._loop).result(timeout=5)
            except Exception as exc:
                log.warning("engine: server stop failed: %s", exc)
        if self._loop:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._loop = None
        self._server = None

    def _watchdog(self) -> None:
        zone = self.zone
        reattached = False
        while not self._stopping.wait(10):
            if zone is not self.zone:
                return
            try:
                state = sn.transport_state(zone)
            except Exception as exc:
                log.warning("watchdog: status query failed: %s", exc)
                continue
            if self._server and self._encoder:
                log.debug(
                    "watchdog: transport=%s clients=%d enc_in=%d enc_out=%d drops=%d",
                    state,
                    self._server.client_count,
                    self._encoder.bytes_in,
                    self._encoder.bytes_out,
                    self._encoder.feed_drops,
                )
            if state == "STOPPED":
                if reattached:
                    self.on_event("error", "Sonos stopped again -- stream ended.")
                    self.stop()
                    return
                self.on_event("warning", "Sonos stopped unexpectedly -- attempting re-attach ...")
                reattached = sn.reattach(zone, self._pc_ip, self.port, codec=self.codec)
                if not reattached:
                    self.on_event("error", "Re-attach failed -- stream ended.")
                    self.stop()
                    return
            elif reattached:
                # Stream recovered and has been healthy for a full cycle — the
                # one-shot reattach budget refills so a later, unrelated drop
                # (e.g. a brief Wi-Fi hiccup hours later) gets its own retry
                # instead of being killed by a reattach used up long before.
                reattached = False
