"""System-tray app: click a Sonos speaker to toggle system-audio streaming to it."""

import logging
import threading

import pystray
import soco
from PIL import Image, ImageDraw

from . import autostart, config, util
from . import mute as mt
from . import sonos as sn
from .engine import Engine

log = logging.getLogger(__name__)

GRAY = (140, 140, 140)
GREEN = (46, 160, 67)
BUSY = (200, 160, 40)
DISCOVERY_WAIT = 6  # seconds to wait for the first discovery before auto-reconnect


def _icon_image(color: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 56, 56), fill=color)
    return img


class TrayApp:
    def __init__(self) -> None:
        self._cfg = config.load()
        self.engine = Engine(mute=self._cfg["mute"], on_event=self._on_engine_event)
        self._zones: list[soco.SoCo] = []
        self._discovered = threading.Event()
        self._busy = threading.Lock()
        self._download_notified = False
        self._icon = pystray.Icon(
            "win2sonos", _icon_image(GRAY), "win2sonos - off", menu=self._build_menu()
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
            label = "(no speakers found)" if self._discovered.is_set() else "Searching..."
            speaker_items = [pystray.MenuItem(label, None, enabled=False)]
        return pystray.Menu(
            # Hidden default item: what a left-click on the icon does.
            pystray.MenuItem("Toggle", self._toggle_default, default=True, visible=False),
            pystray.MenuItem("Speaker", pystray.Menu(*speaker_items)),
            pystray.MenuItem("Refresh speakers", self._refresh_zones),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Mute Windows", self._toggle_mute, checked=lambda item: self._cfg["mute"]
            ),
            pystray.MenuItem(
                "Start with Windows",
                self._toggle_autostart,
                checked=lambda item: autostart.is_enabled(),
            ),
            pystray.MenuItem(
                "Add to Start menu",
                self._toggle_start_menu,
                checked=lambda item: autostart.has_start_menu_entry(),
            ),
            pystray.MenuItem("Allow through firewall...", self._open_firewall),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self._quit),
        )

    def _refresh_menu(self) -> None:
        self._icon.menu = self._build_menu()

    def _set_icon(self, color: tuple[int, int, int], tooltip: str) -> None:
        self._icon.icon = _icon_image(color)
        self._icon.title = tooltip

    def _on_engine_event(self, kind: str, message: str) -> None:
        if kind == "progress":
            if not self._download_notified:
                self._download_notified = True
                self._icon.notify(
                    "Downloading the audio encoder (one-time, ~90 MB). This takes a minute.",
                    "win2sonos",
                )
            self._set_icon(BUSY, f"win2sonos - downloading encoder {message}%")
            return
        if kind == "started":
            self._set_icon(GREEN, f"win2sonos -> {message}")
        elif kind == "stopped":
            self._set_icon(GRAY, "win2sonos - off")
        elif kind == "error":
            self._set_icon(GRAY, "win2sonos - error")
            self._icon.notify(message, "win2sonos")
        elif kind == "warning":
            self._icon.notify(message, "win2sonos")
        self._refresh_menu()

    def _refresh_zones(self, icon=None, item=None) -> None:
        def work() -> None:
            self._zones = sn.discover()
            self._discovered.set()
            self._refresh_menu()

        threading.Thread(target=work, daemon=True).start()

    def _default_zone(self) -> soco.SoCo | None:
        last = self._cfg.get("last_device")
        match = next((z for z in self._zones if z.player_name == last), None)
        if match is None and len(self._zones) == 1:
            match = self._zones[0]
        return match

    def _toggle_default(self, icon, item) -> None:
        if self.engine.zone:
            self._stop_stream()
            return
        zone = self._default_zone()
        if zone:
            self._start_stream(zone)
        elif not self._discovered.is_set():
            self._icon.notify("Still searching for speakers -- try again in a moment.", "win2sonos")
        else:
            self._icon.notify("Right-click the icon and pick a speaker.", "win2sonos")

    def _make_toggle(self, zone: soco.SoCo):
        def toggle(icon, item) -> None:
            if self.engine.zone and self.engine.zone.player_name == zone.player_name:
                self._stop_stream()
            else:
                self._start_stream(zone)

        return toggle

    def _start_stream(self, zone: soco.SoCo) -> None:
        # Claim the lock before spawning: a check-then-set inside the worker
        # let two quick clicks both start a stream.
        if not self._busy.acquire(blocking=False):
            return

        def work() -> None:
            self._set_icon(BUSY, f"win2sonos - connecting to {zone.player_name} ...")
            try:
                if self.engine.zone:
                    self.engine.stop()
                self.engine.start(zone)
                self._cfg["last_device"] = zone.player_name
                config.save(self._cfg)
            except Exception as exc:
                log.warning("tray: start failed: %s", exc)
                self._set_icon(GRAY, "win2sonos - error")
                self._icon.notify(str(exc), "win2sonos: start failed")
            finally:
                self._busy.release()
                self._refresh_menu()

        threading.Thread(target=work, daemon=True).start()

    def _stop_stream(self) -> None:
        if not self._busy.acquire(blocking=False):
            return

        def work() -> None:
            try:
                self.engine.stop()
            finally:
                self._busy.release()
                self._refresh_menu()

        threading.Thread(target=work, daemon=True).start()

    def _toggle_mute(self, icon, item) -> None:
        self._cfg["mute"] = not self._cfg["mute"]
        self.engine.mute = self._cfg["mute"]
        config.save(self._cfg)

    def _toggle_autostart(self, icon, item) -> None:
        autostart.set_enabled(not autostart.is_enabled())

    def _toggle_start_menu(self, icon, item) -> None:
        try:
            autostart.set_start_menu_entry(not autostart.has_start_menu_entry())
        except Exception as exc:
            log.warning("tray: start menu entry failed: %s", exc)
            self._icon.notify(f"Could not change the Start menu entry: {exc}", "win2sonos")
        self._refresh_menu()

    def _open_firewall(self, icon, item) -> None:
        if util.open_firewall(self.engine.port):
            self._icon.notify(
                "Firewall rule added. Pick the speaker again if it didn't play.", "win2sonos"
            )
        else:
            self._icon.notify("Cancelled -- admin permission is needed.", "win2sonos")

    def _shutdown(self) -> None:
        if self.engine.zone:
            self.engine.stop()
        self._icon.stop()

    def _quit(self, icon, item) -> None:
        self._shutdown()

    def run(self) -> None:
        mt.recover_stale()
        # Closing the console window must not leave Windows muted.
        util.on_console_close(self._shutdown)
        self._refresh_zones()

        def auto_reconnect() -> None:
            if not self._cfg.get("last_device") or not self._discovered.wait(DISCOVERY_WAIT):
                return
            zone = self._default_zone()
            if zone and zone.player_name == self._cfg["last_device"]:
                self._start_stream(zone)

        threading.Thread(target=auto_reconnect, daemon=True).start()
        self._icon.run(self._on_ready)

    def _on_ready(self, icon) -> None:
        icon.visible = True
        if self._cfg["hint_shown"]:
            return
        # Windows hides new tray icons behind the ^ arrow; tell first-time users once.
        icon.notify(
            "win2sonos is running in the system tray. Can't see the icon? Click the ^ arrow "
            "next to the clock. Left-click starts/stops streaming, right-click opens the menu.",
            "win2sonos",
        )
        self._cfg["hint_shown"] = True
        config.save(self._cfg)


def main() -> None:
    TrayApp().run()
