Projektauftrag: Native Spotify-Connect-Integration für CoreELEC 22 / Kodi 22

Projektname: Soloist for Spotify (bis 0.3.61: Kodi Soloist Native)
Geplante Add-on-ID: service.soloist.native
Zielplattform: CoreELEC 22 mit Kodi 22 „Piers“
Referenzhardware: Hardkernel Odroid N2+
Systemarchitektur: Amlogic / AArch64 (Amlogic-no.aarch64)
Stand der Spezifikation: 12. November 2026
Entwicklungsumgebung: Codex / GitHub
Projekttyp: Kodi-Service-Add-on mit eigener Benutzeroberfläche

1. Ausgangssituation

Auf einem Odroid N2+ wird CoreELEC 22 mit Kodi 22 betrieben.

Bislang wurde Spotify Connect über das offizielle librespot-Service-Add-on verwendet.

Dieses Add-on funktioniert mit dem vorhandenen Spotify-Konto nicht mehr zuverlässig.

Der Fehler entspricht dem dokumentierten librespot-Problem:

https://github.com/librespot-org/librespot/issues/1649

Dabei verweigert Spotify die benötigten Audioschlüssel. Der charakteristische Fehler lautet:

audio key error 0 1

Der Fehler wurde bereits festgestellt und muss nicht erneut diagnostiziert werden.

Eine bekannte, allgemein funktionsfähige Korrektur für librespot ist derzeit nicht verfügbar.

Daher soll eine neue Spotify-Connect-Integration entstehen, die den offiziellen Spotify-Soloist-Client verwendet.

Das vorhandene librespot-Add-on darf nicht ungefragt verändert oder entfernt werden.

2. Übergeordnetes Projektziel

Entwickle ein vollständig über Kodi installierbares, konfigurierbares, wartbares und aktualisierbares Service-Add-on, das Spotify Soloist nativ auf CoreELEC betreibt.

Spotify Connect soll sich aus Sicht des Anwenders möglichst wie das bisherige librespot-Add-on verhalten.

Insbesondere:

Das Gerät erscheint in der Spotify-App als Spotify-Connect-Wiedergabegerät.

Musik wird über die vorhandene Audioausgabe des Odroid N2+ wiedergegeben.

Kodi bleibt die zentrale Multimedia-Anwendung.

Spotify-Titelinformationen und Cover werden nach Möglichkeit in Kodi angezeigt.

Die Wiedergabe ist über Spotify und Kodi steuerbar.

Der Betrieb erfolgt ohne Docker.

Installation, Einrichtung, Bedienung und Wartung erfolgen über Kodi.

Ein Terminal oder SSH ist für den normalen Betrieb nicht erforderlich.

Das Add-on aktualisiert die Soloist-Laufzeitumgebung selbstständig.

Fehler werden verständlich angezeigt und nachvollziehbar protokolliert.

Die Lösung soll nicht nur als experimenteller Prototyp funktionieren, sondern langfristig wartbar sein.

3. Verbindliche Architektur- und Installationsvorgaben

3.1 Installation ausschließlich über Kodi

Diese Vorgabe ist zwingend.

Erlaubt:

Installation einer Kodi-kompatiblen ZIP-Datei über „Aus ZIP-Datei installieren“.

Installation über ein eigenes Kodi-Repository.

Installation regulärer, erforderlicher Add-on-Abhängigkeiten durch Kodi.

Automatische Downloads und Aktualisierungen durch das installierte Add-on selbst, soweit rechtlich zulässig.

Speicherung von Programmdaten im vorgesehenen Kodi-Add-on-Datenverzeichnis.

Nicht erlaubt:

Docker-Container.

Manuelle Installation per SSH.

Manuelle Paketinstallation über die Shell.

Manuelles Kopieren von Bibliotheken in Systemverzeichnisse.

Manuelles Bearbeiten von Systemdateien.

Veränderungen an der CoreELEC-Systempartition.

Manuell anzulegende systemd-Dienste.

Zusätzliche dauerhaft betriebene externe Server.

Änderungen an der Kodi-Konfiguration außerhalb der vorgesehenen Add-on-Schnittstellen ohne ausdrückliche Zustimmung.

Änderungen am bestehenden librespot-Add-on.

Das fertige ZIP-Paket muss über die Kodi-Oberfläche installierbar sein.

Nach der Installation muss die vollständige Erstkonfiguration ebenfalls über Kodi möglich sein.

Technische Diagnose während der Entwicklung darf über SSH erfolgen. Die fertige Lösung darf jedoch nicht auf solche Schritte angewiesen sein.

3.2 Native Ausführung

Spotify Soloist soll als nativer Linux-Prozess ausgeführt werden.

Die Steuerung des Prozesses übernimmt ein Python-Service-Add-on für Kodi.

Die tatsächliche ABI-Kompatibilität zwischen der offiziellen ARM64-Soloist-Binärdatei und CoreELEC 22 muss zuerst nachgewiesen werden.

Dabei sind insbesondere zu untersuchen:

ELF-Architektur.

Dynamischer Linker.

glibc-Anforderungen.

Systembibliotheken.

libatomic.so.1.

PulseAudio.

Dateisystem- und Ausführungsrechte.

Netzwerk- und DNS-Funktionalität.

Es darf nicht angenommen werden, dass eine auf LibreELEC funktionierende Binärdatei automatisch unter CoreELEC funktioniert.

Fehlende Bibliotheken dürfen nur dann über ein Add-on bereitgestellt werden, wenn dies technisch kompatibel und lizenzrechtlich zulässig ist.

Keine unkontrollierten Bibliothekskopien aus fremden Linux-Distributionen verwenden.

Kann eine benötigte Systemabhängigkeit nicht sauber innerhalb eines Kodi-Add-ons bereitgestellt werden, ist dies als technischer Blocker zu dokumentieren.

4. Technische Grundlage

4.1 Offizieller Spotify-Soloist-Client

Dokumentation:

