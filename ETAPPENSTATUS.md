# Etappenstatus

## Aktueller Stand

- Ziel: privates Kodi-Service-Add-on für Spotify Soloist; primäres Ziel ist Odroid N2+ mit CoreELEC 22 / Kodi 22. Android ist ausgeschlossen.
- Verbindliche Grenzen: kein Docker, keine Systemänderungen, Installation und Bedienung über Kodi. Soloist-Binary, Schlüssel und Sitzung werden nicht ins Git-Repository aufgenommen.
- Etappe 2: Add-on-Grundgerüst und Kodi-API-Verträge sind lokal implementiert. XML-/Dateistruktur-Fallbackprüfung bestanden; Python-Tests und Installation/Lifecycle auf dem Kodi-Ziel konnten mit diesem Host nicht ausgeführt werden.
- Plan: `Etappenplan.md`; Coding-Regeln: `CODING_RULES.md`.
- Vorarbeit: `Analyse_Phase_1.md` enthält Quellen-, statische ELF- und Zielgerät-Prüfungen. Auf CoreELEC 22 RC1/AArch64 wurden ABI-/Start-, Add-on-Datenpfad-, Sitzungs-, Shutdown- und erster isolierter 48-kHz-RTP/SDP-Audioweg geprüft. Etappe 1 ist für dieses konkrete Implementierungsziel abgeschlossen; längere Audiostabilität und Bedienung bleiben spätere Etappen.
- Laufzeit- und Audiofunktionen sind nicht implementiert. Die manuelle Hardwareprobe ist kein Add-on-Implementierungs- oder Supportfreigabe-Nachweis.
- Etappe 1 abgeschlossen für den Machbarkeitsnachweis CoreELEC 22 RC1 / Kodi 22 RC1 / Odroid N2+ / AArch64. Das ist eine Freigabe, mit Etappe 2 für dieses Ziel zu beginnen, keine Endnutzer-Supportfreigabe. Andere Plattformen bleiben ungeprüfte Kandidaten.

## Etappenstatus

| Etappe | Status |
|---|---|
| 0 – Projekt- und Repository-Grundlage | abgeschlossen |
| 1 – Plattform- und Machbarkeitsprüfung | abgeschlossen am 13. November 2026; CoreELEC-Ziel machbar, noch keine Supportfreigabe |
| 2 – Kodi-Add-on-Skelett und API-Verträge | implementiert; Kodi-Zielabnahme offen |
| 3 – Soloist-Laufzeit, Schlüssel und Prozesslebenszyklus | offen |
| 4 – WebSocket und Spotify-Steuerung | offen |
| 5 – Audio und Kodi-Player | offen |
| 6 – Kodi-Bedienung und Diagnose | offen |
| 7 – Updates, Packaging und Veröffentlichungsvorbereitung | offen |
| 8 – Systemtests und Supportfreigabe | offen |

## Etappe 0 – Ergebnis

