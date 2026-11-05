# win2sonos

*Deutsche Version: [README_DE.md](README_DE.md)*

Streams your entire Windows system audio (browser, Spotify, games, everything) in real time to a Sonos or IKEA SYMFONISK speaker — a replacement for TuneBlade/SWYH.

## Support

Does the stream run more reliably for you than your Wi-Fi connection to your neighbor? Then feel free to send a virtual coffee ⚡ down the line — 100% latency-free, guaranteed no silence-padding:

☕ [buymeacoffee.com/themsfx](https://buymeacoffee.com/themsfx) · 💛 [ko-fi.com/themsfx](https://ko-fi.com/themsfx)

## How it works

WASAPI loopback captures the default output device -> ffmpeg encodes live (FLAC, optionally MP3) -> local HTTP server (`:8901`) -> Sonos plays the stream via UPnP/AVTransport.

**Latency: 2–5 seconds.** Built for music and podcasts — not for video lip-sync.

## Building the exe yourself

```
python -m venv .venv && .venv\Scripts\activate
pip install -e .[dev]
pyinstaller --onefile --name win2sonos run.py
```

Result: `dist\win2sonos.exe`, ~35 MB, no Python needed on the target system. ffmpeg isn't bundled — it downloads automatically on the first `start` (see below).

## Installation

Prebuilt exe: `dist\win2sonos.exe` — no Python required. On the first `start`, ffmpeg is downloaded automatically (~90 MB, gyan.dev, checksum verified) into `%LOCALAPPDATA%\win2sonos\`.

From source:

```
python -m venv .venv && .venv\Scripts\activate
pip install -e .[dev]
```

## Usage

```
win2sonos --version                # show version
win2sonos list                     # show speakers on the network
win2sonos start --device Office    # stream (a name substring is enough)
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

## Tray App

```
win2sonos tray
```

Icon in the system tray (gray = off, green = streaming, yellow = connecting). Right-click opens the menu:

- **Speaker** — submenu with all discovered Sonos devices; clicking one starts/switches the stream to it, clicking the active one again stops it.
- **Refresh speakers** — re-run discovery.
- **Mute Windows** — checkbox, controls `--mute` behavior.
- **Start with Windows** — checkbox, sets/removes the autostart registry entry (`HKCU\...\Run`).
- **Quit** — stops the stream, restores mute, closes the app.

The most recently used speaker is remembered (`%LOCALAPPDATA%\win2sonos\config.json`) and automatically reconnected the next time the tray app starts.

Uses the same engine as `start` — the console window stays visible on purpose (debuggability), no `--noconsole` build.

## Firewall

The Sonos needs to reach the PC on the stream port. If a warning appears at startup, allow it in an **admin** console:

```
netsh advfirewall firewall add rule name="win2sonos" dir=in action=allow protocol=TCP localport=8901
```

## Limitations & known issues

- **Latency 2–5 s** — no video sync.
- **Exclusive-mode apps** (some audio players/games) bypass the Windows mixer -> nothing to capture. Not fixable.
- **Mute behavior:** if the process is hard-killed (Task Manager), Windows stays muted — unmute manually in Sound settings. `q`/Ctrl+C restores the state correctly.
- **Device switching:** capture automatically follows the default output device (brief glitch when switching).
- **Sonos groups:** not actively supported; if the group coordinator plays the stream, Sonos distributes it to the group on its own.
- Sonos may show a running but meaningless time display during the FLAC live stream — cosmetic.
- If someone stops playback in the Sonos app, win2sonos attempts a single re-attach, then shuts itself down.

## Development

```
pytest                          # tests
ruff check . && ruff format .   # lint/format
pyinstaller --onefile --name win2sonos run.py   # build exe (dist\win2sonos.exe)
```

Structure: `capture.py` (WASAPI loopback + silence pacer), `encoder.py` (ffmpeg), `server.py` (aiohttp `/stream.flac`), `sonos.py` (soco), `mute.py` (pycaw), `buffer.py` (ring buffer), `util.py` (LAN IP, ffmpeg locator), `engine.py` (capture->encoder->server->Sonos pipeline, used by CLI and tray), `tray.py` (pystray), `config.py`/`autostart.py` (tray settings, registry autostart).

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