https://developer.spotify.com/documentation/soloist

Offizielles Projekt:

https://github.com/spotify/soloist

Downloads:

https://developer.spotify.com/documentation/soloist/reference/downloads-and-updates

Benötigte Architektur:

linux / aarch64

Offizielles ARM64-Archiv:

https://soloist-builds.spotifycdn.com/soloist_release_arm64.tar.gz

Der Client unterstützt:

Spotify Connect.

Spotify-Audioausgabe über Linux-Audiosysteme.

PulseAudio als Fallback zu PipeWire.

Lokale Steuerung über WebSocket.

Wiedergabeinformationen und Statusereignisse.

Titelwechsel, Pause, Fortsetzen und weitere Wiedergabefunktionen.

4.2 Vorhandenes Kodi-Soloist-Projekt

Referenzprojekt:

https://github.com/willheisenberg/kodi-soloist

Dieses Projekt dient als technische Referenz.

Vorhandene Funktionen und Ansätze sollen untersucht und bei Eignung übernommen werden.

Insbesondere:

Spotify-Connect-Integration.

WebSocket-Kommunikation.

Titel- und Coveranzeige.

Kodi-Wiedergabesteuerung.

PulseAudio-Routing.

RTP-Audioübertragung.

Verwaltung des Soloist-Prozesses.

Kodi-Einstellungen.

Das vorhandene Projekt verwendet Docker und ist primär für LibreELEC entwickelt worden.

Die Docker-Abhängigkeit darf nicht übernommen werden.

Die verwendeten Lizenzen, insbesondere GPL-2.0-only bei übernommenem Code, sind einzuhalten.

4.3 CoreELEC

Referenz:

https://github.com/CoreELEC/CoreELEC

Entwicklungszweig:

coreelec-22

CoreELEC 22 konfiguriert grundsätzlich PulseAudio-Unterstützung.

Ob die notwendige PulseAudio-Laufzeitumgebung auf dem Zielgerät tatsächlich verfügbar und verwendbar ist, muss geprüft werden.

5. Architektur des neuen Add-ons

Das Add-on soll aus klar getrennten Funktionsmodulen bestehen.

Vorgeschlagene Architektur:

Kodi 22 / CoreELEC 22 │ └── service.soloist.native │ ├── Kodi-Service │ ├── Start / Stopp │ ├── Prozessüberwachung │ ├── Kodi-Ereignisse │ └── Fehlerbehandlung │ ├── Soloist-Manager │ ├── Binary-Download │ ├── Versionsprüfung │ ├── Updates │ └── Prozesssteuerung │ ├── Spotify-Verbindung │ ├── API-Schlüssel │ ├── Spotify-Connect-Status │ ├── Sitzungsverwaltung │ └── WebSocket │ ├── Audio-Integration │ ├── PulseAudio │ ├── Routing │ ├── Kodi-Wiedergabe │ └── Lautstärke │ ├── Kodi-Integration │ ├── Titelinformationen │ ├── Cover │ ├── Player-Steuerung │ └── Wiedergabekonflikte │ ├── Benutzeroberfläche │ ├── Einstellungen │ ├── Einrichtungsassistent │ ├── Status │ └── Diagnose │ └── Protokollierung ├── Statusmeldungen ├── Fehlermeldungen └── Diagnosedaten 

Die Module sollen voneinander getrennt implementiert werden.

Direkte Abhängigkeiten zwischen Benutzeroberfläche und nativer Prozessverwaltung sind möglichst zu vermeiden.

Die Implementierung soll auf den offiziellen Kodi-Python-APIs basieren.

6. Spotify-Authentifizierung

6.1 API-Schlüssel

Spotify Soloist benötigt einen persönlichen API-Schlüssel.

Dieser wird unter folgender Adresse erstellt:

https://developer.spotify.com/dashboard/soloist

Für die Erstellung ist ein Spotify-Premium-Konto erforderlich.

Nach der Einrichtung können laut Spotify auch Free-Konten das Wiedergabegerät verwenden.

Der API-Schlüssel soll über die Kodi-Oberfläche eingegeben werden können.

Anforderungen:

Eingabe über Kodi-Dialog.

Verdeckte Darstellung.

Änderungsmöglichkeit.

Möglichkeit zum vollständigen Löschen.

Keine Speicherung in Debug-Logs.

Keine Übertragung an Drittserver.

Keine Hinterlegung im Quellcode.

Keine Ausgabe des Klartextschlüssels im Statusdialog.

Eine bloß verdeckte Kodi-Einstellung darf nicht als verschlüsselte Speicherung bezeichnet werden.

Bevorzugt wird eine separate Datei mit restriktiven Zugriffsrechten im Add-on-Datenverzeichnis.

Zu berücksichtigen ist, dass die offizielle Soloist-CLI den Schlüssel als Startargument erwartet. Eine mögliche Sichtbarkeit über lokale Prozessinformationen ist entsprechend zu dokumentieren und soweit technisch möglich einzuschränken.

6.2 Spotify-Connect-Anmeldung

Die Spotify-Anmeldung erfolgt über die Spotify-App.

Ablauf:

Add-on installieren.

API-Schlüssel eintragen.

Soloist starten.

Gerät in der Spotify-App auswählen.

Spotify Connect stellt die Sitzung her.

Sitzung wird persistent gespeichert.

Ein separates Passwort für den Spotify-Account darf nicht abgefragt werden.

Die Sitzung muss Kodi-Neustarts überstehen.

Eine erneute Anmeldung soll nur erforderlich sein, wenn die Sitzung ungültig geworden ist oder bewusst zurückgesetzt wurde.

6.3 Anmeldungsverwaltung

Über die Kodi-Oberfläche sollen folgende Funktionen verfügbar sein:

Verbindungsstatus anzeigen.

Spotify-Gerät aktivieren.

Spotify-Gerät freigeben.

Erneute Kopplung starten.

Gespeicherte Sitzung nach Bestätigung löschen.

