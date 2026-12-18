# Änderungen

Für Nutzer wichtige Änderungen von **Soloist for Spotify** (`service.soloist.native`). Technische Einzelheiten und Testprotokolle stehen in `docs/projekt/ETAPPENSTATUS.md` und `docs/BG-Repository-Release.md`.

## 0.3.113 – 18. Dezember 2026

- **CD-Art scheiterte an überlastetem MusicBrainz:** Das Debug-Log zeigte für Depeche Mode „MusicBrainz-Albenliste fehlgeschlagen (HTTP 503)“. MusicBrainz lehnt auch bei einer Anfrage pro Sekunde zufällig Anfragen ab (Test: 2 von 7 Seiten); bisher ließ eine abgelehnte Seite die ganze Liste scheitern. Jetzt wird jede Seite bis zu dreimal wiederholt, Teilergebnisse bleiben erhalten und werden später vervollständigt.
- **CD-Art bei Künstlern mit sehr vielen Alben:** Die MusicBrainz-Albenliste wird bis 1000 statt 500 Einträge gelesen (Depeche Mode hat 656).
- **Diagnose nennt den Grund**, wenn keine CD-Art gefunden wird, z. B. `Bibliothek: Album mehrdeutig; fanart.tv: 12 Alben mit CD-Art, Albenliste 656 Titel, kein passender (…)` oder `fanart.tv: keine CD-Art beim Künstler (oder kein Schlüssel)`. Fehler der Hintergrund-Abfragen (fanart.tv, MusicBrainz, Wikidata, Wikipedia) stehen bei eingeschalteter Audiodiagnose im Log statt nur im Kodi-Debug-Log.

## 0.3.112 – 18. Dezember 2026

- **Mehrere Künstlerfotos:** Bis zu zehn Fotos des ersten Künstlers als `Soloist.ArtistImage1` … `10`, dazu `Soloist.ArtistImageCount` und `Soloist.ArtistImagesRev`. Reihenfolge: Kodi-Bibliothek, fanart.tv `artistthumb` (mit Schlüssel, alle Fotos nach Likes statt nur dem beliebtesten), Wikidata; ohne Dubletten. `Soloist.ArtistImage` bleibt als Einzelbild.
- **Als Kodi-Liste:** `plugin://service.soloist.native/?action=artistimages` liefert die Fotos als Listeneinträge für einen Skin-Container; mit `rev=` aus `Soloist.ArtistImagesRev` lädt Kodi die Liste beim Künstlerwechsel neu.
- fanart.tv-Cache-Einträge älterer Versionen werden einmal neu geladen (sie enthalten nur ein Foto).

## 0.3.111 – 18. Dezember 2026

- **CD-Art bei Deluxe-, Extended- und Remaster-Ausgaben:** Ein Nutzer meldete, dass CD-Art von fanart.tv selten erschien, bei ~20 Alben mit „Deluxe“, „Extended“ oder „Remaster“ im Namen nie, und dass Warten nichts änderte. Ursachen: Zusätze nach Doppelpunkt („Deadringer: Deluxe“) und das Wort „Extended“ wurden nicht entfernt, Satzzeichen/Apostrophe mussten exakt übereinstimmen, und ein Fehlschlag der freien MusicBrainz-Titelsuche wurde 7 Tage gemerkt.
- **Neuer Abgleich:** Die fanart.tv-Antwort zum Künstler nennt die Alben mit CD-Art; deren Titel holt das Add-on einmal pro Künstler von MusicBrainz (Liste aller Alben) und vergleicht den Spotify-Namen nur mit diesen Kandidaten – erst genau, sonst „Titel + Zusatz“, nur bei eindeutigem Treffer. Gemerkte Fehlschläge der alten Suche werden verworfen (neue Cache-Datei).

## 0.3.110 – 18. Dezember 2026