- Lokales Git-Repository im vorhandenen Projektordner. Der lokale Commit und der GitHub-Commit enthalten denselben Projektbaum; wegen fehlender Git-Transport-Anmeldedaten haben sie unterschiedliche Commit-IDs und der lokale `main`-Commit ist kein Kind des GitHub-Initial-Commits.
- `origin` verweist auf `https://github.com/blauesgruen/service.soloist.git`.
- GitHub-Verbindung bestätigte zu Beginn das private Repository `blauesgruen/service.soloist`, Standardbranch `main`, mit Initial-Commit `1a8a433ec3ff654da3b4250bf9086c0bea65ab66`. Der Remote enthielt zu diesem Zeitpunkt nur `LICENSE`; dessen Git-Blob-SHA entspricht exakt der lokalen GPL-2-Lizenzdatei. Der Nutzer hat bestätigt, das Repository angelegt zu haben.
- Zu Beginn war das lokale `main` noch ein unveröffentlichter/unborn Branch und hatte keine lokale Referenz auf den Remote-Commit. `git fetch origin` scheiterte im lokalen Git-Transport an fehlenden GitHub-Anmeldedaten. Der GitHub-API-Zugriff kann den Remote lesen. Der veröffentlichte Projekt-Commit wurde auf dem bestehenden Initial-Commit aufgebaut; der lokale Commit hat eine separate Historie.
- Vorhandene Dateien im Arbeitsordner waren ausschließlich die Projektdokumente sowie der leere Dokumentations-Unterordner `docs/etappen`; keine Soloist-Binärdatei, Schlüssel- oder Sitzungsdatei war vorhanden.
- `README.md` beschreibt Zweck, aktuellen Nicht-Implementierungsstatus, Repository-Aufteilung, Branch-/Releaseablauf und die Trennung zwischen privater Quellcodeablage und Kodi-Updatequelle.
- `LICENSE` enthält denselben GPL-2-Lizenztext wie der bestehende Remote-Blob; `README.md` legt für eigenständigen Projektquellcode `GPL-2.0-only` fest. Spotify-Binary und Marken sind davon ausgenommen.
- `.gitignore` schließt Build-/ZIP-Ausgaben, Soloist-Archive und -Binary, Geheimnis-/Sitzungsdateien sowie Python-Caches aus.
- `Etappenplan.md` wurde korrigiert: Ein GitHub-Repository-Erstellungswerkzeug ist nicht mehr nötig, weil das private Repository bereits existiert und erreichbar ist.
- Die Dateien waren am Ende der vorherigen Etappe lokal und uncommittet. Der Projektverantwortliche hat Commit und Push am 13. November 2026 ausdrücklich angewiesen; der aktuelle Stand ist im Abschnitt „Git-Stand“ festgehalten.

## Prüfungen in Etappe 0

- Ordnerinventar geprüft: bestanden.
- Lokaler Git-Status geprüft: Repository auf `main`, noch kein Commit.
- Remote-URL mit der erreichbaren privaten GitHub-Repository-Identität abgeglichen: bestanden.
- Ausschlussregeln mit Beispielpfaden für Binary, Geheimnis-/Laufzeitdaten und Build-Artefakte geprüft; geplante `soloist_process.py`-Quelldatei wird nicht ignoriert: bestanden.
- Keine Tests ausgeführt; in Etappe 0 gibt es noch keinen Programmcode.

## Etappe 1 – Ergebnis

