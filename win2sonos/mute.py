"""Mute the local Windows output while streaming.

WASAPI loopback taps the mix before endpoint mute (verified empirically), so
muting the speaker silences the room but not the stream. pycaw/comtypes must
not share COM init with soundcard's MTA main thread, so all COM work lives in
one dedicated worker thread that also does the comtypes import.
"""

import logging
import queue
import threading

log = logging.getLogger(__name__)


class SystemMute:
    def __init__(self) -> None:
        self._cmds: queue.Queue[bool | None] = queue.Queue()
        self._prev: bool | None = None
        self._thread = threading.Thread(target=self._worker, daemon=True, name="mute")
        self._thread.start()

    def _worker(self) -> None:
        try:
            from pycaw.pycaw import AudioUtilities  # COM init happens in this thread
        except Exception as exc:
            log.warning("mute: pycaw nicht verfügbar: %s", exc)
            return
        while True:
            cmd = self._cmds.get()
            if cmd is None:
                return
            try:
                vol = AudioUtilities.GetSpeakers().EndpointVolume
                if self._prev is None:
                    self._prev = bool(vol.GetMute())
                vol.SetMute(1 if cmd else int(self._prev), None)
                log.info("mute: Windows-Ausgabe %s", "stumm" if cmd else "wiederhergestellt")
            except Exception as exc:
                log.warning("mute: fehlgeschlagen: %s", exc)

    def mute(self) -> None:
        self._cmds.put(True)

    def restore(self) -> None:
        self._cmds.put(False)
        self._cmds.put(None)
        self._thread.join(timeout=3)