- **Bandinfos für Skins:** Soloist liefert zum Künstler nur den Namen, Kodis eigene Felder bleiben bei einem Stream leer. Neue Properties zum ersten Künstler: `Soloist.ArtistBio` (Kodi-Musikbibliothek, sonst Wikipedia-Einleitung in Kodis Sprache bzw. Englisch), `Soloist.ArtistBioSource` (`Kodi-Bibliothek`/`Wikipedia`), `Soloist.ArtistGenre` (Bibliothek), `Soloist.ArtistFormed` (Bibliothek, sonst MusicBrainz) und `Soloist.ArtistOrigin` (MusicBrainz). Ohne Schlüssel; Wikipedia über MusicBrainz → Wikidata. Wikipedia-Texte sind CC BY-SA – Skins müssen die Quelle nennen. Diagnosezeile `Bandinfo: Künstler=… Bio=… Genre=… Gründung=… Herkunft=…`.

## 0.3.109 – 18. Dezember 2026

- **CD-Art verschwand wieder:** Schickte Soloist zwischendurch einen Zustand ohne Album- oder Künstlerangaben, leerte das Add-on `Soloist.AlbumDiscArt` (und `Soloist.ArtistLogo`/`ArtistImage`) ohne Logzeile. In Metis fiel das beim Logo nicht auf (Rückfall auf `artist.clearlogo`), bei der CD-Art schon. Jetzt ändern fehlende Angaben während der Wiedergabe nichts; geleert wird nur bei neuem Album/Künstler oder Ende der Wiedergabe.
- **Keine „offen“-Phasen mehr bei der minütlichen Neuprüfung:** Abgelaufene Bibliotheks- und Album-ID-Einträge werden weiter genutzt, bis die neue Antwort da ist.
- **„fanart.tv offen“ ohne Ende:** Findet MusicBrainz keine eindeutige Künstler-ID, gilt das jetzt als „leer“ statt als „wartet noch“ (betrifft auch das Wikidata-Foto). Eine fehlgeschlagene Album-Abfrage bleibt nicht mehr dauerhaft „offen“.
- **Diagnose:** `CD-Art gesetzt: Soloist.AlbumDiscArt=<URL>` bzw. `CD-Art geleert: … (neues Album | Wiedergabe beendet)`. Fehler beim Aktualisieren der Skin-Properties stehen mit Ort im Log; ein Fehler blockiert die übrigen Properties nicht mehr.

## 0.3.108 – 18. Dezember 2026

- **Nicht mehr unter Musik-Add-ons:** Der interne Baustein, der die Playlist-Einträge `plugin://service.soloist.native/…` in den Soloist-Stream auflöst, meldete sich bei Kodi als Musik-Add-on (`<provides>audio</provides>`) und zeigte dort beim Öffnen nichts Sinnvolles. Ohne diesen Eintrag listet Kodi ihn in keiner Kategorie; die Wiedergabe ist nicht betroffen, da Kodi für `plugin://` nur den Add-on-Typ prüft (Kodi-Quelle `PluginDirectory.cpp`). Das Bedienmenü bleibt unter Programm-Add-ons.

## 0.3.107 – 18. Dezember 2026

- **CD-Art für Skins:** Neue Property `Soloist.AlbumDiscArt`. Ein Soloist-Titel ist für Kodi ein Stream ohne Bibliotheks-ID, deshalb lädt Kodi Album-Bilder wie `album.discart` nicht selbst nach – Logos erschienen (das Add-on liefert sie), CD-Art nicht. Quellen: 1. Kodi-Musikbibliothek (Album über Künstler und Albumname, Zusätze wie „(Remastered)“ werden ignoriert, nur eindeutige Treffer), 2. fanart.tv `cdart` (mit Schlüssel) über die MusicBrainz-Album-ID aus der Bibliothek oder einer MusicBrainz-Suche. Die CD-Art aller Alben kommt aus der fanart.tv-Antwort zum Künstler, die ohnehin abgerufen wird. Albumwechsel setzt oder leert sofort, Stopp leert. Diagnosezeile `CD-Art: Album=… Quelle=…`.
- fanart.tv-Cache-Einträge älterer Versionen werden einmal neu geladen (sie enthalten noch keine CD-Art).

## 0.3.106 – 13. Dezember 2026