- Spotify listet aktuelle Archive für Linux ARM64, ARM32 und x86-64, macOS Apple Silicon und Windows x86-64; außerdem 90 Tage Buildlaufzeit und Exit-Code 10 nach Ablauf. Linux-Audio nutzt laut Doku PipeWire mit PulseAudio-Fallback. Eine ELF-/glibc-/Shared-Library-Baseline für CoreELEC ist nicht dokumentiert.
- Das eingeschaltete CoreELEC-Gerät meldet `22.0-Piers_rc1`, `Amlogic-no.aarch64` und Kernel `5.15.196`. Der Build-ID entspricht dem offiziellen RC1-Quellstand: Kodi `22.0rc1-Piers`, Python `3.14.8`, glibc `2.44`, GCC `16.2.0`, PulseAudio `17.0`; PulseAudio ist aktiviert, PipeWire deaktiviert und `pulseaudio.service` im Image-Build aktiviert. Das belegt Build-Konfiguration, nicht laufende Dienste oder Audio.
- Das offizielle Spotify-Archiv wurde per HTTPS nach `/tmp` geladen und statisch geprüft. ELF64/AArch64, Loader `/lib/ld-linux-aarch64.so.1`, GLIBC-Symbolbedarf bis `2.38`, Abhängigkeit von `libatomic.so.1`, `LIBATOMIC_1.0`; kein RPATH/RUNPATH. Statische Strings zeigen Laufzeit-Audiobibliotheken `libpulse.so.0` und `libpipewire-0.3.so.0`. Der exakte CoreELEC-RC1-Build konfiguriert glibc `2.44` und installiert AArch64-libatomic. Das spricht für passende ABI-Abhängigkeiten, ersetzt aber keinen Starttest am Gerät.
- Die manuelle SSH-Diagnose bestätigt PulseAudio 17 am laufenden Ziel, Default-Format Stereo/44.1 kHz, vorhandenen `librespot`-Null-Sink und ein vorhandenes RTP-Sendemodul zu `127.0.0.1:23432`. Das vorhandene librespot-Audio wurde nicht verändert. `libatomic.so.1` und `libpulse.so.0` sind im Zielsystem vorhanden.
- Ein aktueller offizieller ARM64-Download wurde direkt auf CoreELEC geprüft: Archiv-SHA-256 `2801355b367b0155136b4a13d3a0433fe151f3dafd894b44ac337cac294229b0`; Binary-SHA-256 `793210d7acd7ebcc76e0c565c8ab5bc1b5c2090274a96f6ccf74f30165ffb323`. `./soloist --version` lief erfolgreich und meldete `1.3.10.68 build 1794528096 (20261113) (g19412df6ea) (linux/aarch64)`, Exit-Code 0. Die Werte sind lokale Identifikatoren, keine von Spotify veröffentlichte Integritätsbestätigung.
- `./soloist --help` bestätigt die erforderlichen Optionen Gerätename/API-Schlüssel, getrennte Daten-/Cachepfade und Loopback-WebSocket mit automatischer Portwahl. Der normale Connect-Login geschieht durch Auswahl des gestarteten Geräts in der Spotify-App; `--pair` wird nicht verwendet, da es laut aktueller Doku eine Sitzung ersetzen kann. Schlüssel werden nicht in Chat, Logs oder Screenshots geteilt.
- `./soloist ctl --help` bestätigt Statusabfrage ohne Login, Now-/Queue-/Eventbeobachtung, Steueraktionen und Datenverzeichniswahl. Live-Status meldete nach einem Neustart mit demselben temporären Datenpfad `running`, WebSocket auf Loopback, `logged in: yes`, `active device: no`; die gespeicherte Anmeldung wurde damit nachgewiesen.
- Ein regulärer Daemonstart mit eigenem Namen, temporären Daten-/Cachepfaden, Loopback-WebSocket und lokal verdeckt eingegebenem Schlüssel war erfolgreich. Logs meldeten Listener `127.0.0.1:46615`, Connect-Anmeldung und Aktivierung als Gerät; Wiedergabezustandswechsel traten auf. Private Konto-/Track-Angaben wurden nicht übernommen. Der Nutzer beendete den Vordergrundprozess; sauberer Shutdown ist nicht bestätigt.
- Der erste Daemonstart lief noch über den Standard-Sink `librespot` und belegt allein kein isoliertes Kodi-Audio. Im späteren isolierten Test lief Soloist mit `PULSE_SINK=soloist_diag`; dessen Input lag auf Sink 2. Ein neuer RTP-Sender (Modul 17) verwendete `soloist_diag.monitor` und Port `23434`; der Standard blieb `librespot`. Das bestehende Modul 15/Port `23432` wurde nicht verändert.
- Nach SIGINT an den von `ctl status` gemeldeten Soloist-PID meldete `./soloist ctl status -D data` `not running` und keine PID-Datei. Der kontrollierte Prozessstopp ist damit belegt; der exakte Prozess-Exitcode wurde nicht erfasst.
- `paplay`, `pacat`, `parec`, `aplay` und `kodi-send` sind vorhanden; `ffmpeg`, `ss` und `netstat` fehlen. `kodi-send --help` bestätigt EventServer-Aktionen. Nach dem Test bleibt `librespot` Default-Sink; es gibt keine aktiven Sink-Inputs.
- `/proc/net/udp*` zeigt SAP-Port 9875 und Kodi EventServer 9777 gebunden, vorhandenen RTP-Sender zum Zielport 23432 und Testport 23434 ohne Treffer. CoreELEC-librespot-Quellcode bestätigt `nc -lup 9875`, Sink `librespot` und RTP-Port 23432. Keine Prozesse zuordnen oder Module verändern; separaten Test-RTP-Port 23434 verwenden.
- Beim isolierten Test lud PulseAudio `soloist_diag` mit Modul-ID 16 (48 kHz Stereo); `librespot` blieb Standard. Der RTP-Sender mit Modul-ID 17 nutzte Port 23434. Kodi/FFmpeg erkannte die CRLF-SDP-Datei; `/proc/net/udp` zeigte anschließend den lokalen Listener `127.0.0.1:23434`. `PlayMedia()` allein scheiterte zunächst. Das unter `/storage/.kodi/userdata/scripts/play_sdp.py` ausgeführte Kodi-Python-Skript rief `xbmc.Player().play()` erfolgreich auf. Nutzer meldete hörbaren Ton. Die tatsächliche Medienidentität und längere Stabilität sind nicht separat bestätigt.
- Bereinigung bestätigt: `pactl get-default-sink` blieb `librespot`; `pactl list short sinks/modules` zeigte danach nur den bestehenden Sink `librespot` und RTP-Modul 15 zu Port 23432. Die temporäre Skriptdatei wurde entfernt; Testmodule 16/17 sind entladen.
- Der vorgesehene Ordner `/storage/.kodi/userdata/addon_data` existiert und ist beschreibbar/durchsuchbar. Eine temporäre Kopie des offiziellen Soloist-Binaries startete unter `/storage/.kodi/userdata/addon_data/service.soloist.native/diag/` mit `--version`; Binary und `diag`-Verzeichnis wurden anschließend entfernt. Das belegt Schreib- und Ausführungsfähigkeit im vorgesehenen Add-on-Datenpfad.
- Die erste Archiv-/Binary-Kopie blieb auf dem Arbeits-Host unter `/tmp` und wurde dort nicht ausgeführt. Die separate CoreELEC-Probe lief aus `/tmp/soloist-diag.Qftvmy`; kein Binary wurde ins Projekt übernommen. Spotify veröffentlicht keine Prüfsumme; die SHA-256-Werte sind lokale Identifikatoren.
- Der Host hat weder `curl`, `wget`, `python3`, `readelf`, `objdump` noch `file`; Download erfolgte mit Node.js, ELF-Felder wurden mit einem lokalen Node.js-Parser ausgewertet.
- CoreELEC-Quellen belegen einen librespot-Referenzweg mit Null-Sink/RTP; Kodi-Quellen belegen URL-Wiedergabe und RTP/SDP-Input-Routing. Das sind Build-/API-Belege, kein Laufzeitbeweis für den Audioweg.
- `python3 --version` meldet Python 3.14.8; `kodi` und `getconf` sind nicht im Shell-`PATH`. Das beweist nicht, dass Kodi fehlt. `pactl` und die genannten PulseAudio-Ressourcen sind vorhanden. Erster Kodi-Player-/Audio-Proof, Add-on-Datenpfad, gespeicherte Anmeldung nach Neustart und kontrollierter Shutdown sind belegt.
- Etappe-1-Gates sind für das konkrete CoreELEC-Ziel erfüllt; die Kombination kann in Etappe 2 als einziges erstes Implementierungsziel aufgenommen werden. Das ist keine Supportfreigabe. Andere Plattformen bleiben ungeprüft; längere Audiostabilität, Pause/Resume, HDMI-Wechsel und Koexistenz sind spätere Laufzeit-/Systemtests.
- Keine automatisierten Projekttests ausgeführt. `--version`, regulärer Daemon-/Connect-Start und erster isolierter Audiotest auf CoreELEC sind oben dokumentiert. Keine Projektdateien mit Binary oder Geheimnissen erzeugt. Temporäre PulseAudio-Module 16/17 und das Kodi-Hilfsskript wurden entfernt; der bestehende Sink und Sender blieben übrig.

