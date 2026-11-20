# Analyse: Audioaussetzer bei Soloist

Stand: 18. November 2026

## Neue Zielgerätprobe mit 0.3.31 (18. November 2026)

Nach Installation von 0.3.31 war kein Ton hörbar; beim Kodi-Stopp hing die Wiedergabe. Das Log zeigt, dass Kodi `http://127.0.0.1:35323/soloist.pcm` geöffnet hat und `PAPlayer::PrepareStream - Ready` erreichte. Nach dem Stop-Key um 13:02:55 liefen `CCurlFile::Stat` und `CReadState::FillBuffer` auf Zeitüberschreitungen und Wiederholungen. Die sichtbaren Einträge enden mit einem fehlgeschlagenen Abruf um 13:03:51; Kodi erzeugte danach wieder JobWorker-Logs.

Damit liegt der beobachtbare Stillstand in Kodis HTTP-Leseweg zum Add-on-PCM-Server. Dieser Logausschnitt allein beweist nicht, ob der RTP-Eingang keine Pakete lieferte, ob sie Null-PCM enthielten oder ob der HTTP-Schreibweg den Client nicht mehr bediente. Die vorhandene 0.3.31-Stilleinfügung hätte den TCP-Leser aktiv halten sollen; die Zeitüberschreitungen zeigen, dass diese Annahme im Zielbetrieb nicht erfüllt war. Es gibt keine ausreichenden Audioflussproben im frischen Log, um die drei Fälle rückwirkend zu unterscheiden.

## PCM-HTTP- und Shutdown-Änderung in 0.3.32 (noch unbestätigt)

Der HTTP-Handler setzt für Socket-Schreibvorgänge einen 0,5-Sekunden-Timeout. Wenn Kodi nicht mehr aus dem Stream liest und der Socket-Puffer voll ist, bricht der Handler die Verbindung ab, damit Kodi EOF beobachten und den Player freigeben kann. Alle fünf Sekunden protokolliert der Handler unabhängig vom optionalen Kodi-Debug-Schalter die gesendeten RTP-PCM-Bytes, Nullframes, RTP-Paketzuwachs, Nichtnull-/Null-PCM und das Alter des letzten RTP-Pakets. Bei Verbindungsende wird die Ursache und die Menge beider Bytearten festgehalten. Beim Kodi-Service-Shutdown werden offene HTTP-PCM-Verbindungen vor einem Playerstopp geschlossen. `Player.stop()` wird nur aufgerufen, wenn Kodi tatsächlich genau die Soloist-HTTP-Quelle wiedergibt; ein veraltetes Besitzflag reicht nicht mehr aus. Dadurch entfällt auch der beim Update beobachtete unnötige Player-Stoppaufruf, wenn Kodi bereits steht.

Diese Änderung behebt nachweislich nur ein mögliches dauerhaft blockiertes `sendall`; sie kann fehlende oder stumme PulseAudio-RTP-Eingabe nicht erzeugen. Das nächste Gerätelog muss zeigen, ob RTP eintrifft und ob die PCM-Nutzdaten Nichtnullwerte enthalten. 0.3.32 ist im BG-Piers-Feed veröffentlicht. Bis Ton und ein schneller Stopp am Zielgerät bestätigt sind, ist es kein Stabilitätsrelease.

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

Die lokale Suite besteht mit 35 Tests. Für Kodi-HTTP-Probes und getrennte PCM-Queues wurden zwei Regressionstests ergänzt. Das lokale ZIP `build/service.soloist.native-0.3.29.zip` ist ein Kandidat; weder die Korrektur noch die hörbare Wiedergabe sind auf CoreELEC bestätigt. Eine Geräteprüfung bleibt erforderlich.

Nach Veröffentlichung wurde 0.3.29 laut Kodi-Log automatisch installiert. Beim aktuellen Test meldete Kodi abwechselnd `Soloist_Kodi` und `Device not found` als Ausgang. Es sind zwei alte virtuelle Soloist-Sinks (PID 1341/1716) und ein aktueller (PID 3045) vorhanden. Kodi-Zeit lief in den Audioflussproben mit normaler Rate; eine Probe enthielt 302 Nichtnull- und 411 Null-PCM-Pakete, spätere Proben nur Nichtnull-PCM. Eine lokale, sichere Startbereinigung verwaister Sinks ist ergänzt und die Suite besteht mit 36 Tests; sie ist noch nicht versioniert oder veröffentlicht.


### Zielprüfung 0.3.51 am 20. November – nicht bestanden

Nutzer meldet erneuten unbeabsichtigten Abbruch, unbrauchbare schnelle Folgeauswahl und fehlendes Previous; anschließend Dienst ausdrücklich beendet. MCP-Logabruf nach einmaligem automatischem Review-Timeout erfolgreich wiederholt; Log enthält installierte Version 0.3.51 um 16:28:50 und den Lauf 16:29.

