# Soloist-Songzeit im Skin anzeigen

Ab Version 0.3.61 stellt `service.soloist.native` die Songzeit als Window-Properties des Home-Fensters bereit. Ein Skin kann damit Position, Dauer, Restzeit und Fortschritt des aktuellen Spotify-Titels anzeigen. Kodis eigene Anzeige (`Player.Time`, `Player.Duration`, `Player.Progress`) bleibt dafür ungeeignet. Die Begründung steht unten unter „Warum nicht Player.Time?“.

## Labels

Alle Werte liegen im Home-Fenster (ID 10000) und werden so abgefragt:

```
$INFO[Window(Home).Property(Soloist.<Name>)]
```

| Property | Inhalt | Beispiel | Leer, wenn … |
|---|---|---|---|
| `Soloist.Active` | `true`, solange Soloist die aktive Kodi-Quelle ist und spielt, puffert oder pausiert | `true` | Soloist nicht die Kodi-Quelle ist, oder bei Status `idle` |
| `Soloist.Status` | Soloist-Wiedergabestatus | `playing`, `paused`, `buffering` | `Soloist.Active` leer ist |
| `Soloist.Time` | Position im Song, Format wie `Player.Time` | `01:05`, `1:01:40` | noch keine Positionsmeldung vorliegt |
| `Soloist.Elapsed` | gleicher Wert wie `Soloist.Time` (für Skins, die `soloist.elapsed` lesen; Groß-/Kleinschreibung egal) | `01:05` | wie `Soloist.Time` |
| `Soloist.TimeSeconds` | Position in ganzen Sekunden | `65` | wie `Soloist.Time` |
| `Soloist.Duration` | Songdauer | `03:20` | Spotify keine Dauer liefert |
| `Soloist.DurationSeconds` | Songdauer in Sekunden | `200` | wie `Soloist.Duration` |
| `Soloist.Remaining` | Restzeit | `02:15` | Position oder Dauer fehlt |
| `Soloist.RemainingSeconds` | Restzeit in Sekunden | `135` | wie `Soloist.Remaining` |
| `Soloist.Progress` | Fortschritt in ganzen Prozent, 0–100 | `32` | Position oder Dauer fehlt |

Für Titel, Interpret, Album und Cover gibt es keine eigenen Properties. Das Add-on übergibt sie bereits an Kodis normale Labels (`MusicPlayer.Title`, `MusicPlayer.Artist`, `MusicPlayer.Album`, `Player.Art(thumb)`, `Player.Art(fanart)`).

### Zeitformat

- Unter einer Stunde gilt `mm:ss` mit führender Null, zum Beispiel `03:25`, wie bei Kodis `Player.Time`.
- Ab einer Stunde gilt `h:mm:ss`, zum Beispiel `1:01:40`.
- Die Position wird nie größer als die Dauer. Am Songende stehen Fortschritt 100 und Restzeit `00:00`.

## Verhalten

- **Aktualisierung:** Der Dienst rechnet die Position etwa viermal pro Sekunde aus der letzten Soloist-Positionsmeldung und deren Tempo fort. Properties werden nur geschrieben, wenn sich ihr Text ändert, also höchstens einmal pro Sekunde je Wert.
- **Pause:** Soloist meldet Tempo 0, die Zeit bleibt stehen. `Soloist.Status` ist `paused`.
- **Spulen am Handy oder in der App:** Die nächste Soloist-Positionsmeldung setzt die Zeit sofort richtig, ohne Neuöffnen des Kodi-Streams.
- **Titelwechsel:** Soloist verwirft die alte Position bewusst, weil Positionsmeldungen keine Titelkennung tragen. `Soloist.Time`, `Soloist.Remaining` und `Soloist.Progress` sind deshalb kurz leer, bis die erste Positionsmeldung des neuen Titels eintrifft. Wie lange das dauert, ist auf dem Gerät noch nicht gemessen. `Soloist.Duration` zeigt schon die neue Dauer.
- **Andere Kodi-Medien, Stopp, Dienstende:** Alle Properties werden gelöscht. `Soloist.Active` leer heißt: Kodis normale Anzeige verwenden.
- Die Properties werden unabhängig von der Einstellung „Soloist-Audiodiagnose“ gesetzt.

## Einbau im Skin

### Sichtbarkeit

Die Soloist-Anzeige soll nur sichtbar sein, solange Soloist spielt. Kodis normale Zeitanzeige wird in dieser Zeit ausgeblendet:

```xml
<visible>String.IsEqual(Window(Home).Property(Soloist.Active),true)</visible>
```

```xml
<!-- vorhandene Kodi-Zeitanzeige -->
<visible>!String.IsEqual(Window(Home).Property(Soloist.Active),true)</visible>
```

Kürzer, aber gleichwertig: `!String.IsEmpty(Window(Home).Property(Soloist.Active))`.

### Zeitlabel