- **Kodi-Bibliothek:** Steht ein Künstler nicht in der Kodi-Musikbibliothek, lässt Kodi die Liste `artists` in der Antwort weg. Das Add-on wertete das als Fehler (`lookup_failed (invalid_schema)`, bei jedem Titelwechsel mehrfach und während der Wiedergabe alle 30 s erneut). Jetzt gilt es als „kein Treffer“.
- **Diagnose:** Bei eingeschalteter Audiodiagnose steht pro Änderung eine Zeile im Log, woher Foto und Logo kommen, z. B. `Künstlerbilder: Künstler=Nirvana Foto=keins (Bibliothek leer, fanart.tv leer, Wikidata offen) Logo=Bibliothek`.

## 0.3.105 – 13. Dezember 2026

- **Erscheinungsjahr an Kodi:** Liefert Soloist zum Album ein Datum (`2008`, `2008-05` oder `2008-05-05`), setzt das Add-on `MusicPlayer.Year`; sonst bleibt das Jahr leer (nie 0). Album und Album-Interpret (`MusicPlayer.Album`, `…AlbumArtist`) setzt das Add-on schon länger aus Soloists Daten. Soloists Format ist nicht dokumentiert; mit Audiodiagnose schreibt das Add-on deshalb bei geänderter Struktur einmal die Feldnamen (ohne Inhalte) der Titel- und Albumdaten ins Log.

## 0.3.104 – 13. Dezember 2026

- **Genauere Fehlermeldungen bei Künstlerbildern** (Debug-Log): Die Wikidata-Kette nennt den Schritt und den HTTP-Code, z. B. „Wikidata-Abfrage fehlgeschlagen (MusicBrainz HTTP 503); neuer Versuch in 2 min.“; fanart.tv meldet bei 401/403 „API-Schlüssel abgelehnt?“.
- **Schneller neuer Versuch bei Überlastung:** Antwortet MusicBrainz, Wikidata oder fanart.tv mit 429/502/503/504 („server busy“), fragt das Add-on nach 2 statt 15 Minuten erneut. Anlass: Am N2+ meldete MusicBrainz am 13.12. vorübergehend 503.

## 0.3.103 – 13. Dezember 2026

- **Künstlerbilder ohne Schlüssel:** `Soloist.ArtistImage` kommt jetzt der Reihe nach aus der Kodi-Musikbibliothek (`thumb`), von fanart.tv (`artistthumb`, nur mit Schlüssel) oder von Wikidata/Wikimedia Commons (MusicBrainz → Wikidata-Bild P18 → 640-px-Vorschau, kein Schlüssel nötig). `Soloist.ArtistLogo` kommt aus der Kodi-Bibliothek (`clearlogo`) oder von fanart.tv. Ist eine bessere Quelle noch nicht beantwortet, wird gewartet, statt ein gezeigtes Bild später zu tauschen. Alle MusicBrainz-Anfragen teilen sich die Grenze von einer pro Sekunde.
- Am N2+ geprüft: Soloist liefert zum Künstler nur den Namen (`identity.name`), kein Bild. Die Diagnosezeile dazu ist wieder entfernt.

## 0.3.102 – 13. Dezember 2026

- **Künstlerlogo und -foto für Skins:** Neue Properties `Soloist.ArtistLogo` (freigestelltes Logo, `hdmusiclogo` vor `musiclogo`) und `Soloist.ArtistImage` (Foto, `artistthumb`) zum ersten Künstler des laufenden Titels. Quelle: MusicBrainz-ID (vorhandene Auflösung) → fanart.tv, jeweils das Bild mit den meisten Likes. Neue Einstellung „fanart.tv-API-Schlüssel“ (verdeckt); ohne Schlüssel bleiben beide leer. Abfragen im eigenen Thread (Timeout 5 s), Cache auf Platte (Treffer 7 Tage, kein Treffer 24 h, Fehler 15 min). Künstlerwechsel setzt oder leert sofort, gleicher Künstler ändert nichts, Stopp und Dienstende löschen beide. Keine Spotify Web API.
- MusicBrainz-User-Agent trägt jetzt die echte Add-on-Version.

## 0.3.101 – 10. Dezember 2026