Belegt: Next 16:29:25 und gecachtes Next 16:29:32 werden an Soloist gesendet und bestätigt. Previous 16:29:34 erreicht Unsainted; weitere Previous-Befehle um 16:29:41 und 16:29:47 starten denselben Titel neu (geschätzte Position vorher 6557/5618 ms, danach 60/0 ms). Das erneute Öffnen einschließlich Resolver-/Statusabgleich und AV-Start beansprucht mehrere Sekunden. Damit ist ein zweites Previous vor der Spotify-Neustartschwelle praktisch erschwert. Der Code übernimmt weitere gecachte Leser während einer laufenden Bestätigung, sendet aber absichtlich keinen weiteren Skip: schnelle Folgeaktionen sind somit nicht vollständig abgebildet.

Abbruch: 16:29:51.530 öffnet Kodi einen gecachten Slot. 16:29:52.080 erkennt das Add-on Richtung next, Index 2 statt vorher 1; im selben Zeitpunkt Abbruch der Übergabe mit Anfragefehler RuntimeError. get_state/get_queue werden gesendet, kein neuer skip_next. 16:29:52.095 CloseFile; 52.140 neue FFmpegDirect-Öffnung; 52.167 OpenDemuxStream - Error creating demuxer; 53.078 Stopped-Callback; erst 53.091 sendet das Add-on pause an Soloist. Pause ist Folge, keine Erklärung des anfänglichen Abbruchs. Nutzer hat ihn nicht ausgelöst.

Konkrete Codegrenze: _observe_cached_start ruft vor der frischen Zielbestätigung _early_recenter und _swap auf. _swap liest den während des Öffnens veränderlichen Kodi-Kontext erneut und kann bei inzwischen fehlender Übereinstimmung RuntimeError auslösen; auch die RPC-Antwort kann RuntimeError liefern. Das bisherige Fehlerlog nennt nur die Klasse, deshalb ist der genaue Zweig nicht belegt. Kodi-Quellcode CPlayListPlayer::Swap vertauscht Einträge und aktuellen Index, zeigt aber keinen direkten Player.Open-/CloseFile-Aufruf. Eine kausale Behauptung Swap erzeugt sicher den Demuxerfehler wäre unbelegt. Parallel liegen wiederholte OpenFile-Aufrufe während noch nicht bestätigtem AV-Start vor.

Nächster Korrekturauftrag innerhalb Etappe 5: Steuerabsicht, bestätigten Soloist-Zustand und Kodi-Leserwechsel getrennt führen; schnelle Folgeaktionen begrenzt und geordnet erhalten statt verwerfen, Neustart/Previous-Semantik ausdrücklich prüfen; Playlistabgleich nicht vor bestätigter stabiler Quelle erzwingen. Regressionen müssen verzögerte/wechselnde Kodi-Kontexte, echte asynchrone Opens und schnelle Richtungswechsel abbilden. Den Demuxerfehler nicht durch pauschales Ignorieren von Stopps oder automatisches Skippen kaschieren. Noch keine 0.3.52 gebaut oder veröffentlicht; Audiotransport unverändert, native Songzeiten weiterhin offen.


### 0.3.52 – Steuerabsicht, Soloist-Bestätigung und Kodi-Leser getrennt

Auslöser ist die fehlgeschlagene 0.3.51-Zielprüfung (20. November, 16:29:52): Request-RuntimeError unmittelbar vor Kodi-Demuxerfehler, wiederholtes Previous startet nur denselben Titel neu, schnelle Folgeaktionen gehen verloren. Nutzer bestätigt erneut Dienst gestoppt. Keine erneute Dienststoppfrage ohne neuen Wiedergabelauf. Der genaue native Demuxerfehler ist damit nicht als behoben nachgewiesen.

Umsetzung innerhalb Etappe 5: Der native Queue-Resolver antwortet sofort mit den wirklich aktuellen Soloist-Metadaten. Die gewählte Slotbeschriftung wird nicht als gestarteter Titel ausgegeben. Steuerabsichten werden davon getrennt als höchstens 20 relative Aktionen seriell ausgeführt; höchstens ein Skip gleichzeitig. Jede Aktion fordert frischen Status/Queue an und endet erst mit tatsächlichem Zieltitel oder frischem bestätigtem Previous-Neustart. Die nächste Aktion wartet nicht mehr auf AVStarted. Lokale WebSocket-Empfangssequenzen verhindern, dass bereits gepufferte Ereignisse neue Anfragen bestätigen; sie sind ausdrücklich keine Soloist-Request-IDs. Status und Queue müssen denselben aktuellen Titel betreffen, sonst höchstens ein frischer Abgleich. Ereignisse gleicher URI besitzen weiterhin keinen vollständigen serverseitigen Snapshot-/Antwortvertrag.

Playlist: bis zu zehn echte vorherige und zehn echte kommende Titel, insgesamt maximal 21 eigene Einträge. Keine erfundenen Titel/Platzhalter und keine doppeldeutigen URIs/UIDs; bei ungültigem Nachbarn wird die Folge dort begrenzt. Kein Playlist.Swap mehr. Nur in stabiler eigener AV-Wiedergabe, ohne wartenden Resolver, Steueraktion oder neuen Started-Kandidaten werden inaktive Kanten eingefügt/entfernt; ACK wird anschließend beobachtet. Läuft eine kopierte Auswahl gegen ein bereits gepostetes Remove, wird native Queue-Steuerung deaktiviert, der weiterhin gültige eigene Audioleser bleibt erhalten; keine automatische Wiederöffnung zur Playlist-Reparatur.

