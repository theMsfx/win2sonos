"""ffmpeg subprocess: raw PCM s16le 48k stereo in -> FLAC/MP3 stream out."""

import logging
import subprocess
import threading
from collections.abc import Callable

log = logging.getLogger(__name__)


class Encoder:
    def __init__(
        self,
        ffmpeg: str,
        codec: str = "flac",
        bitrate: int = 320,
        sink: Callable[[bytes], None] | None = None,
    ) -> None:
        self.codec = codec
        self.content_type = "audio/flac" if codec == "flac" else "audio/mpeg"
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
            "pipe:1",
        ]
        self._sink = sink or (lambda _: None)
        self._proc: subprocess.Popen | None = None
        self.bytes_in = 0
        self.bytes_out = 0

    def start(self) -> None:
        self._proc = subprocess.Popen(
            self._cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        threading.Thread(target=self._read_loop, daemon=True, name="encoder-read").start()

    def feed(self, pcm: bytes) -> None:
        if self._proc and self._proc.stdin:
            try:
                self._proc.stdin.write(pcm)
                self.bytes_in += len(pcm)
            except (BrokenPipeError, OSError):
                log.error("encoder: ffmpeg pipe broken")

    def _read_loop(self) -> None:
        assert self._proc and self._proc.stdout
        while True:
            chunk = self._proc.stdout.read(4096)
            if not chunk:
                break
            self.bytes_out += len(chunk)
            self._sink(chunk)

    def stop(self) -> None:
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                self._proc.kill()