- **QR-Code für den API-Schlüssel:** Neue Einstellung „API-Schlüssel bei Spotify erstellen“ (auch im Add-on-Menü) öffnet ein Fenster mit QR-Code und Adresse der Spotify-Seite für den Soloist-API-Schlüssel (`developer.spotify.com/dashboard/soloist`) samt kurzer Anleitung. Fehlt der Schlüssel bei „Soloist starten / einrichten“, erscheint das Fenster vor dem Eingabefeld. Der QR-Code liegt als fertiges Bild im Add-on (Kodis Python hat keine QR-Bibliothek). Zurück schließt das Fenster.

## 0.3.100 – 7. Dezember 2026

- **API-Schlüssel nicht mehr in der Prozessliste:** Bisher bekam Soloist den Schlüssel als `--api-key` – sichtbar für jeden lokalen Benutzer (`ps`, `/proc/<pid>/cmdline`) und in kopierten `ps`-Ausgaben. Jetzt übergibt das Add-on ihn über die Standardeingabe an `soloist setup-api-key`; Soloist speichert ihn selbst (nicht im Klartext, `soloist/data/credentials/api_key`, Rechte 0600) und startet ohne `--api-key`. Die Einrichtung läuft nur, wenn der Schlüssel neu ist oder sich geändert hat (Vergleich per SHA-256-Prüfsumme). Schlägt sie fehl, startet Soloist wie bisher mit `--api-key`. „API-Schlüssel löschen“ entfernt auch Soloists Kopie. Am N2+ geprüft: Anmeldung ohne `--api-key` erfolgreich.
- Hilfetexte: Cache-Grenze (Add-on kürzt selbst, Lossless-Titel 20–50 MB) und Audiodiagnose (ohne sie nur Warnungen und Fehler im Log).

## 0.3.99 – 6. Dezember 2026

- **Spotify-Lautstärke startet bei 100 %:** Soloist setzt den Regler des Kodi-Geräts in der Spotify-App beim Start auf 40 % (eigener Standard, `--help`: „default: 40“). Das Add-on übergibt jetzt `--initial-volume 100`; die hörbare Lautstärke regelt wie bisher Kodi. Der Regler bleibt in der App frei verschiebbar und steht nach jedem Soloist-Start (Kodi-Neustart, Update, „Cache leeren“) wieder auf 100 %.

## 0.3.98 – 30. November 2026

- **Cache-Grenze wird eingehalten:** Soloist bekommt die Grenze (`--cache-size`), hält sich aber nicht daran – am N2+ wuchs der Cache mit Lossless trotz 100 MB in 20 Minuten auf 270 MB. Das Add-on räumt jetzt selbst auf: einmal pro Minute, solange Soloist läuft, löscht es über der Grenze die ältesten Titeldateien (`*.file`). Der laufende und der vorgeladene Titel (in den letzten 10 Minuten benutzt) bleiben, andere Dateien werden nie angefasst. Bei „unbegrenzt“ passiert nichts.
- Hinweis: Weil Soloist ganze Titel vorlädt, kann der Cache kurzzeitig um ein, zwei Titel über der Grenze liegen.
- **Sauberes Kodi-Log:** Info-Meldungen des Add-ons (Start, Audioweg, Soloist-Ausgaben, Cache, Playlist) erscheinen nur noch, wenn „Soloist-Audiodiagnose“ eingeschaltet ist. Sonst stehen sie nur im Debug-Log von Kodi. Warnungen und Fehler werden immer geschrieben.

## 0.3.97 – 29. November 2026

- **Cache leeren:** neue Schaltfläche in den Einstellungen und Eintrag im Add-on-Menü. Soloist wird kurz beendet, die zwischengespeicherten Titel werden gelöscht, danach startet Soloist wieder; eine Meldung zeigt den freigegebenen Platz.
- **Cache-Standard jetzt 100 MB** statt 500 MB. Kleiner geht nicht: Soloist startet mit weniger als 100 MB gar nicht („must be 0 (no limit) or >= 100“).

## 0.3.96 – 29. November 2026

