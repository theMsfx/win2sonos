"""aiohttp streaming server: /stream fans encoded audio out to clients."""

import asyncio
import logging

from aiohttp import web

log = logging.getLogger(__name__)

MAX_CLIENT_QUEUE = 256  # chunks (one encoder frame each, ~6 s); drop oldest to cap latency


def flac_header_len(buf: bytes) -> int | None:
    """Length of 'fLaC' + all metadata blocks; None while incomplete, 0 if not FLAC."""
    if not b"fLaC".startswith(buf[:4]):
        return 0
    pos = 4
    while len(buf) >= pos + 4:
        last = buf[pos] & 0x80
        pos += 4 + int.from_bytes(buf[pos + 1 : pos + 4], "big")
        if last:
            return pos if len(buf) >= pos else None
    return None


class StreamServer:
    def __init__(self, content_type: str, port: int = 8901) -> None:
        self.content_type = content_type
        self.port = port
        self._clients: set[asyncio.Queue[bytes]] = set()
        self.served = 0  # total connections ever; Sonos reconnects often, so count != health
        # FLAC clients need the stream header (fLaC + STREAMINFO); the encoder
        # emits it exactly once, so cache exactly those bytes and replay on connect.
        self._header = b""
        self._header_pending = content_type == "audio/flac"
        self._loop: asyncio.AbstractEventLoop | None = None
        self._runner: web.AppRunner | None = None

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def push(self, chunk: bytes) -> None:
        """Thread-safe: called from the encoder reader thread."""
        if self._loop:
            self._loop.call_soon_threadsafe(self._fanout, chunk)

    def _fanout(self, chunk: bytes) -> None:
        if self._header_pending:
            self._header += chunk
            n = flac_header_len(self._header)
            if n is not None:
                self._header = self._header[:n]
                self._header_pending = False
        for q in self._clients:
            if q.qsize() >= MAX_CLIENT_QUEUE:
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(chunk)

    async def _handle_stream(self, request: web.Request) -> web.StreamResponse:
        log.info("server: client connected: %s", request.remote)
        self.served += 1
        resp = web.StreamResponse(
            headers={
                "Content-Type": self.content_type,
                "icy-name": "win2sonos",
                "Cache-Control": "no-cache, no-store",
            }
        )
        resp.enable_chunked_encoding()
        await resp.prepare(request)
        q: asyncio.Queue[bytes] = asyncio.Queue()
        if self._header:
            q.put_nowait(self._header)
        self._clients.add(q)
        try:
            while True:
                await resp.write(await q.get())
        except Exception as exc:
            log.info("server: client disconnected: %s (%s)", request.remote, type(exc).__name__)
        finally:
            self._clients.discard(q)
        return resp

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        app = web.Application()
        app.router.add_get("/stream", self._handle_stream)
        # Sonos infers MIME from the path extension (UPnP error 714 otherwise)
        app.router.add_get("/stream.flac", self._handle_stream)
        app.router.add_get("/stream.mp3", self._handle_stream)
        self._runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "0.0.0.0", self.port)
        await site.start()
        log.info("server: listening on 0.0.0.0:%d", self.port)

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
