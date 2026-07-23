"""aiohttp streaming server: /stream fans encoded audio out to clients."""

import asyncio
import logging

from aiohttp import web

log = logging.getLogger(__name__)

MAX_CLIENT_QUEUE = 256  # chunks (~1 MB); drop oldest to cap latency


class StreamServer:
    def __init__(self, content_type: str, port: int = 8901) -> None:
        self.content_type = content_type
        self.port = port
        self._clients: set[asyncio.Queue[bytes]] = set()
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
        for q in self._clients:
            if q.qsize() >= MAX_CLIENT_QUEUE:
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(chunk)

    async def _handle_stream(self, request: web.Request) -> web.StreamResponse:
        log.info("server: client connected: %s", request.remote)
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
        self._clients.add(q)
        try:
            while True:
                await resp.write(await q.get())
        except (ConnectionResetError, asyncio.CancelledError, Exception) as exc:
            log.info("server: client disconnected: %s (%s)", request.remote, type(exc).__name__)
        finally:
            self._clients.discard(q)
        return resp

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        app = web.Application()
        app.router.add_get("/stream", self._handle_stream)
        self._runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "0.0.0.0", self.port)
        await site.start()
        log.info("server: listening on 0.0.0.0:%d", self.port)

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