- **Cache läuft nicht mehr voll:** Soloist speichert gespielte Titel zwischen und begrenzt diesen Cache von sich aus nicht; das Add-on gab bisher keine Grenze vor. Mit Lossless (20–40 MB pro Titel) war der Speicher schnell voll. Neue Einstellung **„Cache-Größe für Musik“**: 100 MB, 250 MB, 500 MB (Standard), 1 GB, 2 GB oder unbegrenzt. Wirkt beim nächsten Start von Soloist. Der Cache liegt unter `addon_data/service.soloist.native/soloist/cache`.

## 0.3.95 – 26. November 2026

- **Playlist füllt sich jetzt zuverlässig** (am Odroid C2 live geprüft: nach knapp 3 Sekunden 1 vorheriger, der aktuelle und 10 kommende Titel). Ursache: Den vorherigen Titel fügte das Add-on vor dem laufenden mit Kodis Python-Funktion ein; die ändert nur die Liste, Kodis Positionszähler blieb stehen. Kodi meldete dann die falsche Position, und das Add-on rührte die Playlist nicht mehr an. Zeilen vor dem laufenden Titel gehen jetzt über Kodis JSON-Befehl, der den Zähler mitführt.
- **Kodi friert beim Beenden, Deaktivieren oder Update nicht mehr ein:** Der Dienst rief beim Beenden Kodis Player-Stopp auf, der auf Kodis Hauptablauf wartet – der aber wartete selbst auf das Ende des Dienstes. Kodi schoss den Dienst nach 5 Sekunden ab und blieb teils hängen. Jetzt endet der Dienst in einer halben Sekunde.
- Nach einem solchen Abbruch blieb ein virtueller PulseAudio-Ausgang des Add-ons liegen, teils als Standardausgang. Er wird beim nächsten Start entfernt.
- Diagnose: Wartet die Playlist-Pflege länger als 5 Sekunden, steht der Grund im Log.

## 0.3.94 – 26. November 2026

- **Playlist füllt sich jetzt wirklich sofort:** 0.3.93 reichte auf dem Odroid C2 nicht. Kodi hängt den neuen Soloist-Eintrag hinter die alten Zeilen, meldet aber weiter die Position der alten Zeile; das Add-on erkennt dann seinen laufenden Eintrag nicht. Vor dem Start leert das Add-on deshalb Kodis Musik-Playlist, wenn sie nur eigene Alteinträge enthält und gerade nichts läuft. Fremde Einträge bleiben unangetastet.

## 0.3.93 – 26. November 2026

- **Playlist füllt sich sofort:** Nach einem Add-on-Update oder Neustart blieben alte Einträge des Add-ons in Kodis Playlist liegen. Die neue Sitzung erwartete nur den laufenden Titel und füllte die Playlist erst, nachdem man selbst einen Eintrag gewählt hatte (Odroid C2: 30 Sekunden nur 2 Einträge). Eigene Alteinträge werden jetzt übernommen, bereinigt und aufgefüllt. Fremde Einträge (eigene Musik) bleiben unangetastet.

## 0.3.92 – 26. November 2026

- **Keine kleinen Aussetzer mehr bei langsameren Geräten:** Das Add-on schob Stille ein, sobald 20 ms keine Daten von `parec` kamen. Auf einem Odroid C2 (LibreELEC 13) passierte das ständig (rund 0,8 s Stille in 2 Minuten, in Stücken von 20–80 ms). Stille gibt es jetzt nur noch, wenn die Quelle wirklich 250 ms stockt.
- **„Weiter“ in Kodi stoppt nicht mehr die Wiedergabe** (LibreELEC, Odroid C2): Drückte man „Weiter“, während das Add-on gerade die Playlist pflegte, wechselte Kodi auf dem langsamen Gerät die Zeile mitten in der Bearbeitung. Das Add-on wertete das als Fehler, schaltete seine Playlist-Verwaltung ab, und Kodi stoppte. Das gilt jetzt als vorübergehend; das Add-on versucht es beim nächsten Durchlauf wieder.
- Steigt die Playlist-Verwaltung aus einem anderen Grund aus, bekommt Kodi den laufenden Stream statt „nicht abspielbar“; die Wiedergabe läuft weiter.
- Diagnose: Steigt die Playlist-Verwaltung wegen eines Fehlers aus, stehen Fehlertext und Codestelle im Log.
- Diagnose: Die Meldung „langsame Fenster-Anforderungsabfrage“ erscheint bei eingeschalteter Audiodiagnose nur noch gebündelt, höchstens einmal pro Minute mit Anzahl und längster Dauer, statt bei jeder Abfrage.

