"""LAN IP detection, ffmpeg locator/downloader, firewall fix, console-close hook."""

import ctypes
import hashlib
import logging
import os
import shutil
import socket
import sys
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

FFMPEG_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FIREWALL_RULE = "win2sonos"

Progress = Callable[[int], None]  # percent 0..100


def get_lan_ip(target_ip: str, target_port: int = 1400) -> str:
    """LAN IP of the interface that routes to target (UDP connect trick, no traffic sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target_ip, target_port))
        return s.getsockname()[0]
    finally:
        s.close()


def app_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    d = Path(base) / "win2sonos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def find_ffmpeg(progress: Progress | None = None) -> str:
    """Locate ffmpeg: PATH -> next to exe/script -> app dir -> download."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    here = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    for candidate in (
        here / "ffmpeg.exe",
        Path(sys.argv[0]).parent / "ffmpeg.exe",
        app_dir() / "ffmpeg.exe",
    ):
        if candidate.is_file():
            return str(candidate)
    return download_ffmpeg(progress)


def download_ffmpeg(progress: Progress | None = None) -> str:
    """Download gyan.dev release-essentials build, verify sha256, extract ffmpeg.exe.

    Shows a console progress bar; `progress` (if given) gets percent updates in
    5% steps, e.g. for a tray tooltip.
    """
    dest = app_dir() / "ffmpeg.exe"
    zip_path = app_dir() / "ffmpeg.zip"
    log.info("ffmpeg not found -- downloading (%s)", FFMPEG_ZIP_URL)
    print("Downloading audio encoder (ffmpeg, one-time, ~90 MB) ...")
    last = [-1]

    def hook(blocks: int, block_size: int, total: int) -> None:
        if total <= 0:
            return
        pct = min(100, blocks * block_size * 100 // total)
        if pct == last[0]:
            return
        last[0] = pct
        bar = "#" * (pct // 4)
        print(f"\r  [{bar:<25}] {pct:3d}%", end="", flush=True)
        if progress and pct % 5 == 0:
            progress(pct)

    try:
        urllib.request.urlretrieve(FFMPEG_ZIP_URL, zip_path, reporthook=hook)
    finally:
        print()
    expected = urllib.request.urlopen(FFMPEG_ZIP_URL + ".sha256").read().decode().split()[0]
    with open(zip_path, "rb") as f:  # streamed: don't hold the ~90 MB zip in RAM
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual.lower() != expected.lower():
        zip_path.unlink()
        raise RuntimeError(f"ffmpeg download: checksum mismatch ({actual} != {expected})")
    with zipfile.ZipFile(zip_path) as zf:
        member = next(n for n in zf.namelist() if n.endswith("/bin/ffmpeg.exe"))
        with zf.open(member) as src, open(dest, "wb") as out:
            shutil.copyfileobj(src, out)
    zip_path.unlink()
    log.info("ffmpeg installed: %s", dest)
    return str(dest)


def firewall_hint(port: int) -> str:
    return (
        "The speaker never fetched the stream -- most likely the Windows firewall "
        f"blocks port {port}.\n"
        "Fix: run 'win2sonos firewall' (or tray menu 'Allow through firewall'). "
        "Windows will ask for admin permission."
    )


def open_firewall(port: int) -> bool:
    """Add an inbound allow rule via netsh, elevated through the Windows UAC prompt.

    The UAC dialog is the user's explicit consent; nothing runs elevated without it.
    Returns True if the elevated process was launched (user clicked Yes).
    """
    args = (
        f'advfirewall firewall add rule name="{FIREWALL_RULE}" '
        f"dir=in action=allow protocol=TCP localport={int(port)}"
    )
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "netsh", args, None, 0)
    return rc > 32


CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT = 2, 5, 6
_console_handlers: list = []  # keep ctypes callbacks alive


def on_console_close(cleanup: Callable[[], None]) -> None:
    """Run `cleanup` when the console window is closed (X button), logoff, or shutdown.

    Windows gives ~5 s for this before killing the process -- enough to unmute
    Windows and stop the speaker. Ctrl+C is left to Python's KeyboardInterrupt.
    """
    handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)

    def handler(event: int) -> bool:
        if event in (CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT):
            try:
                cleanup()
            except Exception as exc:
                log.warning("console-close cleanup failed: %s", exc)
            return True
        return False

    cb = handler_type(handler)
    _console_handlers.append(cb)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(cb, True)
