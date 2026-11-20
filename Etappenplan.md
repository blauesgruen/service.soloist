# Etappenplan – Kodi Soloist Native

## Ziel

Ein Kodi-Service-Add-on für Spotify Soloist, dessen Installation, Einrichtung und Bedienung über Kodi erfolgen. Android ist ausgeschlossen. Unterstützt werden nur Systeme, auf denen Soloist nativ lauffähig ist und die Audioausgabe zuverlässig an Kodi übergeben werden kann.

Die Plattformliste ist zunächst eine Kandidatenliste. Ein System gilt erst dann als unterstützt, wenn seine Etappen-Gates bestanden und die Ergebnisse dokumentiert sind.

## Feste Vorgaben

- Kein Docker. Die Vorgabe aus ziel.md bleibt maßgeblich, solange sie nicht ausdrücklich geändert wird.
- Das Spotify-Soloist-Binary wird zur Laufzeit direkt von Spotify bezogen und nicht in Quellcode, Kodi-ZIP oder Repository-Artefakte aufgenommen.
- Keine Änderungen an CoreELEC-/LibreELEC-Systemdateien und keine manuelle Paketinstallation.
- Jede dauerhafte Nutzereinrichtung ist über Kodi möglich.
- Keine Plattform wird aufgrund ähnlicher Architektur als kompatibel angenommen.
- Keine Aussage „unterstützt“, bevor die konkrete Kodi-/OS-/Architektur-/Audio-Kombination geprüft wurde.

## Plattformkandidaten

| Plattform | Soloist-Artefakt laut Spotify | Einstufung |
|---|---|---|
| Linux AArch64 | vorhanden | Kandidat: CoreELEC, LibreELEC und allgemeines Linux; ABI und Audio je Ziel prüfen |
| Linux ARM32 / ARMv7 | vorhanden | Kandidat; nur aufnehmen, wenn Kodi-Zielgeräte und Audioweg nachgewiesen sind |
| Linux x86-64 | vorhanden | Kandidat; generisches Linux mit Kodi prüfen |
| macOS Apple Silicon | vorhanden | bedingter Kandidat; eigener Core-Audio-zu-Kodi-Weg erforderlich |
| Windows x86-64 | vorhanden | bedingter Kandidat; eigener WASAPI-zu-Kodi-Weg erforderlich |
| Android | kein offizielles Soloist-Artefakt in der geprüften Downloadliste | ausgeschlossen |

Eine Architekturdatei allein belegt keine Kodi- oder Audio-Kompatibilität. CoreELEC und LibreELEC sind getrennte Testziele, auch wenn beide dieselbe ARM64-Soloist-Datei verwenden können.

## Etappen

### Etappe 0 – Projekt- und Repository-Grundlage

**Ziel:** Arbeitsgrundlage und privates GitHub-Repository herstellen.

**Arbeiten:**
- Lokales Git-Projekt im vorhandenen Ordner Soloist einrichten.
- Privates GitHub-Repository mit passendem Namen und Standardbranch anlegen und verbinden.
- Dokumente und später Add-on-Code von generierten ZIPs, Schlüsseln, Sitzung und Soloist-Binary trennen.
- Minimale Struktur, Lizenzentscheidung und Branch-/Releaseablauf festlegen.

**Abnahmekriterien:**
- Lokales Projekt und privates Remote sind erreichbar.
- Es liegen keine Spotify-Geheimnisse, Sitzungsdaten oder Binärdownloads im Repository.
- Noch keine Laufzeit- oder Audiofunktion wird als implementiert behauptet.

**Status:** abgeschlossen am 12. November 2026. Das private Repository `blauesgruen/service.soloist` war bereits angelegt und ist über die GitHub-Verbindung erreichbar. Der lokale Ordner wurde als Git-Projekt auf `main` eingerichtet und mit `origin` verbunden. Es wurde nichts committet oder gepusht.

### Etappe 1 – Plattform- und Machbarkeitsprüfung

**Ziel:** Verbindliche Support-Matrix und Architekturentscheidung erstellen, bevor umfangreiche Implementierung beginnt.

