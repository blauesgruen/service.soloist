# Plan: Soloist for Spotify auf LibreELEC und Windows

Stand 23. November 2026, Version 0.3.77. Nur ein Plan, nichts davon ist umgesetzt. Auftrag des Nutzers: „Plane es, falls man es mal auf LibreELEC oder Windows probieren möchte.“ Laut `ziel.md` gehört das nicht zur verbindlichen Abnahme, dort steht es unter „Erweiterung auf Windows, Android oder andere Betriebssysteme“.

## Heutige Annahmen im Code

Das Add-on erkennt keine Plattform. Es setzt den Aufbau von CoreELEC 22 voraus:

| Annahme | Stelle | CoreELEC 22 | LibreELEC | Windows |
|---|---|---|---|---|
| Kodi 22 und `inputstream.ffmpegdirect` ab 22.0.0 | `addon.xml` | ✓ | erst ab LibreELEC 13 (Kodi 22), LibreELEC 12 hat Kodi 21 | ✓ bei Kodi 22 |
| Soloist für Linux AArch64 | `runtime.py` (fester Download, ELF-Prüfung) | ✓ | nur auf ARM64-Geräten (z. B. Raspberry Pi 4/5 mit 64-Bit-Image) | ✗, braucht das Windows-Paket |
| System-Python unter `/usr/bin/python3` für den Audioworker | `audio_bridge.py` | ✓ | wahrscheinlich ✓, prüfen | ✗, Kodi bettet sein Python ein |
| PulseAudio mit `pactl`, Null-Sink, `module-rtp-send` | `audio.py` | ✓ | prüfen, ob PulseAudio mitläuft (Kodi nutzt dort ALSA) | ✗, Windows hat WASAPI |
| POSIX: `fcntl`, `chmod`, `start_new_session` | `audio_worker.py`, `credentials.py`, `runtime.py`, `audio_bridge.py` | ✓ | ✓ | teilweise ✗ |
| Plattform-Tag | `addon.xml`: `<platform>linux</platform>` | ✓ | ✓ | ✗, Kodi bietet das Add-on gar nicht an |

Spotify bietet Soloist laut Download-Seite außerdem an für Linux ARM32, Linux x86-64, macOS Apple Silicon und Windows x86-64 (`soloist_release_windows_x86_64.zip`, Ausgabe über WASAPI). Belege: `Analyse_Phase_1.md`, Abschnitt „Plattform-Supportmatrix“.

## Befunde vom 23. November 2026 (ohne Testgerät)

Quellen: die drei offiziellen Soloist-Pakete (Download und statische Prüfung des Programmkopfs, nicht ausgeführt), die Quellen von LibreELEC.tv (`master` = LibreELEC 13, `libreelec-12.2`) und CoreELEC (`coreelec-22`) sowie der Release-Index `releases.libreelec.tv/releases.json`.

### Soloist-Pakete (Version 1.4.0, erschienen am 23.11.2026)

| Paket | Format | Lader | Benötigt | glibc ab |
|---|---|---|---|---|
| `soloist_release_arm64.tar.gz` | 64-Bit, AArch64 | `/lib/ld-linux-aarch64.so.1` | libc, libm, libpthread, libdl, librt, libgcc_s, **libatomic** | 2.38 |
| `soloist_release_arm32.tar.gz` | 32-Bit, ARMv7-A, Hard-Float | `/lib/ld-linux-armhf.so.3` | libc, libm, libpthread, libdl, librt, **libatomic** | 2.38 |
| `soloist_release_x86_64.tar.gz` | 64-Bit, x86-64 | `/lib64/ld-linux-x86-64.so.2` | libc, libm, **libatomic** | 2.38 |

- Alle drei laden PulseAudio oder PipeWire erst zur Laufzeit (`libpulse.so.0`, `libpipewire-0.3.so.0`).
- Aus `libatomic` brauchen sie nur `__atomic_load`, `__atomic_store` und `__atomic_exchange`, bei x86-64 zusätzlich die 16-Byte-Varianten.
- Neu in 1.4.0: `--audio-device` wählt das Ausgabegerät unter Linux, `setup-api-key` speichert den Schlüssel.
- Ausgabe von `--version` für arm32 und x86_64: hier nicht ausführbar (der Container hat glibc 2.36 und kein libatomic). Die Prüfung im Add-on muss deshalb über das Programmformat laufen, nicht über einen festen Text wie `linux/aarch64`.

### Voraussetzungen je System

