# Phase 1 – technische Machbarkeitsprüfung

**Projekt:** Soloist for Spotify, damals Kodi Soloist Native (geplante Add-on-ID `service.soloist.native`)  
**Ziel:** CoreELEC 22 / Kodi 22, Odroid N2+, AArch64  
**Stand:** 13. November 2026

## Ergebnis

Der vorgesehene Audio- und Kodi-Ansatz ist technisch plausibel: Soloist nativ starten, seine PulseAudio-Ausgabe in einen eigenen virtuellen Sink leiten, per lokalem RTP/SDP an den Kodi-Player übergeben und Zustand sowie Metadaten über die lokale WebSocket-API spiegeln.

Etappe 1 ist für das konkrete Implementierungsziel CoreELEC 22.0-Piers RC1 / Kodi 22 RC1 / Odroid N2+ / AArch64 abgeschlossen. Das offizielle ARM64-Binary `1.3.10.68` lief regulär und im vorgesehenen Add-on-Datenpfad; Loopback-WebSocket und Connect-Anmeldung funktionierten, die gespeicherte Anmeldung bestand einen Neustart, und ein isolierter 48-kHz-RTP/SDP-Weg führte laut Nutzer zu hörbarem Ton in Kodi. Ein kontrollierter SIGINT-Shutdown entfernte die PID-Datei. Das reicht für den Beginn von Etappe 2 auf diesem konkreten Ziel, aber nicht für eine Endnutzer-Supportfreigabe. Längere Wiedergabestabilität, Pause/Resume, 44,1 kHz, HDMI-Wechsel, Koexistenz und weitere Geräte bleiben für spätere Etappen offen.

## Geprüfte Fakten

### Spotify Soloist

- Spotify stellt ein Linux-AArch64-Archiv bereit und untersagt ausdrücklich, das Archiv oder Binary weiterzuverteilen. Es darf daher nicht in Git, Kodi-ZIP oder Repository-Artefakte aufgenommen werden.
- Unter Linux verwendet Soloist PulseAudio oder PipeWire und standardmäßig das System-Standardausgabegerät. Die CLI-Dokumentation weist keinen direkten ALSA-Modus aus. `--data-dir` und `--cache-dir` erlauben, Sitzung, Laufzeitdaten und Cache unter Kodi-Add-on-Daten zu halten.
- Ein persönlicher API-Schlüssel ist bei jedem Start erforderlich und wird von einem Spotify-Premium-Konto erstellt. Die Connect-Sitzung ist davon getrennt und wird im Datenverzeichnis gespeichert.
- Die CLI erwartet den Schlüssel als `--api-key`-Argument. Spotify stuft Befehlszeilen, Prozessmanager-Konfigurationen, Screenshots und Logs mit diesem Argument als sensibel ein. Eine geschützte Datei schützt die Ablage, verhindert aber nicht sicher, dass das Argument während des Laufs in Prozessinformationen sichtbar ist.
- Die optionale WebSocket-API hat keine eigene Authentifizierung oder TLS. Sie muss auf Loopback gebunden werden. `--ws 127.0.0.1:0` und die Dateien `ws.addr`/ `ws.port` sind dokumentiert. Wenn das Binden fehlschlägt, kann Soloist ohne API weiterlaufen; der Service muss den Endpunkt daher aktiv prüfen.
- Die dokumentierten Befehle umfassen Status, Play/Pause, Next/Previous, Seek, Volume und Connect-Aktivierung/Freigabe. Ereignisse liefern Status, Track, Position und Lautstärke.
- Die aktuelle offizielle Doku bestätigt eine Build-Laufzeit von 90 Tagen und Exit-Code 10 nach Ablauf. `soloist --version` gibt laut Download-/Update-Dokumentation Build-Zeit, Plattform und Architektur aus.
- Spotify listet Linux ARMv8/AArch64 als Downloadziel und untersagt die Weitergabe der Archive/Binaries. Die Doku nennt keine ELF-Interpreter-, glibc- oder Shared-Library-Baseline; die Plattformbezeichnung allein weist CoreELEC-Kompatibilität nicht nach.
- Spotify dokumentiert den Austausch des Binaries, aber in den geprüften Seiten keinen signierten Release-Index und keine Prüfsumme. Der Updater darf daher keine kryptografische Prüfung behaupten, wenn Spotify kein entsprechendes Artefakt bereitstellt.

### Statische Prüfung des offiziellen Linux-AArch64-Archivs

