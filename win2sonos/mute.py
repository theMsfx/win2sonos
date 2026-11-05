"""Mute the local Windows output while streaming.

WASAPI loopback taps the mix before endpoint mute (verified empirically), so
muting the speaker silences the room but not the stream. pycaw/comtypes must
not share COM init with soundcard's MTA main thread, so all COM work lives in
one dedicated worker thread that also does the comtypes import.

While muted, the original mute state is persisted to disk. If the process dies
without restoring (crash, Task Manager), recover_stale() on the next launch
puts Windows back the way the user had it.
"""

import json
import logging
import queue
import threading
from pathlib import Path

from .util import app_dir

log = logging.getLogger(__name__)


def _state_file() -> Path:
    return app_dir() / "mute_state.json"


class SystemMute:
    def __init__(self, prev: bool | None = None) -> None:
        self._cmds: queue.Queue[bool | None] = queue.Queue()
        self._prev = prev
        self._thread = threading.Thread(target=self._worker, daemon=True, name="mute")
        self._thread.start()

    def _worker(self) -> None:
        try:
            from pycaw.pycaw import AudioUtilities  # COM init happens in this thread
        except Exception as exc:
            log.warning("mute: pycaw not available: %s", exc)
            return
        while True:
            cmd = self._cmds.get()
            if cmd is None:
                return
            try:
                vol = AudioUtilities.GetSpeakers().EndpointVolume
                if self._prev is None:
                    self._prev = bool(vol.GetMute())
                if cmd:
                    _state_file().write_text(json.dumps({"prev": self._prev}), encoding="utf-8")
                vol.SetMute(1 if cmd else int(self._prev), None)
                if not cmd:
                    _state_file().unlink(missing_ok=True)
                log.info("mute: Windows output %s", "muted" if cmd else "restored")
            except Exception as exc:
                log.warning("mute: failed: %s", exc)

    def mute(self) -> None:
        self._cmds.put(True)

    def restore(self) -> None:
        self._cmds.put(False)
        self._cmds.put(None)
        self._thread.join(timeout=3)


def recover_stale() -> bool:
    """Restore Windows mute left behind by a previous run that didn't clean up."""
    f = _state_file()
    if not f.is_file():
        return False
    try:
        prev = bool(json.loads(f.read_text(encoding="utf-8"))["prev"])
    except (OSError, ValueError, KeyError, TypeError):
        f.unlink(missing_ok=True)
        return False
    log.info("mute: restoring Windows mute state left over from an unclean exit")
    SystemMute(prev=prev).restore()
    return True
