# Plan: Direkte Übergabe des Soloist-Streams an Kodi per Schalter

Stand 23. November 2026, Etappe 5. Planung, keine Umsetzung. Auftrag des Nutzers: „Erstelle einen Plan, der die native, direkte Übergabe des Streams an Kodi per Schalter ermöglicht.“

## Ausgangslage

Heutiger Audioweg (Standard seit 0.3.45/0.3.48):

1. Soloist spielt in einen add-on-eigenen PulseAudio-Sink.
2. `module-rtp-send` schickt dessen Monitor als RTP (L16, 48 kHz, Stereo) über Loopback-UDP.
3. Ein Python-Audioworker empfängt RTP, prüft Lücken/Reihenfolge, füllt Stille auf und liefert PCM als Matroska über eine lokale TCP-Verbindung.
4. Kodi öffnet über den Plugin-Resolver `inputstream.ffmpegdirect` (Echtzeit) im VideoPlayer.

Direkter Weg (Ziel des Schalters): Kodi öffnet den RTP-Strom selbst über eine lokale SDP-Beschreibung; der Python-Audioworker liegt nicht mehr im Audiopfad. So arbeitet auch die Referenz willheisenberg/kodi-soloist (siehe `docs/Vergleich_kodi-soloist_LibreELEC.md`).

## Was bisher bekannt ist

- 0.3.22 (direktes SDP/UDP) stallte nach ca. 17 s, 0.3.23 (mit Relay) nach ca. 6 s; die Ursache blieb offen. Deshalb wurde der Weg verlassen, nicht weil er grundsätzlich unmöglich ist.
- Belegte Unterschiede zur Referenz (Wirkung jeweils nicht bewiesen): `inhibit_auto_suspend=always` am RTP-Sendemodul, periodische Prüfung des Sink-/Source-Routings, eigener Listener für SAP-Ankündigungen (UDP 9875), kein Inputstream-Zwang am SDP-Eintrag.
- FFmpegDirect (Piers) schaltet bei generischen RTP/SDP-Quellen trotz `realtime=true` Streamanalyse teilweise wieder ein und öffnet den Eingang zweimal; SDP-Protokollfreigabe und Stoppdauer sind offene Prüfpunkte.
- Statischer RTP-Payload 10 passt nur zu 44,1 kHz; unser Pfad nutzt 48 kHz mit dynamischem Payload (127) und SDP.

## Ziel und Abgrenzung

- Ein Schalter in den Add-on-Einstellungen wählt den Audioweg: **„Standard (Puffer über Add-on)“** (heutiger Weg, Voreinstellung) oder **„Direkt (Kodi empfängt RTP)“**.
- Erwarteter Nutzen des Direktwegs: weniger Python im Audiopfad, möglicherweise geringere Latenz und weniger CPU; Kodi demuxt selbst.
- Nicht Ziel: native Songzeit/Fortschritt, Kodi-Pause (beides bleibt beim Live-Strom wie heute), Änderungen an Kodi, Skin oder anderen Add-ons, Docker.
- Der Standardweg bleibt unverändert und jederzeit zurückschaltbar.

## Umsetzungsschritte

