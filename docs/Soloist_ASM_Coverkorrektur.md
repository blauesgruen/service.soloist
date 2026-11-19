# Soloist-Cover: Integrationsbefund und frühere Monitor-Übergabe

Stand: 18. November 2026. Nutzerentscheidung: ausschließlich Soloist ändern. Monitor-/Skinänderungen werden nicht umgesetzt oder veröffentlicht. Der folgende Entwurf bleibt eine dokumentierte Übergabe.

Aktuelle Nutzerentscheidung vom 19. November 2026: Die Ursache soll im Soloist-Integrationsweg behoben werden. Der unten beschriebene Monitor-Patch ist nur eine historische Übergabe, keine freigegebene oder abschließende Lösung. Soloists HTTP-WAV-Ausgabe aktiviert einen Radio-Anzeigepfad; die Transportentscheidung des Soloist-Add-ons gehört daher zur Ursachenanalyse.

Der sichtbare Überschreibungsablauf ist:

1. `service.audio.stream.monitor/service.py`, `_is_monitorable_audio_source`: Jeder HTTP-/HTTPS-Stream wird übernommen, einschließlich Soloists Loopback-WAV.
2. Derselbe Monitor bevorzugt im Logo-Pfad `ListItem.Icon`. Beim Start aus dem Add-on-Browser enthält dies das Soloist-Add-on-Icon, nicht das laufende Titelcover.
3. Metis `xml/Inc_Player.xml`, Ausdruck `RadioLogo`, bevorzugt das nichtleere `RadioMonitor.Logo` vor `Player.Art(thumb)`.

Die Kodi-Logs bestätigen den erfolgreichen Spotify-Coverdownload und das anschließende Setzen von RadioMonitor.Logo auf das Add-on-Icon. Daraus folgt keine Veränderung des eigentlichen Kodi-Artworks.

## Vorbereitete Änderung

In `blauesgruen/service.audio.stream.monitor`, `service.py`, am Anfang von `_is_monitorable_audio_source` ergänzen. `urlparse` ist dort bereits aus `urllib.parse` importiert:

```python
        try:
            source = urlparse(str(playing_file or '').strip())
            if (
                source.scheme.lower() == 'http'
                and source.hostname == '127.0.0.1'
                and source.port is not None
                and source.path in ('/soloist.wav', '/soloist.pcm')
                and not source.query
                and not source.fragment
            ):
                return False
        except ValueError:
            # Malformed URLs retain the existing classification below.
            pass
```

Die bestehende HTTP-/PVR-Klassifikation folgt unverändert. Die vorhandenen False-Pfade in `onAVStarted` und `check_playing` beenden Radio-Monitoring und löschen Radio-Properties. Damit fällt Metis auf Kodis Titelcover zurück. Keine Skin-XML-Änderung, keine globale Property-Manipulation durch Soloist und kein Ausschluss anderer lokaler Streams.

Vor Veröffentlichung Monitor-Version/Paket und dessen Release-Regeln selbst prüfen. Keine Tests ohne ausdrücklichen Nutzerauftrag ausführen. Abnahme: Radio → Soloist → Radio, Titelwechsel und korrekte Cover-/Logo-Fallbacks; Artist Slideshow separat prüfen.

Quellen:

- https://github.com/blauesgruen/service.audio.stream.monitor/blob/master/service.py
- Metis: `xml/Inc_Player.xml`, `RadioLogo` und `RadioHasLogo`.

Die Änderung betrifft ein anderes Add-on-Repository und wurde vom Nutzer nicht freigegeben. Die Soloist-Kurzlistenkorrektur wird unabhängig paketiert. Der Coverfehler bleibt offen.
