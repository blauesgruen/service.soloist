# Kodi Soloist Native

Privates Projekt für ein Kodi-Service-Add-on, das Spotify Soloist nativ betreiben soll. Zielgerät ist zunächst Odroid N2+ mit CoreELEC 22 und Kodi 22. Ein manueller Machbarkeitstest hat Soloist-Start, Datenpfad-Ausführung und einen ersten hörbaren RTP/SDP-Audioweg auf diesem Ziel gezeigt; Add-on-Laufzeitcode ist noch nicht implementiert und es gibt keine Supportfreigabe.

## Projektstand

Die Projektvorgaben stehen in `ziel.md`, die Etappen und Akzeptanzkriterien in `Etappenplan.md`. `Analyse_Phase_1.md` enthält Quellenprüfung, statische ELF-Auswertung sowie Soloist-Start-, Connect-, Datenpfad- und Audio-Proben auf CoreELEC. Etappe 1 ist für die Machbarkeit des CoreELEC-Ziels abgeschlossen. Das Etappe-2-Add-on-Grundgerüst und die API-Verträge liegen vor; Kodi-Installation, Laufzeit und Tests sind noch abzunehmen. Längere Wiedergabe, Steuerung, HDMI-Wechsel und Koexistenz sind ebenfalls noch zu prüfen, bevor später eine Supportfreigabe bewertet wird.

Spotify-Soloist-Binaries, API-Schlüssel, Sitzungsdaten und Laufzeitdaten gehören nicht in dieses Repository. Das Add-on soll das proprietäre Binary später zur Laufzeit direkt von Spotify beziehen. Das vorhandene Kodi-Service-Gerüst startet noch keine Soloist-Laufzeit oder Audiofunktion. Ein ZIP liegt lokal unter `build/service.soloist.native-0.1.0.zip`; es wurde noch nicht in Kodi installiert.

## Struktur

- `ziel.md`, `Etappenplan.md`, `ETAPPENSTATUS.md`, `CODING_RULES.md`: Projektauftrag und Arbeitssteuerung.
- `Analyse_Phase_1.md`: technische Voranalyse.
- `docs/`: ergänzende technische Dokumentation.
- `service.soloist.native/`: Kodi-Add-on-Grundgerüst aus Etappe 2.
- `repository.soloist.native/`: für Kodi-Repository-Metadaten in einer späteren Etappe.
- `tests/`: Struktur- und API-Vertragstests; Ausführung und Kodi-Zielabnahme stehen noch aus.
- `build/` und `dist/`: lokale, generierte Ausgaben; werden nicht versioniert.

## Git- und Release-Ablauf

- `main` ist der Standard- und Integrationsbranch.
- Änderungen werden auf kurzlebigen `feature/<thema>`- oder `fix/<thema>`-Branches vorbereitet und nach Review in `main` integriert.
- Veröffentlichungen erhalten Versions-Tags im Format `vMAJOR.MINOR.PATCH`. Kodi-ZIPs und andere generierte Artefakte werden reproduzierbar aus einem Tag erstellt und nicht als Quellcode eingecheckt.
- Das GitHub-Repository ist eine private Quellcodeablage. Es gilt nicht automatisch als für Kodi erreichbare Online-Updatequelle.
- Commits und Pushes erfolgen nur nach ausdrücklicher Anweisung des Projektverantwortlichen.

## Lizenz

Der eigenständige Projektquellcode steht unter **GPL-2.0-only**; der Lizenztext liegt in `LICENSE`. Übernommene Bestandteile behalten ihre jeweiligen Lizenz- und Copyright-Hinweise. Das Spotify-Soloist-Binary und Spotify-Marken werden durch diese Projektlizenz nicht mitlizenziert.
