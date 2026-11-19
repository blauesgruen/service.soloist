# Vergleich mit willheisenberg/kodi-soloist

Stand: 19. November 2026. Referenz: Commit `8d292e953486b3e2971a95a31c5018f10cbc0cf8`, über GitHub-MCP gelesen. Analyse von Quellcode, kein Laufzeittest auf LibreELEC oder CoreELEC.

## Audiotechnik

Die Referenz startet Soloist in Docker und verbindet es mit dem PulseAudio-Socket des Hosts. `PULSE_SINK=soloist` routet Soloist in einen virtuellen Null-Sink. `module-rtp-send` überträgt dessen Monitor als 48-kHz-/16-Bit-Stereo-L16 über Loopback-UDP direkt an Kodi. Kodi öffnet eine lokale `soloist.sdp`, die Payloadtyp 127 und L16/48000/2 beschreibt. Es gibt keinen Python-HTTP-Server und keinen WAV-Dauerstream. Docker isoliert den Prozess; es löst keine Titelzeit-Synchronisierung und ist für unser Projekt ausgeschlossen.

Quelle: [pulseaudio.py](https://github.com/willheisenberg/kodi-soloist/blob/8d292e953486b3e2971a95a31c5018f10cbc0cf8/service.soloist/resources/lib/pulseaudio.py), [container.py](https://github.com/willheisenberg/kodi-soloist/blob/8d292e953486b3e2971a95a31c5018f10cbc0cf8/service.soloist/resources/lib/container.py).

## Steuerung, Metadaten und Grenzen

Der Python-Service empfängt WebSocket-Ereignisse und aktualisiert den MusicInfoTag. Titel, Interpret, Album und Dauer werden gesetzt, Cover als thumb/fanart. Kodi-Pause/Fortsetzen nutzt JSON-RPC Player.PlayPause mit explizitem play-Bool statt eines doppelten pause()-Toggles. Rückkopplungen werden zeitlich unterdrückt. Der Dispatcher ignoriert position_sync; Playercode implementiert keine Übertragung der Spotify-Position auf Kodis Uhr und keine Kodi-Seekcallback-Weitergabe. Eine gesetzte Titeldauer beweist daher keine korrekte Fortschritts-/Seekanzeige. Spotify-Lautstärke skaliert Soloist; Kodi-Lautstärke bleibt unverändert. Eine Garantie geringer hörbarer Verzögerung lässt sich aus diesem Code nicht ableiten.

Quelle: [player.py](https://github.com/willheisenberg/kodi-soloist/blob/8d292e953486b3e2971a95a31c5018f10cbc0cf8/service.soloist/resources/lib/player.py), [service.py](https://github.com/willheisenberg/kodi-soloist/blob/8d292e953486b3e2971a95a31c5018f10cbc0cf8/service.soloist/resources/lib/service.py).

## Konkrete Unterschiede zu unserem früheren RTP-Weg

- Die Referenz setzt module-rtp-send inhibit_auto_suspend=always. Unsere ZIPs 0.3.22/0.3.23 und der aktuelle RTP-Empfängerpfad setzen dies nicht. Die Referenz suspendiert den eigenen Sink bei idle explizit und hält ihn während Pause aktiv. Der Unterschied ist belegbar; eine Ursache der damaligen Kodi-Stalls ist damit nicht bewiesen.
- Die Referenz prüft alle fünf Sekunden sowie beim Übergang zu playing, ob Soloist-Sinkinputs und der RTP-Sourceoutput noch auf die vorgesehenen Ressourcen geroutet sind, und versucht sie zurückzusetzen. Eine tatsächliche Wirksamkeit dieser Prüfung am Zielgerät wurde hier nicht bestätigt.
- SAP-Ankündigungen auf UDP 9875 werden durch einen eigenen Listener aufgenommen. Das verhindert lokale ICMP-Port-unreachable-Antworten; ein kausaler Zusammenhang mit unseren früheren Stalls ist nicht nachgewiesen.
- Die Referenz warnt ausdrücklich vor inputstream.ffmpeg am SDP-ListItem, weil dessen Protokoll-Whitelist RTP ablehnen kann. Unsere damaligen Musik-ListItems enthielten diesen Inputstream-Zwang ebenfalls nicht; dies ist kein neu gefundener Unterschied, der den ursprünglichen Fehler erklärt.
- Laut Referenz-README wurde LibreELEC 12/Kodi 21 auf Raspberry Pi 5 geprüft. Unser Ziel ist CoreELEC 22/Kodi 22 RC1 auf Odroid N2+. Gleiches SDP-Format beweist keine Gleichheit von FFmpeg-, PulseAudio- oder Playerverhalten.

Unsere 0.3.22-Wiedergabe stallte bereits ohne Diagnose-Relay; 0.3.23 zeigte nach einem Stall wieder regelmäßigen RTP-Relayfluss bei stehender Kodi-Uhr. Deshalb direkte RTP-Wiedergabe nicht als fertigen Fix zurückbringen. Zuerst die konkreten Suspend-/Routing-/Demux-Unterschiede gegen diesen Befund bewerten. Kein Docker, kein Transportwechsel und keine neue ZIP aus diesem Vergleich.

## Cover und Zeiten in unserer Integration

Der Nutzer bestätigt mit 0.3.39 korrekten Ton. Das Titelcover ist beim Laden kurz korrekt, danach greift die Radio-Anzeige ein. Die Ursache bleibt als Soloist-Integrationsproblem offen: unser HTTP-WAV-Eingang fällt in die Internetstream-Klassifikation. Im eigenen Builder sind Spotify thumb/icon weiterhin gesetzt; MIME und contentLookup verändern diese Art-Zuweisung nicht. Es ist kein dokumentierter Python-ListItem-Schalter belegt, der die echte HTTP-Quelle aus dieser Klassifikation entfernt. Ein periodisches Überschreiben fremder RadioMonitor-Properties wäre keine belastbare Lösung. ASM/Metis werden nicht geändert.

Die SDP-Referenz verwendet eine lokale Eingabedatei und vermeidet damit unsere HTTP-Integration. Ob dies auf CoreELEC zugleich Cover und Latenz verbessert, erfordert einen tragfähigen, zuvor stabilisierten Audioweg; es ist noch kein Zielnachweis. Die native Kodi-Uhr bleibt auch mit SDP eine gesonderte Grenze: ohne Positions-/Seekintegration zählt sie weiterhin den Stream. Unser WAV-Dauerstream hat keine Titelgrenzen, Gesamtdauer und Suchposition. Die Nutzerbeobachtung von ca. sechs Sekunden hörbarer Seek-/Lautstärkelatenz ist bestätigt; ihre genaue Verteilung zwischen PulseAudio, Decoder und Kodi-Puffern ist offen.

Keine Tests ausgeführt. Fremder Quellcode wurde nur gelesen und nicht übernommen.
