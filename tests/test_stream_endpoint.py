import asyncio

import pytest
from aiohttp import ClientSession

from win2sonos.server import StreamServer, flac_header_len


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


def test_flac_header_len():
    streaminfo = b"\x00\x00\x00\x22" + bytes(34)
    last_block = b"\x84\x00\x00\x03abc"
    header = b"fLaC" + streaminfo + last_block
    assert flac_header_len(header + b"FRAMEDATA") == len(header)
    assert flac_header_len(header[:-1]) is None
    assert flac_header_len(b"fL") is None
    assert flac_header_len(b"\xff\xfbmp3") == 0


async def test_late_client_gets_header_only_not_stale_audio(server):
    header = b"fLaC" + b"\x80\x00\x00\x02hi"
    server.push(header[:5])  # header split across chunks
    server.push(header[5:] + b"OLD1")
    server.push(b"OLD2")
    await asyncio.sleep(0.1)
    async with ClientSession() as session:
        async with session.get("http://127.0.0.1:18901/stream.flac") as resp:
            await asyncio.sleep(0.1)
            server.push(b"NEW")
            assert await resp.content.readexactly(len(header) + 3) == header + b"NEW"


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
