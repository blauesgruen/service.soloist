# Analyse: Audioaussetzer bei Soloist

Stand: 17. November 2026

## Was aktuell belegt ist

Soloist hat einen offenen Upstream-Fehler für PulseAudio: Bei einem natürlichen Titelende kann der nächste Titel in der Spotify-App als laufend erscheinen und seine Position weiterzählen, während kein Ton ausgegeben wird. Der gemeldete Fehler nennt den PulseAudio-Sink als pausiert nach EOS (End of Stream). Ein Skip oder ein neuer Wiedergabestart kann den Ton wiederherstellen. Im Issue wird PipeWire als funktionierende Umgehung genannt. Der Bericht stammt von Soloist 1.3.8.105 auf Linux/AArch64; er beweist nicht, dass jeder beobachtete Aussetzer auf dem CoreELEC-Gerät dieselbe Ursache hat.

Quelle: https://github.com/spotify/soloist/issues/15 (weiterhin offen am 17.11.2026).

## Konsequenz für das Kodi-Addon

Das Add-on kann über die dokumentierte Soloist-WebSocket-Schnittstelle Status, Position und Befehle abfragen. Diese Schnittstelle bestätigt nicht, dass PulseAudio tatsächlich hörbare Samples ausgibt. Ein angenommener `play`-/`pause`-Befehl oder ein fortschreitender Zeitstempel ist daher kein Beleg für Ton.

Die offizielle [WebSocket-API-Beschreibung](https://developer.spotify.com/documentation/soloist/reference/websocket-api) führt `track_changed` als Ereignis mit dem neuen `item` auf. Einen Zeitstempel oder eine PCM-/Audio-Frame-Grenze enthält es nicht. `position_sync` liefert separat einen Position-/Zeitanker; auch dieser ist kein Marker im PCM-Strom. Kodi erhält Metadaten und PulseAudio-Audio über getrennte Wege. Damit kann das Add-on erkennen, dass ein Ereignis oder Audiopfad hängt, aber nicht exakt beweisen, zu welchem Track ein gerade hörbares PCM-Frame gehört.

Das Add-on protokolliert den Unterschied zwischen fortschreitendem Soloist-Status und Null-PCM am Kodi-Eingang. Ein Kodi-Player-Neustart kann diese Störung nicht beseitigen, wenn schon der RTP-Eingang nur Nullen enthält.

## Neue, begrenzte Wiederherstellung in 0.3.28

Der lokale Kandidat versucht einen kontrollierten Suspend/Resume-Zyklus auf genau dem virtuellen PulseAudio-Sink, den das Add-on für Soloist angelegt hat. Er startet weder Soloist neu noch sendet er Skip/Pause/Play und verändert damit nicht absichtlich Track oder Queue. Der Versuch startet bei mindestens 15 Sekunden Null-PCM oder mindestens 10 Sekunden vollständigem RTP-Paketstillstand. In beiden Fällen muss Soloist aktiv sein und seine Position fortschreiten, Kodi muss nachweislich den Soloist-Stream abspielen, zuvor muss Nichtnull-PCM eingetroffen sein und die WebSocket-Verbindung muss stehen. Vor dem Sink-Zyklus prüft der Dienst den add-on-eigenen Sink und einen aktiven, dorthin gerouteten Eingang; Versuche sind mindestens fünf Minuten gedrosselt. Erfolg wird nur nach zwei aufeinanderfolgenden Proben mit frischem Nichtnull-PCM und ohne Nullpaket dazwischen angenommen; nach spätestens 30 Sekunden ohne anhaltenden Eingang zeigt Kodi eine kurze Fehlermeldung.

Die Prüf- und Wiederherstellungsroutine war zuvor irrtümlich nur aktiv, wenn das optionale Detail-Debuglogging eingeschaltet war. 0.3.28 entfernt diese Abhängigkeit. Recovery-Anforderung, Erfolg und Fehlschlag werden knapp und unabhängig vom Debug-Schalter im Kodi-Log festgehalten; ausführliche Audioflussproben bleiben optional.

Diese Maßnahme zielt auf den offenen PulseAudio-Fehler nach Trackwechsel. Sie kann den Sink-Zustand anstoßen, kann aber keine Trackgrenze an die PCM-Daten heften und stellt somit keine exakte Audio-/Metadaten-Synchronisation her.

Das ist eine kontrollierte Wiederherstellungsmaßnahme, aber noch keine bestätigte Reparatur der Soloist-EOS-Störung. Es ist bisher nur gegen den projektinternen PulseAudio-Fake geprüft, nicht auf CoreELEC. Auch ein wieder eintreffendes Nichtnull-PCM beweist nicht akustisch, dass der Ton am HDMI-Ausgang hörbar und identisch zum angezeigten Track ist. Ein reales Gerät muss den Versuch bestätigen.

## Nächster belastbarer Schritt

1. 0.3.28 auf dem Zielgerät installieren und bei einem erneuten Ausfall prüfen, ob Kodi Null-PCM oder RTP-Paketstillstand erkennt, den Sink-Zyklus anfordert, PCM wiederkehrt und der richtige Titel hörbar ist.
2. Die Probe mit einem langen echten stillen Abschnitt eines Titels beobachten. Der aktuelle Schutz beschränkt Fehlauslösungen durchgehend auf kurze Zeit nach Trackwechsel; vollständige akustische Erkennung ist mit den verfügbaren Schnittstellen nicht möglich.
3. Wenn Sink-Resume das bekannte EOS-Problem nicht behebt, bleibt eine dauerhafte Korrektur im Soloist-Audiotreiber oder ein von Soloist unterstützter anderer Renderer erforderlich. Der Upstream-Issue-Bericht ist weiterhin offen.
4. PipeWire ist in dieser Umgebung keine vom Add-on herstellbare Option: Der Benutzer kann CoreELEC nicht ändern. Das Add-on darf PipeWire nicht voraussetzen oder als verfügbare Lösung ausgeben.

## Status / Grenze

Der Upstream-Bericht passt auffällig genau zum Symptom „Status und Zeit laufen weiter, aber kein Ton“. Er ist eine plausible Ursache für Aussetzer nach natürlichem Titelende, aber kein Nachweis, dass alle am Gerät beobachteten Ausfälle dieselbe Ursache haben. Die API liefert Metadaten- und Wiedergabeereignisse, aber keinen Nachweis, welcher Track gerade hörbar aus dem Lautsprecher kommt. 0.3.28 ergänzt eine eng begrenzte PulseAudio-Wiederherstellung für Null-PCM und vollständigen RTP-Paketstillstand und wurde im BG-Piers-Feed veröffentlicht; Stabilität und Metadaten-Audio-Übereinstimmung bleiben bis zur Zielgeräteprüfung offen.

Die vollständige lokale Suite besteht mit 33 Tests. Ein neuer Regressionstest deckt insbesondere ab, dass Audioverlust-Recovery auch bei deaktiviertem Detail-Debuglogging ausgelöst wird. Das beweist nur die Add-on-Entscheidungslogik am Fake, nicht die PulseAudio-Wirkung auf CoreELEC. Das lokale ZIP ist `build/service.soloist.native-0.3.28.zip` (2.762.190 Bytes; SHA-256 `777a8638699af1dbf6721fcb54ef2469b9129e92ac9fab34299568585f2f6734`).