**Arbeiten:**
- Für jedes Ziel OS, Kodi-Version, CPU-Architektur, Audio-API, verfügbare Kodi-/Systemabhängigkeiten und Installationsweg festhalten.
- Offizielle Soloist-Downloads je Architektur prüfen: Archivpfade, ELF-/Executable-Format, ABI, dynamische Bibliotheken und Startverhalten.
- Pro Plattform Soloist-Prozess, Datenpfad, Schreib-/Ausführungsrechte und Shutdown prüfen.
- Für Linux PulseAudio/RTP/SDP zu Kodi untersuchen; für macOS Core Audio und Windows WASAPI jeweils einen separaten Weg bewerten.
- Spotify-WebSocket, Authentifizierung, Schlüsselverwendung und Lizenz-/Weitergabebedingungen gegen die aktuelle Dokumentation prüfen.
- Pro Kombination ein Ergebnis festlegen: unterstützt, bedingt unterstützt oder ausgeschlossen.

**Abnahmekriterien:**
- ABI- und Audio-Proof für jedes als unterstützt geplante Ziel liegt vor.
- Abhängigkeiten können ohne Systemänderung und vollständig über Kodi bereitgestellt werden.
- Für jede nicht geprüfte Kombination ist die Lücke ausdrücklich notiert.
- Architekturentscheidung und verbleibende Risiken sind in Analyse_Phase_1.md und der Support-Matrix nachvollziehbar.

**Gate:** Wenn Prozessstart, sicherer Datenpfad oder Kodi-Audioübergabe auf einem Ziel nicht möglich ist, wird dieses Ziel nicht in die Implementierung als unterstützt aufgenommen. Eine Änderung der festen Vorgaben braucht eine ausdrückliche Nutzerentscheidung.

**Status:** abgeschlossen am 13. November 2026 für die Machbarkeitsprüfung des konkreten Ziels CoreELEC 22.0-Piers RC1 / Kodi 22 RC1 / Odroid N2+ / AArch64. ABI-/Prozessstart, gespeicherte Anmeldung nach Neustart, beschreib- und ausführbarer Kodi-Add-on-Datenpfad, kontrollierter Shutdown und ein erster hörbarer 48-kHz-RTP/SDP-Audioweg wurden auf dem Zielgerät nachgewiesen. Das ist eine Freigabe, Etappe 2 für dieses Ziel zu beginnen, keine Endnutzer-Supportfreigabe. Andere Plattformkandidaten bleiben ungeprüft und außerhalb des ersten Implementierungsziels.

### Etappe 2 – Kodi-Add-on-Skelett und API-Verträge

**Ziel:** Auf jeder freigegebenen Plattform ein installierbares, leeres Service-Add-on starten und sauber beenden.

**Arbeiten:**
- addon.xml, Service-Einstiegspunkt, Script-Menü, Einstellungen und Sprachdateien anlegen.
- Kodi-Abbruchsignal, Add-on-Datenpfad und Plattform-/Kodi-Metadaten anbinden.
- Test-Stubs für Kodi-APIs und minimale Strukturprüfungen ergänzen.

**Abnahmekriterien:**
- Kodi installiert das ZIP ohne Fehlermeldung.
- Der Service startet einmal, zeigt eine einfache Statusansicht und beendet sich beim Kodi-Shutdown.
- Add-on-ID und Ordnerstruktur sind stabil; keine Soloist-Funktion wird vorgetäuscht.

### Etappe 3 – Soloist-Laufzeit, Schlüssel und Prozesslebenszyklus

**Ziel:** Soloist kontrolliert beziehen, konfigurieren, starten, überwachen und stoppen.

**Arbeiten:**
- Download nur aus der offiziellen Quelle mit TLS-Prüfung.
- Archivpfade, Größe, Dateitypen und Zielarchitektur validieren.
- API-Schlüssel in Kodi erfassen, restriktiv speichern, nie loggen und Prozessargument-Risiko dokumentieren.
- Daten- und Cachepfade über Kodi-APIs setzen; Prozess eindeutig besitzen und kontrolliert beenden.
- Fehler und Zustände für fehlende Bibliotheken, falsche Architektur, Schreibfehler und unerwartetes Ende abbilden.

