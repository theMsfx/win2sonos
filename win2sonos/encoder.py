"""ffmpeg subprocess: raw PCM s16le 48k stereo in -> FLAC/MP3 stream out."""

import logging
import queue
import subprocess
import threading
from collections.abc import Callable

log = logging.getLogger(__name__)

# ~500ms of 10ms blocks. Bounds memory if ffmpeg stalls; feed() must never
# block the real-time capture pacer thread that calls it.
FEED_QUEUE_SIZE = 50


class Encoder:
    def __init__(
        self,
        ffmpeg: str,
        codec: str = "flac",
        bitrate: int = 320,
        sink: Callable[[bytes], None] | None = None,
    ) -> None:
        self.codec = codec
        out_args = (
            ["-f", "flac", "-compression_level", "0"]
            if codec == "flac"
            else ["-f", "mp3", "-b:a", f"{bitrate}k"]
        )
        self._cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "s16le",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-i",
            "pipe:0",
            *out_args,
            "-flush_packets",  # emit each frame at once instead of filling a 32 KB buffer
            "1",
            "pipe:1",
        ]
        self._sink = sink or (lambda _: None)
        self._proc: subprocess.Popen | None = None
        self._feed_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=FEED_QUEUE_SIZE)
        self._write_thread: threading.Thread | None = None
        self._read_thread: threading.Thread | None = None
        self.bytes_in = 0
        self.bytes_out = 0
        self.feed_drops = 0

    def start(self) -> None:
        self._proc = subprocess.Popen(
            self._cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self._read_thread = threading.Thread(
            target=self._read_loop, daemon=True, name="encoder-read"
        )
        self._read_thread.start()
        self._write_thread = threading.Thread(
            target=self._write_loop, daemon=True, name="encoder-write"
        )
        self._write_thread.start()

    def feed(self, pcm: bytes) -> None:
        """Queue PCM for the writer thread. Never blocks -- drops oldest on overflow
        so a stalled ffmpeg can't freeze the real-time capture pacer that calls this."""
        try:
            self._feed_queue.put_nowait(pcm)
        except queue.Full:
            try:
                self._feed_queue.get_nowait()
            except queue.Empty:
                pass
            self._feed_queue.put_nowait(pcm)
            self.feed_drops += 1

    def _write_loop(self) -> None:
        assert self._proc and self._proc.stdin
        while True:
            pcm = self._feed_queue.get()
            if pcm is None:
                return
            try:
                self._proc.stdin.write(pcm)
                self._proc.stdin.flush()
                self.bytes_in += len(pcm)
            except (BrokenPipeError, OSError):
                log.error("encoder: ffmpeg pipe broken")
                return

    def _read_loop(self) -> None:
        assert self._proc and self._proc.stdout
        while True:
            # read1 returns what's available; read(n) waits for n bytes, which
            # stalls the stream for seconds when silence compresses to almost nothing.
            chunk = self._proc.stdout.read1(65536)
            if not chunk:
                break
            self.bytes_out += len(chunk)
            self._sink(chunk)

    def stop(self) -> None:
        # Drain first: if the writer died, nothing empties the queue and a
        # blocking put(None) on a full queue would hang shutdown forever.
        while True:
            try:
                self._feed_queue.get_nowait()
            except queue.Empty:
                break
        self._feed_queue.put_nowait(None)
        if self._write_thread:
            self._write_thread.join(timeout=2)
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                self._proc.kill()
        if self._read_thread:
            self._read_thread.join(timeout=2)
