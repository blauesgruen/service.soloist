# Soloist for Spotify

Kodi-Add-on `service.soloist.native`. Macht Kodi zu einem Spotify-Connect-Gerät: In der Spotify-App „Kodi Soloist“ als Wiedergabegerät wählen, die Musik läuft über Kodi – mit Titel, Interpret, Album, Cover und Künstlerbild.

Technisch betreibt das Add-on Spotifys offizielles Programm **Soloist** und reicht dessen Ton an Kodis Player weiter.

> **Status:** Entwicklungsstand, keine Supportfreigabe. Getestet auf **CoreELEC 22 (Odroid N2+)** und **LibreELEC 13 (Odroid C2, 64 Bit)**, jeweils mit Kodi 22. Andere Linux-Systeme sind möglich, aber ungetestet. Windows und Android werden nicht unterstützt – dort gibt es die offizielle Spotify-App.

## Inhalt

- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Einrichtung](#einrichtung)
- [Bedienung](#bedienung)
- [Bekannte Grenzen](#bekannte-grenzen)
- [Für Skinner: Einbau in den eigenen Skin](#für-skinner-einbau-in-den-eigenen-skin)
- [Fehlersuche](#fehlersuche)
- [Datenschutz](#datenschutz)
- [Entwicklung](#entwicklung)
- [Lizenz](#lizenz)

## Voraussetzungen

- Linux mit **Kodi 22**. Getestet: CoreELEC 22 (Odroid N2+), LibreELEC 13 (Odroid C2, 64 Bit).
- Andere Linux-Systeme mit Kodi 22 sind möglich, aber ungetestet. Das Add-on lädt automatisch das passende Soloist-Paket (ARM 64 Bit, ARM 32 Bit oder x86-64). Das System braucht glibc ab 2.38, die Bibliothek `libatomic` und PulseAudio. LibreELEC liefert `libatomic` auf 64-Bit-Geräten (Raspberry Pi 4/5, Odroid C2, x86-PCs) nicht mit; das Add-on lädt die Bibliothek dann selbst aus dem offiziellen Debian-Paket (feste Prüfsumme) und nutzt sie nur für Soloist. Details: [docs/Plan_Weitere_Plattformen.md](docs/Plan_Weitere_Plattformen.md).
- Das Kodi-Add-on **inputstream.ffmpegdirect** (wird bei der Installation als Abhängigkeit geholt).
- Ein **Soloist-API-Schlüssel** von Spotify: <https://developer.spotify.com/dashboard/soloist>. Zum Erstellen ist ein Spotify-Premium-Konto nötig.

## Installation

1. In Kodi das **BG-Repository** installieren (`repository.bg`).
2. *Add-ons → Aus Repository installieren → BG-Repository* und dort **Soloist for Spotify** installieren.
3. Updates kommen automatisch über das Repository.

**Soloist selbst** (das Spotify-Programm) läuft laut Spotify je Version nur 90 Tage. Das Add-on lädt die aktuelle Version automatisch: ab 30 Tage vor Ablauf im Hintergrund, mit Neustart von Soloist, sobald gerade nichts über Kodi läuft; ist eine Version schon abgelaufen, sofort beim Start.

**Updates sicher installieren:** Vor einem Update den Soloist-Dienst stoppen (Add-on-Dialog → *Deaktivieren* oder Menüpunkt *Kodi-Add-on-Update vorbereiten*), dann aktualisieren und den Dienst wieder starten. In Kodis Einstellungen empfiehlt sich *Updates: Benachrichtigen, aber nicht installieren*.

## Einrichtung

Das Add-on-Menü öffnen (*Add-ons → Soloist for Spotify* oder Einstellungen → *Soloist-Menü öffnen*) und **Soloist starten / einrichten** wählen:

1. API-Schlüssel eingeben (wird im Add-on-Profil mit Dateirechten nur für Kodi gespeichert, nie protokolliert).
2. Gerätenamen festlegen, unter dem Kodi in Spotify erscheint (Standard: „Kodi Soloist“).
3. Beim ersten Start fragt das Add-on, ob es das offizielle Soloist-Programm direkt von Spotify laden darf. Es prüft vorher, ob PulseAudio nutzbar ist, wählt das passende Paket für das System und zeigt den Download mit Fortschrittsfenster. Fehlt die Bibliothek `libatomic`, lädt es sie mit.
4. Ein Fenster bestätigt, dass Soloist läuft, und nennt das Gerät, das in der Spotify-App zu wählen ist.

Danach startet Soloist bei jedem Kodi-Start automatisch.

**Menü:** Projektstatus · Soloist starten / einrichten · Soloist beenden · API-Schlüssel ändern · API-Schlüssel löschen · Kodi-Add-on-Update vorbereiten.

**Einstellungen:**

| Einstellung | Wirkung |
|---|---|
| Spotify-Connect-Gerätename | Name des Geräts in der Spotify-App. |
| Meldungen bei Statusänderungen | Kurze Kodi-Hinweise, wenn Soloist startet, die Verbindung verliert oder Kodi einen Songstart nicht übernehmen kann. |
| Cache-Größe für Musik | Höchster Speicherplatz für zwischengespeicherte Titel: 100 MB (Standard, kleiner lässt Soloist nicht zu), 250 MB, 500 MB, 1 GB, 2 GB oder unbegrenzt. Lossless-Titel brauchen je 20–50 MB. Soloist hält die Grenze selbst nicht ein; das Add-on löscht deshalb einmal pro Minute die ältesten Titel (der laufende und der nächste bleiben, kurzzeitig also bis zu einem Titel darüber). |
| fanart.tv-API-Schlüssel | Optional: Künstlerlogos und mehr Künstlerfotos für Skins (`Soloist.ArtistLogo`, `Soloist.ArtistImage`). Ohne Schlüssel kommen Fotos aus der Kodi-Bibliothek oder von Wikidata, Logos nur aus der Bibliothek. |
| API-Schlüssel bei Spotify erstellen | Zeigt einen QR-Code und die Adresse der Spotify-Seite, auf der man den Soloist-API-Schlüssel erstellt. Auch im Add-on-Menü und bei der Einrichtung. |
| Cache leeren | Beendet Soloist kurz, löscht die zwischengespeicherten Titel und startet Soloist wieder. Auch im Add-on-Menü. |
| Soloist-Audiodiagnose | Ausführliches Protokoll für die Fehlersuche. Standardmäßig aus; dann schreibt das Add-on nur Warnungen und Fehler ins Kodi-Log. |

## Bedienung

**Am besten über die Spotify-App.** Titel wählen, Pause, Spulen, Lautstärke und Warteschlange funktionieren dort ohne Einschränkung.

**Lautstärke:** Der Spotify-Regler für das Kodi-Gerät steht nach jedem Start von Soloist auf 100 %; die hörbare Lautstärke regelt Kodi. Wer den Regler in der App verschiebt, macht Soloists Signal leiser, bevor es bei Kodi ankommt. Spotifys Lautstärke-Normalisierung lässt sich für Connect-Geräte nicht abschalten.

In Kodi ist die Bedienung möglich, reagiert aber langsamer, weil Kodi bei jedem Wechsel den Audiostrom neu öffnet (ca. 1,5–2 s):

| Aktion in Kodi | Verhalten |
|---|---|
| **Weiter** | Nächster Titel. |
| **Zurück** | Immer der vorherige Titel (nicht Neustart des aktuellen). |
| **Playlist** | Zeigt den vorherigen, den aktuellen und bis zu 10 kommende Titel der Spotify-Warteschlange. |
| **Titel in der Playlist wählen** | Springt dorthin; die übersprungenen Titel verschwinden wie in Spotify. Während des Sprungs pausiert Spotify kurz, damit keine Zwischentitel zu hören sind. |
| **Auswahl bei gestopptem Kodi** | Funktioniert, solange Spotify auf diesem Gerät pausiert ist; die Wiedergabe startet dann am gewählten Titel. |
| **Stopp** | Beendet die Kodi-Wiedergabe und pausiert Spotify. |
| **Pause** | Wird von Kodi bei diesem Live-Strom nicht unterstützt – bitte in der Spotify-App pausieren. |

Startet Kodi andere Medien (Film, Radio), pausiert Soloist. Wechselt Spotify auf ein anderes Gerät, stoppt Kodi und entfernt die Soloist-Einträge aus seiner Playlist.

## Bekannte Grenzen

- **Pause in Kodi:** nicht verfügbar (Live-Strom ohne Zwischenspeicher).
- **Kodis Zeitanzeige** (`Player.Time`) zählt über Titelgrenzen weiter. Die richtige Songzeit stellt das Add-on für Skins bereit, siehe unten.
- **Vorheriger Titel:** Spotify kennt nur Titel, die Soloist selbst gespielt hat. Direkt nach dem Start oder der Übernahme von einem anderen Gerät gibt es deshalb noch keinen vorherigen Eintrag.
- **Zurückwechseln von einem anderen Gerät:** War derselbe Titel noch in Soloist geladen, beginnt er von vorne. Das ist ein Verhalten von Soloist.
- **Playlist-Länge:** höchstens 10 kommende Titel. Eine vollständige Spotify-Playlist liefert Soloist nicht.

## Für Skinner: Einbau in den eigenen Skin

Das Add-on nutzt Kodis normale Musik-Labels, ein Skin funktioniert also ohne Anpassung. Für eine **richtige Songzeit** und eine **saubere Playlist-Darstellung** lohnen sich die folgenden Ergänzungen.

### Titel, Interpret, Cover

Wie bei jeder Musik:

| Label | Inhalt |
|---|---|
| `MusicPlayer.Title` | Songtitel |
| `MusicPlayer.Artist` | Interpret(en), mehrere durch „ / “ getrennt |
| `MusicPlayer.Album` | Album |
| `MusicPlayer.Year` | Erscheinungsjahr – nur wenn Soloist ein Datum liefert, sonst leer |
| `Player.Art(thumb)` | Cover |
| `Player.Art(fanart)` | Künstlerbild aus Kodis Musikbibliothek (falls vorhanden) |

### Songzeit: `Window(Home).Property(Soloist.*)`

Alle Werte liegen im Home-Fenster:

```
$INFO[Window(Home).Property(Soloist.<Name>)]
```

| Property | Inhalt | Beispiel | Leer, wenn … |
|---|---|---|---|
| `Soloist.Active` | `true`, solange Soloist die aktive Kodi-Quelle ist | `true` | Soloist nicht spielt |
| `Soloist.Status` | Wiedergabestatus | `playing`, `paused`, `buffering` | `Active` leer |
| `Soloist.Time` | Position im Song (Format wie `Player.Time`) | `01:05`, `1:01:40` | noch keine Positionsmeldung |
| `Soloist.Elapsed` | wie `Soloist.Time` | `01:05` | wie `Time` |
| `Soloist.TimeSeconds` | Position in Sekunden | `65` | wie `Time` |
| `Soloist.Duration` | Songdauer | `03:20` | Spotify liefert keine Dauer |
| `Soloist.DurationSeconds` | Songdauer in Sekunden | `200` | wie `Duration` |
| `Soloist.Remaining` | Restzeit | `02:15` | Position oder Dauer fehlt |
| `Soloist.RemainingSeconds` | Restzeit in Sekunden | `135` | wie `Remaining` |
| `Soloist.Progress` | Fortschritt in Prozent, 0–100 | `32` | Position oder Dauer fehlt |

Groß-/Kleinschreibung spielt keine Rolle (`soloist.elapsed` funktioniert ebenso). Die Werte laufen mit, stehen bei Pause, stimmen nach Spulen in der App und werden bei Stopp oder fremden Medien gelöscht. Nach einem Titelwechsel sind `Time`, `Remaining` und `Progress` kurz leer, bis die erste Position des neuen Titels eintrifft.

**Soloist-Zeit statt Kodi-Zeit anzeigen:**

```xml
<!-- Soloist-Zeit -->
<control type="label">
    <label>$INFO[Window(Home).Property(Soloist.Time)]$INFO[Window(Home).Property(Soloist.Duration), / ]</label>
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.Active))</visible>
</control>

<!-- vorhandene Kodi-Zeitanzeige nur ohne Soloist -->
<visible>String.IsEmpty(Window(Home).Property(Soloist.Active))</visible>
```

Restzeit: `$INFO[Window(Home).Property(Soloist.Remaining),-]`

**Fortschrittsbalken:** Ein Kodi-`progress`-Control kann eine Window-Property nicht als Zahl lesen und bleibt leer. Stattdessen einen Balken aus Segmenten bauen, die über `Integer.IsGreater` erscheinen (hier 20 Segmente à 5 %):

```xml
<control type="group">
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.Progress))</visible>
    <control type="image">                                  <!-- Hintergrund -->
        <width>400</width><height>6</height>
        <texture colordiffuse="33FFFFFF">white.png</texture>
    </control>
    <control type="image">                                  <!-- Segment 1: > 0 % -->
        <left>0</left><width>20</width><height>6</height>
        <texture>white.png</texture>
        <visible>Integer.IsGreater(Window(Home).Property(Soloist.Progress),0)</visible>
    </control>
    <control type="image">                                  <!-- Segment 2: > 5 % -->
        <left>20</left><width>20</width><height>6</height>
        <texture>white.png</texture>
        <visible>Integer.IsGreater(Window(Home).Property(Soloist.Progress),5)</visible>
    </control>
    <!-- Segment n: left = (n-1)*20, Schwelle = (n-1)*5 -->
</control>
```

Hintergründe (warum `Player.Time` nicht passt, Quellcodebelege) stehen in [docs/Skin_Zeitanzeige.md](docs/Skin_Zeitanzeige.md).

### Quellqualität: `Soloist.Quality` und Co.

Kodis eigene Werte (`MusicPlayer.Codec`, `…BitsPerSample`, `…BitRate`) zeigen bei Soloist nur das Transportformat zwischen Add-on und Kodi (seit 0.3.91 immer PCM 24 Bit / 44,1 kHz). Was Spotify tatsächlich liefert, stellt das Add-on als eigene Properties bereit, solange Soloist spielt:

| Property | Beispiel | Hinweis |
|---|---|---|
| `Soloist.Quality` | `FLAC · 24 Bit · 44,1 kHz` | fertige Zeile; bei verlustbehaftet z. B. `Ogg Vorbis · 320 kbit/s · 44,1 kHz` |
| `Soloist.Codec` | `FLAC`, `Ogg Vorbis` | |
| `Soloist.BitDepth` | `24`, `16` | nur bei Lossless; aus Spotifys Qualitätsstufe abgeleitet |
| `Soloist.SampleRate` | `44,1 kHz` | |
| `Soloist.Bitrate` | `1498 kbit/s` | gemessener Durchschnitt der Datei, sonst Nennwert |
| `Soloist.Lossless` | `true` | leer bei verlustbehaftet |
| `Soloist.OutputBitDepth` | `24` | was bei Kodi ankommt (16 beim Rückfallweg ohne `parec`) |

Wird weniger Bittiefe wiedergegeben als geliefert, steht das in `Soloist.Quality` dabei, z. B. `(16 Bit wiedergegeben)`. Die Angaben wechseln mit dem Titel; bis Soloist die Daten eines neuen Titels meldet, bleibt kurz der vorherige Wert stehen.

```xml
<control type="label">
    <label>$INFO[Window(Home).Property(Soloist.Quality)]</label>
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.Quality))</visible>
</control>
<!-- Kodis eigene Codec-Anzeige nur ohne Soloist -->
<visible>String.IsEmpty(Window(Home).Property(Soloist.Active))</visible>
```

### Künstlerlogo und -foto: `Soloist.ArtistLogo`, `Soloist.ArtistImage`

Zum ersten Künstler des laufenden Titels stellt das Add-on Foto und Logo bereit. Soloist selbst liefert zum Künstler nur den Namen; die Bilder kommen aus diesen Quellen, in dieser Reihenfolge:

| Property | Quellen (die erste mit Treffer gilt) | ohne fanart.tv-Schlüssel |
|---|---|---|
| `Soloist.ArtistImage` | 1. Kodi-Musikbibliothek (`thumb`) · 2. fanart.tv `artistthumb` · 3. Wikidata/Wikimedia Commons (640 px) | Bibliothek oder Wikidata |
| `Soloist.ArtistLogo` | 1. Kodi-Musikbibliothek (`clearlogo`) · 2. fanart.tv `hdmusiclogo`, sonst `musiclogo` | nur Bibliothek |

Die Künstler-ID kommt von MusicBrainz; alle Abfragen laufen im Hintergrund und werden zwischengespeichert. Eine bessere Quelle wird abgewartet, statt ein schon gezeigtes Bild später auszutauschen.

- Bei einem Künstlerwechsel werden beide sofort für den neuen Künstler gesetzt oder geleert; ein Bild des vorigen Künstlers bleibt nie stehen. Ergebnisse dürfen kurz nachkommen.
- Bleibt der Künstler gleich, ändert sich nichts (kein Flackern).
- Kein Platzhalter, kein Albumcover als Ersatz.

```xml
<control type="image">
    <texture background="true">$INFO[Window(Home).Property(Soloist.ArtistLogo)]</texture>
    <aspectratio>keep</aspectratio>
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.ArtistLogo))</visible>
</control>
```

### Mehrere Künstlerfotos: `Soloist.ArtistImage1` … `10`

Zusätzlich zum Einzelbild `Soloist.ArtistImage` gibt es bis zu zehn Fotos des ersten Künstlers, in dieser Reihenfolge: Kodi-Bibliothek, fanart.tv `artistthumb` (mit Schlüssel, nach Likes), Wikidata; doppelte Bilder entfallen.

| Property | Inhalt |
|---|---|
| `Soloist.ArtistImage1` … `Soloist.ArtistImage10` | Foto-URLs bzw. Bibliothekspfade |
| `Soloist.ArtistImageCount` | Anzahl der Fotos (leer ohne Fotos) |
| `Soloist.ArtistImagesRev` | Kennung der aktuellen Liste; ändert sich mit jeder neuen Liste |

Als Kodi-Liste: `plugin://service.soloist.native/?action=artistimages` liefert die aktuellen Fotos als Einträge (Art `thumb`, `icon`, `poster`, `fanart`; Property `index`). Hängt die Skin `&rev=$INFO[Window(Home).Property(Soloist.ArtistImagesRev)]` an, lädt Kodi die Liste bei jedem Künstlerwechsel neu. Gleicher Künstler: die Liste wächst nur, wenn Fotos nachkommen; neuer Künstler oder Stopp: neu bzw. leer.

### CD-Art: `Soloist.AlbumDiscArt`

Ein Soloist-Titel ist für Kodi ein Stream ohne Bibliotheks-ID; Kodi lädt deshalb keine Album-Bilder wie `album.discart` selbst nach. Das Add-on stellt die CD-Art des laufenden Albums deshalb als eigene Property bereit:

| Property | Quellen (die erste mit Treffer gilt) | ohne fanart.tv-Schlüssel |
|---|---|---|
| `Soloist.AlbumDiscArt` | 1. Kodi-Musikbibliothek (`discart` des Albums) · 2. fanart.tv `cdart` | nur Bibliothek |

- Das Album wird über Künstler und Albumname in der Bibliothek gesucht. Zusätze wie „(Remastered)“, „- Deluxe Edition“, „: Extended“ oder „(2019 Mix)“ werden beim Vergleich ignoriert, ebenso Satzzeichen, Apostrophe und „&“/„and“; nur ein eindeutiger Treffer zählt.
- fanart.tv ordnet CD-Art der MusicBrainz-ID des Albums (Release Group) zu. Die fanart.tv-Antwort zum Künstler sagt, für welche Alben es CD-Art gibt; deren Titel holt das Add-on einmal pro Künstler von MusicBrainz und vergleicht den Spotify-Albumnamen nur mit diesen Kandidaten (genauer Treffer, sonst „Titel + Zusatz“ wie „Deadringer“/„Deadringer: Deluxe“, nur wenn eindeutig).
- Albumwechsel setzt oder leert sofort, gleiches Album ändert nichts, Stopp leert.

```xml
<control type="image">
    <texture background="true">$INFO[Window(Home).Property(Soloist.AlbumDiscArt)]</texture>
    <aspectratio>keep</aspectratio>
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.AlbumDiscArt))</visible>
</control>
```

### Bandinfos: `Soloist.ArtistBio` und Co.

Soloist liefert zum Künstler nur den Namen, und Kodis eigene Felder (`MusicPlayer.Property(Artist_Description)` usw.) bleiben bei einem Stream leer. Das Add-on stellt deshalb zum ersten Künstler des laufenden Titels eigene Properties bereit:

| Property | Inhalt | Quellen (die erste mit Treffer gilt) |
|---|---|---|
| `Soloist.ArtistBio` | Biografie als Fließtext | 1. Kodi-Musikbibliothek (`description`) · 2. Wikipedia-Einleitung in Kodis Sprache, sonst Englisch |
| `Soloist.ArtistBioSource` | `Kodi-Bibliothek` oder `Wikipedia` | – |
| `Soloist.ArtistGenre` | Genre(s), z. B. `Grunge / Alternative Rock` | Kodi-Musikbibliothek |
| `Soloist.ArtistFormed` | Jahr der Gründung bzw. Geburt | 1. Kodi-Musikbibliothek · 2. MusicBrainz |
| `Soloist.ArtistOrigin` | Herkunft, z. B. `Aberdeen` | MusicBrainz |

- Keine Schlüssel nötig. Wikipedia wird über die MusicBrainz-ID und Wikidata gefunden; Ergebnisse werden 30 Tage zwischengespeichert.
- Gleiche Regeln wie bei den Bildern: Künstlerwechsel setzt oder leert sofort, gleicher Künstler ändert nichts, Stopp leert.
- **Lizenz:** Wikipedia-Texte stehen unter CC BY-SA. Zeigt die Skin den Text, muss sie bei `Soloist.ArtistBioSource` = `Wikipedia` die Quelle nennen, z. B. „Quelle: Wikipedia“.

```xml
<control type="textbox">
    <label>$INFO[Window(Home).Property(Soloist.ArtistBio)]</label>
    <autoscroll delay="8000" time="3000" repeat="10000">true</autoscroll>
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.ArtistBio))</visible>
</control>
<control type="label">
    <label>Quelle: $INFO[Window(Home).Property(Soloist.ArtistBioSource)]</label>
    <visible>String.IsEqual(Window(Home).Property(Soloist.ArtistBioSource),Wikipedia)</visible>
</control>
```

### Playlist (Fenster `musicplaylist`, ID 10500)

Die Soloist-Titel stehen in Kodis normaler Musik-Playlist und lassen sich mit `ActivateWindow(musicplaylist)` öffnen. Jeder Eintrag trägt vollständige Musik-Infos:

| Label | Inhalt |
|---|---|
| `ListItem.Title` | Songtitel |
| `ListItem.Artist` | Interpret(en) |
| `ListItem.Album` | Album |
| `ListItem.Art(thumb)` | Cover |
| `ListItem.Label` | „Interpret – Titel“ (Kodis Standardformat) |

Für eine eindeutige zweizeilige Darstellung `ListItem.Title` und `ListItem.Artist` statt `ListItem.Label`/`Label2` verwenden; `ListItem.Label` als Rückfall für Einträge ohne Musik-Infos behalten:

```xml
<label>$INFO[ListItem.Title]</label>
<label2>$INFO[ListItem.Artist]</label2>
```

Das Add-on aktualisiert die Einträge bei Titelwechseln und lädt ein geöffnetes Playlist-Fenster dabei selbst neu. Ein eigener Playlist-Container im Skin (`<content>playlistmusic://</content>`) außerhalb dieses Fensters ist damit nicht geprüft – das Standardfenster ist der getestete Weg.

## Fehlersuche

- **Projektstatus** im Add-on-Menü zeigt, ob Soloist läuft und die Steuerverbindung steht.
- **„PulseAudio fehlt / läuft nicht / hat kein Ausgabegerät“:** Soloist braucht PulseAudio (oder PipeWire mit PulseAudio-Unterstützung). Auf CoreELEC und LibreELEC ist es immer vorhanden; auf anderen Systemen nachinstallieren bzw. starten.
- **„Spotify bietet Soloist für dieses System nicht an“:** Es gibt Soloist nur für Linux auf ARM 64 Bit, ARM 32 Bit und x86-64.
- **„libatomic fehlt und konnte nicht geladen werden“:** Internetverbindung prüfen und Soloist erneut starten; das Add-on lädt die Bibliothek dann nach.
- **Soloist neu laden:** Den Ordner `soloist/bin` im Add-on-Datenordner (`userdata/addon_data/service.soloist.native/`) löschen und *Soloist starten / einrichten* wählen.
- **Kein Ton / Kodi startet nicht:** In Spotify das Gerät „Kodi Soloist“ erneut wählen. Läuft in Kodi gerade Radio oder ein Film, übernimmt Soloist nicht automatisch – erst stoppen.
- **Für Fehlerberichte:** *Soloist-Audiodiagnose* einschalten, Soloist neu starten, Fehler nachstellen und das Kodi-Log (`/storage/.kodi/temp/kodi.log`) beilegen. Einträge beginnen mit `[service.soloist.native]`.

## Datenschutz

- Der API-Schlüssel liegt nur im Add-on-Profil auf dem Gerät (Dateirechte 0600) und erscheint nie im Log. Soloist bekommt ihn einmalig über `setup-api-key` und speichert ihn selbst; er steht nicht in der Prozessliste.
- Das Soloist-Programm wird zur Laufzeit direkt von Spotify geladen und nicht mit dem Add-on verteilt.
- Für Künstler-IDs fragt das Add-on MusicBrainz an (höchstens eine Anfrage pro Sekunde, Ergebnisse werden zwischengespeichert). Für Künstlerfotos fragt es Wikidata und Wikimedia Commons, mit fanart.tv-Schlüssel auch fanart.tv (jeweils nur mit der MusicBrainz-ID); für die CD-Art mit fanart.tv-Schlüssel zusätzlich MusicBrainz nach der Album-ID (Künstler-ID und Albumname). Für Bandinfos fragt es MusicBrainz, Wikidata und Wikipedia (nur mit der MusicBrainz-ID bzw. dem Artikeltitel). Es gibt keine Telemetrie.

## Entwicklung

| Pfad | Inhalt |
|---|---|
| `service.soloist.native/` | Das Kodi-Add-on |
| `tests/` | Unit- und Strukturtests mit Kodi-Stubs (`cd tests && python3 -m unittest discover -p 'test_*.py'`) |
| `CHANGELOG.md` | Änderungen je Version für Nutzer |
| `docs/` | Technische Analysen, Skin-Doku, Plattform-Plan, Release-Ablauf |
| `docs/projekt/` | Projektauftrag (`ziel.md`), Etappen (`Etappenplan.md`), Regeln (`CODING_RULES.md`), Erstanalyse und laufender Arbeitsstand (`ETAPPENSTATUS.md`) |
| `build/` | Lokale ZIP-Pakete (nicht versioniert) |

- Veröffentlicht wird im [BG-Repository](https://github.com/blauesgruen/BG-Repository) (Piers-Feed). Ablauf und Versionsliste: [docs/BG-Repository-Release.md](docs/BG-Repository-Release.md).
- Änderungen je Version: [CHANGELOG.md](CHANGELOG.md); technische Einzelheiten in [docs/projekt/ETAPPENSTATUS.md](docs/projekt/ETAPPENSTATUS.md) und `docs/BG-Repository-Release.md`.
- Commits und Pushes nur auf ausdrückliche Anweisung des Projektverantwortlichen.

## Lizenz

Projektquellcode: **GPL-2.0-only** (siehe `LICENSE`). Das Spotify-Soloist-Programm und Spotify-Marken sind davon nicht erfasst.
