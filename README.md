# Soloist for Spotify

Kodi-Add-on `service.soloist.native` (bis 0.3.61 „Kodi Soloist Native“).

Privates Projekt für ein Kodi-Service-Add-on, das Spotify Soloist nativ betreibt. Zielgerät ist zunächst Odroid N2+ mit CoreELEC 22 und Kodi 22. Ein manueller Machbarkeitstest hat Soloist-Start, Datenpfad-Ausführung und einen ersten hörbaren RTP/SDP-Audioweg auf diesem Ziel gezeigt; es gibt noch keine Supportfreigabe.

## Projektstand

0.3.61 stellt die Songzeit für Skins bereit: `Window(Home).Property(Soloist.Time/Duration/Remaining/Progress/…)` aus Soloists eigener Positionsmeldung, also auch nach Spulen und Pause richtig. Kodis `Player.Time` bleibt technisch an die durchlaufende Streamuhr gebunden. Labels, Verhalten und Einbaubeispiele stehen in `docs/Skin_Zeitanzeige.md`. Seit 0.3.60 ist die Audiodiagnose standardmäßig aus und im gesunden Zustand auf minütliche Zusammenfassungen reduziert. 0.3.59 hat das Add-on-Menü entschlackt und die deutschen Texte repariert.

0.3.58 ist gebaut:196 gezielte Tests bestanden. Ungültige UTF-8-Ausgabe beendet den Soloist-Pipe-Leser nicht mehr; Kodis Logger ist vom Drain getrennt und das Beenden wartet begrenzt. Reader-Zustand und eine einmalige Vollstatusprobe bei langem Buffering ergänzen die Diagnose. Die konkrete Ursache des bisherigen CoreELEC-Ausfalls ist noch nicht nachgewiesen. Dienststopp bestätigt, Veröffentlichung wird vorbereitet. Fanart, Audiotransport und native Zeit-/Previous-Grenzen bleiben unverändert.

0.3.52 ist veröffentlicht. Die erste Hörprobe meldet keinen Abbruch und etwas bessere Sprünge, aber instabile Titelinfos. 0.3.53 ist veröffentlicht und korrigiert Soloist-Startüberwachung bei fremden Kodi-Medien und Metadatenupdates vor Übernahme des neuen Playlistpfads. 139 gezielte Tests bestehen; die Wirkung auf dem Zielgerät ist noch zu prüfen.

0.3.52 trennt die native Kodi-Auswahl von Soloists tatsächlicher Titelbestätigung und Kodis AV-Start. Der Resolver liefert sofort echte aktuelle Metadaten; bis zu 20 Folgeaktionen werden seriell gegen frischen Soloist-Status geprüft. Bis zu zehn echte Nachbarn je Seite ersetzen die Dreierliste, frühzeitige Playlist-Swaps entfallen. 131 gezielte Tests bestehen; eine CoreELEC-Stabilitätsabnahme steht aus. Native Titeltasten öffnen weiterhin den Stream neu, zusammengefasste unidentifizierbare Callback-Folgen werden gemeldet. Native Songzeiten bleiben offen.

0.3.51 hat die Zielprüfung nicht bestanden: unbeabsichtigter Abbruch nach Queue-/Demuxerfehler und unzuverlässige schnelle Vor-/Zurück-Auswahl. Frühere Versionsangaben darunter sind historisch.

Die CoreELEC-Prüfung von 0.3.50 ist nicht bestanden: Nach anfänglich korrektem Next und aktuellem Titelneustart umgehen wiederholte Kodi-Auswahlen den Resolver; Kodi- und Soloist-Titel laufen auseinander, anschließend kommt es zu einem unbeabsichtigten Stopp. Der genaue letzte Stoppauslöser ist noch offen. Die native Navigation wird deshalb nicht als stabil unterstützt bezeichnet.