API-Schlüssel ersetzen.

7. Audiowiedergabe

Dieser Bereich ist technisch besonders wichtig.

7.1 Grundanforderung

Der Ton muss über die bereits eingerichtete Audioausgabe von Kodi beziehungsweise CoreELEC ausgegeben werden.

Die vorhandene Audiohardware und die regulären Kodi-Funktionen dürfen nicht beeinträchtigt werden.

Es darf keine zweite, unabhängig zu konfigurierende Audioinstallation notwendig sein.

7.2 Bevorzugter Signalweg

Der vorhandene Kodi-Soloist-Ansatz soll auf native Ausführung überprüft werden:

Spotify │ ▼ Spotify Soloist │ ▼ PulseAudio │ ▼ Lokaler Audiotransport │ ▼ Kodi Player │ ▼ CoreELEC-Audioausgabe │ ▼ HDMI / Audiohardware 

Die technische Machbarkeit des direkten Kodi-Player-Betriebs ist ausdrücklich nachzuweisen.

Der bestehende Ansatz mit PulseAudio, RTP und SDP darf als Referenz dienen.

Es muss geprüft werden:

Ob Kodi 22 den erzeugten Audiostream zuverlässig wiedergeben kann.

Ob die Übertragung unter CoreELEC stabil funktioniert.

Ob Audiounterbrechungen auftreten.

Ob die Wiedergabe nach Pausen zuverlässig fortgesetzt wird.

Ob HDMI-Gerätewechsel korrekt behandelt werden.

Ob die nötigen Prozesse und Bibliotheken ohne Systemmodifikation bereitgestellt werden können.

Die Verwendung von RTP/SDP ist eine zu prüfende Implementierungsstrategie, keine bereits bestätigte Voraussetzung.

7.3 Alternativer Audioweg

Falls die Kodi-Player-Integration nachweislich nicht funktioniert, ist eine native PulseAudio-Ausgabe als Alternative zu untersuchen.

Diese darf jedoch nicht stillschweigend als vollständig gleichwertig behandelt werden.

Insbesondere muss dann geklärt werden, wie Kodi Titelinformationen, Wiedergabezustand und Steuerung bereitstellt.

Vor einem Wechsel der grundlegenden Audioarchitektur ist eine dokumentierte technische Entscheidung erforderlich.

7.4 Audioqualität

Anforderungen:

Stereo-Wiedergabe.

Keine hörbaren Aussetzer im regulären Betrieb.

Keine unerwartete Veränderung der Wiedergabegeschwindigkeit.

Keine dauerhaft knisternde oder verzerrte Ausgabe.

Korrekte Behandlung der Abtastrate.

Kontrollierte Pufferung.

Keine unnötige Mehrfachkonvertierung.

Keine unkontrollierten Pegelveränderungen.

Sampleformat, Abtastrate und Puffergröße müssen anhand des tatsächlich verwendeten Audiowegs festgelegt werden.

Es dürfen keine unbelegten Aussagen über bitperfekte Wiedergabe oder verlustfreie Signalführung gemacht werden.

8. Spotify-Integration in Kodi

8.1 Wiedergabeinformationen

Während Spotify spielt, sollen nach Möglichkeit folgende Informationen in Kodi verfügbar sein:

Titel.

Interpret.

Album.

Cover.

Wiedergabedauer.

Wiedergabeposition.

Wiedergabestatus.

Aktive Spotify-Sitzung.

Die Daten sollen über die offizielle lokale Soloist-WebSocket-API bezogen werden.

8.2 Kodi-Oberfläche

Angestrebt wird eine reguläre Darstellung im Kodi-Player.

Das umfasst:

Now-Playing-Anzeige.

Cover-Anzeige.

Wiedergabestatus.

Fortschrittsanzeige.

Pause und Fortsetzen.

Titelwechsel.

Bedienung über Fernbedienung.

Die Integration soll mit dem Standard-Skin Estuary funktionieren.

Zusätzlich soll die Implementierung möglichst skinunabhängig sein.

Keine hart codierten Änderungen an Skin-XML-Dateien.

Individuelle Skins dürfen nicht verändert werden.

8.3 Wiedergabesteuerung

Folgende Aktionen sollen unterstützt werden:

AktionAnforderungPlaySpotify-Wiedergabe fortsetzenPauseSpotify pausierenStopDefiniertes Stop- oder FreigabeverhaltenNextNächster Spotify-TitelPreviousVorheriger Spotify-TitelSeekWiedergabeposition ändern, soweit unterstütztVolumeLautstärke entsprechend gewähltem ModusDeactivateSpotify-Connect-Gerät freigeben 

Die Umsetzung erfolgt über die offiziellen WebSocket-Kommandos.

Der tatsächliche Funktionsumfang muss mit dem jeweiligen Wiedergabezustand und den vom Soloist-Client angebotenen Aktionen abgeglichen werden.

Kodi-Kommandos dürfen keine Endlosschleifen zwischen Kodi und Soloist auslösen.

9. Verhalten bei paralleler Kodi-Wiedergabe

Kodi wird auch für Filme, Serien und lokale Musik genutzt.

Spotify darf diese Funktionen nicht unkontrolliert beeinträchtigen.

Es sind zwei Wiedergabemodi vorzusehen.

Modus A: Kodi hat Vorrang

Standardverhalten:

Läuft bereits eine Kodi-Wiedergabe, wird diese nicht durch Spotify unterbrochen.

Spotify wird entsprechend pausiert beziehungsweise nicht auf Kodi übernommen.

Bei einer während Spotify gestarteten Kodi-Wiedergabe wird Spotify pausiert.

Ein späteres automatisches Fortsetzen ist nur bei eindeutigem Zustand zulässig.

Modus B: Spotify darf übernehmen

Optional:

Ein Wiedergabestart über Spotify Connect übernimmt den Kodi-Player.

Die bisherige Kodi-Wiedergabe wird kontrolliert beendet.

Spotify startet.

