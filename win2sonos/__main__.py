"""win2sonos CLI: stream Windows system audio to Sonos/SYMFONISK."""

import logging
import sys
import time
import wave

import typer

from . import capture as cap
from . import sonos as sn
from . import __version__
from .engine import Engine

# Frozen console defaults to the legacy codepage (cp1252), which can't encode
# the arrows/umlauts in our help text and log output.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

app = typer.Typer(add_completion=False, help="Stream Windows system audio to Sonos.")
log = logging.getLogger("win2sonos")


def _version_callback(value: bool) -> None:
    if value:
        print(f"win2sonos {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    version: bool = typer.Option(
        False, "--version", callback=_version_callback, is_eager=True, help="Show version and exit."
    ),
) -> None:
    pass


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    if not verbose:
        logging.getLogger("soco").setLevel(logging.WARNING)
    print(
        f"{time.strftime('%H:%M:%S')} INFO    win2sonos {__version__} - "
        "https://github.com/theMsfx/Win2Sonos"
    )


@app.command("list")
def list_devices() -> None:
    """List Sonos speakers on the network."""
    _setup_logging(False)
    zones = sn.discover()
    if not zones:
        print("No Sonos speakers found.")
        raise typer.Exit(1)
    for z in zones:
        print(f"{z.player_name}  ip={z.ip_address}  model={z.speaker_info.get('model_name', '?')}")


@app.command("debug-capture")
def debug_capture(
    seconds: int = typer.Option(10, "--seconds"),
    out: str = typer.Option("test.wav", "--out"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Record N seconds of system audio to WAV (capture test, M1)."""
    _setup_logging(verbose)
    chunks: list[bytes] = []
    c = cap.LoopbackCapture(sink=chunks.append)
    c.start()
    print(f"Recording: {seconds} s ...")
    time.sleep(seconds)
    c.stop()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(cap.CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(cap.SAMPLERATE)
        wf.writeframes(b"".join(chunks))
    print(
        f"OK: wrote {out} ({c.frames_captured} frames captured, "
        f"{c.frames_padded} frames silence-padded)"
    )


@app.command("start")
def start(
    device: str | None = typer.Option(None, "--device", help="Name substring"),
    ip: str | None = typer.Option(None, "--ip", help="Sonos IP directly"),
    port: int = typer.Option(8901, "--port"),
    codec: str = typer.Option("flac", "--codec", help="flac|mp3"),
    bitrate: int = typer.Option(320, "--bitrate"),
    volume: int | None = typer.Option(None, "--volume", min=0, max=100),
    buffer_ms: int = typer.Option(200, "--buffer-ms"),
    mute: bool = typer.Option(True, "--mute/--no-mute", help="Mute Windows output while streaming"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Start streaming: capture -> encoder -> HTTP -> Sonos."""
    _setup_logging(verbose)
    if codec not in ("flac", "mp3"):
        print("Codec must be flac or mp3.")
        raise typer.Exit(2)

    zone = sn.pick_device(device, ip)
    print(f"Target: {zone.player_name} ({zone.ip_address})")

    def on_event(kind: str, message: str) -> None:
        if kind == "started":
            print(f"Streaming: http://{engine._pc_ip}:{port}/stream.{codec} -> {message}")
            if mute:
                print("Windows output muted (--no-mute to disable).")
        elif kind in ("warning", "error"):
            print(message)

    engine = Engine(
        codec=codec, bitrate=bitrate, port=port, buffer_ms=buffer_ms, mute=mute, on_event=on_event
    )
    engine.start(zone, volume=volume)

    deadline = time.time() + 5
    while time.time() < deadline and (not engine._server or engine._server.client_count == 0):
        time.sleep(0.2)
    if not engine._server or engine._server.client_count == 0:
        print("WARNING: Sonos hasn't pulled the stream after 5 s.")

    print("Commands: v <0-100> = volume, p = pause/resume, q = quit (or Ctrl+C)")

    try:
        while engine.state == "streaming":
            try:
                line = input("> ").strip().lower()
            except EOFError:
                while engine.state == "streaming":
                    time.sleep(1)
                break
            if line == "q":
                break
            if line == "p":
                try:
                    if sn.transport_state(zone) == "PLAYING":
                        zone.pause()
                        print("Paused.")
                    else:
                        zone.play()
                        print("Resumed.")
                except Exception as exc:
                    print(f"Error: {exc}")
            elif line.startswith("v "):
                try:
                    zone.volume = max(0, min(100, int(line[2:])))
                    print(f"Volume: {zone.volume}")
                except ValueError:
                    print("Usage: v <0-100>")
    except KeyboardInterrupt:
        pass
    finally:
        print("\nStopping ...")
        engine.stop()
        print("Stopped.")


@app.command("tray")
def tray() -> None:
    """Run as a tray icon: click a speaker to toggle streaming."""
    _setup_logging(False)
    from .tray import main as tray_main

    tray_main()


if __name__ == "__main__":
    sys.exit(app())