## Etappe 2 – Ergebnis

- Add-on-Ordner `service.soloist.native/` mit stabiler ID und Kodi-Manifest angelegt. `addon.xml` deklariert `xbmc.service`, ein als `executable` sichtbares `xbmc.python.script`, die `xbmc.python`-API-Mindestversion 3.0.0, Linux als Kodi-Plattform sowie das konkrete Projektziel CoreELEC 22 RC1 / Kodi 22 RC1 / Odroid N2+ / AArch64. Die Metadaten erteilen keine Supportfreigabe.
- `service.py` startet als leeres Service-Gerüst, löst `getAddonInfo("profile")` über `xbmcvfs.translatePath()` auf, legt das Add-on-Profilverzeichnis bei Bedarf an und wartet über `xbmc.Monitor.waitForAbort(1)` auf Kodi-Abbruch. Es werden keine Kindprozesse, Netzwerkschnittstellen oder Audioressourcen gestartet.
- `menu.py` bietet eine einfache lokalisierte Statusansicht. Sie benennt ausdrücklich, dass Soloist-Laufzeit und Audiofunktionen nicht implementiert sind.
- `resources/settings.xml` enthält nur die bereits verwendete Option für eine optionale Startbenachrichtigung (Standard: aus). Deutsche und englische `.po`-Kataloge enthalten die sichtbaren Script-/Einstellungstexte.
- `docs/etappen/Etappe_2_API_Vertraege.md` beschreibt Service-, Menü-, Profilpfad- und Metadatenverträge sowie die Grenze zwischen API-Mindestversion und tatsächlichem Kodi-22-Testziel.
- Test-Stubs für die verwendeten Kodi-APIs sowie `tests/test_addon_structure.py` ergänzen minimale Prüfungen für Manifest-ID und -Einstiegspunkte, Settings/Sprachdateien, Kodi-Profilpfad, Abbruchsignal und Statusdialog. Es waren keine vorhandenen Programmtests zu ändern.
- **Nicht als bestanden behauptet:** Kodi-ZIP-Installation, echter Service-Start, Dialoganzeige und Kodi-Shutdown auf dem Odroid. In dieser Umgebung war weder ein Kodi-Ziel verfügbar noch ein ZIP-Werkzeug vorhanden. Ein Kodi-installierbares ZIP wurde in Etappe 2 nicht erzeugt.