- Quelle: `https://soloist-builds.spotifycdn.com/soloist_release_arm64.tar.gz`; Abruf am 12. November 2026 über HTTPS, HTTP 200, 13.222.101 Bytes. Lokaler SHA-256 des abgerufenen Archivs: `05003e1368a8c216b3d64365f46ab776b97aab314852275b08fc661e2caa46c6`. Spotify veröffentlicht in den geprüften Dokumenten keine erwartete Prüfsumme; dies ist nur ein lokaler Identifikator, kein Signatur-/Herkunftsnachweis.
- Das Archiv enthält `CHANGELOG.md`, `THIRD_PARTY_LICENSES.txt` und `soloist`; die aufgelisteten Einträge sind einfache Dateien ohne absolute oder traversalartige Pfade. Die Binärdatei hat 33.672.576 Bytes und lokalen SHA-256 `337e4f79c25998a2c960aacf045e267f27446323bcc78cba2e02e1f6290263bf`.
- ELF: 64-bit, little-endian, `EM_AARCH64`, PIE (`ET_DYN`), Interpreter `/lib/ld-linux-aarch64.so.1`, kein RPATH/RUNPATH.
- `DT_NEEDED`: `libm.so.6`, `libpthread.so.0`, `libdl.so.2`, `libatomic.so.1`, `librt.so.1`, `libgcc_s.so.1`, `libc.so.6`, `ld-linux-aarch64.so.1`.
- Höchste geforderte GLIBC-Symbolversion ist `GLIBC_2.38`; die GCC-Atomic-Anforderung ist `LIBATOMIC_1.0`. Die genaue CoreELEC-`22.0-Piers_rc1`-Build-ID `75626f5a6e955cdee0aa1a4c97b0d8660e1ea1af` entspricht dem offiziellen RC1-Quellstand. Dort sind glibc `2.44` und GCC `16.2.0` angegeben; die GCC-Konfiguration aktiviert libatomic für AArch64 und installiert `libatomic.so*` in das Zielimage. Das ist ein starker Build-Konfigurationsvergleich zugunsten dieser ABI-Abhängigkeiten, aber keine Laufzeitprüfung der installierten Dateien.
- Die statischen Strings enthalten `libpipewire-0.3.so.0` und `libpulse.so.0` sowie Meldungen zu Laufzeit-Symbolauflösung und PulseAudio-Fallback. Diese Audiobibliotheken stehen nicht in `DT_NEEDED`; die Binary scheint sie zur Laufzeit aufzulösen. Ob dieser Ladepfad im Gerät funktioniert, ist offen.
- Die beim ersten statischen Host-Test geladene Binary-Kopie wurde dort nicht ausgeführt und keine Binary-Kopie wurde ins Repository gelegt. Eine separat auf CoreELEC geladene aktuelle Kopie wurde am 13. November 2026 ausschließlich mit `--version` gestartet; siehe Geräteprobe unten.

### CoreELEC-Laufzeitprobe am 13. November 2026