**Abnahmekriterien:**
- Kein Parallelstart, kein Beenden fremder Prozesse, kein Schlüssel in Logs.
- Downloadfehler lassen eine vorhandene funktionsfähige Version unbeschädigt.
- Start, Stop und Neustart sind für jede freigegebene Plattform praktisch geprüft.

### Etappe 4 – WebSocket und Spotify-Steuerung

**Ziel:** Lokale Soloist-API sicher anbinden und Zustände modellieren.

**Arbeiten:**
- Loopback-Bindung verlangen, dynamischen Port aus Laufzeitdateien lesen und API-Erreichbarkeit prüfen.
- Nachrichten validieren, Verbindung wiederherstellen und blockierende Kodi-Threads vermeiden.
- Auth-, Geräte-, Track-, Wiedergabe-, Positions- und Lautstärkezustände abbilden.
- Play, Pause, Next, Previous, Seek, Volume, Activate und Deactivate entsprechend den tatsächlich verfügbaren Aktionen steuern.

**Abnahmekriterien:**
- Unbekannte oder fehlerhafte Nachrichten führen nicht zum Serviceabsturz.
- Zustand bleibt nach Reconnect konsistent.
- Tests belegen, dass Kodi- und Soloist-Ereignisse keine Rückkopplungsschleifen erzeugen.

### Etappe 5 – Audio und Kodi-Player

**Ziel:** Spotify-Ton, Metadaten und Bedienung in Kodi integrieren.

**Arbeiten:**
- Je freigegebener Plattform den in Etappe 1 belegten Audioadapter umsetzen.
- Linux: PulseAudio-Sink und lokaler RTP-/SDP-Weg testen und implementieren, falls der Proof erfolgreich war.
- macOS/Windows: eigene Audioadapter nur für Plattformen bauen, deren Kodi-Übergabe nachgewiesen wurde.
- Kodi-ListItem/InfoTag, Cover und Status über die Python-API anbinden.
- Für Soloist-Künstler MBIDs über MusicBrainz zuordnen und in Kodis `InfoTagMusic` setzen. URI-Zuordnung bevorzugen, Namenssuche nur bei eindeutiger exakter Übereinstimmung; Treffer cachen und MusicBrainz-Anfragerate einhalten.
- Kodi lädt das Service-Add-on automatisch. Nach fünf Sekunden abbrechbarer Bereitschaftsverzögerung startet der Service den Soloist-Kindprozess ohne manuellen Menüaufruf, sofern Laufzeit und Einrichtung bereits vorhanden sind. Ein Binary-Download braucht die einmalige ausdrückliche Freigabe über die Einrichtung. Bei Kodi-Shutdown darf ein verzögerter Start nicht weiterlaufen.
- Statusdialog und Meldungen spiegeln den beobachteten Prozess- und WebSocket-Zustand wider; der Service-Start allein ist kein Beleg dafür, dass Soloist oder seine Steuerverbindung bereit ist.
- Ein standardmäßig ausgeschalteter Diagnosemodus protokolliert bei Bedarf Soloist-Wiedergabezustände samt Titel/Interpret, Kodi-Playeraktionen, WebSocket-Befehle/-Verbindungswechsel und zeitbegrenzte Player-Zeitproben. RTP-Paketzähler helfen, Ausfälle vor Kodis Empfänger zu erkennen; der lokale Python-Messrelay kann Timing leicht beeinflussen. Zugangsdaten, Audioinhalte und rohe WebSocket-Daten werden nie protokolliert.
- Wenn Spotify/Soloist einen Song startet, während Kodi bereits Radio oder eine andere Quelle abspielt, erscheint eine kurze Kodi-Meldung, dass Kodi-Radio läuft. Lösung: Radio stoppen und den Song in Spotify neu starten. Das Add-on übernimmt den laufenden Kodi-Player dabei nicht automatisch.
- Bei aktiviertem Diagnoselog alle fünf Sekunden Soloist-Status/Position, Kodi-Playerstatus/Quelltyp/Zeit sowie den Zustand des add-on-eigenen PulseAudio-Sinks und RTP-Sendemoduls protokollieren. Diese PulseAudio-Messung zeigt den lokalen Signalpfad, zählt aber keine tatsächlich gesendeten/empfangenen RTP-Pakete.
- Fortschritt und OSD-Steuerung nur dann als integriert ausweisen, wenn Kodis Player-Zeitbasis tatsächlich mit Soloist synchronisiert und Kodi-Aktionen nachweisbar an Soloist geleitet werden. InfoTag-Metadaten allein erfüllen diese Kriterien nicht.
- Eine Add-on-eigene Fortschrittsanzeige mit Kodi `WindowXMLDialog`/`ControlProgress` und Soloist-Positionsankern wäre eine getrennte Python-OSD-Alternative, keine native Kodi-Fortschrittsanzeige. Der Nutzer hat diese Option am 15. November 2026 zurückgestellt; nicht weiterverfolgen, bis sie ausdrücklich wieder aufgenommen wird.
- Konfliktregeln für Kodi-Video/-Musik/PVR und Spotify sowie Stop-/Freigabeverhalten umsetzen. Beim Start einer anderen Kodi-Quelle während Soloist läuft muss Soloist pausieren, während die neue Kodi-Quelle weiterlaufen darf; der Zieltest dafür steht aus.