Stoppen oder Freigeben erfolgt nach definiertem Verhalten.

Der Wechsel zwischen beiden Modi erfolgt über die Add-on-Einstellungen.

Es muss verhindert werden, dass sich Spotify und Kodi durch gegenseitige Player-Ereignisse permanent starten und stoppen.

Das Verhalten beim Betätigen von Stop ist ausdrücklich zu definieren und konsistent umzusetzen.

10. Lautstärkeregelung

Folgende Modi sollen angeboten werden:

Lautstärke über die Spotify-App steuern.

Konstante Spotify-Lautstärke verwenden und die Lautstärke extern regeln.

Im zweiten Modus kann beispielsweise ein AV-Receiver für die Lautstärkeregelung zuständig sein.

Die Kopplung zwischen Kodi- und Spotify-Lautstärke darf nicht zu ungewollten Pegelsprüngen führen.

Erforderliche Einstellungen:

Lautstärkemodus.

Anfangslautstärke.

Feste Lautstärke aktivieren.

Definierter Lautstärkewert.

11. Installation und Erstkonfiguration

11.1 Installationspaket

Das Projekt muss ein gültiges Kodi-Add-on-ZIP erzeugen.

Geplante Add-on-ID:

service.soloist.native

Das Paket enthält:

addon.xml

Service-Einstiegspunkt

Benutzeroberfläche

Python-Module

Konfigurationsdefinitionen

Sprachdateien

Icon

Fanart

Lizenzinformationen

Dokumentation

Erforderliche eigene Ressourcen

Die proprietäre Soloist-Binärdatei darf nicht enthalten sein.

11.2 Einrichtungsassistent

Nach der Installation muss ein verständlicher Einrichtungsablauf verfügbar sein.

Ablauf:

Systemkompatibilität prüfen.

Benötigte Laufzeitkomponenten prüfen.

Nutzer über den offiziellen Soloist-Download informieren.

Zustimmung zum Download einholen.

Soloist von Spotify herunterladen.

Archiv und Binärdatei prüfen.

API-Schlüssel abfragen.

Audioverbindung vorbereiten.

Soloist starten.

Spotify-Connect-Kopplung ermöglichen.

Verbindungsstatus anzeigen.

Audiowiedergabe testen.

Jeder Schritt muss eine verständliche Erfolgsmeldung oder konkrete Fehlermeldung liefern.

Bereits erfolgreich abgeschlossene Einrichtungsschritte sollen nach einem Kodi-Neustart nicht unnötig wiederholt werden.

12. Automatische Soloist-Aktualisierung

12.1 Ausgangslage

Spotify-Soloist-Binärversionen sind laut offizieller Dokumentation 90 Tage ab ihrem Build-Datum nutzbar.

Nach Ablauf beendet sich Soloist mit Exit-Code 10.

Daher muss das Add-on die Aktualisierung der Binärdatei selbst verwalten.

Ein regelmäßiges Neuveröffentlichen des gesamten Kodi-Add-ons ist hierfür nicht erforderlich.

12.2 Update-Strategie

Verbindliche Anforderungen:

Beim Add-on-Start installierte Version prüfen.

Build-Datum aus soloist --version ermitteln, soweit vom dokumentierten Ausgabeformat unterstützt.

Ablaufzeitpunkt berechnen.

Regelmäßig nach neueren offiziellen Builds suchen.

Rechtzeitig vor Ablauf aktualisieren.

Eine manuelle Funktion „Jetzt auf Updates prüfen“ anbieten.

Neue Builds ausschließlich von Spotify beziehen.

Laufende Wiedergabe nach Möglichkeit nicht unterbrechen.

Aktualisierung kontrolliert durchführen.

Update-Ergebnis im Add-on anzeigen.

Vorgeschlagene Strategie:

Beim Start prüfen.

Danach mindestens einmal pro Woche prüfen.

Ab 14 Tagen Restlaufzeit einen verfügbaren neueren Build bevorzugt installieren.

Bei weniger als 7 Tagen Restlaufzeit eine deutliche Warnung anzeigen, falls kein Update möglich ist.

Bei Exit-Code 10 sofort einen Aktualisierungsversuch auslösen, sofern Netzwerk und Einwilligung vorliegen.

Die Fristen sind Projektvorgaben und keine von Spotify vorgeschriebenen Updateintervalle.

12.3 Sicheres Update

Das Update muss transaktional erfolgen.

Ablauf:

Offiziellen Download abrufen.

HTTPS-Verbindung validieren.

Downloadbegrenzungen und Zeitüberschreitungen beachten.

Archiv sicher entpacken.

Archivpfade und Dateitypen prüfen.

Architektur validieren.

Integrität anhand offizieller Prüfsummen kontrollieren, sofern Spotify solche bereitstellt.

Neue Binärdatei mit --version testen.

Aktuelle Installation sichern.

Wiedergabezustand berücksichtigen.

Prozess kontrolliert beenden.

Neue Version atomar aktivieren.

Prozess starten.

Erfolgreichen Start überprüfen.

Bei Fehlern auf die letzte funktionierende und noch gültige Version zurückfallen.

Es darf nicht behauptet werden, eine kryptografische Herkunftsprüfung durchgeführt zu haben, wenn Spotify dafür keine geeigneten signierten Artefakte oder Prüfsummen bereitstellt.

Ein fehlgeschlagener Download darf die bestehende Installation nicht zerstören.

12.4 Update-Status

Anzuzeigen sind:

Installierte Soloist-Version.

Build-Datum.

Voraussichtlicher Ablaufzeitpunkt.

Restlaufzeit.

Zeitpunkt der letzten Prüfung.

Zeitpunkt der letzten erfolgreichen Aktualisierung.

Verfügbarkeit eines Updates.

Letzter Updatefehler.

13. Kodi-Add-on-Aktualisierung

Die Add-on-Software selbst soll getrennt vom Spotify-Soloist-Binary aktualisiert werden.