## 0.3.91 – 25. November 2026

- **24 Bit:** Der Ton geht jetzt in 24 Bit an Kodi (PCM 24 Bit / 44,1 kHz). Das Add-on nimmt seinen virtuellen Ausgang direkt mit `parec` auf statt über RTP, das in PulseAudio nur 16 Bit kann. Spotify Lossless in 24 Bit kommt damit vollständig an; Soloists Lautstärkeregler kostet keine Auflösung mehr. Fehlt `parec` oder startet es nicht, nutzt das Add-on den bisherigen 16-Bit-Weg. Bricht `parec` ab, startet der Audioprozess es neu.
- **Quellqualität für Skins:** `Soloist.Quality` (z. B. „FLAC · 24 Bit · 44,1 kHz“) sowie `Soloist.Codec`, `.BitDepth`, `.SampleRate`, `.Bitrate`, `.Lossless`, `.OutputBitDepth`, gelesen aus Soloists eigener Ausgabe. Siehe README.

## 0.3.90 – 25. November 2026

- Diagnose: Soloists Angaben zur Quelle je Titel (Codec, Sample-Format, Bitrate) erscheinen im Kodi-Log. Grundlage für eine spätere Qualitätsanzeige im Skin.

## 0.3.89 – 25. November 2026

- **Lautstärke-Kopplung entfernt** (aus 0.3.86–0.3.88): Der Ausgleich lief Soloists eigener Lautstärkeregelung hinterher; nach jeder Änderung in der App war es kurz zu laut (Übersteuern, Rauschen) oder zu leise, bis nach einigen Sekunden der richtige Pegel kam. Die Lautstärke regelt wieder Soloist selbst, wie bis 0.3.85. Die Übertragungsverstärkung wird beim Start auf neutral gesetzt, damit kein alter Wert von PulseAudio wiederhergestellt wird.
- Änderungen in den Add-on-Einstellungen (z. B. Audiodiagnose) wirken jetzt sofort, ohne Neustart.
- Spotifys Lautstärke-Normalisierung lässt sich für Soloist nicht abschalten (weder in der App noch über eine lokale Einstellung); daher keine Option dafür.
- Bleibt: 44,1 kHz ohne Umrechnung, Mischung in 32-Bit-Gleitkomma.

## 0.3.88 – 25. November 2026

- Sicherheit beim Lautstärke-Ausgleich: PulseAudio stellt nach einem Neustart die zuletzt genutzte Verstärkung wieder her. Das Add-on setzt sie direkt nach dem Einrichten neutral (100 %), so dass es nie lauter als vorgesehen wird, und gleicht danach durchgehend aus, solange Soloist läuft. Ist „Spotify-Lautstärke regelt Kodi-Lautstärke“ aus, bleibt die Verstärkung neutral.
- Diagnose: Spotifys Lautstärke-Normalisierung je Titel (Lautheit, True Peak) erscheint im Kodi-Log.
- Hinweis: PulseAudio merkt sich auch Soloists Lautstärke. Kodi startet deshalb mit dem zuletzt in Spotify eingestellten Wert.

## 0.3.87 – 25. November 2026

- Korrektur zu 0.3.86: Der App-Regler sprang nach jeder Änderung auf 100 zurück, weil Soloist die vom Add-on auf 100 % gesetzte Stream-Lautstärke übernahm. Jetzt bleibt Soloists Lautstärke unangetastet; der virtuelle Ausgang mischt in 32-Bit-Gleitkomma, und der Übertragungsweg gleicht Soloists Absenkung vor der Wandlung auf 16 Bit genau aus. Kodis Lautstärke folgt dem App-Regler.

## 0.3.86 – 25. November 2026