Started ist keine AV-Bereitschaft: vorübergehend fehlender Kodi-Kontext wird begrenzt erneut gelesen, nicht als sofortiger Anfrageabbruch behandelt. Bereits registrierte Resolver-Auswahlen erzeugen beim Started-Echo keinen zweiten Skip. Auch stale Slotrevisionen binden den tatsächlich geöffneten Pfad für Metadaten, ohne daraus einen neuen Steuerbefehl zu erfinden. Tatsächliche Titelinformationen werden während laufender Steuerbestätigung nachgeführt. Echte Pause/Stopp und Quell-/Verbindungswechsel verwerfen ausstehende Aktionen; kein pauschales Ignorieren von Stopps.

Grenzen: Kodi PlayNext/PlayPrevious öffnen weiterhin jeweils den Medienstrom neu; Python bietet in diesem Pfad keinen belegten Hook zum Verhindern der Öffnung. Die größere echte Queue entschärft die bisherige sofortige Dreierlisten-Endgrenze, garantiert aber keine beliebig langen Bursts, insbesondere nicht über das tatsächliche Queue-Ende hinaus. Started/AVStarted enthalten keine unveränderliche Reader-/Slot-ID. Werden mehrere Started-Ereignisse zwischen zwei Beobachtungen zusammengefasst, wird die unbekannte Richtungsfolge gemeldet und nicht geraten. Diese Fälle sind keine nachgewiesen verlustfreie native Steuerung. Native Songzeiten bleiben offen, eigenes OSD bleibt zurückgestellt. Keine Änderungen an Kodi/CoreELEC, Skin, ASM oder anderen Add-ons.

Aufräumen: Der frühere gekoppelte Resolver-/Opening-/Cached-Übergabeautomat und sämtliche Recenter-/Swap-Logik entfallen. Fehlerdiagnose nennt nun feste Verarbeitungsphase, Exceptionklasse und Codeort mit Dateiname/Zeile, keine Exceptiontexte, Frame-Locals, URLs oder Schlüssel. audio.py, audio_bridge.py, audio_worker.py und soloist_process.py sind gegenüber 0.3.51 bytegleich. Am WebSocket ändern sich nur interne Empfangssequenzen, nicht Protokoll oder Audioausgabe.

Prüfung im ausdrücklich erlaubten Umfang: 49 bestehende Queue-, 16 zusätzliche Burst-/Race-, 5 Nachbarvalidierungs-, 3 Streamresolver-, 54 Runtime-/Lifecycle- und 4 Service-/Strukturtests bestanden, insgesamt 131; keine vollständige Projektsuite. Alte Tests wurden auf den bewusst geänderten Resolververtrag (sofort echte aktuelle Metadaten statt auf Ziel/AV warten) umgestellt. Sicherheitsassertions für echten Titel, keine Doppelbefehle, alte Positionsanker, abgesagte Aktionen, fremde Quelle, ACK-Beobachtung und reale Stopps bleiben erhalten; neue Tests decken serielle Folgeaktionen vor AV, Doppeldruck-Previous, gemischte Snapshots, veraltete Revisionen, transiente RPC-Lücken, zusammengefasste Callbacks und Remove-Rennen ab. Tests verwenden kleine API-Stubs und ersetzen keine Kodi-Zielabnahme.

Nächste CoreELEC-Abnahme: Start, mehrere schnelle Next/Previous einschließlich zweitem Previous direkt nach aktuellem Neustart, korrekter aktueller/nächster Titel, natürlicher Titelwechsel sowie echte Pause und Stopp. Hören und Log gemeinsam beurteilen; keine behauptete Demuxer-/Latenz- oder Stabilitätsfreigabe vor diesem Lauf. Source-Übernahme/Merge/Push bleiben beim Nutzer unter Windows; lokal eigener Branch codex/native-control-0.3.52.

Referenz erneut geprüft: https://forum.libreelec.tv/thread/30640-soloist-for-kodi-spotify-connect-on-libreelec-via-spotify-s-official-soloist-cli/ und https://github.com/willheisenberg/kodi-soloist/blob/8d292e953486b3e2971a95a31c5018f10cbc0cf8/service.soloist/resources/lib/player.py . Referenz verwendet direkten RTP/SDP-Player, Metadatenupdates und Pause/Resume/Stop-Callbacks, enthält im geprüften Player keinen Next/Previous-Dispatch und keine Positionssynchronisation; gesetzte Dauer ist kein Nachweis einer synchronen Songuhr. Kodi-Quellcode CPlayListPlayer::Swap vertauscht nur Einträge/Index, kein Beleg für direkten CloseFile. PlayNext am Listenende beendet dagegen die Playlist; dieser Vertrag begründet das größere echte Fenster.