| Voraussetzung | CoreELEC 22 (Amlogic-no, aarch64) | LibreELEC 13 (12.95.1, Kodi 22 RC) aarch64 | LibreELEC 13 x86_64 (Generic) | LibreELEC 13 arm (RPi2, H3, R40) | LibreELEC 12.x (Kodi 21) |
|---|---|---|---|---|---|
| Kodi 22 und ffmpegdirect ab 22.0.0 | ✓ | ✓ (ffmpegdirect 22.2.11) | ✓ | ✓ | ✗ (Kodi 21.3) |
| glibc ab 2.38 | ✓ (2.44) | ✓ (2.44) | ✓ (2.44) | ✓ (2.44) | ✓ knapp (2.38) |
| **libatomic** | ✓ (seit 22.11.2025 auch für aarch64 gebaut) | **✗ wird nicht gebaut** | **✗ wird nicht gebaut** | ✓ | wie LibreELEC 13 |
| PulseAudio mit `pactl`, Null-Sink, RTP-Modul | ✓ (am Gerät belegt) | ✓ Systemdienst `pulseaudio --system` als root, Unix-Socket, Standard-Module | ✓ | ✓ | ✓ |
| System-Python | ✓ | ✓ `/usr/bin/python` und `/usr/bin/python3.14` | ✓ | ✓ | ✓ (3.11) |

Beleg libatomic: In `packages/lang/gcc/package.mk` aktiviert LibreELEC libatomic nur für `arm | riscv64`. CoreELEC hat `aarch64` mit Commit `0a50bce6` („gcc: enable atomic lib for aarch64“, 22.11.2025) ergänzt, CoreELEC 21 hatte das noch nicht. Die Referenz kodi-soloist umgeht das Problem mit Docker (`resources/docker/Dockerfile`).

### Folgerung