Zunächst muss eine installierbare ZIP-Datei erstellt werden.

Zusätzlich ist eine Kodi-Repository-Struktur vorzubereiten.

Geplante Repository-ID:

repository.soloist.native

Anforderungen:

Korrekte Versionsnummern.

Gültige Add-on-Metadaten.

Reproduzierbare ZIP-Erstellung.

Repository-Metadaten.

Prüfsummen, soweit vom Kodi-Repositoryformat vorgesehen.

Changelog.

Migrationsfähigkeit bestehender Einstellungen.

Automatische Add-on-Updates setzen ein tatsächlich veröffentlichtes und erreichbares Repository voraus.

Die Bereitstellung eines Repository-Artefakts allein darf nicht als bereits funktionierende Online-Updateinfrastruktur ausgegeben werden.

14. Benutzeroberfläche

Die Kodi-Oberfläche soll deutschsprachig sein.

Zusätzlich soll Englisch unterstützt werden.

14.1 Hauptmenü

Vorgesehene Einträge:

Status anzeigen

Spotify verbinden

Spotify-Gerät freigeben

Wiedergabe starten/pausieren

Einstellungen

Soloist aktualisieren

Diagnose anzeigen

Über das Add-on

14.2 Einstellungen

Allgemein

Add-on aktivieren/deaktivieren.

Spotify-Connect-Gerätename.

Automatischer Start.

Wiedergabeverhalten.

Spotify

API-Schlüssel verwalten.

Spotify-Verbindung zurücksetzen.

Erneute Kopplung.

Sitzungsstatus anzeigen.

Audio

Audioausgabemodus.

Lautstärkemodus.

Anfangslautstärke.

Erweiterte Audioparameter, nur soweit tatsächlich unterstützt.

Aktualisierungen

Automatische Soloist-Updates.

Letzte Aktualisierung.

Installierte Version.

Restlaufzeit.

Jetzt prüfen.

Diagnose

Diagnosestatus.

Fehlerdetails.

Debug-Protokollierung.

Protokoll exportieren, soweit über Kodi möglich.

Sensible Informationen vor einem Export entfernen.

Unnötige technische Einstellungen sollen standardmäßig ausgeblendet werden.

15. Prozess- und Ressourcenverwaltung

Das Add-on muss Soloist kontrolliert starten und beenden.

Anforderungen:

Kein mehrfacher Soloist-Start.

Keine doppelten Hintergrundprozesse.

Sauberes Beenden beim Kodi-Shutdown.

Keine Endlosschleifen bei Startfehlern.

Kontrollierte Wiederholungsversuche.

Automatische Wiederverbindung bei temporären Verbindungsabbrüchen.

Definierte Zustände für Start, Bereit, Verbunden, Wiedergabe, Pause und Fehler.

Keine unkontrolliert wachsenden Logdateien.

Begrenzter Cache.

Keine unnötige CPU-Auslastung im Leerlauf.

Ein Prozess darf nicht ausschließlich anhand eines passenden Namens beendet werden, wenn dadurch fremde Prozesse betroffen sein könnten.

Die Prozessverwaltung muss ihre eigenen gestarteten Prozesse eindeutig identifizieren.

Beim Deaktivieren des Kodi-Add-ons muss der zugehörige Soloist-Prozess beendet werden.

16. WebSocket-Kommunikation

Die Steuerung erfolgt über die offizielle Soloist-WebSocket-Schnittstelle.

Dokumentation:

https://developer.spotify.com/documentation/soloist/reference/websocket-api

Für den Start soll nach Möglichkeit folgende Konfiguration verwendet werden:

--ws 127.0.0.1:0

Dabei vergibt das System einen freien lokalen Port.

Dieser kann über die von Soloist bereitgestellten Laufzeitdateien ws.addr und ws.port ermittelt werden.

Anforderungen:

Ausschließlich lokale Bindung.

Keine Freigabe im LAN.

Keine externe WebSocket-Steuerung.

Automatische Wiederverbindung.

Prüfung eingehender JSON-Daten.

Saubere Zustandsverwaltung.

Behandlung unbekannter Ereignisse.

Begrenzte Wiederholungsversuche.

Vermeidung von blockierenden Kodi-Threads.

Die WebSocket-Schnittstelle besitzt laut Spotify keine eigene Zugriffsauthentifizierung.

Daher ist eine Beschränkung auf die lokale Loopback-Schnittstelle zwingend.

17. Fehlerbehandlung

Das Add-on soll konkrete, verständliche Fehler ausgeben.

Mindestens folgende Fälle müssen unterschieden werden:

FehlerErwartete ReaktionAPI-Schlüssel fehltEinrichtung öffnenAPI-Schlüssel ungültigVerständliche MeldungKeine Spotify-AnmeldungKopplung anbietenNetzwerk nicht erreichbarVerbindung später erneut prüfenDownload fehlgeschlagenBestehende Installation erhaltenSoloist-Binary fehltInstallation anbietenSoloist-Binary abgelaufenUpdate anbietenFalsche ArchitekturStart verhindernFehlende SystembibliothekKonkrete Bibliothek nennenPulseAudio nicht verfügbarAudiotest und Diagnose anbietenAudio-Routing fehlgeschlagenFehler anzeigen und sicher stoppenWebSocket nicht erreichbarKontrollierter NeuverbindungsversuchSpotify-Verbindung abgebrochenZustand aktualisierenProzess unerwartet beendetExit-Code protokollierenKodi wird beendetSoloist sauber beendenSpeichermangelOperation abbrechen und erklärenDateisystem nicht beschreibbarFehler konkret melden 

Fehler dürfen nicht lediglich als „Allgemeiner Fehler“ angezeigt werden.

Das Kodi-Log muss die technische Ursache erkennen lassen.

18. Sicherheit

Verbindliche Sicherheitsanforderungen:

Keine fest eingebauten Spotify-Zugangsdaten.

Keine Speicherung persönlicher Spotify-Passwörter.

