# Kodi Soloist Native

Privates Projekt für ein Kodi-Service-Add-on, das Spotify Soloist nativ betreibt. Zielgerät ist zunächst Odroid N2+ mit CoreELEC 22 und Kodi 22. Ein manueller Machbarkeitstest hat Soloist-Start, Datenpfad-Ausführung und einen ersten hörbaren RTP/SDP-Audioweg auf diesem Ziel gezeigt; es gibt noch keine Supportfreigabe.

## Projektstand

Die Projektvorgaben stehen in `ziel.md`, die Etappen in `Etappenplan.md` und der aktuelle Arbeitsstand in `ETAPPENSTATUS.md`. Aktiv ist Etappe 5 – Audio und Kodi-Player. Autostart und hörbare Wiedergabe wurden auf CoreELEC bestätigt; 0.3.46 korrigierte Titelwechsel und lieferte wieder Artist-Slideshow-Bilder. Im 0.3.47-Lauf meldete der eigene UDP-Socket 37 Verluste und bis 900 ms Paketalter bis zur Python-Verarbeitung. Eine konkrete blockierende Kodi-Funktion ist damit noch nicht nachgewiesen.

<<<<<<< HEAD
0.3.48 trennt UDP-Empfang, PCM-Verarbeitung und TCP-Ausgabe in einen eigenständigen System-Python-Prozess. Kodi verwaltet weiterhin Soloist, PulseAudio-Ressourcen, Metadaten und Steuerung. Audiodaten laufen unverändert als 48-kHz-/16-Bit-Stereo-Matroska-PCM über Loopback-TCP zum vorhandenen `inputstream.ffmpegdirect`; über die Prozesssteuerung laufen nur begrenzte Befehle, Bestätigungen und Diagnosewerte. Das entfernt die gemeinsame Python-Interpreter-Sperre zwischen Kodi-Aufrufen und Audioempfang. Der neue Prozess muss seine Bereitschaft vor dem Soloist-Start bestätigen; kein stiller Rückfall auf die bisherige Kopplung. Die Verfügbarkeit des eigenständigen Interpreters und das Verhalten auf CoreELEC werden beim Start geprüft; die Zielabnahme dieses Umbaus steht aus.

Pause schließt den Live-Stream, Fortsetzen öffnet einen neuen. Die Metadatenauflösung vor Audiostart und der korrigierte Pfad für laufende Titelupdates bleiben erhalten. Alte Audiofelder sind bereinigt, Positionsschätzung vereinheitlicht und Kodis Seek-Callback in Einheiten und Songzeitbasis korrigiert. Das macht den nicht suchbaren Livestream nicht nativ suchbar. Native Songzeiten bleiben unsynchronisiert; eine reine Dauer-Metadatenangabe löst dies nicht. Eine eigene Fortschrittsanzeige ist weiterhin zurückgestellt. Kodis Echtzeit-Audiostart enthält außerdem eine zusätzliche native Reserve von einer Sekunde; die hörbare Bedienlatenz muss getrennt von der Ankunft eines WebSocket-Ereignisses beurteilt werden.

Kein eigener C++-Build und keine Änderungen an Kodi/CoreELEC, Skin oder Audio Stream Monitor. Automatisierte Tests werden ausschließlich auf ausdrücklichen Wunsch ausgeführt.
=======
Version 0.3.28 ist im BG-Piers-Feed als ungeprüfter Kandidat veröffentlicht. Zusätzlich zur begrenzten Sink-Wiederherstellung aus 0.3.27 prüft sie Audioverluste auch bei vollständigem RTP-Paketstillstand während Soloist-Position und Kodi-Stream weiterlaufen. Die automatische Prüfung und Wiederherstellung läuft unabhängig vom optionalen Detail-Debuglogging; Recovery-Anforderung, Erfolg und Fehlschlag erscheinen immer im Kodi-Log. Erfolg wird erst nach anhaltendem Nichtnull-PCM gemeldet. WebSocket-Steuerbefehle werden nur bei aktiver Verbindung eingereiht; ungesendete Befehle und veraltete Ereignisse werden bei Trennung/Reconnect verworfen, nach Ereignisverlust wird ein frischer Gesamtstatus angefordert. Angenommene lokale Pause-/Play-/Skip-Befehle werden bis zu acht Sekunden auf passende Wiedergabeereignisse geprüft, aber nicht blind wiederholt. Die 33 Projekttests bestehen; eine CoreELEC-Prüfung steht aus. Keine Stabilitätsfreigabe. Audio und Titelmetadaten bleiben getrennte Soloist-Kanäle; Python kann die Track-ID des hörbaren Signals nicht unabhängig verifizieren. Vor einem manuellen Update „Kodi-Add-on-Update vorbereiten“ verwenden; für diesen Feed-Eintrag bestätigte der Nutzer, dass CoreELEC nicht lief.
>>>>>>> origin/main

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
