# win2sonos

*Deutsche Version: [README_DE.md](README_DE.md)*

Streams your entire Windows system audio (browser, Spotify, games, everything) in real time to a Sonos or IKEA SYMFONISK speaker — a replacement for TuneBlade/SWYH.

- **One click:** tray icon, left-click toggles streaming to your last speaker.
- **Lossless:** FLAC by default, MP3 as a fallback for weak Wi-Fi.
- **Polite:** mutes the PC's own speakers while streaming and restores them afterwards, even after a crash.
- **Self-contained:** a single `.exe`; the audio encoder (ffmpeg) is fetched automatically on first run.

**Requirements:** Windows 10/11, a Sonos or SYMFONISK speaker on the same network. Python 3.11+ is only needed to run from source or build the exe.

## Quick start

1. **Download** `win2sonos.exe` from the [Releases page](https://github.com/theMsfx/Win2Sonos/releases). No installation, no Python needed.
2. **Double-click** it. A speaker icon appears in the system tray (bottom right). Windows often hides new icons behind the `^` arrow next to the clock; on the first start, a notification tells you so.
3. **Right-click** the icon → **Speaker** → pick your speaker. The icon turns green and your PC's sound now plays on the Sonos.
4. Next time, a simple **left-click** on the icon toggles the stream on/off for your last speaker.

On the very first start, the audio encoder (ffmpeg, ~90 MB) downloads once — a progress bar shows in the console window and the tray tooltip.

> **"Windows protected your PC" warning?** The exe isn't code-signed, so Windows SmartScreen warns about it. Click **More info → Run anyway**.

> **Windows Firewall prompt?** Click **Allow** (at least for *Private networks*) — the speaker has to connect to your PC.

## Support

win2sonos is free, open source and built in spare time, fueled by coffee ☕ and the dream of never buying another smart speaker just to hear the PC in the kitchen.

If it saved you a cable, a subscription or a few nerves, a tip keeps the bits flowing — delivered with 0 ms latency and zero silence-padding:

☕ [buymeacoffee.com/themsfx](https://buymeacoffee.com/themsfx) · 💛 [ko-fi.com/themsfx](https://ko-fi.com/themsfx)

A ⭐ on GitHub is free and works nearly as well.

## How it works

WASAPI loopback captures the default output device -> ffmpeg encodes live (FLAC, optionally MP3) -> local HTTP server (`:8901`) -> Sonos plays the stream via UPnP/AVTransport.

**Latency: 2–5 seconds.** Built for music and podcasts — not for video lip-sync.

## Tray App

Starts when you double-click the exe (or run `win2sonos` / `win2sonos tray`).

Icon colors: gray = off, green = streaming, yellow = connecting/downloading.

- **Left-click** — start/stop streaming to the last-used speaker (or the only one, if you have just one).
- **Right-click** — menu:
  - **Speaker** — all discovered Sonos speakers; click one to stream to it, click the active one again to stop.
  - **Refresh speakers** — search the network again.
  - **Mute Windows** — silence the PC's own speakers while streaming (on by default).
  - **Start with Windows** — launch automatically at login.
  - **Add to Start menu** — creates a Start menu entry so you can find it again.
  - **Allow through firewall...** — fixes the most common "no sound" cause (asks for admin permission).
  - **Quit** — stops streaming, un-mutes Windows, exits.

The last speaker is remembered and reconnected automatically on the next start. Closing the console window is safe: streaming stops and Windows is un-muted before the app exits.

## Troubleshooting

| Problem | Fix |
|---|---|
| **Speaker shows "connected" but no sound / tray says "never fetched the stream"** | Firewall is blocking. Tray menu → **Allow through firewall...** (or run `win2sonos firewall`), then pick the speaker again. |
| **"(no speakers found)"** | PC and speaker must be on the same network. Guest Wi-Fi, VPNs, and separate "IoT" networks block discovery. Disconnect the VPN, then **Refresh speakers**. |
| **Windows is still muted** | Start win2sonos again — it restores the mute state left behind by a crash. Or un-mute in Windows sound settings. |
| **Some apps aren't heard** | Apps using "exclusive mode" (some games/audio players) bypass the Windows mixer and can't be captured. Turn off exclusive mode in that app. |
| **Sound is 2–5 s behind** | Normal for this method. Not suitable for video sync. |
| **"Port already in use"** | win2sonos is already running — look for the icon in the tray. |

## Command line

```
win2sonos                          # start the tray app (same as double-click)
win2sonos --version                # show version
win2sonos list                     # show speakers on the network
win2sonos start --device Office    # stream in the console (a name substring is enough)
win2sonos firewall                 # allow through the Windows firewall (asks for admin)
win2sonos debug-capture --seconds 10 --out test.wav   # capture test
```

`start` options:

| Option | Default | Description |
|---|---|---|
| `--device <name>` | – | speaker by name substring (case-insensitive) |
| `--ip <addr>` | – | speaker IP directly, no discovery |
| `--codec flac\|mp3` | `flac` | MP3 (`--bitrate 320`) for weak Wi-Fi |
| `--volume 0-100` | – | starting volume |
| `--mute/--no-mute` | `--mute` | mute Windows output while streaming |
| `--port <n>` | `8901` | HTTP port |
| `--buffer-ms <n>` | `200` | capture buffer |
| `--verbose` | off | debug logging |

Without `--device`/`--ip`: if exactly one speaker is found, it's used; with multiple, you get a selection prompt.

Runtime commands: `v <0-100>` = volume, `p` = pause/resume, `q` or Ctrl+C = quit (stops the speaker and restores Windows mute).

## Firewall

The speaker connects to your PC on TCP port 8901. If it can't, win2sonos warns after a few seconds. Easiest fix: tray menu **Allow through firewall...** or `win2sonos firewall` — Windows shows an admin permission prompt; nothing changes without your OK. Manual equivalent in an admin console:

```
netsh advfirewall firewall add rule name="win2sonos" dir=in action=allow protocol=TCP localport=8901
```

## Limitations & known issues

- **Latency 2–5 s** — no video sync.
- **Exclusive-mode apps** bypass the Windows mixer -> nothing to capture. Not fixable.
- **Mute after a crash:** if win2sonos is killed hard (Task Manager, crash), Windows stays muted until win2sonos starts again — it then restores the previous state automatically.
- **Device switching:** capture automatically follows the default output device (brief glitch when switching).
- **Sonos groups:** not actively supported; if the group coordinator plays the stream, Sonos distributes it to the group on its own.
- Sonos may show a running but meaningless time display during the FLAC live stream — cosmetic.
- If someone stops playback in the Sonos app, win2sonos attempts a re-attach, then stops.

## Running from source

Needs Python 3.11 or newer and Git.

```
git clone https://github.com/theMsfx/Win2Sonos.git
cd Win2Sonos
python -m venv .venv
.venv\Scripts\activate
pip install -e .
win2sonos                # tray app (or: python -m win2sonos)
```

## Building the exe yourself

Needs Python 3.11 or newer. Run in the project folder:

```
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
pyinstaller --onefile --name win2sonos run.py
```

- **Result:** `dist\win2sonos.exe` (~35 MB, single file, no console flags needed).
- **Check it:** `dist\win2sonos.exe --version`
- **ffmpeg isn't bundled:** it downloads on first use into `%LOCALAPPDATA%\win2sonos\` (checksum verified) unless `ffmpeg` is already on your PATH.
- **Clean rebuild:** delete `build\`, `dist\` and the generated `win2sonos.spec` first.
- **Antivirus false positives** are common with unsigned PyInstaller exes; building it yourself is the way to verify what you run.

## Development

```
pytest                          # tests
ruff check . && ruff format .   # lint/format
```

Structure: `capture.py` (WASAPI loopback + silence pacer), `encoder.py` (ffmpeg), `server.py` (aiohttp `/stream.flac`), `sonos.py` (soco), `mute.py` (pycaw + crash recovery), `buffer.py` (ring buffer), `util.py` (LAN IP, ffmpeg download, firewall fix, console-close hook), `engine.py` (capture->encoder->server->Sonos pipeline, used by CLI and tray), `tray.py` (pystray), `config.py` (tray settings), `autostart.py` (autostart + Start menu).

## License

MIT License

Copyright (c) 2026 theMsfx

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