Entscheidung 23.11.2026: Weg 1 (LibreELEC baut libatomic). Plan, Simulation und Patch: `docs/libreelec/Plan_libatomic_LibreELEC.md`.
Stand 24.11.2026: LibreELEC lehnt ab (siehe #11902); dauerhafte Lösung liegt bei Spotify (spotify/soloist#16). Bis dahin lädt das Add-on ab 0.3.83 libatomic selbst (Weg 2, siehe docs/libreelec/Plan_libatomic_LibreELEC.md).
Am Gerät bestätigt 24.11.2026: LibreELEC 13 auf Odroid C2 (64 Bit) läuft mit 0.3.84 stabil.

- **CoreELEC 22:** Alles erfüllt. Die automatische Paketauswahl ändert dort nichts.
- **LibreELEC 13 auf 32-Bit-ARM (RPi2, H3, R40):** Nach der Quellenlage erfüllt, mit dem Paket `arm32`. Ungetestet, und die Leistung alter Geräte ist fraglich.
- **LibreELEC 13 auf aarch64 (RPi4/5, Amlogic, Allwinner) und x86_64:** Ein einziges Hindernis, das fehlende `libatomic.so.1`. Soloist startet dort nicht. Wege:
  1. LibreELEC bitten, libatomic auch für aarch64 und x86_64 zu bauen (Änderung in einer Zeile wie bei CoreELEC). Sauberste Lösung, aber nicht in unserer Hand.
  2. Das Add-on lädt ein passendes `libatomic.so.1` aus einer festgelegten offiziellen Quelle (z. B. Debian-Paket `libatomic1` mit geprüfter Prüfsumme) in den eigenen Datenordner und startet nur Soloist mit `LD_LIBRARY_PATH` darauf. Das widerspricht derzeit `ziel.md` („Keine unkontrollierten Bibliothekskopien aus fremden Linux-Distributionen“). Nur mit ausdrücklicher Nutzerentscheidung und fester Prüfsumme.
  3. Docker wie bei der Referenz. Braucht das Docker-Add-on und ist deutlich schwerer.
- **LibreELEC 12 (Kodi 21):** Scheitert schon an der Kodi-Version. Nicht verfolgen.
- **Andere Linux-Systeme mit Kodi 22:** glibc ab 2.38 nötig (z. B. Debian 13, Ubuntu 24.04; nicht Debian 12 oder Ubuntu 22.04). `libatomic1` ist dort normalerweise installiert. PipeWire stellt über `pipewire-pulse` ein `pactl` bereit; ob Null-Sink und `module-rtp-send` damit genauso funktionieren, ist ungeprüft.
- **Python-Suche:** Die feste Liste in `audio_bridge.py` (`python3`, `python3.14`, `python`) trifft LibreELEC 13 über `/usr/bin/python`. Robuster wäre eine Suche nach `python3*` im Verzeichnis `/usr/bin`.

## Stufe 0: Plattformprüfung (für alle Wege sinnvoll, kleiner Aufwand)

Beim Einrichten und beim Dienststart prüft das Add-on Folgendes und meldet verständlich, was fehlt, statt mitten im Ablauf abzubrechen:

- Architektur (`os.uname().machine`) und Betriebssystem (`sys.platform`).
- Ob ein System-Python vorhanden ist.
- Ob `pactl` vorhanden ist und PulseAudio antwortet (`pactl info`).
- Die Kodi-Version (`System.BuildVersion`).

Beispielmeldung: „Dieses Gerät wird nicht unterstützt: Benötigt Linux ARM64 mit PulseAudio (z. B. CoreELEC 22).“ Das Ergebnis erscheint auch unter „Projektstatus“.

Tests: Je Kombination ein Test mit Stubs. Der heutige CoreELEC-Ablauf bleibt unverändert.

## Stufe 1: LibreELEC 13 (Kodi 22) auf ARM64

Kleiner Abstand zu CoreELEC, denn auch LibreELEC ist ein schlankes Linux mit Kodi. Die Referenz kodi-soloist nutzt PulseAudio unter LibreELEC, allerdings in Docker.

### Erst klären (auf einem Testgerät, ohne Code)

1. Läuft PulseAudio? `pactl info` auf LibreELEC 13. Kodi gibt dort über ALSA aus, PulseAudio läuft eventuell nur als Dienst für Bluetooth. Wenn es nicht läuft: Lässt es sich ohne Systemänderung als Benutzerdienst starten?
2. Gibt es `/usr/bin/python3`, und mit welcher Version?
3. Startet das offizielle Soloist-Binary? `soloist --version` im Add-on-Datenordner prüfen (glibc, `ld-linux-aarch64.so.1`). Laut `ziel.md` darf man nicht annehmen, dass ein Binary von LibreELEC auf CoreELEC läuft, und umgekehrt gilt dasselbe.
4. Kommt Ton aus Kodi an, obwohl Soloist in einen PulseAudio-Null-Sink spielt und Kodi über ALSA ausgibt? Bei uns läuft der Ton über RTP und TCP zurück in Kodi, das Ausgabegerät von Kodi spielt also keine Rolle. Zu prüfen ist das trotzdem.

### Umsetzung, wenn 1 bis 3 erfüllt sind

- Pfade nicht mehr fest auf CoreELEC zuschneiden: Fehlermeldung in `audio_bridge.py` allgemeiner fassen, Python-Kandidaten erweitern.
- Wenn PulseAudio nicht von selbst läuft: Starten nur, wenn der Nutzer zustimmt, und nur als eigener Benutzerprozess. Das System wird dabei nicht verändert.
- Release: dieselbe ZIP. Eine eigene Version ist nicht nötig, solange `addon.xml` gleich bleibt.

### Prüfpunkte am Gerät

Dieselben wie bei der CoreELEC-Abnahme: Start, Ton über 30 Minuten, Titelwechsel, Playlist-Sprung, Zurück, Auswahl bei gestopptem Kodi, Gerätewechsel hin und zurück, Dienststopp, Update.

Aufwand: klein bis mittel, abhängig von Punkt 1.

### LibreELEC 12 (Kodi 21)

Nur mit zusätzlichem Aufwand möglich: `inputstream.ffmpegdirect` 21.x als Abhängigkeit (getrennte ZIP oder Versionszweig), Python-API von Kodi 21 prüfen (InfoTag-Funktionen). Empfehlung: nicht verfolgen, sondern auf LibreELEC 13 warten.

## Stufe 2: Windows (Kodi 22, x86-64)

**Entscheidung 24.11.2026:** Windows und Android werden nicht verfolgt. Dort gibt es die offizielle Spotify-App. Ziel sind nur Linux-Systeme (CoreELEC, LibreELEC, andere Linux-Distributionen mit Kodi). Der folgende Abschnitt bleibt nur als Hintergrund stehen. **06.12.2026:** macOS ebenfalls verworfen (Soloist nur für Apple Silicon, kein PulseAudio, virtueller Audiotreiber wie BlackHole und eigener Core-Audio-Abgriff nötig, offizielle Spotify-App vorhanden).

Großer Abstand. Das Grundprinzip gilt dort nicht: Soloist spielt in einen virtuellen PulseAudio-Ausgang, und Kodi holt den Ton über RTP und TCP ab. Windows hat kein PulseAudio, und das Windows-Soloist gibt über WASAPI direkt auf ein Windows-Ausgabegerät aus.

### Mögliche Wege

| Weg | Idee | Bewertung |
|---|---|---|
| **A: Fernsteuerung ohne Kodi-Ton** | Soloist spielt selbst auf dem Windows-Ausgabegerät. Kodi zeigt nur Titel, Cover, Playlist und Steuerung, aber ohne Kodi-Player. | Am einfachsten. Kodis Zeitanzeige, Playlist-Wiedergabe und Lautstärke greifen dann nicht. Das ist ein anderes Produkt, eher eine Anzeige mit Fernbedienung. |
| **B: Virtuelles Audiokabel** | Ein Treiber wie VB-CABLE als Ausgabegerät für Soloist; das Add-on liest den Ton daraus und gibt ihn wie heute als Stream an Kodi. | Braucht einen Fremdtreiber, den der Nutzer installieren muss. Das Lesen ist mit der Standardbibliothek von Python nicht möglich, es bräuchte native Bausteine (WASAPI). |
| **C: WASAPI-Loopback** | Den Ton des Soloist-Prozesses per Loopback mitschneiden (Windows 10 ab 2004: Process Loopback). | Braucht nativen Code (ctypes und COM oder eine Hilfs-EXE). Fehleranfällig und schwer zu warten. |

Ob das Windows-Soloist ein bestimmtes Ausgabegerät wählen kann (für Weg B), ist nicht dokumentiert und müsste geprüft werden.

### Weitere Punkte unabhängig vom Weg

- `addon.xml`: Plattform `windx`, Kodi bietet das Add-on sonst nicht an. Wahrscheinlich ist eine eigene ZIP oder ein eigener Plattformzweig nötig.
- `runtime.py`: Windows-ZIP laden, statt der ELF-Prüfung die EXE prüfen (PE-Format, Signatur), Updates und Ablaufdatum wie heute.
- Prozesse: kein `start_new_session` und keine POSIX-Signale; Beenden über `terminate()` oder Job-Objekte.
- Audioworker: Kodi unter Windows bringt kein eigenständiges Python mit. Den Worker im Kodi-Prozess als Thread laufen lassen, oder Weg A ohne Worker.
- Zugangsdaten: Statt `chmod 0600` sichert das Profilverzeichnis des Windows-Benutzers den Zugriff. Das ist zu dokumentieren und zu prüfen.

### Empfehlung für Windows

Erst eine Machbarkeitsprobe mit Weg A, ohne den CoreELEC-Code anzufassen: Das Windows-Soloist von Hand starten, über die WebSocket-API steuern und prüfen, ob Titelinfos, Queue und Steuerung wie unter Linux funktionieren. Weg B oder C nur, wenn Kodi den Ton unbedingt selbst abspielen soll; dafür vorher eine eigene Analyse.

Aufwand: groß. Weg A mittel, B und C groß, dazu ein zweiter Testaufbau dauerhaft für jede Änderung.

## Reihenfolge

1. Stufe 0, die Plattformprüfung. Sie hilft sofort, weil Nutzer auf nicht unterstützten Geräten eine klare Meldung bekommen.
2. Stufe 1, LibreELEC 13 ARM64: zuerst die vier Fragen auf einem Testgerät klären, dann entscheiden.
3. Stufe 2, Windows: nur nach eigener Entscheidung, zuerst die Machbarkeitsprobe von Weg A.

## Risiken

- Jede weitere Plattform vervielfacht die Prüfungen am Gerät bei jeder Änderung. Ohne eigenes Testgerät gibt es keine Freigabe.
- Spotify kann die Soloist-Pakete für einzelne Plattformen ändern oder einstellen.
- Unterschiede bei PulseAudio, FFmpegDirect und dem Kodi-Player zwischen den Systemen sind nicht vorhersagbar. Siehe `docs/Vergleich_kodi-soloist_LibreELEC.md`: Gleiches Format beweist nicht gleiches Verhalten.

## Offene Fragen an den Nutzer

1. Gibt es ein LibreELEC-Testgerät (welches Gerät, welche LibreELEC-Version)?
2. Soll Windows den Ton über Kodi ausgeben (Weg B oder C), oder reicht Kodi als Anzeige und Fernbedienung, während Soloist direkt spielt (Weg A)?
3. Soll Stufe 0, die Plattformprüfung, schon jetzt umgesetzt werden?
