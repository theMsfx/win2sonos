"""Windows integration: autostart (HKCU Run key) and Start menu shortcut."""

import os
import subprocess
import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "win2sonos"


def _target() -> tuple[str, str]:
    """(executable, arguments) that launch the tray app."""
    if getattr(sys, "frozen", False):
        return sys.executable, "tray"
    return sys.executable, "-m win2sonos tray"


def _command() -> str:
    exe, args = _target()
    return f'"{exe}" {args}'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False


def set_enabled(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _command())
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass


def _start_menu_link() -> Path:
    programs = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return programs / "win2sonos.lnk"


def has_start_menu_entry() -> bool:
    return _start_menu_link().is_file()


def set_start_menu_entry(enabled: bool) -> None:
    link = _start_menu_link()
    if not enabled:
        link.unlink(missing_ok=True)
        return
    exe, args = _target()
    # Paths go in via environment variables, never spliced into the script text.
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:W2S_LNK);"
        "$s.TargetPath = $env:W2S_EXE; $s.Arguments = $env:W2S_ARGS;"
        "$s.Description = 'Stream Windows audio to Sonos'; $s.Save()"
    )
    env = {**os.environ, "W2S_LNK": str(link), "W2S_EXE": exe, "W2S_ARGS": args}
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        env=env,
        check=True,
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
