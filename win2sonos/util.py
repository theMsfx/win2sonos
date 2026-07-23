"""LAN IP detection and ffmpeg locator/downloader."""

import hashlib
import logging
import os
import shutil
import socket
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

log = logging.getLogger(__name__)

FFMPEG_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def get_lan_ip(target_ip: str, target_port: int = 1400) -> str:
    """LAN IP of the interface that routes to target (UDP connect trick, no traffic sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target_ip, target_port))
        return s.getsockname()[0]
    finally:
        s.close()


def _app_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    d = Path(base) / "win2sonos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def find_ffmpeg() -> str:
    """Locate ffmpeg: PATH -> next to exe/script -> app dir -> download."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    here = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    for candidate in (
        here / "ffmpeg.exe",
        Path(sys.argv[0]).parent / "ffmpeg.exe",
        _app_dir() / "ffmpeg.exe",
    ):
        if candidate.is_file():
            return str(candidate)
    return download_ffmpeg()


def download_ffmpeg() -> str:
    """Download gyan.dev release-essentials build, verify sha256, extract ffmpeg.exe."""
    dest = _app_dir() / "ffmpeg.exe"
    zip_path = _app_dir() / "ffmpeg.zip"
    log.info("ffmpeg nicht gefunden — lade herunter (%s)", FFMPEG_ZIP_URL)
    print("ffmpeg wird heruntergeladen (einmalig, ~90 MB) ...")
    urllib.request.urlretrieve(FFMPEG_ZIP_URL, zip_path)
    expected = urllib.request.urlopen(FFMPEG_ZIP_URL + ".sha256").read().decode().split()[0]
    actual = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if actual.lower() != expected.lower():
        zip_path.unlink()
        raise RuntimeError(f"ffmpeg-Download: Checksumme falsch ({actual} != {expected})")
    with zipfile.ZipFile(zip_path) as zf:
        member = next(n for n in zf.namelist() if n.endswith("/bin/ffmpeg.exe"))
        with zf.open(member) as src, open(dest, "wb") as out:
            shutil.copyfileobj(src, out)
    zip_path.unlink()
    log.info("ffmpeg installiert: %s", dest)
    return str(dest)


def port_reachable(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def firewall_hint(port: int) -> str:
    return (
        f"Windows-Firewall blockiert vermutlich Port {port}. Freigeben mit (Admin-Konsole):\n"
        f'  netsh advfirewall firewall add rule name="win2sonos" '
        f"dir=in action=allow protocol=TCP localport={port}"
    )


def ffmpeg_version(path: str) -> str:
    out = subprocess.run([path, "-version"], capture_output=True, text=True, check=True)
    return out.stdout.splitlines()[0]