0.3.50 ist die veröffentlichte Korrektur nach der fehlgeschlagenen nativen Navigation in 0.3.49. Die Neustartbestätigung nutzt die fortgeschriebene Soloist-Position statt eines alten Rohankers. Native Slots behalten ihre Resolveradressen und bekommen versionierte Ziele; nach AV-Start wird der aktuelle Eintrag per bestätigtem Playlist-Swap eingeordnet. Auch der ursprüngliche Starteintrag bleibt innerhalb seiner eigenen Session erneut auflösbar. Natürliche Titelwechsel benötigen keine neuen Slots oder Audioverbindungen. Unbestätigte Aktionen werden als solche gemeldet und liefern den tatsächlichen aktuellen Titel, statt Kodis Fehler-Weiterschaltkette auszulösen. Gezielte Regressionen bestehen; CoreELEC-Abnahme steht aus. Native Songzeiten bleiben offen.

0.3.49 führte native Queue-Nachbarn ein und wurde im Kodi-Feed durch 0.3.50 ersetzt. Die Zielprüfung bestätigte sichtbare Nachbarn, zeigte aber Fehler beim Previous-Neustart und der anschließenden Auswahl. Die Korrektur 0.3.50 ist deshalb noch auf CoreELEC zu prüfen; eine stabile native Navigation wird nicht behauptet.

Die Projektvorgaben stehen in `ziel.md`, die Etappen in `Etappenplan.md` und der aktuelle Arbeitsstand in `ETAPPENSTATUS.md`. Aktiv ist Etappe 5 – Audio und Kodi-Player. Autostart und hörbare Wiedergabe wurden auf CoreELEC bestätigt; 0.3.46 korrigierte Titelwechsel und lieferte wieder Artist-Slideshow-Bilder. Im 0.3.47-Lauf meldete der eigene UDP-Socket 37 Verluste und bis 900 ms Paketalter bis zur Python-Verarbeitung. Eine konkrete blockierende Kodi-Funktion ist damit noch nicht nachgewiesen.

0.3.48 trennt UDP-Empfang, PCM-Verarbeitung und TCP-Ausgabe in einen eigenständigen System-Python-Prozess. Kodi verwaltet weiterhin Soloist, PulseAudio-Ressourcen, Metadaten und Steuerung. Audiodaten laufen unverändert als 48-kHz-/16-Bit-Stereo-Matroska-PCM über Loopback-TCP zum vorhandenen `inputstream.ffmpegdirect`; über die Prozesssteuerung laufen nur begrenzte Befehle, Bestätigungen und Diagnosewerte. Das entfernt die gemeinsame Python-Interpreter-Sperre zwischen Kodi-Aufrufen und Audioempfang. Der neue Prozess muss seine Bereitschaft vor dem Soloist-Start bestätigen; kein stiller Rückfall auf die bisherige Kopplung. Die Verfügbarkeit des eigenständigen Interpreters und das Verhalten auf CoreELEC werden beim Start geprüft; die Zielabnahme dieses Umbaus steht aus.

Pause schließt den Live-Stream, Fortsetzen öffnet einen neuen. Die Metadatenauflösung vor Audiostart und der korrigierte Pfad für laufende Titelupdates bleiben erhalten. Alte Audiofelder sind bereinigt, Positionsschätzung vereinheitlicht und Kodis Seek-Callback in Einheiten und Songzeitbasis korrigiert. Das macht den nicht suchbaren Livestream nicht nativ suchbar. Native Songzeiten bleiben unsynchronisiert; eine reine Dauer-Metadatenangabe löst dies nicht. Eine eigene Fortschrittsanzeige ist weiterhin zurückgestellt. Kodis Echtzeit-Audiostart enthält außerdem eine zusätzliche native Reserve von einer Sekunde; die hörbare Bedienlatenz muss getrennt von der Ankunft eines WebSocket-Ereignisses beurteilt werden.

Kein eigener C++-Build und keine Änderungen an Kodi/CoreELEC, Skin oder Audio Stream Monitor. Automatisierte Tests werden ausschließlich auf ausdrücklichen Wunsch ausgeführt.

Spotify-Soloist-Binaries, API-Schlüssel, Sitzungsdaten und Laufzeitdaten gehören nicht in dieses Repository. Das Add-on lädt das proprietäre Binary zur Laufzeit direkt von Spotify. Die Kodi-Integration bleibt Python-basiert; ein nativer Kodi-InputStream-Build ist nicht Teil des aktuellen Lösungswegs. Generierte ZIP-Dateien werden nicht versioniert.