## Prüfungen in Etappe 2

- `python3 -m unittest discover -s tests -v`: **nicht ausführbar** – der Arbeits-Host meldet `python3: command not found`. Keine Python-Testassertion wurde ausgeführt.
- Alternative Host-Werkzeuge: `xmllint`, `xmlstarlet`, `zip` und `unzip` sind nicht verfügbar.
- Node-basierter Fallback: **bestanden** für XML-Tag-Verschachtelung von `addon.xml` und `resources/settings.xml`, erforderliche ID-/Extension-/Linux-Metadaten, vorhandene Einstiegspunkte sowie erforderliche Sprach-IDs in Deutsch und Englisch. Dieser Fallback validiert weder Kodi-Schema-Kompatibilität noch Python-Syntax oder tatsächliche Kodi-Laufzeit.
- Keine Kodi-Installation, Hardwaretests, ZIP-Erstellung, Soloist-Funktion, Spotify-Steuerung oder Audiofunktion ausgeführt.
- Repository-Prüfung zu Beginn: `origin` stimmte mit `https://github.com/blauesgruen/service.soloist.git` überein; das private GitHub-Repository war erreichbar, `main` zeigte auf Initial-Commit `1a8a433ec3ff654da3b4250bf9086c0bea65ab66` und enthielt nur `LICENSE`. Lokal war `main` noch ohne Commit; alle Projektdateien und Etappe-2-Dateien standen uncommittet.
- Dokumentwiderspruch: Der Abschnitt „Vorarbeit und aktueller Stand“ am Ende von `Etappenplan.md` behauptet noch, Git sei nicht eingerichtet und es gebe keinen Add-on-Code. Das widerspricht dem tatsächlichen lokalen Zustand und dem neueren Statusbericht. Dieser Abschnitt wurde außerhalb des Etappe-2-Umfangs nicht geändert.

## Offene Punkte nach Etappe 2