**Abnahmekriterien:**
- Audio ist stabil und ohne dauerhafte Änderung der System-Audiokonfiguration hörbar. 0.3.10 spielte nach Autostart; ein einmaliger Hänger nach CoreELEC-Neustart wurde protokolliert (`CVideoPlayerAudio::Process - stream stalled`) und ist noch nicht erklärt. Stabilität nach Kaltstart bleibt zu prüfen.
- Pause, Fortsetzen, Trackwechsel und Kodi-Shutdown funktionieren.
- Nach einem Kodi-Neustart laufen Service und Soloist-Kindprozess ohne manuellen Menüaufruf an. Der Start wurde vom Nutzer mit 0.3.10 auf CoreELEC bestätigt. Die fünf Sekunden sind eine Verzögerung, kein Kodi-Bereitschaftssignal; sauberer Kodi-Shutdown ist noch separat zu prüfen.
- Bei Titelwechsel bleiben Audio und Vollbildwiedergabe erhalten. Fortschritt folgt nur dann als native Kodi-Anzeige, wenn Kodis Player-Zeitbasis nachweisbar synchron ist; sonst bleibt diese Funktion als Python/API-Blocker dokumentiert. Ein `stop()`/`play()`-Neustart gilt nicht als Lösung, wenn er den Vollbildmodus verlässt. Eine eigene Add-on-Anzeige ist zurückgestellt.
- Native Vor-/Zurück-Aktionen sind nicht an Soloists Queue angebunden. Quellenprüfung: kein Python-Callback für den Tastenwunsch; eine echte native Playlist wäre erforderlich. Vor Umsetzung müssen Resolver-Wiederverwendung, Queue-/Titelidentität, Spotify-seitiger Titelwechsel ohne Player-Neustart und sichere Audioübergabe bei Kodi-Navigation nachgewiesen sein. Details und Abnahmekriterien: `docs/etappen/Etappe_4_5_WebSocket_Audio_Kodi.md`, „Native Vor-/Zurück-Steuerung“. Artist-Slideshow-Verhalten bleibt separat offen. Nicht belegbare Python-/Kodi-Grenzen werden nicht als implementierte Unterstützung dargestellt.
- HDMI-/Gerätewechsel und Rückkopplungstests sind protokolliert. Ein optionaler Quellwechsel-/Konflikttest bedeutet: Soloist spielen lassen und zusätzlich Kodi-Musik oder ein Kodi-Video starten (und umgekehrt); beobachten, ob die Audioströme sich mischen oder Kodi/Soloist einander unerwartet stoppen. Er ist nur nötig, wenn wechselnde oder gleichzeitige Nutzung beider Quellen unterstützt werden soll.

### Etappe 6 – Kodi-Bedienung und Diagnose

**Ziel:** Einrichtung und Wartung vollständig über Kodi bedienbar machen.

**Arbeiten:**
- Einrichtungsassistent, Status, Verbindungsverwaltung, Einstellungen und Diagnoseansicht erstellen.
- Deutsch und Englisch pflegen.
- Schlüssel, Sitzungsreset, Updatezustand und Logexport sicher behandeln.
- Fehler verständlich anzeigen und technische Details redigiert protokollieren.