- **Abtastrate:** Der Audioweg läuft jetzt mit 44,1 kHz wie die Musik bei Spotify. Vorher rechnete PulseAudio jeden Titel auf 48 kHz um. Mit Kodis Ausgabe „Beste Übereinstimmung“ geht der Ton in 44,1 kHz an Verstärker oder Fernseher.
- **Lautstärke:** Der Regler in der Spotify-App stellt jetzt Kodis Lautstärke ein; Soloist selbst spielt immer mit voller Lautstärke. Vorher senkte Soloist den Ton digital ab, bevor er auf 16 Bit übertragen wurde (bei 40 % etwa −23 dB), das kostete Auflösung. Änderungen in Kodi erscheinen am App-Regler. Endet die Spotify-Wiedergabe auf diesem Gerät, stellt das Add-on Kodis vorherige Lautstärke wieder her. Abschaltbar in den Einstellungen.

## 0.3.85 – 24. November 2026

- Add-on-Beschreibung nennt die Voraussetzungen als kurze Liste; getestet auf CoreELEC 22 und LibreELEC 13.

## 0.3.84 – 24. November 2026

- Fehlt `libatomic` bei einem schon installierten Soloist, lädt das Add-on die Bibliothek beim Start nach.

## 0.3.83 – 24. November 2026

- **LibreELEC 64 Bit** (z. B. Odroid C2, Raspberry Pi 4/5, x86-PCs): Fehlt die Systembibliothek `libatomic`, lädt das Add-on sie aus dem offiziellen Debian-Paket (feste Prüfsumme) und nutzt sie nur für Soloist. Getestet auf LibreELEC 13 (Odroid C2).

## 0.3.82 – 24. November 2026

- PulseAudio wird vor Download und Start geprüft. Fehlt es, läuft es nicht oder gibt es kein Ausgabegerät, erscheint eine klare Meldung statt eines Downloads mit späterem Fehler.

## 0.3.81 – 24. November 2026

- Nach Download und Start erscheint ein Bestätigungsfenster mit dem Gerätenamen, der in der Spotify-App zu wählen ist.

## 0.3.80 – 24. November 2026

- Fortschrittsfenster beim Herunterladen von Soloist (Prozent, MB, danach Prüfung).

## 0.3.79 – 23. November 2026

- Soloist wird automatisch aktuell gehalten. Spotify begrenzt jede Version auf 90 Tage. Das Add-on lädt ab 30 Tage vor Ablauf im Hintergrund nach und startet Soloist neu, sobald nichts über Kodi läuft. Eine abgelaufene Version wird sofort ersetzt.

## 0.3.78 – 23. November 2026

- Das passende Soloist-Paket wird je System geladen: ARM 64 Bit, ARM 32 Bit oder x86-64. Entscheidend sind die Programme des Systems, nicht der Kernel.
- Klare Meldungen für nicht unterstützte Systeme und fehlende Bibliotheken.

## 0.3.72 – 0.3.77 – 23. November 2026

- Die geöffnete Playlist aktualisiert sich selbst: bei Titelwechsel, beim Wechsel zu einem anderen Spotify-Gerät (Liste wird geleert) und beim Zurückwechseln (Liste wird gefüllt).
- Fehlende Einträge werden in einem Durchgang eingefügt, das Fenster lädt nur einmal neu; kein mehrfaches Flackern der Cover.

## 0.3.63 – 0.3.71 – 23. November 2026

- Playlist zeigt den vorherigen, den aktuellen und bis zu 10 kommende Titel.
- Titel in der Playlist auswählen springt dorthin, auch bei gestopptem Kodi; übersprungene Titel verschwinden wie in Spotify.
- „Zurück“ in Kodi geht immer zum vorherigen Titel.
- Einträge zeigen Interpret und Titel getrennt (`ListItem.Artist`, `ListItem.Title`), ohne Flackern.
- Menü verschlankt, Texte überarbeitet.

## 0.3.61 – 0.3.62 – 22. November 2026

- Songzeit für Skins: `Window(Home).Property(Soloist.Time/Duration/Remaining/Progress/…)`, siehe README.
- Neuer Name „Soloist for Spotify“.

## Frühere Versionen

Aufbau von Soloist-Start, Audioweg (PulseAudio → RTP → Kodi), Metadaten, Cover und Steuerung. Einzelheiten in `docs/projekt/ETAPPENSTATUS.md`.
