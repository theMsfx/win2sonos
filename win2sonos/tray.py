"""System-tray app: click a Sonos speaker to toggle system-audio streaming to it."""

import logging
import threading

import pystray
import soco
from PIL import Image, ImageDraw

from . import autostart, config, sonos as sn
from .engine import Engine

log = logging.getLogger(__name__)

GRAY = (140, 140, 140)
GREEN = (46, 160, 67)
BUSY = (200, 160, 40)


def _icon_image(color: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 56, 56), fill=color)
    return img


class TrayApp:
    def __init__(self) -> None:
        self._cfg = config.load()
        self.engine = Engine(mute=self._cfg.get("mute", True), on_event=self._on_engine_event)
        self._zones: list[soco.SoCo] = []
        self._busy = False
        self._icon = pystray.Icon(
            "win2sonos", _icon_image(GRAY), "win2sonos — aus", menu=self._build_menu()
        )

    def _build_menu(self) -> pystray.Menu:
        active_name = self.engine.zone.player_name if self.engine.zone else None
        speaker_items = [
            pystray.MenuItem(
                z.player_name,
                self._make_toggle(z),
                checked=lambda item, z=z: active_name == z.player_name,
                radio=True,
            )
            for z in self._zones
        ]
        if not speaker_items:
            speaker_items = [pystray.MenuItem("(keine Speaker gefunden)", None, enabled=False)]
        return pystray.Menu(
            pystray.MenuItem("Speaker", pystray.Menu(*speaker_items)),
            pystray.MenuItem("Speaker aktualisieren", self._refresh_zones),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Windows stummschalten", self._toggle_mute, checked=lambda item: self._cfg["mute"]
            ),
            pystray.MenuItem(
                "Mit Windows starten",
                self._toggle_autostart,
                checked=lambda item: autostart.is_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Beenden", self._quit),
        )

    def _refresh_menu(self) -> None:
        self._icon.menu = self._build_menu()

    def _set_icon(self, color: tuple[int, int, int], tooltip: str) -> None:
        self._icon.icon = _icon_image(color)
        self._icon.title = tooltip

    def _on_engine_event(self, kind: str, message: str) -> None:
        if kind == "started":
            self._set_icon(GREEN, f"win2sonos → {message}")
        elif kind == "stopped":
            self._set_icon(GRAY, "win2sonos — aus")
        elif kind == "error":
            self._set_icon(GRAY, "win2sonos — Fehler")
            self._icon.notify(message, "win2sonos")
        elif kind == "warning":
            self._icon.notify(message, "win2sonos")
        self._refresh_menu()

    def _refresh_zones(self, icon=None, item=None) -> None:
        def work() -> None:
            self._zones = sn.discover()
            self._refresh_menu()

        threading.Thread(target=work, daemon=True).start()

    def _make_toggle(self, zone: soco.SoCo):
        def toggle(icon, item) -> None:
            if self._busy:
                return
            if self.engine.zone and self.engine.zone.player_name == zone.player_name:
                self._stop_stream()
            else:
                self._start_stream(zone)

        return toggle

    def _start_stream(self, zone: soco.SoCo) -> None:
        def work() -> None:
            self._busy = True
            self._set_icon(BUSY, f"win2sonos — verbinde zu {zone.player_name} ...")
            try:
                if self.engine.zone:
                    self.engine.stop()
                self.engine.start(zone)
                self._cfg["last_device"] = zone.player_name
                config.save(self._cfg)
            except Exception as exc:
                log.warning("tray: Start fehlgeschlagen: %s", exc)
                self._set_icon(GRAY, "win2sonos — Fehler")
                self._icon.notify(str(exc), "win2sonos: Start fehlgeschlagen")
            finally:
                self._busy = False
                self._refresh_menu()

        threading.Thread(target=work, daemon=True).start()

    def _stop_stream(self) -> None:
        def work() -> None:
            self._busy = True
            try:
                self.engine.stop()
            finally:
                self._busy = False
                self._refresh_menu()

        threading.Thread(target=work, daemon=True).start()

    def _toggle_mute(self, icon, item) -> None:
        self._cfg["mute"] = not self._cfg["mute"]
        self.engine.mute = self._cfg["mute"]
        config.save(self._cfg)

    def _toggle_autostart(self, icon, item) -> None:
        autostart.set_enabled(not autostart.is_enabled())

    def _quit(self, icon, item) -> None:
        if self.engine.zone:
            self.engine.stop()
        icon.stop()

    def run(self) -> None:
        self._refresh_zones()
        if self._cfg.get("last_device"):

            def try_last() -> None:
                for _ in range(20):  # wait up to ~4s for discovery
                    if self._zones:
                        break
                    threading.Event().wait(0.2)
                match = next(
                    (z for z in self._zones if z.player_name == self._cfg["last_device"]), None
                )
                if match:
                    self._start_stream(match)

            threading.Thread(target=try_last, daemon=True).start()
        self._icon.run()


def main() -> None:
    TrayApp().run()