Keine Veröffentlichung von API-Schlüsseln.

Keine Weitergabe von Sitzungsdaten.

Keine unverschlüsselte Netzwerkübertragung von Zugangsdaten.

TLS-Zertifikatsprüfung nicht deaktivieren.

Keine ungesicherten Fernsteuerungsports.

Keine ungeprüfte Ausführung heruntergeladener Dateien.

Keine Shell-Befehle aus ungeprüften Benutzereingaben.

Kein unnötiges Schreiben außerhalb des Add-on-Datenverzeichnisses.

Keine Änderungen am System ohne Zustimmung.

Keine unkontrollierte Ausführung fremder Installationsskripte.

Kein Telemetrieversand an eigene oder fremde Server.

Die tatsächlichen Berechtigungen des Kodi-Prozesses und seiner Kindprozesse müssen berücksichtigt werden.

Wo technische Einschränkungen eine ideale Absicherung verhindern, müssen diese ausdrücklich dokumentiert werden.

19. Persistente Daten

Alle dauerhaft benötigten Add-on-Daten sollen unter folgendem Kodi-Pfad liegen:

special://profile/addon_data/service.soloist.native/

Vorgesehene Inhalte:

service.soloist.native/ │ ├── config/ │ └── credentials │ ├── soloist/ │ ├── bin/ │ ├── data/ │ └── cache/ │ ├── runtime/ │ └── diagnostics/ 

Die konkrete Verzeichnisstruktur darf angepasst werden, wenn dies technisch sinnvoller ist.

Die Kodi-Pfadübersetzung muss über die vorgesehenen Kodi-APIs erfolgen.

Anforderungen:

Einstellungen bleiben nach Updates erhalten.

Spotify-Sitzungen bleiben erhalten.

Cache kann separat gelöscht werden.

Sitzungen können gezielt zurückgesetzt werden.

Sensible Daten werden nicht versehentlich in ZIP-Pakete übernommen.

Die Datenverzeichnisse dürfen nicht über einen öffentlichen Webserver zugänglich gemacht werden.

20. Kompatibilität

Primäres Entwicklungsziel:

Odroid N2+

CoreELEC 22

Kodi 22 Piers

AArch64

Andere Plattformen sind zunächst nicht Bestandteil der verbindlichen Abnahme.

Die Implementierung soll dennoch möglichst wenig unnötige Hardwareabhängigkeiten enthalten.

Andere CoreELEC- oder LibreELEC-Geräte können später berücksichtigt werden.

Die Unterstützung weiterer Architekturen darf jedoch nicht behauptet werden, bevor diese getestet wurden.

21. Entwicklungsvorgehen

Die Umsetzung soll in klar abgegrenzten Phasen erfolgen.

Phase 1: Technische Machbarkeitsprüfung

Vor umfangreicher Implementierung müssen folgende Punkte verifiziert werden:

Offizielle Soloist-ARM64-Binärdatei unter CoreELEC 22 startfähig?

Welche dynamischen Bibliotheken fehlen gegebenenfalls?

Sind diese über reguläre Kodi-Abhängigkeiten oder rechtlich zulässige Add-on-Ressourcen verfügbar?

Funktioniert Soloist nativ mit PulseAudio?

Kann die Audioausgabe zuverlässig an Kodi übertragen werden?

Lassen sich die Spotify-Metadaten über WebSocket lesen?

Funktioniert die Kodi-Player-Steuerung?

Können sämtliche nötigen Laufzeitkomponenten aus einem Kodi-Add-on heraus verwaltet werden?

Ergebnis dieser Phase:

Ein technischer Machbarkeitsbericht mit:

Nachgewiesenen Funktionen.

Nicht nachgewiesenen Funktionen.

Relevanten CoreELEC-Einschränkungen.

Benötigten Abhängigkeiten.

Technischen Risiken.

Konkreter Architekturentscheidung.

Falls ein zentraler Punkt nicht machbar ist, muss dies vor der vollständigen Implementierung offengelegt werden.

Phase 2: Minimal funktionsfähige Integration

Entwicklung eines installierbaren Kodi-Service-Add-ons, das:

Spotify Soloist herunterlädt.

Den API-Schlüssel verwaltet.

Soloist startet.

Als Spotify-Connect-Gerät erscheint.

Musik über die Zielhardware ausgibt.

Sich sauber stoppen lässt.

Diese Phase muss auf der Zielhardware überprüft werden.

Phase 3: Kodi-Player-Integration

Implementierung von:

Audio-Routing zu Kodi.

Titelinformationen.

Cover.

Wiedergabestatus.

Wiedergabesteuerung.

Konfliktbehandlung mit anderen Kodi-Medien.

Phase 4: Verwaltung und Wartung

Implementierung von:

Update-Manager.

Ablaufüberwachung der Soloist-Builds.

Diagnoseoberfläche.

Fehlerbehandlung.

Prozessüberwachung.

Sprachdateien.

Vollständigen Einstellungen.

Phase 5: Qualitätssicherung

Durchführung automatisierter Tests und praktischer Tests auf dem Odroid N2+.

Fehler werden dokumentiert und vor Freigabe behoben.

Phase 6: Veröffentlichungsfähiges Add-on

Erstellung von:

Kodi-ZIP.

Repository-Struktur.

README.

Installationsanleitung.

Changelog.

Lizenzhinweisen.

Testbericht.

Versionsnummer.

Bekannten Einschränkungen.

22. Testanforderungen

22.1 Automatisierte Tests

Soweit ohne die Zielhardware möglich:

Konfigurationsverwaltung.

API-Schlüsselbehandlung.

Pfadverwaltung.

Download- und Update-Logik.

Versionsvergleich.

Ablaufberechnung.

Archivvalidierung.

WebSocket-Nachrichtenverarbeitung.

Zustandsautomaten.

Prozessfehlerbehandlung.

Log-Redaktion.

Migrationslogik.

Externe Dienste sollen für entsprechende Tests simuliert werden.

