"""win2sonos CLI: Windows-System-Audio auf Sonos/SYMFONISK streamen."""

import asyncio
import logging
import sys
import threading
import time
import wave

import typer

from . import capture as cap
from . import sonos as sn
from . import util
from .encoder import Encoder
from .server import StreamServer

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
    pc_ip = util.get_lan_ip(zone.ip_address)
    ffmpeg = util.find_ffmpeg()
    log.debug("ffmpeg: %s", util.ffmpeg_version(ffmpeg))

    server = StreamServer("audio/flac" if codec == "flac" else "audio/mpeg", port)
    encoder = Encoder(ffmpeg, codec=codec, bitrate=bitrate, sink=server.push)
    capture = cap.LoopbackCapture(sink=encoder.feed, buffer_ms=buffer_ms)

    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True, name="aiohttp").start()
    asyncio.run_coroutine_threadsafe(server.start(), loop).result(timeout=10)

    if not util.port_reachable(pc_ip, port):
        print(util.firewall_hint(port))
        raise typer.Exit(1)

    encoder.start()
    capture.start()
    sn.play(zone, pc_ip, port, volume=volume, codec=codec)
    print(f"Streaming: http://{pc_ip}:{port}/stream.{codec} → {zone.player_name}")

    muter = None
    if mute:
        from .mute import SystemMute

        muter = SystemMute()
        muter.mute()
        print("Windows-Ausgabe stummgeschaltet (--no-mute zum Deaktivieren).")

    deadline = time.time() + 5
    while time.time() < deadline and server.client_count == 0:
        time.sleep(0.2)
    if server.client_count == 0:
        print("WARNUNG: Sonos hat den Stream nach 5 s nicht abgerufen.")
        print(util.firewall_hint(port))

    stopping = threading.Event()

    def watchdog() -> None:
        reattached = False
        while not stopping.wait(10):
            try:
                state = sn.transport_state(zone)
            except Exception as exc:
                log.warning("watchdog: Statusabfrage fehlgeschlagen: %s", exc)
                continue
            log.debug(
                "watchdog: transport=%s clients=%d enc_in=%d enc_out=%d",
                state,
                server.client_count,
                encoder.bytes_in,
                encoder.bytes_out,
            )
            if state == "STOPPED":
                if reattached:
                    print("Sonos erneut gestoppt — beende.")
                    stopping.set()
                    return
                print("Sonos unerwartet gestoppt — versuche Re-Attach ...")
                reattached = sn.reattach(zone, pc_ip, port, codec=codec)
                if not reattached:
                    print("Re-Attach fehlgeschlagen — beende.")
                    stopping.set()

    threading.Thread(target=watchdog, daemon=True, name="watchdog").start()
    print("Befehle: v <0-100> = Volume, p = Pause/Resume, q = Beenden (oder Ctrl+C)")

    try:
        while not stopping.is_set():
            try:
                line = input("> ").strip().lower()
            except EOFError:
                stopping.wait()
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
        stopping.set()
        print("\nStoppe ...")
        if muter:
            muter.restore()
        sn.stop(zone)
        capture.stop()
        encoder.stop()
        asyncio.run_coroutine_threadsafe(server.stop(), loop).result(timeout=5)
        loop.call_soon_threadsafe(loop.stop)
        print("Beendet.")


if __name__ == "__main__":
    sys.exit(app())