1. **Einstellung** `audio_path` (Liste, Standard „Standard“), Texte de/en, Wirkung dokumentiert. Wechsel wirkt beim nächsten Dienststart; das Menü weist darauf hin. Keine automatische Umschaltung bei Fehlern im laufenden Betrieb, aber ein klarer Hinweis mit Rückweg.
2. **RTP-Sender für den Direktweg:** dasselbe Sink-/Modul-Setup, zusätzlich `inhibit_auto_suspend=always`; Zieladresse/Port so wählen, dass Kodi direkt empfängt (eigener Port, keine Kollision mit dem Worker-Port). Routing-Prüfung analog zur Referenz (Soloist-Sinkinput und RTP-Sourceoutput alle 5 s bzw. bei `playing`), nur add-on-eigene Ressourcen.
3. **SDP-Datei** im Add-on-Datenverzeichnis (L16/48000/2, Payload 127, Loopback). Kein Inputstream-Zwang am Eintrag; Player-Wahl nach Zieltest (VideoPlayer vs. PAPlayer).
4. **SAP-Port:** optionaler lokaler Listener auf UDP 9875, damit keine ICMP-Fehler entstehen (wie Referenz), nur wenn SAP-Ankündigungen tatsächlich gesendet werden.
5. **Resolver und Queue-Bridge:** Die Bridge erkennt die eigene Quelle heute an `playback_url` (TCP). Im Direktweg liefert der Resolver die SDP-URL; `playback_url` wird pro Modus gesetzt. Sprünge, Zurück, Auswahl bei Stopp und Metadaten bleiben gleich, da sie nur auf Soloist-Befehlen und Kodi-Callbacks beruhen. Zu prüfen: ob Kodi beim Wechsel eines Playlist-Eintrags den RTP-Empfang sauber neu öffnet (Port-Bindung, doppeltes Öffnen durch FFmpegDirect).
6. **Pause/Fortsetzen/Stopp:** heutige Logik (Soloist-Pause stoppt Kodi, Fortsetzen öffnet neu) übernehmen; prüfen, dass der Port nach Stopp frei ist.
7. **Diagnose:** Im Direktweg fehlen die Worker-Zähler (RTP-Lücken, TCP-Puffer). Ersatz: PulseAudio-Zustand, Kodi-Callbacks, Kodi-Zeitfortschritt, Stall-Meldungen aus kodi.log beim Zieltest. Kennzeichnung des aktiven Wegs in jeder Audioflussprobe.
8. **Tests (lokal):** Einstellung/Defaults/Texte, SDP-Inhalt, Modulparameter, Resolver liefert je Modus die richtige URL, Bridge erkennt die Quelle in beiden Modi, Standardweg bytegleich unverändert.

## Machbarkeits-Gate vor jeder Freigabe

Erst ein Testbuild für das Zielgerät; Freigabe im Feed nur nach bestandenem Gate. Prüfpunkte am CoreELEC-Gerät, jeweils mit Logauswertung:

1. Start über den Direktweg, hörbarer Ton, keine `stream stalled`-Meldung über mindestens 30 Minuten (die alten Stalls kamen nach 6–17 s).
2. Natürlicher Titelwechsel, Sprung über die Playlist, Zurück, Auswahl bei gestopptem Kodi.
3. Pause/Fortsetzen über Spotify, Stopp in Kodi, Stoppdauer (kein Hänger).
4. Hörlatenz und Reaktionszeit im Vergleich zum Standardweg.
5. Rückschalten auf Standard funktioniert ohne Neuinstallation.

Scheitert Punkt 1, wird der Direktweg nicht freigegeben; der Schalter wird dann nicht ausgeliefert (kein funktionsloser Schalter).

## Risiken

- Die Ursache der alten Stalls ist unbekannt; die Referenz-Unterschiede sind Kandidaten, kein Beweis.
- FFmpegDirects RTP/SDP-Verhalten (Doppelöffnung, Streamanalyse) kann Start- und Wechselzeiten verlängern.
- Ohne Worker keine Lückenauffüllung: Paketverluste werden hörbar statt mit Stille überbrückt.
- Zwei Audiowege verdoppeln den Testaufwand bei jeder künftigen Änderung.

## Offene Fragen an den Nutzer

1. Ist mit „nativ, direkt“ der RTP/SDP-Weg wie bei der Referenz gemeint, oder eine andere Übergabe (z. B. Kodi-eigener PAPlayer, HTTP-Strom ohne FFmpegDirect)?
2. Soll der Schalter nur in den Einstellungen liegen oder zusätzlich im Add-on-Menü?
3. Welche Erwartung hat Vorrang: geringere Latenz, weniger Last oder etwas anderes (z. B. bessere Integration in Kodi-Anzeigen)?

## Entscheidung

23. November 2026: Der Nutzer verzichtet auf den Umschalter („den Umschalter lassen wir“). Der Plan wird nicht umgesetzt; der Standardweg bleibt der einzige Audioweg.
