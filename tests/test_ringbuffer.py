import threading

from win2sonos.buffer import RingBuffer


def test_basic_write_read():
    rb = RingBuffer(100)
    rb.write(b"abc")
    assert rb.read(3) == b"abc"


def test_underrun_pads_silence():
    rb = RingBuffer(100)
    rb.write(b"ab")
    assert rb.read(4) == b"ab\x00\x00"
    assert rb.read(2) == b"\x00\x00"


def test_overflow_drops_oldest():
    rb = RingBuffer(4)
    rb.write(b"1234")
    rb.write(b"56")
    assert rb.overflows == 1
    assert rb.read(4) == b"3456"


def test_concurrent_access():
    rb = RingBuffer(10_000)
    total = 100_000

    def writer():
        for _ in range(total // 100):
            rb.write(b"x" * 100)

    t = threading.Thread(target=writer)
    t.start()
    got = 0
    while t.is_alive() or len(rb) > 0:
        got += len(rb.read(500).rstrip(b"\x00"))
    t.join()
    assert got <= total  # buffer capped at 10k, rest legitimately dropped
    assert got > 0