- Das Gerät meldet erneut CoreELEC `22.0-Piers_rc1`, Build-ID `75626f5a6e955cdee0aa1a4c97b0d8660e1ea1af`, `Amlogic-no.aarch64`, Kernel `5.15.196`, Python `3.14.8`; die Shell läuft als root. `/storage` hat 19,0 GB frei, `/tmp` ist ein 1,8-GB-tmpfs.
- `kodi` ist nicht im Shell-`PATH`; das allein sagt nichts darüber aus, ob Kodi installiert oder gerade aktiv ist. `getconf` und `readelf` wurden nicht gefunden.
- `pactl info` meldet einen lokalen PulseAudio-17-Server unter `/var/run/pulse/native`, Standardformat `s16le`, Stereo, 44.1 kHz, Standard-Sink `librespot`. `pactl list short sinks` zeigt `librespot` als PulseAudio-Null-Sink im Zustand `SUSPENDED`. `pactl list short modules` zeigt ein vorhandenes `module-rtp-send` von `librespot.monitor` zu `127.0.0.1:23432`. Diese vorhandenen Ressourcen gehören zum bestehenden Wiedergabepfad und wurden nicht verändert; ihre Kodi-Wiedergabe wurde noch nicht geprüft.
- Auf dem Ziel sind `paplay`, `pacat`, `parec`, `aplay` und `kodi-send` vorhanden; `ffmpeg`, `ss` und `netstat` fehlen. `kodi-send --help` zeigt EventServer-Aktionen und Tastendrücke; Kodi EventServer Port 9777 ist in `/proc/net/udp6` gebunden.
- `kodi-send --help` bestätigt EventServer-Aktionen und Tastendrücke (Standardport 9777), nicht JSON-RPC. Kodi dokumentiert `PlayMedia(mediaPath)` als Built-in für Dateien, Playlists und URLs; die genaue lokale SDP-Übergabe und EventServer-Erreichbarkeit sind noch zu testen.
- Das ARM64-Archiv wurde auf dem Gerät mit `curl` über HTTPS/TLS 1.2 geladen. Die Archivliste enthielt nur `CHANGELOG.md`, `THIRD_PARTY_LICENSES.txt` und `soloist`; extrahiert wurde ausschließlich `soloist` nach `/tmp/soloist-diag.Qftvmy`.
- Lokaler SHA-256 des Geräte-Downloads: Archiv `2801355b367b0155136b4a13d3a0433fe151f3dafd894b44ac337cac294229b0`; Binary `793210d7acd7ebcc76e0c565c8ab5bc1b5c2090274a96f6ccf74f30165ffb323`. Spotify veröffentlicht keine Vergleichsprüfsumme; diese Werte identifizieren nur die lokal geprüften Dateien.
- `./soloist --version` lief auf CoreELEC erfolgreich: `soloist 1.3.10.68 build 1794528096 (20261113) (g19412df6ea) (linux/aarch64)`, Exit-Code 0. Das bestätigt Architektur, Ausführungsrecht und die für diesen Aufruf nötige Laufzeitumgebung. Der spätere reguläre Daemon-/WebSocket-/Connect-Test ist separat dokumentiert.
- `./soloist --help` auf dem Ziel bestätigt als Pflichtoptionen Gerätename (`-n`) und API-Schlüssel (`-k`), getrennte Daten-/Cachepfade (`-D`/`-C`), WebSocket-Bindung (`-w`, Port `0` für automatische Portwahl) sowie den separaten `--pair`-Modus. Laut aktueller Spotify-Dokumentation authentifiziert sich der normale Connect-Ablauf, wenn die Spotify-App das gestartete Gerät auswählt; `--pair` kann eine vorhandene Sitzung ersetzen und wird für diese Diagnose deshalb nicht verwendet. Der Schlüssel muss bei jedem Start übergeben werden und ist auch in Prozessinformationen schützenswert.
- `./soloist ctl --help` bestätigt lokale Statusabfrage ohne Login, Beobachtungsbefehle (`now`, `queue`, `trace`), Steuerbefehle sowie `-D` zur Auswahl des Datenverzeichnisses und `-w` für einen expliziten WebSocket-Endpunkt.
- Der reguläre Daemon wurde mit eigenem Namen, Daten-/Cachepfaden unter `/tmp/soloist-diag.Qftvmy`, Loopback-WebSocket auf Port 0 und lokal verdeckt eingegebenem API-Schlüssel gestartet. Er meldete `ready`, hörte auf `127.0.0.1:46615`, wartete zunächst auf Login und meldete danach erfolgreiche Connect-Anmeldung sowie Aktivierung als Gerät. Logs zeigten Wiedergabezustandswechsel; private Konto-/Track-Angaben werden nicht dokumentiert.
- Beim späteren Neustart mit demselben temporären Datenpfad meldete `soloist ctl status -D data` `running`, WebSocket `127.0.0.1:33831`, `logged in: yes`, `active device: no`. Damit ist die gespeicherte Anmeldung nach Neustart belegt; der Connect-Client war zum Statuszeitpunkt nicht aktiv. Nach SIGINT an den gemeldeten PID meldete `ctl status` `not running` und keine PID-Datei. Ein Prozess-Exitcode wurde nicht geteilt.
- Der Soloist wurde ohne separates Audio-Routing gestartet. Zu diesem Zeitpunkt zeigte PulseAudio als Standard-Sink `librespot`, an dessen Monitor ein RTP-Sender zu `127.0.0.1:23432` hing. Daher ist nicht belegt, ob Kodi hörbares Audio erhielt; der Test kann außerdem den bestehenden librespot-Pfad geteilt haben. Für die nächste Audioprobe muss ein eigener Sink/RTP-Port verwendet und der Standardpfad unangetastet gelassen werden.
- Nach dem Prozessende zeigen `pactl list short sinks/modules` unverändert nur den bestehenden Sink `librespot` und dessen RTP-Sendemodul auf Port `23432`; vom Soloist-Testdaemon angelegte PulseAudio-Ressourcen blieben nicht zurück.
- Eine weitere Vorab-Abfrage nach Prozessende bestätigt `librespot` weiterhin als Standard-Sink und aktuell keine aktiven PulseAudio-Sink-Inputs. `ss` und `netstat` fehlen; `/proc/net/udp*` ist lesbar. Die Socket-Tabelle zeigt `127.0.0.1:2693` (SAP 9875) gebunden, den vorhandenen RTP-Zielport `23432`, keine Bindung für Testport `23434` sowie `[::]:2631` (Kodi EventServer 9777) gebunden. Dies ist eine Momentaufnahme, keine Portreservierung.
- `pactl info` gab bei der Nutzerabfrage eine Cookie-Zeile aus. Der Wert wird nicht in diesem Bericht gespeichert; weitere Diagnosedumps müssen die Cookie-Zeile schwärzen.
- Isolierter Audiotest am 13. November: Der temporäre PulseAudio-Sink `soloist_diag` wurde als Sink 2 angelegt (Modul-ID 16, 48 kHz Stereo); der Standard-Sink wurde auf `librespot` zurückgestellt und blieb es. Soloist wurde mit `PULSE_SINK=soloist_diag` gestartet. `pactl list short sink-inputs` zeigte einen aktiven Input auf Sink 2; der aktive RTP-Sender (Modul-ID 17) nutzte `soloist_diag.monitor` und `127.0.0.1:23434`, Format `s16be`, 48 kHz Stereo. Das bestehende Modul 15 zu Port 23432 blieb unangetastet.
- Kodi-Test: `PlayMedia()` über den EventServer führte zunächst zu einem `OpenInputStream`-Fehler. Die SDP-Datei wurde anschließend im CRLF-Format geschrieben; Kodi/FFmpeg erkannte sie als SDP und `/proc/net/udp` zeigte danach einen lokalen Socket auf `127.0.0.1:23434`. Ein temporäres Skript unter `/storage/.kodi/userdata/scripts/play_sdp.py` lief laut Kodi-Log erfolgreich und rief `xbmc.Player().play()` mit einem `ListItem` samt Musik-Tag auf. Der Nutzer berichtete hörbaren Ton. Der gehörte Inhalt wurde nicht separat identifiziert; dies ist ein positiver, aber noch kurzer manueller Audio-Proof.
- Die temporären Audioressourcen wurden anschließend entfernt: `pactl get-default-sink` meldete weiterhin `librespot`; nur Sink `librespot` und RTP-Modul 15 zu Port `23432` blieben gelistet. Die temporäre Kodi-Skriptdatei wurde gelöscht. Damit blieb der vorherige librespot-Sender unangetastet.
- Kodi-Datenpfad-/Ausführungsprobe: `/storage/.kodi/userdata/addon_data` ist vorhanden, beschreibbar und durchsuchbar. Das offizielle Binary wurde temporär nach `/storage/.kodi/userdata/addon_data/service.soloist.native/diag/soloist` kopiert, dort mit Modus `700` ausgeführt und meldete mit `--version` erfolgreich `1.3.10.68 ... (linux/aarch64)`. Die temporäre Binary und das `diag`-Verzeichnis wurden anschließend entfernt. Der übergeordnete Add-on-Datenpfad ist damit auf diesem Gerät als schreib- und ausführbar belegt.
- Die anschließende Prozessprüfung meldete `soloist: not running (no pid file at data/soloist.pid)`. Die temporären Audioressourcen waren bereits entladen; `librespot` blieb Standard, nur das vorherige RTP-Modul 15 zu Port 23432 blieb bestehen.

