# win2sonos

*English version: [README.md](README.md)*

Streamt das komplette Windows-System-Audio (Browser, Spotify, Spiele, alles) in Echtzeit auf einen Sonos- oder IKEA-SYMFONISK-Speaker — Ersatz für TuneBlade/SWYH.

- **Ein Klick:** Tray-Symbol, Linksklick schaltet den Stream zum zuletzt genutzten Lautsprecher um.
- **Verlustfrei:** standardmäßig FLAC, MP3 als Ausweichlösung bei schwachem WLAN.
- **Rücksichtsvoll:** schaltet die PC-Lautsprecher während des Streamings stumm und danach wieder laut — auch nach einem Absturz.
- **Eigenständig:** eine einzelne `.exe`; der Audio-Encoder (ffmpeg) wird beim ersten Start automatisch geladen.

**Voraussetzungen:** Windows 10/11 und ein Sonos- oder SYMFONISK-Lautsprecher im selben Netzwerk. Python 3.11+ braucht man nur zum Ausführen aus dem Quellcode oder zum Bauen der exe.

## Schnellstart

1. **Herunterladen:** `win2sonos.exe` von der [Releases-Seite](https://github.com/theMsfx/Win2Sonos/releases). Keine Installation, kein Python nötig.
2. **Doppelklicken.** Im Infobereich der Taskleiste (unten rechts) erscheint ein Lautsprecher-Symbol. Windows versteckt neue Symbole oft hinter dem `^`-Pfeil neben der Uhr; beim ersten Start weist eine Benachrichtigung darauf hin.
3. **Rechtsklick** auf das Symbol → **Speaker** → Lautsprecher wählen. Das Symbol wird grün, der PC-Sound läuft jetzt über den Sonos.
4. Beim nächsten Mal genügt ein **Linksklick** auf das Symbol, um den Stream zum zuletzt genutzten Lautsprecher ein-/auszuschalten.

Beim allerersten Start wird einmalig der Audio-Encoder (ffmpeg, ~90 MB) heruntergeladen — ein Fortschrittsbalken erscheint im Konsolenfenster und im Tooltip des Symbols.

> **Warnung „Der Computer wurde durch Windows geschützt"?** Die exe ist nicht signiert, daher warnt Windows SmartScreen. Auf **Weitere Informationen → Trotzdem ausführen** klicken.

> **Abfrage der Windows-Firewall?** Auf **Zulassen** klicken (mindestens für *Private Netzwerke*) — der Lautsprecher muss sich mit dem PC verbinden können.

## Unterstützung

win2sonos ist kostenlos, Open Source und entsteht in der Freizeit — angetrieben von Kaffee ☕ und dem Traum, nie wieder einen Smart Speaker zu kaufen, nur um den PC in der Küche zu hören.

Wenn dir das Tool ein Kabel, ein Abo oder ein paar Nerven gespart hat, hält ein Trinkgeld die Bits am Fließen — geliefert mit 0 ms Latenz und garantiert ohne Silence-Padding:

☕ [buymeacoffee.com/themsfx](https://buymeacoffee.com/themsfx) · 💛 [ko-fi.com/themsfx](https://ko-fi.com/themsfx)

Ein ⭐ auf GitHub ist gratis und wirkt fast genauso gut.

## Funktionsweise

WASAPI-Loopback nimmt das Default-Ausgabegerät auf → ffmpeg encodiert live (FLAC, optional MP3) → lokaler HTTP-Server (`:8901`) → Sonos spielt den Stream per UPnP/AVTransport ab.

**Latenz: 2–5 Sekunden.** Für Musik und Podcasts gedacht — nicht für Video-Lippensync.

## Tray-App

Startet per Doppelklick auf die exe (oder `win2sonos` / `win2sonos tray`).

Symbolfarben: grau = aus, grün = streamt, gelb = verbindet/lädt herunter.

- **Linksklick** — Stream zum zuletzt genutzten Lautsprecher starten/stoppen (oder zum einzigen, falls nur einer vorhanden ist).
- **Rechtsklick** — Menü:
  - **Speaker** — alle gefundenen Sonos-Lautsprecher; Klick startet den Stream dorthin, erneuter Klick auf den aktiven stoppt ihn.
  - **Refresh speakers** — Netzwerk erneut durchsuchen.
  - **Mute Windows** — PC-eigene Lautsprecher während des Streamings stumm (standardmäßig an).
  - **Start with Windows** — beim Anmelden automatisch starten.
  - **Add to Start menu** — legt einen Startmenü-Eintrag an, damit man das Programm wiederfindet.
  - **Allow through firewall...** — behebt die häufigste Ursache für „kein Ton" (fragt nach Admin-Rechten).
  - **Quit** — stoppt den Stream, hebt die Stummschaltung auf, beendet die App.

Der zuletzt genutzte Lautsprecher wird gemerkt und beim nächsten Start automatisch wieder verbunden. Das Konsolenfenster zu schließen ist unbedenklich: Der Stream wird gestoppt und Windows vor dem Beenden wieder lautgeschaltet.

## Fehlerbehebung

| Problem | Lösung |
|---|---|
| **Lautsprecher „verbunden", aber kein Ton / Meldung „never fetched the stream"** | Die Firewall blockiert. Tray-Menü → **Allow through firewall...** (oder `win2sonos firewall`), dann den Lautsprecher erneut wählen. |
| **„(no speakers found)"** | PC und Lautsprecher müssen im selben Netzwerk sein. Gast-WLAN, VPN und separate „IoT"-Netze verhindern die Suche. VPN trennen, dann **Refresh speakers**. |
| **Windows bleibt stumm** | win2sonos erneut starten — es stellt den Zustand nach einem Absturz automatisch wieder her. Oder in den Windows-Soundeinstellungen lautschalten. |
| **Manche Apps sind nicht zu hören** | Apps im „exklusiven Modus" (manche Spiele/Audio-Player) umgehen den Windows-Mixer und lassen sich nicht aufnehmen. Exklusiven Modus in der App abschalten. |
| **Ton 2–5 s verzögert** | Bei diesem Verfahren normal. Nicht für Video-Synchronität geeignet. |
| **„Port already in use"** | win2sonos läuft bereits — nach dem Symbol im Infobereich schauen. |

## Kommandozeile

```
win2sonos                          # Tray-App starten (wie Doppelklick)
win2sonos --version                # Version anzeigen
win2sonos list                     # Speaker im Netzwerk anzeigen
win2sonos start --device Büro      # Streamen in der Konsole (Name-Substring reicht)
win2sonos firewall                 # Freigabe in der Windows-Firewall (fragt nach Admin-Rechten)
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

## Firewall

Der Lautsprecher verbindet sich über TCP-Port 8901 mit dem PC. Klappt das nicht, warnt win2sonos nach wenigen Sekunden. Einfachste Lösung: Tray-Menü **Allow through firewall...** oder `win2sonos firewall` — Windows zeigt eine Admin-Abfrage; ohne deine Zustimmung ändert sich nichts. Manuell in einer Admin-Konsole:

```
netsh advfirewall firewall add rule name="win2sonos" dir=in action=allow protocol=TCP localport=8901
```

## Grenzen & bekannte Punkte

- **Latenz 2–5 s** — kein Video-Sync.
- **Exclusive-Mode-Apps** umgehen den Windows-Mixer → nichts zu capturen. Nicht lösbar.
- **Stumm nach Absturz:** Wird win2sonos hart beendet (Task-Manager, Absturz), bleibt Windows stumm, bis win2sonos erneut startet — dann wird der vorherige Zustand automatisch wiederhergestellt.
- **Gerätewechsel:** Capture folgt dem Default-Ausgabegerät automatisch (kurzer Aussetzer beim Umschalten).
- **Sonos-Gruppen:** Nicht aktiv unterstützt; spielt der Gruppen-Coordinator den Stream, verteilt Sonos ihn selbst an die Gruppe.
- Sonos zeigt beim FLAC-Livestream eine sinnlose Laufzeit an — kosmetisch.
- Stoppt jemand die Wiedergabe in der Sonos-App, versucht win2sonos ein Re-Attach und stoppt danach.

## Aus dem Quellcode starten

Benötigt Python 3.11 oder neuer und Git.

```
git clone https://github.com/theMsfx/Win2Sonos.git
cd Win2Sonos
python -m venv .venv
.venv\Scripts\activate
pip install -e .
win2sonos                # Tray-App (oder: python -m win2sonos)
```

## Exe selbst bauen

Benötigt Python 3.11 oder neuer. Im Projektordner ausführen:

```
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
pyinstaller --onefile --name win2sonos run.py
```

- **Ergebnis:** `dist\win2sonos.exe` (~35 MB, einzelne Datei, keine Konsolen-Optionen nötig).
- **Prüfen:** `dist\win2sonos.exe --version`
- **ffmpeg ist nicht eingebettet:** es wird bei der ersten Nutzung nach `%LOCALAPPDATA%\win2sonos\` geladen (Checksumme geprüft), sofern `ffmpeg` nicht schon im PATH liegt.
- **Sauberer Neubau:** vorher `build\`, `dist\` und die erzeugte `win2sonos.spec` löschen.
- **Virenscanner-Fehlalarme** sind bei unsignierten PyInstaller-Exes häufig; wer selbst baut, weiß genau, was er ausführt.

## Entwicklung

```
pytest                          # Tests
ruff check . && ruff format .   # Lint/Format
```

Struktur: `capture.py` (WASAPI-Loopback + Silence-Taktgeber), `encoder.py` (ffmpeg), `server.py` (aiohttp `/stream.flac`), `sonos.py` (soco), `mute.py` (pycaw + Absturz-Wiederherstellung), `buffer.py` (Ringpuffer), `util.py` (LAN-IP, ffmpeg-Download, Firewall-Fix, Konsolen-Schließen-Hook), `engine.py` (Capture→Encoder→Server→Sonos-Pipeline, von CLI und Tray genutzt), `tray.py` (pystray), `config.py` (Tray-Settings), `autostart.py` (Autostart + Startmenü).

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
