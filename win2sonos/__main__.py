"""win2sonos CLI: Windows-System-Audio auf Sonos/SYMFONISK streamen."""

import logging
import sys
import time
import wave

import typer

from . import capture as cap
from . import sonos as sn
from .engine import Engine

# Frozen console defaults to the legacy codepage (cp1252), which can't encode
# the arrows/umlauts in our help text and log output.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

app = typer.Typer(add_completion=False, help="Windows-System-Audio auf Sonos streamen.")
log = logging.getLogger("win2sonos")


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    if not verbose:
        logging.getLogger("soco").setLevel(logging.WARNING)


@app.command("list")
def list_devices() -> None:
    """Sonos-Speaker im Netzwerk auflisten."""
    _setup_logging(False)
    zones = sn.discover()
    if not zones:
        print("Keine Sonos-Speaker gefunden.")
        raise typer.Exit(1)
    for z in zones:
        print(f"{z.player_name}  ip={z.ip_address}  model={z.speaker_info.get('model_name', '?')}")


@app.command("debug-capture")
def debug_capture(
    seconds: int = typer.Option(10, "--seconds"),
    out: str = typer.Option("test.wav", "--out"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """System-Audio N Sekunden als WAV aufnehmen (Capture-Test, M1)."""
    _setup_logging(verbose)
    chunks: list[bytes] = []
    c = cap.LoopbackCapture(sink=chunks.append)
    c.start()
    print(f"Aufnahme läuft: {seconds} s ...")
    time.sleep(seconds)
    c.stop()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(cap.CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(cap.SAMPLERATE)
        wf.writeframes(b"".join(chunks))
    print(
        f"OK: {out} geschrieben ({c.frames_captured} Frames captured, "
        f"{c.frames_padded} Frames Silence-Padding)"
    )


@app.command("start")
def start(
    device: str | None = typer.Option(None, "--device", help="Name-Substring"),
    ip: str | None = typer.Option(None, "--ip", help="Sonos-IP direkt"),
    port: int = typer.Option(8901, "--port"),
    codec: str = typer.Option("flac", "--codec", help="flac|mp3"),
    bitrate: int = typer.Option(320, "--bitrate"),
    volume: int | None = typer.Option(None, "--volume", min=0, max=100),
    buffer_ms: int = typer.Option(200, "--buffer-ms"),
    mute: bool = typer.Option(
        True, "--mute/--no-mute", help="Windows-Ausgabe während des Streamings stummschalten"
    ),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Streaming starten: Capture → Encoder → HTTP → Sonos."""
    _setup_logging(verbose)
    if codec not in ("flac", "mp3"):
        print("Codec muss flac oder mp3 sein.")
        raise typer.Exit(2)

    zone = sn.pick_device(device, ip)
    print(f"Ziel: {zone.player_name} ({zone.ip_address})")

    def on_event(kind: str, message: str) -> None:
        if kind == "started":
            print(f"Streaming: http://{engine._pc_ip}:{port}/stream.{codec} → {message}")
            if mute:
                print("Windows-Ausgabe stummgeschaltet (--no-mute zum Deaktivieren).")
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
        print("WARNUNG: Sonos hat den Stream nach 5 s nicht abgerufen.")

    print("Befehle: v <0-100> = Volume, p = Pause/Resume, q = Beenden (oder Ctrl+C)")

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
                        print("Pause.")
                    else:
                        zone.play()
                        print("Weiter.")
                except Exception as exc:
                    print(f"Fehler: {exc}")
            elif line.startswith("v "):
                try:
                    zone.volume = max(0, min(100, int(line[2:])))
                    print(f"Volume: {zone.volume}")
                except ValueError:
                    print("Nutzung: v <0-100>")
    except KeyboardInterrupt:
        pass
    finally:
        print("\nStoppe ...")
        engine.stop()
        print("Beendet.")


@app.command("tray")
def tray() -> None:
    """Als Tray-Icon laufen: Klick auf Speaker schaltet Streaming um."""
    _setup_logging(False)
    from .tray import main as tray_main

    tray_main()


if __name__ == "__main__":
    sys.exit(app())
