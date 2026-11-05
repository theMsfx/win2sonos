"""Persisted tray settings: last speaker, mute preference."""

import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULTS = {"last_device": None, "mute": True, "autostart": False, "hint_shown": False}


def _path() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    d = Path(base) / "win2sonos"
    d.mkdir(parents=True, exist_ok=True)
    return d / "config.json"


def load() -> dict:
    p = _path()
    if not p.is_file():
        return dict(DEFAULTS)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("config: failed to read %s: %s", p, exc)
        return dict(DEFAULTS)
    if not isinstance(data, dict):
        return dict(DEFAULTS)
    return {**DEFAULTS, **data}


def save(data: dict) -> None:
    _path().write_text(json.dumps(data, indent=2), encoding="utf-8")
