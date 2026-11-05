import asyncio

import pytest
from aiohttp import ClientSession

from win2sonos.server import StreamServer


@pytest.fixture
async def server():
    s = StreamServer("audio/flac", port=18901)
    await s.start()
    yield s
    await s.stop()


async def test_stream_headers_and_data(server):
    async with ClientSession() as session:
        async with session.get("http://127.0.0.1:18901/stream") as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "audio/flac"
            assert resp.headers["icy-name"] == "win2sonos"
            assert "Content-Length" not in resp.headers
            await asyncio.sleep(0.1)
            server.push(b"chunk1")
            data = await resp.content.read(6)
            assert data == b"chunk1"


async def test_served_counts_connections(server):
    assert server.served == 0
    async with ClientSession() as session:
        async with session.get("http://127.0.0.1:18901/stream.flac"):
            await asyncio.sleep(0.1)
    assert server.served == 1


async def test_multiple_clients(server):
    async with ClientSession() as s1, ClientSession() as s2:
        async with (
            s1.get("http://127.0.0.1:18901/stream") as r1,
            s2.get("http://127.0.0.1:18901/stream") as r2,
        ):
            await asyncio.sleep(0.1)
            assert server.client_count == 2
            server.push(b"abc")
            assert await r1.content.read(3) == b"abc"
            assert await r2.content.read(3) == b"abc"


async def test_client_disconnect_cleanup(server):
    async with ClientSession() as session:
        resp = await session.get("http://127.0.0.1:18901/stream")
        await asyncio.sleep(0.1)
        assert server.client_count == 1
        resp.close()
    await asyncio.sleep(0.2)
    server.push(b"x")  # triggers write to dead client -> cleanup
    await asyncio.sleep(0.2)