- Python-Tests auf einer Umgebung mit Python ausführen und etwaige Fehler beheben.
- Add-on als ZIP unter der Ordnerwurzel `service.soloist.native/` paketieren und auf CoreELEC 22 RC1 / Kodi 22 RC1 installieren.
- Auf dem Odroid prüfen: Service startet beim Kodi-Profilstart einmal, Status-Script öffnet den Dialog, optionale Meldung folgt der Einstellung, Shutdown beendet die Warteschleife. Installations-/Laufzeitnachweise in diesem Status ergänzen.
- Etappe 3 erst beginnen, wenn diese Etappe-2-Zielabnahme abgeschlossen ist. Soloist-Laufzeit, Schlüssel, Download, Spotify-Steuerung und Audio bleiben unangetastet.
- Keine weiteren Commits oder Pushes ohne ausdrückliche Anweisung.

## Übergreifende offene Punkte und Risiken

- Die Etappe-1-Proben belegen Machbarkeit, nicht Produktfunktion oder Supportstatus. Spätere offene Punkte: längere Wiedergabe, 44,1 kHz, Pause/Resume, HDMI-Wechsel, Koexistenz, WebSocket-Laufzeitintegration und Supporttests. Schlüssel und PulseAudio-Cookie nicht teilen.
- Das private GitHub-Repository ist eine Quellcodeablage und keine Kodi-Updatequelle. Der lokale Git-Transport besitzt keine GitHub-Anmeldedaten; der Commit wird über die verbundene GitHub-Schnittstelle übertragen.
- Etappe-0- und Etappe-2-Dateien wurden vor dem Commit geprüft; siehe den nachstehenden Git-Stand.

## Startauftrag für das nächste frische Context-Fenster

Lies zuerst `ziel.md`, `Analyse_Phase_1.md`, `Etappenplan.md`, `ETAPPENSTATUS.md` und `CODING_RULES.md`. Prüfe den lokalen Ordner, `git status --short --branch`, `origin` und den privaten GitHub-Stand erneut. Schließe zunächst die offene Etappe-2-Abnahme für ausschließlich CoreELEC 22 RC1 / Kodi 22 RC1 / Odroid N2+ / AArch64: führe `python3 -m unittest discover -s tests -v` aus, erstelle ein Kodi-ZIP mit der Add-on-ID als Ordnerwurzel und installiere/prüfe es am Zielgerät (Service-Start, Status-Script, optionale Startmeldung und Kodi-Shutdown). Aktualisiere diesen Status mit den tatsächlichen Ergebnissen. Beginne Etappe 3 erst, wenn die Etappe-2-Abnahme bestanden ist. Etappe 1 belegt Machbarkeit, keine Supportfreigabe. Spätere Audiotests bleiben Dauer, 44,1 kHz, Pause/Resume, HDMI und Koexistenz. Keine SAP-Zweitinstanz, keine Schlüssel/Cookies teilen. Keine weiteren Commits oder Pushes ohne ausdrückliche Anweisung.

## Git-Stand

- Commit und Push des vollständigen lokalen Projektstands wurden am 13. November 2026 ausdrücklich angewiesen.
- Projekt-Snapshot vor dieser Statuskorrektur: lokaler Commit `0ae0074ff97da2baf5bf9c598331f873493e6c62` und GitHub-Commit `0bf6696bc321b52c8eb8206bd7f1ad6774f326c7` hatten denselben Projektbaum `1058555f76cf3a08e8432cd8816e6a8579ce1548`. Der GitHub-Commit hat den Elterncommit `1a8a433ec3ff654da3b4250bf9086c0bea65ab66`; der lokale Commit nicht. Eine nachfolgende Statuskorrektur hält diese Abweichung fest. Die GitHub-Veröffentlichung wurde über die verbundene GitHub-Schnittstelle ausgeführt, weil `git fetch origin` an fehlenden Transport-Anmeldedaten scheiterte. Vor dem nächsten Git-Push muss die lokale Branch-Historie mit GitHub abgeglichen werden.