22.2 Integrationstests

Auf der Zielhardware sind mindestens folgende Situationen zu testen:

Frische Add-on-Installation.

Erster Soloist-Download.

Eingabe des API-Schlüssels.

Spotify-Connect-Erkennung.

Erstmalige Wiedergabe.

Mehrere aufeinanderfolgende Titel.

Pause und Fortsetzen.

Titelwechsel.

Änderung der Lautstärke.

Kodi-Film starten, während Spotify spielt.

Spotify starten, während Kodi bereits etwas abspielt.

Spotify-Verbindung kurzzeitig verlieren.

Internetverbindung unterbrechen.

Kodi neu starten.

CoreELEC neu starten.

Add-on deaktivieren und wieder aktivieren.

Soloist-Prozess unerwartet beenden.

Download künstlich fehlschlagen lassen.

Update einer vorhandenen Soloist-Version simulieren.

Abgelaufenen Build beziehungsweise Exit-Code 10 simulieren.

API-Schlüssel ersetzen.

Spotify-Sitzung zurücksetzen.

Add-on über eine neue ZIP-Version aktualisieren.

Einstellungen nach dem Update erneut prüfen.

Bestehendes librespot-Add-on unverändert belassen und mögliche Konflikte prüfen.

Alle Hardwaretests müssen tatsächlich durchgeführt oder ausdrücklich als noch offen gekennzeichnet werden.

23. Verbindliche Abnahmekriterien

Das Projekt gilt erst als funktional abgeschlossen, wenn folgende Kriterien erfüllt sind:

A1 – Installation

Ein Nutzer kann das Add-on vollständig über die Kodi-Oberfläche installieren.

A2 – Keine manuelle Systemeinrichtung

Für den späteren Betrieb sind weder SSH noch Docker noch manuelle Linux-Systemänderungen erforderlich.

A3 – Spotify Connect

Der Odroid N2+ wird in der Spotify-App als auswählbares Wiedergabegerät angezeigt.

A4 – Wiedergabe

Ein Spotify-Musiktitel wird über die vorhandene CoreELEC-Audioausgabe hörbar und stabil wiedergegeben.

A5 – Kodi-Integration

Titel, Künstler, Cover und Wiedergabestatus sind in Kodi sichtbar. Soweit die direkte Integration in den Kodi-Player technisch möglich ist, muss sie umgesetzt sein.

Falls dies nicht möglich ist, darf die Abnahme dieses Kriteriums nicht ohne Zustimmung durch eine funktional reduzierte Alternative ersetzt werden.

A6 – Bedienung

Mindestens Play, Pause, Next und Previous funktionieren zuverlässig.

A7 – Parallele Mediennutzung

Kodi kann weiterhin Filme, Serien und lokale Musik wiedergeben, ohne durch Spotify dauerhaft beeinträchtigt zu werden.

A8 – Neustart

Nach einem CoreELEC-Neustart funktioniert das Add-on mit gespeicherter Konfiguration und Spotify-Sitzung weiter.

A9 – Updates

Soloist kann ohne manuelle Linux-Befehle aktualisiert werden. Der Ablaufzeitpunkt wird erkannt und eine Aktualisierung vor Ablauf angestrebt.

A10 – Fehlerdiagnose

Wichtige Fehler werden verständlich angezeigt und technisch nachvollziehbar protokolliert.

A11 – Sicherheit

API-Schlüssel werden nicht in Logs ausgegeben. Der WebSocket-Dienst ist ausschließlich lokal erreichbar.

A12 – Wartbarkeit

Quellcode, Abhängigkeiten, Build-Prozess und Update-Mechanismus sind dokumentiert und durch geeignete Tests abgesichert.

A13 – Installationspaket

Ein funktionsfähiges Kodi-ZIP wird bereitgestellt.

A14 – Rechtliche Anforderungen

Die proprietäre Spotify-Soloist-Binärdatei wird nicht im Projekt oder ZIP-Paket weiterverteilt. Alle verwendeten Komponenten und übernommenen Quellcodebestandteile erfüllen ihre Lizenzbedingungen.

24. Nichtziele

Folgende Funktionen gehören ausdrücklich nicht zum ursprünglichen Projektumfang:

Entwicklung eines eigenen Spotify-Protokollclients.

Umgehung von Spotify-DRM.

Manipulation der Spotify-Authentifizierung.

Modifikation des Spotify-Soloist-Binarys.

Erstellung eines vollständigen Spotify-Musikbibliothek-Browsers in Kodi.

Offline-Downloads von Spotify-Musik.

Synchronisierte Multiroom-Wiedergabe.

Integration von Squeezelite oder Logitech Media Server.

Erweiterung auf Windows, Android oder andere Betriebssysteme.

Änderungen am CoreELEC-Basissystem.

Entwicklung eines eigenen Audio-Servers außerhalb der vorgesehenen Kodi-Installation.

Diese Funktionen dürfen nicht ohne ausdrückliche Anforderung in das Projekt aufgenommen werden.

25. Dokumentation und Projektergebnisse

Zum Abschluss sind folgende Ergebnisse bereitzustellen:

Quellcode

Vollständiger, wartbarer Add-on-Quellcode mit nachvollziehbarer Modulstruktur.

Installationsdatei

Eine direkt über Kodi installierbare ZIP-Datei.

Repository

Eine gültige Kodi-Repository-Struktur für spätere Aktualisierungen.

Dokumentation

Projektübersicht.

Technische Architektur.

Installation über Kodi.

Erstkonfiguration.

Spotify-API-Schlüssel.

Bedienung.

Update-Verhalten.

Bekannte Probleme.

Fehlerdiagnose.

Entwicklung und Build-Prozess.

Verwendete Abhängigkeiten und Lizenzen.

Qualitätssicherung

Automatisierte Tests.

Ergebnisse der Hardwaretests.

Bekannte Einschränkungen.

Liste offener Fehler.

Reproduzierbare Build-Anleitung.

