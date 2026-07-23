"""Sonos control via soco: discovery, play, watchdog."""

import logging
import time

import soco

log = logging.getLogger(__name__)


def discover(timeout: int = 5) -> list[soco.SoCo]:
    zones = soco.discover(timeout=timeout) or set()
    return sorted(zones, key=lambda z: z.player_name)


def pick_device(device: str | None, ip: str | None) -> soco.SoCo:
    if ip:
        return soco.SoCo(ip)
    zones = discover()
    if not zones:
        raise RuntimeError("Keine Sonos-Speaker gefunden (SSDP-Discovery leer).")
    if device:
        matches = [z for z in zones if device.lower() in z.player_name.lower()]
        if not matches:
            names = ", ".join(z.player_name for z in zones)
            raise RuntimeError(f"Kein Speaker passt zu '{device}'. Gefunden: {names}")
        if len(matches) > 1:
            names = ", ".join(z.player_name for z in matches)
            raise RuntimeError(f"'{device}' ist mehrdeutig: {names}")
        return matches[0]
    if len(zones) == 1:
        return zones[0]
    print("Mehrere Speaker gefunden:")
    for i, z in enumerate(zones, 1):
        print(f"  {i}) {z.player_name} ({z.ip_address})")
    while True:
        choice = input("Nummer wählen: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(zones):
            return zones[int(choice) - 1]


def stream_url(pc_ip: str, port: int, codec: str = "flac") -> str:
    # extension lets Sonos infer the MIME type; ts busts its URI cache
    return f"http://{pc_ip}:{port}/stream.{codec}?ts={int(time.time())}"


def play(
    zone: soco.SoCo, pc_ip: str, port: int, volume: int | None = None, codec: str = "flac"
) -> None:
    if volume is not None:
        zone.volume = volume
    url = stream_url(pc_ip, port, codec)
    log.info("sonos: play_uri %s on %r", url, zone.player_name)
    # force_radio rewrites to x-rincon-mp3radio:// which only decodes MP3;
    # FLAC must go as plain http URI.
    zone.play_uri(url, title="win2sonos", force_radio=(codec == "mp3"))


def transport_state(zone: soco.SoCo) -> str:
    return zone.get_current_transport_info().get("current_transport_state", "UNKNOWN")


def reattach(
    zone: soco.SoCo, pc_ip: str, port: int, attempts: int = 3, codec: str = "flac"
) -> bool:
    delay = 1.0
    for i in range(attempts):
        try:
            play(zone, pc_ip, port, codec=codec)
            return True
        except Exception as exc:
            log.warning("sonos: re-attach %d/%d failed: %s", i + 1, attempts, exc)
            time.sleep(delay)
            delay *= 2
    return False


def stop(zone: soco.SoCo) -> None:
    try:
        zone.stop()
    except Exception as exc:
        log.warning("sonos: stop failed: %s", exc)