### Upstream-Referenzen

Das öffentliche Projekt [willheisenberg/kodi-soloist](https://github.com/willheisenberg/kodi-soloist) ist für LibreELEC 12 / Kodi 21 ausgelegt, Docker ist Voraussetzung, getestet wurde ein Raspberry Pi 5. Das ist kein Kompatibilitätsnachweis für CoreELEC 22 oder den N2+.

Es enthält dennoch einen konkreten Ansatz: PulseAudio-Null-Sink, `module-rtp-send`, 48-kHz-Stereo mit SDP und Kodi als regulären Player. WebSocket-Ereignisse treiben den Kodi-Player; Kodi-Aktionen werden zurück an Soloist gesendet. Tests decken Teile von WebSocket, Zustandslogik, SDP und PulseAudio-Aufbau ab, nicht die CoreELEC-Hardware. Die Lizenz ist GPL-2.0-only; eine spätere Codeübernahme müsste diese Pflichten erfüllen. Die vorgeschlagene Struktur setzt zunächst eigenständige Implementierung voraus.

Die aktuelle Referenzimplementierung nutzt einen 48-kHz-Stereo-Null-Sink, `module-rtp-send` mit L16/48000/2, dynamischem Payloadtyp 127, SDP-Datei und SAP-Port 9875. Sie weist auch auf `module-switch-on-connect` hin: Ein neu erzeugter Sink kann Standard und laufende Streams ändern. Dieses Modul ist ebenfalls auf CoreELEC geladen. Vor dem Anlegen eines Test-Sinks sind daher aktueller Standard-Sink, aktive Sink-Inputs und Portbelegung rein lesend zu erfassen; ein möglicher Standardwechsel muss kontrolliert und rückgängig gemacht werden. Das bleibt eine Referenzbeobachtung, keine Zielgerätebestätigung.

Im exakten CoreELEC-RC1-Quellstand sind Kodi `22.0rc1-Piers`, Python `3.14.8`, glibc `2.44`, GCC `16.2.0` und PulseAudio `17.0` angegeben. `PULSEAUDIO_SUPPORT` und `KODI_PULSEAUDIO_SUPPORT` stehen auf `yes`, `PIPEWIRE_SUPPORT` und `KODI_PIPEWIRE_SUPPORT` auf `no`. Das PulseAudio-Paket aktiviert `pulseaudio.service`; der GCC-Build aktiviert AArch64-libatomic und kopiert die Bibliothek in das Zielimage. Damit sieht der von Spotify dokumentierte PulseAudio-Fallback im Image-Build vor, PipeWire dagegen nicht. Der spätere `coreelec-22`-Branch nennt bereits Kodi RC2 und Python 3.14.10; das ist nicht die Version des angeschlossenen RC1-Geräts. Das librespot-Paket deklariert PulseAudio/ALSA-Abhängigkeiten und kompiliert beide Backends. Sein PulseAudio-Adapter lädt einen Null-Sink und `module-rtp-send`, erzeugt einen lokalen RTP-/SDP-Weg und räumt seine Module beim Ende auf. Das sind Build- und Referenzcode-Belege, kein Nachweis für aktiven Daemon, Socket, RTP-Modul oder funktionierende Audioausgabe im installierten Image. Das vorhandene librespot-Add-on bleibt unangetastet.
Im exakten CoreELEC-RC1-Quellstand sind Kodi `22.0rc1-Piers`, Python `3.14.8`, glibc `2.44`, GCC `16.2.0` und PulseAudio `17.0` angegeben. `PULSEAUDIO_SUPPORT` und `KODI_PULSEAUDIO_SUPPORT` stehen auf `yes`, `PIPEWIRE_SUPPORT` und `KODI_PIPEWIRE_SUPPORT` auf `no`. Das PulseAudio-Paket aktiviert `pulseaudio.service`; der GCC-Build aktiviert AArch64-libatomic und kopiert die Bibliothek in das Zielimage. Damit sieht der von Spotify dokumentierte PulseAudio-Fallback im Image-Build vor, PipeWire dagegen nicht. Der spätere `coreelec-22`-Branch nennt bereits Kodi RC2 und Python 3.14.10; das ist nicht die Version des angeschlossenen RC1-Geräts. Das librespot-Paket deklariert PulseAudio/ALSA-Abhängigkeiten und kompiliert beide Backends. Sein PulseAudio-Adapter lädt einen Null-Sink und `module-rtp-send`, erzeugt einen lokalen RTP-/SDP-Weg und räumt seine Module beim Ende auf. Das sind Build- und Referenzcode-Belege, kein Nachweis für aktiven Daemon, Socket, RTP-Modul oder funktionierende Audioausgabe im installierten Image. Die CoreELEC-`coreelec-22`-Librespot-Implementierung startet zudem `nc -lup 9875 -s 127.0.0.1`, lädt den Sink `librespot` und sendet RTP an Port `23432`. Die Geräte-Socket-Tabelle zeigt SAP-Port 9875 gebunden und den 23432-Sender; die konkrete PID-Zuordnung wurde nicht ermittelt. Einen weiteren SAP-Listener daher nicht starten. Das vorhandene librespot-Add-on bleibt unangetastet.

### Kodi-Integration

Kodi unterstützt Service-Add-ons über den Extension-Point `xbmc.service`; `xbmc.Monitor.waitForAbort` ist der vorgesehene Shutdown-Weg. Die Kodi-Player-API akzeptiert URLs als Wiedergabepfad; Kodi-Quellcode routet `rtp://` und `sdp://` an den FFmpeg-Input-Stream. Player-Callbacks und `updateInfoTag` können Metadaten am laufenden Element aktualisieren. Das belegt API-/Protokollpfade, aber keine Wiedergabe mit dem vorgesehenen SDP, Audiopufferverhalten oder HDMI-Wechsel auf dem N2+. Kodi 22 APIs und Metadaten müssen außerdem gegen die tatsächlich installierte Version geprüft werden.

## Plattform-Supportmatrix – Prüfstand

Keine Kombination ist derzeit als unterstützt freigegeben. Die Kandidaten bleiben bis zu ihren ABI-, Audio- und Laufzeitnachweisen unbestätigt.

| Zielkombination | Artefakt/Audio laut Quellen | Einstufung | Fehlender Nachweis |
|---|---|---|---|
| CoreELEC 22.0-Piers RC1 / Kodi Piers v22.0 RC1 / Projektziel Odroid N2+ / `Amlogic-no.aarch64` | Gerät meldet CoreELEC RC1 und Kernel 5.15.196; exakter Build-Quellstand: glibc 2.44, GCC 16.2 mit AArch64-libatomic, Kodi 22.0rc1, Python 3.14.8, PulseAudio 17. Daemon 1.3.10.68 startete; Loopback-WebSocket, Connect, Anmeldung nach Neustart, Add-on-Datenpfad-Ausführung, kontrollierter Shutdown und erster isolierter Sink/RTP/SDP-Audioweg wurden nachgewiesen. | Etappe-1-Machbarkeit bestanden; erstes Implementierungsziel für Etappe 2, aber nicht als Plattform-Support freigegeben | Längere Wiedergabe, Pause/Resume, 44,1 kHz, HDMI-Wechsel, Koexistenz, WebSocket-Laufzeitintegration und vollständige Systemtests. |
| LibreELEC 12 / Kodi 21 / Raspberry Pi 5 | Referenzprojekt ist dafür ausgelegt | Nicht Ziel dieser Freigabe | Eigene ABI-, Audio- und Installationsprüfung erforderlich |
| Generisches Linux AArch64 | offizielles Linux ARM64-Artefakt | Kandidat, nicht freigegeben | konkrete Distribution, libc, Bibliotheken, Kodi-Version und Kodi-Audioübergabe festlegen und prüfen |
| Linux ARM32 / ARMv7 | Spotify listet `soloist_release_arm32.tar.gz` | Kandidat, nicht geprüft | konkrete Geräte, Kodi-Version, ABI und Audioübergabe festlegen und prüfen |
| Linux x86-64 | Spotify listet `soloist_release_x86_64.tar.gz` | Kandidat, nicht geprüft | Distribution, Kodi-Version, ABI und Audioübergabe festlegen und prüfen |
| macOS Apple Silicon | Spotify listet `soloist_release_osx_arm64.tar.gz`; Core Audio | Nicht Ziel dieser Freigabe | Kodi-Player-Audioweg und Servicebetrieb separat nachweisen |
| Windows x86-64 | Spotify listet `soloist_release_windows_x86_64.zip`; WASAPI | Nicht Ziel dieser Freigabe | Kodi-Player-Audioweg und Servicebetrieb separat nachweisen |
| Android | kein vorgesehenes Ziel | Ausgeschlossen | keine Prüfung geplant |

## Vorläufige Architekturhypothese für den ersten Prototyp

Der grundlegende RTP/SDP- und Player-Weg wurde auf dem CoreELEC-Ziel manuell hörbar getestet. Die Architekturentscheidung für Etappe 2 lautet: zunächst nur CoreELEC 22 RC1 / Kodi 22 RC1 / AArch64 als Implementierungsziel; die Unterstützung für Nutzer wird erst nach den späteren Dauer-, Steuerungs-, HDMI-, Koexistenz- und Systemtests bewertet.

1. Ein `xbmc.service` startet und überwacht Soloist; alle Daten, Sitzungen und Cache liegen in `special://profile/addon_data/service.soloist.native/`.
2. Das Add-on lädt Soloist nur zur Laufzeit von Spotify und kontrolliert Archiv, Architektur, Version und Schreibrechte. Kein Binary und keine Geheimnisse gelangen in Git oder ZIP.
3. Soloist wird mit expliziten Daten-/Cache-Pfaden und einer Loopback-WebSocket gestartet. Prozessstart, `ws.addr`/`ws.port` und tatsächliche WebSocket-Verbindung werden geprüft.
4. Die Ausgabe wird auf einen Add-on-eigenen PulseAudio-Null-Sink geroutet. RTP läuft lokal über ein vom Add-on geschriebenes SDP an den regulären Kodi-Player. Beim Beenden werden ausschließlich die vom Add-on angelegten PulseAudio-Module entfernt.
5. Soloist bleibt Zustandsquelle. Ein kleiner Zustandsautomat spiegelt Track, Cover, Position und Steuerung; eigene Kodi-Aktionen werden erkannt, damit keine Ereignisschleifen entstehen.
6. Die Abtastrate wird nicht vor dem N2+-Test festgelegt. 44,1 kHz aus dem LibreELEC-librespot-Pfad und 48 kHz/SDP aus der Kodi-Soloist-Referenz sind am Gerät zu vergleichen.
7. **Kein direkter ALSA-Modus im ersten Schritt.** Soloist dokumentiert unter Linux PulseAudio/PipeWire. Ein späterer ALSA-Weg wäre nur über eine auf dem Zielgerät vorhandene PulseAudio-zu-ALSA-Konfiguration zu prüfen, ohne Systempakete oder permanente CoreELEC-Einstellungen zu verändern.

## Vorgeschlagene Repository-Struktur

```text
kodi-soloist-native/
├── README.md
├── CHANGELOG.md
├── LICENSE
├── .gitignore
├── docs/
│   ├── Analyse_Phase_1.md
│   ├── Architektur.md
│   ├── Installation.md
│   └── Entwicklung-und-Build.md
├── service.soloist.native/
│   ├── addon.xml
│   ├── default.py
│   ├── menu.py
│   └── resources/
│       ├── settings.xml
│       ├── icon.svg
│       ├── fanart.svg
│       ├── language/
│       │   ├── resource.language.de_de/strings.po
│       │   └── resource.language.en_gb/strings.po
│       └── lib/
│           ├── service.py
│           ├── soloist_process.py
│           ├── audio/
│           ├── websocket.py
│           ├── playback.py
│           ├── updates.py
│           └── logging_utils.py
├── repository.soloist.native/
│   └── addon.xml
├── tests/
└── tools/
    ├── build_addon.py
    └── build_repository.py
```

Die Modulaufteilung bleibt vorläufig, bis der Audio-Proof erfolgt ist. Generierte ZIPs, API-Schlüssel, Sitzungsdaten und Soloist-Binaries werden ausgeschlossen.

Ein privates GitHub-Repository kann als Quellcodeablage dienen. Eine Kodi-Repository-URL ist für normale Kodi-Installationen nur dann erreichbar, wenn Kodi die Dateien ohne GitHub-Anmeldung abrufen kann. Das private GitHub-Repository allein ist daher keine automatische Kodi-Updatequelle. Für die erste Installation ist ein Kodi-ZIP möglich; ein erreichbarer Repository-Endpunkt muss separat entschieden werden.

## Offene Voraussetzungen

| Punkt | Stand / nächster Nachweis |
|---|---|
| AArch64-Binary / ELF-Interpreter / ABI | statisch geprüft; ELF64 AArch64, glibc-Symbolbedarf bis 2.38 und Loader dokumentiert; aktuelles Binary 1.3.10.68 lief mit `--version`, als regulärer Prozess, im Kodi-Datenpfad und während hörbarem PulseAudio/RTP-Test |
| glibc, Systembibliotheken, `libatomic.so.1` | Anforderungen mit exaktem RC1-Buildquellstand verglichen: glibc 2.44 und AArch64-libatomic werden gebaut/installiert; tatsächliche Laufzeitdateien nicht direkt geprüft |
| Soloist-Start auf Odroid N2+ | `--version`, Daemonstart, Loopback-Listener, Connect-Anmeldung und Wiederverwendung der gespeicherten Anmeldung nach Restart erfolgreich; SIGINT hinterließ keine PID-Datei. Exakter Exitcode nicht erfasst |
| PulseAudio-Daemon, Socket, `pactl`, RTP-Module | PulseAudio 17 und lokaler Socket funktionieren; isolierter Soloist-Sink/RTP-Sender zu Kodi ergab laut Nutzer hörbaren Ton. Testmodule entfernt; bestehender librespot-Sender blieb unverändert |
| Kodi-Add-on-Datenpfad / Ausführungsrecht | `addon_data` vorhanden und beschreibbar; temporäre Kopie des offiziellen Binaries in `service.soloist.native/diag` startete mit `--version`; Kopie und Testunterordner entfernt |
| Soloist an eigenen PulseAudio-Sink routen | erster isolierter Test erfolgreich: Soloist-Input auf `soloist_diag`, Standard blieb `librespot`; temporärer Sink/RTP-Sender danach entfernt |
| RTP/SDP und Abtastrate mit Kodi 22/HDMI | 48-kHz-Stereo/S16BE/PT127 mit lokalem RTP-Port 23434 und Kodi-Player führte laut Nutzer zu hörbarem Ton; 44,1 kHz, Dauer, Pause/Resume und HDMI-Wechsel noch offen |
| WebSocket-Feldschema der installierten Version | dokumentiert, Integration gegen echte Version offen |
| Soloist-Updatequelle und Prüfsummen | kein signierter Feed in geprüften Spotify-Seiten gefunden |
| Kodi-22-Metadaten/API-Version | gegen die konkrete CoreELEC-Installation validieren |
| Private GitHub-Quelle als Kodi-Updatequelle | funktioniert ohne Authentisierung voraussichtlich nicht; Bereitstellung separat entscheiden |

Die erste statische Archivprüfung erfolgte auf dem Arbeits-Host mit Node.js und einem lokalen ELF-Datenparser. Eine zweite, aktuelle Archivkopie wurde am 13. November 2026 direkt auf CoreELEC per `curl` geladen; dort gelangen `--version`, regulärer Daemonstart, Loopback-Listener, Connect-Anmeldung, Sitzungswiederverwendung, Kodi-Add-on-Datenpfad, kontrollierter Shutdown sowie ein erster isolierter Kodi-Audio-Proof. Dauer-, Bedienungs-, HDMI- und Koexistenztests bleiben spätere Etappen.

## Qualitätsgates und Umsetzungsplan

1. Zielgerät inventarisieren: CoreELEC-/Kodi-/Python-Version, Architektur, libc, PulseAudio, `pactl`, Module, Audioausgabe und freie Ports; ohne Systemänderung.
2. **Erledigt:** offizielles Binary-Archiv statisch geprüft; ELF-Interpreter, Architektur, `DT_NEEDED`, Symbolversionen mit dem exakten CoreELEC-RC1-Buildquellstand verglichen. Das aktuelle Gerät-Binary 1.3.10.68 lief mit `--version` erfolgreich.
3. **Erledigt:** Native Laufzeitprobe am N2+: Soloist mit Loopback-WebSocket und separaten Daten-/Cachepfaden gestartet; Status/Endpoint geprüft, gespeicherte Anmeldung nach Restart vorhanden, kontrollierter SIGINT-Shutdown ohne PID-Datei.
4. **Erster Proof erledigt:** isolierter 48-kHz-RTP/SDP-Pfad zu Kodi führte laut Nutzer zu hörbarem Ton; temporäre Module wurden aufgeräumt. Dauer, 44,1 kHz, Pause/Fortsetzen, HDMI-Wechsel und Koexistenz bleiben spätere Systemtests.
5. Architektur-Gate dokumentieren. Bei ABI- oder Audiohindernis keine umfangreiche Player-Integration beginnen.
6. Minimales Service-Add-on mit Kodi-Lifecycle, geschützter Schlüsselablage, Prozessüberwachung und WebSocket-State umsetzen.
7. Kodi-Player, Metadaten, Cover, Steuerung und Konfliktverhalten ergänzen.
8. Download/Update erst nach gesicherter Archivvalidierung, Rollback und Klärung der offiziellen Updatequelle umsetzen.
9. Reproduzierbares Kodi-ZIP/Repository-Metadaten bauen; Unit-Tests und ZIP-Inhaltsprüfung ausführen.
10. Auf dem N2+ die Installations-, Spotify-, Wiedergabe-, Neustart-, Netzwerk- und Updatefälle aus `ziel.md` testen. Nicht getestete Kriterien offen ausweisen.

## Quellen

- [Spotify Soloist – Übersicht](https://developer.spotify.com/documentation/soloist)
- [Downloads und Updates](https://developer.spotify.com/documentation/soloist/reference/downloads-and-updates)
- [Spotify Soloist Overview](https://developer.spotify.com/documentation/soloist/concepts/overview)
- [CLI](https://developer.spotify.com/documentation/soloist/reference/command-line)
- [Authentifizierung](https://developer.spotify.com/documentation/soloist/concepts/authentication)
- [WebSocket API](https://developer.spotify.com/documentation/soloist/reference/websocket-api)
- [Kodi Service-Add-ons](https://kodi.wiki/view/Service_add-ons) und [addon.xml](https://kodi.wiki/view/Addon.xml)
- [Kodi Built-in `PlayMedia`](https://kodi.wiki/view/List_of_Built_In_Functions) und [Kodi JSON-RPC API](https://kodi.wiki/view/JSON-RPC_API)
- [PulseAudio module documentation](https://wiki.freedesktop.org/www/Software/PulseAudio/Documentation/User/Modules/)
- Kodi source: [Player API](https://github.com/xbmc/xbmc/blob/master/xbmc/interfaces/legacy/Player.h), [RTP/SDP input routing](https://github.com/xbmc/xbmc/blob/master/xbmc/cores/VideoPlayer/DVDInputStreams/DVDFactoryInputStream.cpp)
- CoreELEC `coreelec-22`: [Build options](https://github.com/CoreELEC/CoreELEC/blob/coreelec-22/distributions/CoreELEC/options)
- CoreELEC RC1: [exact build options](https://github.com/CoreELEC/CoreELEC/blob/22.0-Piers_rc1/distributions/CoreELEC/options)
- CoreELEC `coreelec-22`: [Kodi package](https://github.com/CoreELEC/CoreELEC/blob/coreelec-22/packages/mediacenter/kodi/package.mk), [Python 3 package](https://github.com/CoreELEC/CoreELEC/blob/coreelec-22/packages/lang/Python3/package.mk)
- CoreELEC: [22.0-Piers RC1 release notes](https://github.com/CoreELEC/CoreELEC/releases/tag/22.0-Piers_rc1)
- CoreELEC RC1: [glibc package](https://github.com/CoreELEC/CoreELEC/blob/22.0-Piers_rc1/packages/devel/glibc/package.mk), [GCC/libatomic package](https://github.com/CoreELEC/CoreELEC/blob/22.0-Piers_rc1/packages/lang/gcc/package.mk), [PulseAudio package](https://github.com/CoreELEC/CoreELEC/blob/22.0-Piers_rc1/packages/audio/pulseaudio/package.mk), [Kodi package](https://github.com/CoreELEC/CoreELEC/blob/22.0-Piers_rc1/packages/mediacenter/kodi/package.mk), [Python package](https://github.com/CoreELEC/CoreELEC/blob/22.0-Piers_rc1/packages/lang/Python3/package.mk)
- [Kodi-Soloist-Referenz](https://github.com/willheisenberg/kodi-soloist)
- Kodi-Soloist-Referenz: [PulseAudio/RTP](https://github.com/willheisenberg/kodi-soloist/blob/main/service.soloist/resources/lib/pulseaudio.py) und [Kodi-Player](https://github.com/willheisenberg/kodi-soloist/blob/main/service.soloist/resources/lib/player.py)
- CoreELEC `coreelec-22`: [librespot package.mk](https://github.com/CoreELEC/CoreELEC/blob/coreelec-22/packages/addons/service/librespot/package.mk), [PulseAudio/RTP-Code](https://github.com/CoreELEC/CoreELEC/blob/coreelec-22/packages/addons/service/librespot/source/resources/lib/pulseaudio.py), [PulseAudio-Paket](https://github.com/CoreELEC/CoreELEC/blob/coreelec-22/packages/audio/pulseaudio/package.mk)