26. Arbeitsanweisung an Codex

Bearbeite dieses Projekt als Softwareentwicklungsauftrag.

Arbeite faktenbasiert und verwende die offiziellen Kodi-, CoreELEC- und Spotify-Schnittstellen.

Untersuche zunächst den bestehenden Kodi-Soloist-Quellcode und die maßgeblichen CoreELEC-22-Komponenten.

Übernimm vorhandene Implementierungen nur dann, wenn sie technisch geeignet und lizenzrechtlich verwendbar sind.

Beginne nicht mit einer umfangreichen Neuentwicklung, bevor die native Ausführung von Spotify Soloist und der erforderliche Audioweg ausreichend geprüft sind.

Vermeide unnötige Frameworks und Abhängigkeiten.

Nutze die von Kodi bereitgestellten Mechanismen für Service-Add-ons, Einstellungen, Lokalisierung, Statusdialoge und Ereignisbehandlung.

Trenne klar zwischen:

Nachgewiesenen Funktionen.

Implementierten, aber noch nicht getesteten Funktionen.

Offenen technischen Risiken.

Nachgewiesenen Einschränkungen.

Erfinde keine Testergebnisse.

Bezeichne eine Implementierung nicht als funktionierend, solange wesentliche Integrationsschritte nicht nachgewiesen sind.

Bei Änderungen an der Projektarchitektur dokumentiere:

Das technische Problem.

Die untersuchten Lösungsalternativen.

Die ausgewählte Lösung.

Die Begründung.

Mögliche Einschränkungen.

Erstelle den Code in nachvollziehbaren Entwicklungsabschnitten.

Nach jedem Abschnitt soll der aktuelle Stand testbar sein.

Vorhandene funktionsfähige Komponenten sollen bei Änderungen nicht unnötig ersetzt werden.

Für das fertige Add-on ist die Bedienbarkeit über die Kodi-Oberfläche ein grundlegendes Qualitätskriterium und keine optionale Komfortfunktion.

27. Prioritäten

Falls technische Zielkonflikte entstehen, gilt folgende Reihenfolge:

Keine Beschädigung oder Veränderung der bestehenden CoreELEC-Installation.

Installation und vollständige Einrichtung ausschließlich über Kodi.

Native Spotify-Soloist-Ausführung ohne Docker.

Zuverlässige Spotify-Connect-Wiedergabe.

Saubere Integration in die vorhandene Audioausgabe.

Kodi-Player-Integration und Wiedergabesteuerung.

Automatische Wartung und Updates.

Gute Fehlerdiagnose und Benutzeroberfläche.

Erweiterbarkeit auf weitere Geräte.

Die ersten drei Punkte sind harte Randbedingungen und dürfen nicht zugunsten einer schnelleren Implementierung aufgehoben werden.

28. Gewünschter erster Arbeitsschritt

Beginne mit der technischen Analyse und der Machbarkeitsprüfung aus Phase 1.

Liefere als erstes Ergebnis:

Analyse des vorhandenen kodi-soloist-Projekts.

Analyse der nativen Soloist-Laufzeitanforderungen.

Analyse der CoreELEC-22-Audioinfrastruktur.

Überprüfung der benötigten Abhängigkeiten.

Bewertung des PulseAudio-/RTP-/Kodi-Player-Ansatzes.

Konkrete Entscheidung über die Architektur.

Vorgeschlagene Dateistruktur des Add-ons.

Liste der noch nicht verifizierten Voraussetzungen.

Einen umsetzbaren Entwicklungsplan in sinnvoller Reihenfolge.

Anschließend soll die Implementierung entsprechend diesem Plan erfolgen.

Endziel ist ein eigenständiges, nativ betriebenes und ausschließlich über Kodi verwaltbares Spotify-Connect-Add-on für CoreELEC 22, das den bisherigen librespot-Einsatz zuverlässig ersetzen kann, ohne das CoreELEC-System manuell verändern zu müssen.

Ergänzung zum Projektauftrag: Audioarchitektur

Die Audioverwaltung des bestehenden LibreELEC-librespot-Add-ons soll ausdrücklich als technische Referenz dienen.

Das bisherige Add-on ermöglicht die Auswahl zwischen ALSA und PulseAudio/RTP. Diese bewährte Funktionalität soll für das neue CoreELEC-Soloist-Add-on untersucht und nach Möglichkeit übernommen werden.

Verbindliche Anforderungen:

1. Den Audioquellcode und die Audio-Konfiguration des LibreELEC-librespot-Add-ons analysieren.
2. Die vorhandene PulseAudio/RTP-Integration in Kodi bevorzugt wiederverwenden.
3. Die Audiowiedergabe soll möglichst über den regulären Kodi-Player erfolgen.
4. Die Audioausgabe muss vollständig über die Kodi-Add-on-Einstellungen konfigurierbar sein.
5. Eine direkte ALSA-Ausgabe soll als zusätzlicher Modus untersucht werden.
6. Da Spotify Soloist selbst keinen nativen ALSA-Backend-Modus besitzt, muss gegebenenfalls eine geeignete PulseAudio-zu-ALSA-Anbindung verwendet werden.
7. Kodi und Spotify dürfen nicht unkontrolliert gleichzeitig dasselbe ALSA-Gerät exklusiv beanspruchen.
8. Bestehende CoreELEC-Audioeinstellungen dürfen nicht dauerhaft verändert werden.
9. Die vollständige Lösung muss ohne Docker und ohne manuelle Systeminstallation funktionieren.

Priorität: Zunächst die vorhandene PulseAudio/RTP-Lösung für die Kodi-Integration adaptieren. Danach einen optionalen ALSA-Ausgabemodus evaluieren.

Die nachgewiesenen Funktionen des LibreELEC-librespot-Add-ons sollen als technische Ausgangsbasis dienen. Die Kompatibilität mit dem offiziellen Spotify-Soloist-Client und CoreELEC 22 muss separat überprüft werden.