## Struktur

- `ziel.md`, `Etappenplan.md`, `ETAPPENSTATUS.md`, `CODING_RULES.md`: Projektauftrag und Arbeitssteuerung.
- `Analyse_Phase_1.md`: technische Voranalyse.
- `docs/`: ergänzende technische Dokumentation.
- `service.soloist.native/`: Kodi-Service-Add-on und seine Ressourcen.
- `icon.png`, `fanart.png`: vom Projektverantwortlichen bereitgestellte Ausgangsgrafiken; die Add-on-Kopien liegen im Add-on-Ordner.
- `repository.soloist.native/`: für Kodi-Repository-Metadaten in einer späteren Etappe.
- `tests/`: Struktur-, Kodi-API-Stub- und Laufzeittests; die Tests laufen unter Python 3.11.
- `build/` und `dist/`: lokale, generierte Ausgaben; werden nicht versioniert.

## Git- und Release-Ablauf

- `main` ist der Standard- und Integrationsbranch.
- Änderungen werden auf kurzlebigen `feature/<thema>`- oder `fix/<thema>`-Branches vorbereitet und nach Review in `main` integriert.
- Veröffentlichungen erhalten Versions-Tags im Format `vMAJOR.MINOR.PATCH`. Kodi-ZIPs und andere generierte Artefakte werden reproduzierbar aus einem Tag erstellt und nicht als Quellcode eingecheckt.
- Kodi-Pakete werden im öffentlichen [BG-Repository](https://github.com/blauesgruen/BG-Repository) im Piers-Feed veröffentlicht. ZIP und SHA-256 kommen in `piers/<addon-id>/`; Icon und Fanart liegen dort daneben. Der Kodi-Index `piers/addons.xml`, die gzip-Kopie und MD5-Summe werden mit aktualisiert. Jede neue Add-on-Version wird dort veröffentlicht, damit installierte BG-Repository-Clients sie als Update finden.
- Der dokumentierte Veröffentlichungsablauf samt GitHub-MCP-Schritten und Sicherheitsbedingung steht in [docs/BG-Repository-Release.md](docs/BG-Repository-Release.md).
- Ein lokaler ZIP-Build ist erst für Kodi verfügbar, wenn Paket und Feed-Metadaten ins BG-Repository übernommen und dessen GitHub-Pages-Feed aktualisiert wurden. Keine ZIP mehr manuell nach CoreELEC kopieren, sobald die Installation aus dem BG-Piers-Feed erfolgt.
- Commits und Pushes erfolgen nur nach ausdrücklicher Anweisung des Projektverantwortlichen.

## Lizenz

Der eigenständige Projektquellcode steht unter **GPL-2.0-only**; der Lizenztext liegt in `LICENSE`. Übernommene Bestandteile behalten ihre jeweiligen Lizenz- und Copyright-Hinweise. Das Spotify-Soloist-Binary und Spotify-Marken werden durch diese Projektlizenz nicht mitlizenziert.

0.3.46 korrigiert die Adressierung von Metadatenupdates auf die ursprüngliche Plugin-URL, während die tatsächliche Audioquelle weiter per TCP geprüft wird. Der Titelwechsel war in 0.3.45 nachweislich stehen geblieben. Zielabnahme und Hintergrundbilder bleiben offen.

0.3.47 verwendet Offscreen-Metadatenobjekte und gebündelte GUI-Abfragen, um unnötige Synchronisation zu entfernen. Optionale Kernel-Zähler/Zeitstempel und Kodi-API-Laufzeiten grenzen die verbliebenen RTP-Verluste ein. Audioformat, Pulse-Routing, Matroska-Verpackung und Pausenlogik bleiben gleich. Bild und Ton wurden vom Nutzer für 0.3.46 bestätigt; die Wirkung von 0.3.47 auf Hörlatenz und Tonfehler bleibt am Ziel zu prüfen. Keine automatisierten Tests ausgeführt.