**Abnahmekriterien:**
- Erstinstallation und erneute Kopplung funktionieren ohne Terminal.
- Fehler führen zu konkreten Hinweisen statt allgemeiner Meldung.
- Exportierte Diagnose enthält keine Schlüssel oder Sitzungsdaten.

### Etappe 7 – Updates, Packaging und Veröffentlichungsvorbereitung

**Ziel:** Sichere Soloist-Aktualisierung und reproduzierbare Kodi-Artefakte bereitstellen.

**Arbeiten:**
- Soloist-Builddatum und Exit-Code 10 auswerten; Updatequelle und Prüfsummen nur entsprechend belegter Spotify-Metadaten verwenden.
- Download, Extraktion, Architekturprüfung, atomaren Austausch und Rollback testen.
- Reproduzierbares Kodi-ZIP und Kodi-Repository-Metadaten bauen.
- Privates GitHub-Quellrepository von der für Kodi erreichbaren Updatequelle trennen.
- Changelog, Installations-, Nutzungs-, Lizenz- und Wartungsdokumentation fertigstellen.

**Abnahmekriterien:**
- ZIP enthält weder Soloist-Binary noch Nutzerschlüssel oder Sitzungen.
- Defekte/abgebrochene Updates lassen die letzte gültige Installation erhalten.
- Kodi-Repository-Updates werden nur dann als verfügbar bezeichnet, wenn Kodi den Endpunkt tatsächlich ohne private GitHub-Anmeldung erreicht.

### Etappe 8 – Systemtests und Supportfreigabe

**Ziel:** Nur nachgewiesene Plattformen freigeben.

**Arbeiten:**
- Unit- und Strukturtests, Add-on-ZIP-Prüfung sowie vollständige Installations- und Updatepfade ausführen.
- Pro Plattform die Hardware-/Betriebssystem-Testmatrix aus ziel.md durchführen.
- Bestehendes librespot unangetastet lassen und Koexistenz testen.
- Offene Probleme, Versionsgrenzen und nicht getestete Geräte dokumentieren.

**Abnahmekriterien:**
- Jedes Supportlabel verweist auf bestandene Tests für Kodi-Version, Betriebssystem, Architektur und Audioweg.
- Nicht getestete Plattformen bleiben als Kandidat oder ausgeschlossen gekennzeichnet.
- Freigabe erfolgt erst nach expliziter Nutzerentscheidung.

## Frisches Context-Fenster: verbindliches Übergabeprotokoll

Jede Etappe wird in einem eigenen Context-Fenster bearbeitet. Keine Etappe wird parallel begonnen.

**Zu Beginn einer Etappe:**
1. ziel.md, CODING_RULES.md, Etappenplan.md und ETAPPENSTATUS.md vollständig lesen.
2. Den im Status genannten letzten Stand im Code, in Dateien und Tests selbst verifizieren.
3. Vor Codeänderungen die betroffenen vorhandenen Tests und ihre Assertions lesen.
4. Nur die aktive Etappe bearbeiten; offene Punkte anderer Etappen lediglich dokumentieren.

**Am Ende einer Etappe:**
1. ETAPPENSTATUS.md aktualisieren: Etappe, Ergebnis, geänderte Dateien, ausgeführte Prüfungen mit Status, offene Punkte und nächste Etappe.
2. Fakten, Annahmen und ungeprüfte Bereiche trennen.
3. Einen kopierfertigen Startauftrag für das nächste Context-Fenster in den Status aufnehmen.
4. Die nächste Etappe erst in einem neuen Context-Fenster starten.

## Vorarbeit und aktueller Stand

Dieser Abschnitt dokumentiert nur den Stand vor Etappe 0 und ist als historischer Ausgangspunkt zu lesen. Seitdem wurden das private GitHub-Repository und das lokale Add-on-Projekt eingerichtet, Etappe 1 für das konkrete CoreELEC-Ziel geprüft, das Etappe-2-Skelett am Kodi-Gerät installiert sowie lokale Implementierungen der Etappen 3–5 ergänzt. Der gegenwärtige Prüf- und Git-Stand steht in `ETAPPENSTATUS.md`; daraus folgt keine Endnutzer-Supportfreigabe.
