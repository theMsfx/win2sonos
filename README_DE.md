# win2sonos

*English version: [README.md](README.md)*

Streamt das komplette Windows-System-Audio (Browser, Spotify, Spiele, alles) in Echtzeit auf einen Sonos- oder IKEA-SYMFONISK-Speaker — Ersatz für TuneBlade/SWYH.

## Unterstützung

Läuft der Stream bei dir stabiler als deine WLAN-Verbindung zum Nachbarn? Dann darf gerne ein virtueller Kaffee ⚡ durch die Leitung fließen — dann aber 100 % latenzfrei, garantiert ohne Silence-Padding:

☕ [buymeacoffee.com/themsfx](https://buymeacoffee.com/themsfx) · 💛 [ko-fi.com/themsfx](https://ko-fi.com/themsfx)

## Funktionsweise

WASAPI-Loopback nimmt das Default-Ausgabegerät auf → ffmpeg encodiert live (FLAC, optional MP3) → lokaler HTTP-Server (`:8901`) → Sonos spielt den Stream per UPnP/AVTransport ab.

**Latenz: 2–5 Sekunden.** Für Musik und Podcasts gedacht — nicht für Video-Lippensync.

## Exe selbst bauen

```
python -m venv .venv && .venv\Scripts\activate
pip install -e .[dev]
pyinstaller --onefile --name win2sonos run.py
```

Ergebnis: `dist\win2sonos.exe`, ~35 MB, kein Python auf dem Zielsystem nötig. ffmpeg wird nicht mit eingebettet — lädt sich beim ersten `start` automatisch nach (siehe unten).

## Installation

Fertige exe: `dist\win2sonos.exe` — kein Python nötig. Beim ersten `start` wird ffmpeg automatisch heruntergeladen (~90 MB, gyan.dev, Checksumme wird geprüft) nach `%LOCALAPPDATA%\win2sonos\`.

Aus dem Quellcode:

```
python -m venv .venv && .venv\Scripts\activate
pip install -e .[dev]
```

## Benutzung

```
win2sonos --version                # Version anzeigen
win2sonos list                     # Speaker im Netzwerk anzeigen
win2sonos start --device Büro      # Streamen (Name-Substring reicht)
win2sonos debug-capture --seconds 10 --out test.wav   # Capture-Test
```

`start`-Optionen:

| Option | Default | Beschreibung |
|---|---|---|
| `--device <name>` | – | Speaker per Namens-Substring (case-insensitive) |
| `--ip <addr>` | – | Speaker-IP direkt, ohne Discovery |
| `--codec flac\|mp3` | `flac` | MP3 (`--bitrate 320`) für schwache WLANs |
| `--volume 0-100` | – | Startlautstärke |
| `--mute/--no-mute` | `--mute` | Windows-Ausgabe während des Streamings stummschalten |
| `--port <n>` | `8901` | HTTP-Port |
| `--buffer-ms <n>` | `200` | Capture-Puffer |
| `--verbose` | aus | Debug-Logging |

Ohne `--device`/`--ip`: bei genau einem gefundenen Speaker wird dieser genommen, bei mehreren gibt es eine Auswahl.

Laufzeit-Befehle: `v <0-100>` = Lautstärke, `p` = Pause/Weiter, `q` oder Ctrl+C = Beenden (stoppt den Speaker und hebt den Windows-Mute wieder auf).

## Tray-App

```
win2sonos tray
```

Icon im System-Tray (grau = aus, grün = streamt, gelb = verbindet). Rechtsklick öffnet das Menü:

- **Speaker** — Untermenü mit allen gefundenen Sonos-Geräten; Klick auf einen startet/wechselt den Stream dorthin, erneuter Klick auf den aktiven stoppt ihn.
- **Speaker aktualisieren** — Discovery neu ausführen.
- **Windows stummschalten** — Checkbox, steuert `--mute`-Verhalten.
- **Mit Windows starten** — Checkbox, legt/entfernt den Autostart-Registry-Eintrag (`HKCU\...\Run`).
- **Beenden** — stoppt den Stream, hebt den Mute auf, schließt die App.

Der zuletzt genutzte Speaker wird gemerkt (`%LOCALAPPDATA%\win2sonos\config.json`) und beim nächsten Start der Tray-App automatisch wieder verbunden.

Nutzt dieselbe Engine wie `start` — Konsolenfenster bleibt bewusst sichtbar (Debugbarkeit), kein `--noconsole`-Build.

## Firewall

Der Sonos muss den PC auf dem Stream-Port erreichen. Falls beim Start eine Warnung kommt, in einer **Admin**-Konsole freigeben:

```
netsh advfirewall firewall add rule name="win2sonos" dir=in action=allow protocol=TCP localport=8901
```

## Grenzen & bekannte Punkte

- **Latenz 2–5 s** — kein Video-Sync.
- **Exclusive-Mode-Apps** (manche Audio-Player/Spiele) umgehen den Windows-Mixer → nichts zu capturen. Nicht lösbar.
- **Mute-Verhalten:** Wird der Prozess hart beendet (Task-Manager), bleibt Windows stumm — in den Sound-Einstellungen manuell entmuten. `q`/Ctrl+C stellt den Zustand korrekt wieder her.
- **Gerätewechsel:** Capture folgt dem Default-Ausgabegerät automatisch (kurzer Aussetzer beim Umschalten).
- **Sonos-Gruppen:** Nicht aktiv unterstützt; spielt der Gruppen-Coordinator den Stream, verteilt Sonos ihn selbst an die Gruppe.
- Sonos zeigt beim FLAC-Livestream eine sinnlose Laufzeit an — kosmetisch.
- Stoppt jemand die Wiedergabe in der Sonos-App, versucht win2sonos einmal ein Re-Attach, danach beendet es sich.

## Entwicklung

```
pytest                          # Tests
ruff check . && ruff format .   # Lint/Format
pyinstaller --onefile --name win2sonos run.py   # exe bauen (dist\win2sonos.exe)
```

Struktur: `capture.py` (WASAPI-Loopback + Silence-Taktgeber), `encoder.py` (ffmpeg), `server.py` (aiohttp `/stream.flac`), `sonos.py` (soco), `mute.py` (pycaw), `buffer.py` (Ringpuffer), `util.py` (LAN-IP, ffmpeg-Locator), `engine.py` (Capture→Encoder→Server→Sonos-Pipeline, von CLI und Tray genutzt), `tray.py` (pystray), `config.py`/`autostart.py` (Tray-Settings, Registry-Autostart).

## Lizenz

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