```xml
<control type="label">
    <label>$INFO[Window(Home).Property(Soloist.Time)]$INFO[Window(Home).Property(Soloist.Duration), / ]</label>
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.Active))</visible>
</control>
```

Mit Restzeit:

```xml
<label>$INFO[Window(Home).Property(Soloist.Remaining),-]</label>
```

### Fortschrittsbalken

**Wichtig:** Ein Kodi-`progress`-Control kann `Window(Home).Property(...)` nicht als `<info>` verwenden. Kodi wertet Window-Properties nur als Text aus (`GetLabel`), nicht als Zahl (`GetInt`). Belegt im Kodi-Quellcode: `xbmc/guilib/guiinfo/GUIControlsGUIInfo.cpp` behandelt `WINDOW_PROPERTY` nur in `GetLabel`. `GUIProgressControl::UpdateInfo` braucht aber `GetInt`. Ein solcher Balken bliebe leer.

Funktionierende Variante: ein Balken aus Segmenten, gesteuert über `Integer.IsGreater`. Kodi vergleicht dabei den Property-Text als Zahl. Beispiel mit 20 Segmenten zu je 5 %:

```xml
<control type="group">
    <visible>!String.IsEmpty(Window(Home).Property(Soloist.Progress))</visible>
    <!-- Hintergrund -->
    <control type="image">
        <width>400</width><height>6</height>
        <texture colordiffuse="33FFFFFF">white.png</texture>
    </control>
    <!-- Segment 1 von 20: sichtbar ab > 0 % -->
    <control type="image">
        <left>0</left><width>20</width><height>6</height>
        <texture>white.png</texture>
        <visible>Integer.IsGreater(Window(Home).Property(Soloist.Progress),0)</visible>
    </control>
    <!-- Segment 2: ab > 5 % -->
    <control type="image">
        <left>20</left><width>20</width><height>6</height>
        <texture>white.png</texture>
        <visible>Integer.IsGreater(Window(Home).Property(Soloist.Progress),5)</visible>
    </control>
    <!-- … Segment n: left = (n-1)*20, Schwelle = (n-1)*5 … -->
</control>
```

Metis erzeugt seine XML über `tools/gen_skin.py`. Die Segmente lassen sich dort in einer Schleife erzeugen. 20 Segmente reichen für eine flüssig wirkende Anzeige, 50 oder 100 sind ebenso möglich.

## Warum nicht Player.Time?

Kurzfassung der Quellcodeprüfung vom 22. November 2026:

- Soloist liefert einen durchgehenden Live-Audiostrom. Kodi öffnet ihn einmal und lässt ihn über alle Titel laufen. Kodis Zeit (`Player.Time`) ist die Wiedergabeuhr seit dem Öffnen. Deshalb zählt sie über Titelgrenzen hinweg weiter, etwa auf `25:21`.
- Springen die Zeitstempel im Stream um mehr als eine Sekunde vor oder zurück, gleicht Kodi das aus und hält die Uhr gleichmäßig (`CVideoPlayer::CheckContinuity`, Korrektur über `m_offset_pts`). Ein Zurücksetzen der Zeitstempel im Audiostrom pro Titel ändert die Anzeige deshalb nicht.
- Die Schnittstelle, über die eine Quelle Kodi eine eigene Anzeigezeit übergeben könnte (`INPUTSTREAM_SUPPORTS_IDISPLAYTIME`), ist in `inputstream.ffmpegdirect` abgeschaltet. `GetTimes` liefert für Live-Streams nichts.
- Kodi selbst neu öffnen zu lassen (ein Stream pro Titel) setzte die Uhr nur bei Titelstart auf 0:00. Nach Spulen, Pause oder einem Einstieg mitten im Song wäre sie falsch, und Titelübergänge bekämen hörbare Lücken.

Die Song-Dauer wird deshalb weiterhin nicht in Kodis `MusicInfoTag` gesetzt. Sonst würde Kodi aus Streamzeit und Songdauer einen falschen `Player.Progress` berechnen.

Quellen: `xbmc/cores/VideoPlayer/VideoPlayer.cpp` (CheckContinuity, UpdatePlayState) und `xbmc/guilib/GUIProgressControl.cpp` im Kodi-Repository; `src/stream/FFmpegStream.cpp` (GetCapabilities, GetTimes) in `xbmc/inputstream.ffmpegdirect`, Branch Piers.

## Für Add-on-Entwickler

- Erzeugt in `service.py` von `soloist_time_properties()`, das ist eine reine Funktion ohne Kodi-Aufrufe. Geschrieben wird von `_publish_time_properties()` in der 0,25-Sekunden-Schleife des Dienstes.
- Datenquelle: `playback["position"]` (`position_ms`, `timestamp_ms`, `speed`) aus Soloists `position_sync`-Ereignissen und `item.decorations.playback.duration_ms` aus dem Titel.
- Tests: `tests/test_time_properties.py`.
