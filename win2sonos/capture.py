"""WASAPI loopback capture with silence pacing and default-device follow.

Capture thread pulls frames from the default render device (loopback) into a
ring buffer. Pacer thread emits a steady 48kHz/16bit/stereo PCM stream driven
by a monotonic clock: missing frames are padded with silence so downstream
never starves (Sonos drops the connection otherwise).
"""

import logging
import threading
import time
from collections.abc import Callable

import numpy as np
import soundcard as sc

from .buffer import RingBuffer

log = logging.getLogger(__name__)

SAMPLERATE = 48000
CHANNELS = 2
BYTES_PER_FRAME = CHANNELS * 2  # s16le
BLOCK_FRAMES = 480  # 10 ms
BLOCK_BYTES = BLOCK_FRAMES * BYTES_PER_FRAME
BLOCK_SECONDS = BLOCK_FRAMES / SAMPLERATE


class LoopbackCapture:
    def __init__(self, sink: Callable[[bytes], None], buffer_ms: int = 200) -> None:
        self._sink = sink
        self._ring = RingBuffer(int(SAMPLERATE * buffer_ms / 1000) * BYTES_PER_FRAME)
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self.frames_captured = 0
        self.frames_padded = 0

    def start(self) -> None:
        for fn in (self._capture_loop, self._pace_loop):
            t = threading.Thread(target=fn, daemon=True, name=fn.__name__)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=2)

    def _default_speaker_id(self) -> str:
        return sc.default_speaker().id

    def _capture_loop(self) -> None:
        while not self._stop.is_set():
            try:
                speaker = sc.default_speaker()
                device_id = speaker.id
                mic = sc.get_microphone(device_id, include_loopback=True)
                log.info("capture: opening loopback on %r", speaker.name)
                with mic.recorder(
                    samplerate=SAMPLERATE, channels=CHANNELS, blocksize=BLOCK_FRAMES
                ) as rec:
                    last_check = time.monotonic()
                    while not self._stop.is_set():
                        data = rec.record(numframes=BLOCK_FRAMES)
                        pcm = (np.clip(data, -1.0, 1.0) * 32767).astype("<i2").tobytes()
                        self._ring.write(pcm)
                        self.frames_captured += len(data)
                        now = time.monotonic()
                        if now - last_check > 1.0:
                            last_check = now
                            if self._default_speaker_id() != device_id:
                                log.info("capture: default device changed, reopening")
                                break
            except Exception as exc:
                if self._stop.is_set():
                    return
                log.warning("capture: device error (%s), retrying in 1s", exc)
                time.sleep(1)

    def _pace_loop(self) -> None:
        next_tick = time.monotonic()
        while not self._stop.is_set():
            next_tick += BLOCK_SECONDS
            delay = next_tick - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            else:
                next_tick = time.monotonic()  # fell behind; resync
            before = len(self._ring)
            block = self._ring.read(BLOCK_BYTES)
            if before < BLOCK_BYTES:
                self.frames_padded += (BLOCK_BYTES - before) // BYTES_PER_FRAME
            self._sink(block)
