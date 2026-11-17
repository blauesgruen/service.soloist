# Kodi Soloist Native

Privates Projekt für ein Kodi-Service-Add-on, das Spotify Soloist nativ betreibt. Zielgerät ist zunächst Odroid N2+ mit CoreELEC 22 und Kodi 22. Ein manueller Machbarkeitstest hat Soloist-Start, Datenpfad-Ausführung und einen ersten hörbaren RTP/SDP-Audioweg auf diesem Ziel gezeigt; es gibt noch keine Supportfreigabe.

## Projektstand

Die Projektvorgaben stehen in `ziel.md`, die Etappen und Akzeptanzkriterien in `Etappenplan.md`. `Analyse_Phase_1.md` enthält Quellenprüfung, statische ELF-Auswertung sowie Soloist-Start-, Connect-, Datenpfad- und Audio-Proben auf CoreELEC. Etappe 1 ist für die Machbarkeit des CoreELEC-Ziels abgeschlossen. Der Nutzer bestätigt hörbare Wiedergabe, sichtbaren Interpret und brauchbares Cover. Der Titelwechselpfad der 0.3.8-Version wurde vom Nutzer auf dem Zielgerät als funktionierend bestätigt: Metadaten werden aktualisiert, ohne die RTP/SDP-Quelle neu zu öffnen. Kodis native Zeit-/Fortschrittsanzeige bleibt unsynchronisiert. Gewünscht ist eine bereinigte Soloist-Anzeige ohne CD-Grafik links oben, Zeiten und Fortschrittsbalken, aber mit Titel, Interpret, Album, Cover, Albuminterpret, Wiedergabestatus und Inhaltskennzeichnung; ein Hinweis auf Steuerung am Spotify-Handgerät ist optional. Kodi-Python kann Metadaten setzen, aber nicht gezielt native Estuary-Controls ausblenden. Die eigene Python-Progress-OSD bleibt zurückgestellt; ein separates Infofenster ohne Zeit/Progress wäre noch zu prüfen. Artist Slideshow 4.2.1 startet laut älterem Kodi-Log, aber Debuglogging ist aus, daher ist die Ursache für fehlende Bilder offen.

Version 0.3.28 ist im BG-Piers-Feed als ungeprüfter Kandidat veröffentlicht. Zusätzlich zur begrenzten Sink-Wiederherstellung aus 0.3.27 prüft sie Audioverluste auch bei vollständigem RTP-Paketstillstand während Soloist-Position und Kodi-Stream weiterlaufen. Die automatische Prüfung und Wiederherstellung läuft unabhängig vom optionalen Detail-Debuglogging; Recovery-Anforderung, Erfolg und Fehlschlag erscheinen immer im Kodi-Log. Erfolg wird erst nach anhaltendem Nichtnull-PCM gemeldet. WebSocket-Steuerbefehle werden nur bei aktiver Verbindung eingereiht; ungesendete Befehle und veraltete Ereignisse werden bei Trennung/Reconnect verworfen, nach Ereignisverlust wird ein frischer Gesamtstatus angefordert. Angenommene lokale Pause-/Play-/Skip-Befehle werden bis zu acht Sekunden auf passende Wiedergabeereignisse geprüft, aber nicht blind wiederholt. Die 33 Projekttests bestehen; eine CoreELEC-Prüfung steht aus. Keine Stabilitätsfreigabe. Audio und Titelmetadaten bleiben getrennte Soloist-Kanäle; Python kann die Track-ID des hörbaren Signals nicht unabhängig verifizieren. Vor einem manuellen Update „Kodi-Add-on-Update vorbereiten“ verwenden; für diesen Feed-Eintrag bestätigte der Nutzer, dass CoreELEC nicht lief.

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
