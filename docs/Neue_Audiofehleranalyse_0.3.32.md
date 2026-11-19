# Audiofehler: Neubewertung nach 0.3.32

Stand: 18. November 2026

## Ergebnis des Zielgerätetests

Der Nutzer meldet nach Installation von 0.3.32: **keine Veränderung**. Weiterhin kein hörbarer Ton; Stoppen hängt. 0.3.32 ist damit als Reparaturversuch gescheitert. Es darf nicht als Stabilisierung oder Behebung des PCM-HTTP-Fehlers beschrieben werden.

Im verfügbaren Kodi-Logausschnitt öffnet Kodi den lokalen PCM-Endpunkt und erreicht `PAPlayer::PrepareStream - Ready`; außerdem erscheint `av_started`. Das belegt, dass Kodi die Player-/Decoderinitialisierung weit genug durchläuft. Es belegt weder dauerhaften PCM-Empfang noch hörbare Daten am Audioausgang. Kurzlebige HTTP-Verbindungen enden mit `ConnectionResetError`; in diesem Ausschnitt fehlt die erwartete `HTTP-PCM-Fluss`-Probe. Damit ist die Messung nicht aussagekräftig genug, um den Wiedergabe-GET vom Kodi-Probezugriff zu unterscheiden oder den Datenfluss bis zum Player zu belegen.

Der vorherige Loglauf enthielt zudem `Output Device: Device not found`. Das ist eine eigenständige mögliche Ursache für Stille am Ausgang, darf aber ohne denselben Fehler im fehlgeschlagenen 0.3.32-Lauf nicht als Erklärung festgeschrieben werden. Bei einem neuen Lauf müssen AudioEngine-Ausgangserkennung und PCM-HTTP-Datenstrom zeitlich gemeinsam ausgewertet werden.

## Was Quellcode und Schnittstellen tatsächlich sagen

### Kodi-Eingang und Stopp

Der Dienst gibt Kodi einen HTTP/1.0-Antwortkörper mit `audio/L16;rate=48000;channels=2` und ohne `Content-Length`; dieser Körper bleibt während der Wiedergabe offen. Die Samples sind rohe lineare PCM-Daten. Gemäß [RFC 2586](https://www.rfc-editor.org/rfc/rfc2586) ist L16 16-bit signed PCM in Netzwerk-Byteordnung; die 48-kHz-Samplerate und zwei interleavte Kanäle werden als MIME-Parameter übergeben. Das Format an sich ist plausibel, liefert aber keine Trackgrenzen, Dauer, Zeitstempel oder Seek-Punkte.

Kodi bestätigt den Playerstart separat über `PAPlayer::PrepareStream - Ready` und den Python-Callback `onAVStarted`. Kodis Python-API beschreibt `stop()` als Playerstopp, bietet dem Add-on dabei aber weder Timeoutparameter noch asynchrones Abschlussobjekt. Ein unendlicher Netzwerkleser, der beim Schließen nicht sauber freigegeben wird, bleibt daher eine plausible Erklärung für den Stop-Hänger; das ist noch nicht durch Stacktrace oder korrelierte HTTP-Handlerdaten nachgewiesen. Die bisherige 0,5-s-Socket-Schreibzeitüberschreitung begrenzt nur einen blockierten Send-Aufruf. Sie beweist nicht, dass Kodis HTTP-Leser, Decoder und AudioEngine sauber aussteigen.

Die Kodi-Player-API stellt `playnext()`/`playprevious()` für die aktuelle Kodi-Playlist bereit. Soloist-Wiedergabe öffnet aber eine einzelne endlose HTTP-Quelle ohne Kodi-Playlist. Das erklärt, weshalb Kodi-eigene Next/Previous-Bedienung keine Soloist-Queue steuert. `play()` und ein Playercallback übertragen außerdem keine Soloist-Queue.

### Audioquelle und Soloist

Soloist-WebSocket-Status, Position und Steuerbefehle sind vom PulseAudio-RTP-Audioweg getrennt. Fortschreitender Status beweist daher keine PCM-Ausgabe. Ebenso beweisen vom Add-on empfangene oder per TCP geschriebene Bytes nicht, dass Kodi sie dekodiert, an AudioEngine übergibt oder am physischen Ausgang wiedergibt.

Der offene [Soloist-Issue #15](https://github.com/spotify/soloist/issues/15) beschreibt einen konkret belegten PulseAudio-Fehler: nach einem **natürlichen Trackende** bleibt der folgende Titel stumm, während Status und Position weiterlaufen; der Bericht nennt einen pausierten Sink/Renderer nach EOS und sagt, dass PipeWire im dortigen Setup nicht betroffen war. Die gemeldete Soloist-Version war 1.3.8.105 auf Raspberry Pi/Linux/AArch64. Dieser Bericht passt zu früheren Symptomen nach Titelwechsel, beweist aber nicht die Ursache des aktuellen Fehlers beim Start und erklärt insbesondere keinen Kodi-Stop-Hänger.

## Korrektur der bisherigen Hypothesen

- Ein blockiertes HTTP-`sendall()` war eine plausible, aber unbestätigte Hypothese. Die 0,5-s-Begrenzung in 0.3.32 änderte das beobachtete Verhalten nicht; weitere Änderungen an diesem Timeout ohne neuen Beleg wären Symptombehandlung.
- Synchrone `xbmc.Player.isPlaying()`-/`getTime()`-Abfragen als Ursache des PCM-Senderstillstands sind ebenfalls nicht belegt. Entfernen allein auf Verdacht könnte Recovery-/Quellenwechsel-Erkennung beschädigen und ist daher nicht der nächste Schritt.
- PulseAudio-Sink-Suspend/Resume aus 0.3.28 löste den beobachteten Stummton nicht verlässlich. Ein weiterer automatischer Sink- oder Soloist-Neustart ist ohne Nachweis einer Störung vor dem Kodi-PCM-Eingang nicht begründet.
- `PAPlayer::PrepareStream - Ready` und `av_started` sind Player-Lifecycle-Belege, keine Audioausgangs- oder Hörbarkeitsbestätigung.
- Die Probleme „kein Ton“, „Kodi stoppt nicht“ und „Titel/Audio laufen auseinander“ müssen getrennt diagnostiziert werden. Sie können unterschiedliche Fehlerursachen haben.

## Umsetzung als Diagnosepaket 0.3.33

Version 0.3.33 ergänzt diese Messung. Jede HTTP-Anfrage bekommt für die Laufzeit des Dienstes eine eindeutige Kennung. `HEAD`-Probes und `GET`-Anfragen werden mit Status und Antwortkörper getrennt protokolliert. Für jeden `GET` werden Handlerstart, erstes erfolgreiches `sendall()` für PCM bzw. eingefügtes Stillesample, Ende/Abbruchgrund, Dauer, PCM-/Stille-Bytes, verworfene Queue-Bytes und RTP-/Null-/Nichtnull-Paketzuwächse protokolliert. Die RTP-/PCM-Eingangszähler sind globale Relay-Zähler und werden deshalb ausdrücklich als solche bezeichnet; bei gleichzeitig offenen GETs sind sie nicht einem einzelnen Client zurechenbar. Das Abschlussprotokoll deckt auch Verbindungen ab, die vor dem bisherigen Fünf-Sekunden-Snapshot enden. Ein erfolgreiches `sendall()` bestätigt nur, dass der lokale Kernel die Bytes angenommen hat, nicht dass Kodi sie konsumiert hat. Es werden weder Titel, Zugangsdaten noch Samples geloggt.

Der Gerätetest soll exakt so ablaufen: Dienst/Kodi frisch gestartet; einen Titel einmal starten; nach 10 Sekunden ohne Ton einmal Kodi-Stop drücken; danach keine weiteren Aktionen. Dadurch ergibt sich eine eindeutige Zeitlinie.

Auswertung:

1. Kein RTP oder nur Null-PCM vor Kodi: Fehler liegt vor dem Kodi-HTTP-Decoder, also bei Soloist-Renderer/PulseAudio/RTP. Kodi-Player-Reopen oder Änderungen an HTTP-Timeouts sind dann wirkungslos.
2. Nichtnull-RTP vorhanden, aber kein Wiedergabe-GET oder keine erfolgreichen PCM-`sendall()`-Aufrufe: Fehler in HTTP-Handler/Lifecycle beziehungsweise Kodi-Datei-/MIME-Prüfung. `sendall()`-Erfolg allein belegt noch keinen Kodi-Lesezugriff; zusätzlich Kodis Read-/Timeoutzeilen zeitlich korrelieren.
3. Nichtnull-PCM wird kontinuierlich per `sendall()` übergeben, Kodis Log zeigt tatsächlichen Lesezugriff, aber Kodi meldet einen nicht verfügbaren Ausgang oder es bleibt still: AudioEngine-/Gerätezuordnung separat prüfen. Keine globale Kodi-Einstellung durch das Add-on ändern.
4. Beim Stop endet die Kodi-Anfrage, aber der Handler bleibt aktiv: HTTP-Server-/Thread-Abbruch korrigieren. Der Client sollte beim Schließen der Antwort die Worker-Schleife verlassen.
5. Anfrage und Handler enden, Kodi hängt weiterhin: Fehler ist hinter dem Add-on-HTTP-Server (Kodi-Decoder/Player/AudioEngine). Für Ursachenbeweis braucht es Kodi-Stack-/Thread-Backtrace oder minimales reproduzierbares Roh-L16-Referenzmaterial; zusätzliche Python-Timeouts reichen nicht.

Die 0.3.33-ZIP ist ein Diagnosepaket, keine Reparatur des fehlenden Tons oder des Stop-Hängers. Es wurden keine Tests ausgeführt. Die Veröffentlichung wurde auf Nutzeranweisung vorgenommen; Stabilität kann nur ein erneuter CoreELEC-Lauf bestätigen.

## Quellen

- [Kodi-Python-Player-API](https://xbmc.github.io/docs.kodi.tv/master/kodi-base/d9/da1/group__python___player.html): dokumentiert Playersteuerung, Callback- und Playlist-Methoden.
- [Kodi-PAPlayer-Quellcode](https://github.com/xbmc/xbmc/blob/master/xbmc/cores/paplayer/PAPlayer.cpp): Player-/Decoder-Lifecycle und Audioqueue.
- [RFC 2586](https://www.rfc-editor.org/rfc/rfc2586): Formatdefinition für `audio/L16`.
- [Spotify Soloist Issue #15](https://github.com/spotify/soloist/issues/15): offener, enger PulseAudio-EOS-Fehlerbericht.

## Nachprüfung des verfügbaren Logs am 18. November 2026

Der per CoreELEC-MCP lesbare Ausschnitt endet bei 14:43:48 Kodi-Logzeit. Er zeigt nur Dienststart, erfolgreiche WebSocket-Verbindung und pausierten Status; kein HTTP-PCM-GET und kein Wiedergabeversuch mit 0.3.33 sind darin sichtbar. Daraus folgt kein neues Testergebnis.

Beim Start bleiben alte Soloist-Sinks erhalten, weil die Statusabfrage scheitert. Drei virtuelle Sinks sind sichtbar. Die bisherige Meldung verschluckt, ob der Befehl scheitert oder JSON ungültig ist. Der lokale Folgeentwurf benennt nun die betroffene Liste und unterscheidet Befehlsfehler von JSON-Parsefehlern, ohne rohe Antworten zu protokollieren. Die bestehende Schutzlogik für aktive bzw. als Standard genutzte Sinks bleibt bestehen. Keine neue ZIP veröffentlicht.

Für die aktuelle Audioarchitektur ist ein virtueller Sink als Soloist-Eingang erforderlich; PulseAudio stellt ihn auch Kodi als auswählbaren Ausgang bereit. Kodi soll ihn nicht als Audioausgang verwenden, sonst würde sein Ausgang wieder in den eigenen Eingang gelangen. Die drei Einträge beweisen weder eine solche Auswahl noch die Ursache der Stille. Der ausgegebene ALSA-Eintrag `Output Device: Device not found` ist bei gleichzeitig erfolgreicher ALSA-Initialisierung ebenfalls kein alleiniger Fehlerbeleg.

## MIME-Korrektur 0.3.34 (18. November 2026)

Die Wiedergabe von 0.3.33 ist in kodi.old.log um 14:38:31 und der frische Nutzerstart in kodi.log um 15:03:27 sichtbar. Die frühere Aussage, es gebe noch keinen Zielversuch, war falsch: zunächst wurde nur die aktuelle Datei gelesen.

Beide Läufe öffnen HTTP-GET und pcm_s16be erfolgreich. Danach meldet derselbe Kodi-Service-Thread CCurlFile::Stat-Timeouts für den eigenen HTTP-Endpunkt, während HTTP-/RTP-/WebSocket-Protokolle ausbleiben. Im alten Lauf läuft die Python-Verarbeitung nach etwa 142 Sekunden wieder an. Das stützt eine Selbstblockierung durch synchrone Kodi-Metadatenverarbeitung bei gleichzeitig im selben Python-Interpreter laufendem HTTP-Server. Ein Thread-Backtrace liegt nicht vor.

Kodi Player::updateInfoTag sendet synchron GUI_MSG_UPDATE_ITEM ohne DelayedCallGuard; CFileItem::FillInMimeType fragt bei fehlendem MIME-Typ HTTP ab. Der Add-on-ListItem enthielt bisher keinen MIME-Typ und erlaubte Inhaltsabfragen. Alle neuen Musik-ListItems setzen nun den tatsächlich gelieferten Typ audio/L16;rate=48000;channels=2 sowie setContentLookup(False). Das gilt auch für Track- und MusicBrainz-Aktualisierungen. Damit wird der unnötige Netzwerkzugriff bei Metadatenverarbeitung vermieden. Zielbestätigung von Ton, Stopp und Spotify-Steuerung steht aus.

Quellen: https://raw.githubusercontent.com/xbmc/xbmc/master/xbmc/interfaces/legacy/Player.cpp und https://raw.githubusercontent.com/xbmc/xbmc/master/xbmc/FileItem.cpp.

ZIP build/service.soloist.native-0.3.34.zip: 2.765.948 Bytes, SHA-256 faa9d289ad69915c74198c4baf7fc8aa923c18512938465ec87c1420d8ba4da9. Python-Syntax und ZIP-CRC geprüft. Bestehende Metadaten-Assertions um MIME-/Lookup-Vertrag ergänzt; keine Tests ausgeführt. Veröffentlichung ausstehend, da der Nutzer gerade eine laufende Wiedergabe gemeldet hat.

- 0.3.34 veröffentlicht im BG-Piers-Feed, Commit fbdc8bbe74c7a34a46bf26a626072a268c89e891. Online-Feedversion, XML-MD5 und heruntergeladene ZIP (Bytevergleich/SHA-256) geprüft. Vorversion 0.3.33 und SHA-Sidecar entfernt; Artwork erhalten. Keine Tests ausgeführt, Zielbestätigung ausstehend. Veröffentlichung auf erneuten Nutzerauftrag „fahre fort“; ein tatsächlicher Dienststopp wurde nicht ausdrücklich bestätigt, deshalb vor Installation erforderlich.

### Erster ausgewerteter 0.3.34-Lauf

Kodi bestätigt Installation von 0.3.34 um 15:18:28 Logzeit und Wiedergabestart um 15:18:41. Bis zur letzten Audioflussprobe um 15:19:19 läuft die Kodi-Zeit von 1,647 auf 36,691 Sekunden weiter. HTTP-GET id=2 liefert fortlaufend ungefähr 960.000 Bytes je fünf Sekunden; RTP enthält Nichtnull-PCM ohne Paketlücken oder Queue-Verwerfungen. Im betrachteten Wiedergabeabschnitt treten keine bisherigen Stat-/Read-Timeouts auf. Dies stützt die MIME-Korrektur; hörbarer Ton, Pause/Stopp/Fortsetzen und Trackwechsel sind damit noch nicht vom Nutzer bestätigt.

Separater Fehler jetzt konkretisiert: Die Altlastenbereinigung scheitert an der JSON-Antwort von `pactl --format=json list modules` (Zeile 1, Spalte 1). Sinks und sink-inputs konnten zuvor gelesen werden. Ursache/Antwortformat der Modulliste bleibt zu prüfen; kein neuer Fix oder Release aus dieser Logprüfung.

### 0.3.34: Nutzer bestätigt verzögerten Ton in Zeitlupe und falsche Cover

Der Nutzer meldet hörbaren, stark verzögerten und verlangsamten Ton. Das Foto zeigt pcm_s16be mit 768 kbit/s, obwohl die Bridge 192.000 Byte/s Stereo-PCM (1.536 kbit/s) liefert. Kodi übergibt im Roh-L16-Pfad `channels`, während FFmpeg 8 für den Rohdecoder `ch_layout` mit Default mono verwendet. Im Custom-AVIO-Pfad kann die direkte HTTP-MIME-Auswertung des FFmpeg-Protokolls fehlen. Mono-Interpretation ist deshalb durch Foto/Datenrate stark gestützt; ein interner Decoder-Trace fehlt. Fortlaufende Kodi-Zeit und TCP-Zähler allein hatten korrekte Wiedergabegeschwindigkeit nicht bewiesen.

0.3.35 stellt HTTP auf audio/wav und /soloist.wav um. Jeder GET erhält einen RIFF/WAVE-PCM-Kopf mit 48.000 Hz, zwei Kanälen, 16 Bit und 192.000 Byte/s; RTP-Big-Endian-Samples werden einmal pro Paket in Little Endian umgeordnet. Keine Änderung an Tempo oder Resampling. HEAD bleibt ohne Body, HTTP ohne Content-Length und ohne Range-Unterstützung. RIFF/data-Länge 0xffffffff ist für FFmpegs WAV-Leser eine unbekannte Länge bis EOF (wavdec.c setzt data_end=INT64_MAX); keine erfundene Trackdauer. Expliziter MIME-Typ und deaktivierte Inhaltsabfrage aus 0.3.34 bleiben erhalten. Zielverhalten, Startlatenz und Stopp sind noch unbestätigt.

Primärquellen: https://raw.githubusercontent.com/xbmc/xbmc/master/xbmc/cores/VideoPlayer/DVDDemuxers/DVDDemuxFFmpeg.cpp ; https://raw.githubusercontent.com/FFmpeg/FFmpeg/n8.0/libavformat/pcmdec.c ; https://raw.githubusercontent.com/FFmpeg/FFmpeg/master/libavformat/wavdec.c .

Cover: Um 15:18:42.555 lädt Kodi das Spotify-Cover erfolgreich nach Thumbnails (640x640). Audio Stream Monitor liest zuvor den Add-on-Browser-ListItem (addons://user/service.soloist.native) und setzt danach RadioMonitor.Logo auf das Add-on-Icon. Das sichtbare Radio-/Internetradio-Layout nutzt dieses falsche Logo. Kein Beleg für fehlenden Spotify-Coverdownload; Zuständigkeit von Monitor/Skinauswahl gesondert prüfen.

ZIP 0.3.35 lokal gebaut: 2.766.297 Bytes, SHA-256 265f87c7ff17d4753ef18e1ffe4e6bc91fc090c4f15864dd49716926c70edf95. Syntax/CRC/Diff geprüft, keine Tests ausgeführt. Feed-Veröffentlichung ausstehend.

- 0.3.35 nach ausdrücklicher Bestätigung des beendeten Soloist-Dienstes veröffentlicht: BG-Piers-Commit c1797d81c60313b4ab9da375ca130444464cbad1. Feedversion, gzip/XML-Gleichheit, MD5 380b923b09f767acc0b41060b8f43514 und ZIP-Bytegleichheit/SHA-256 online zurückgelesen. ZIP 2.766.297 Bytes, SHA-256 265f87c7ff17d4753ef18e1ffe4e6bc91fc090c4f15864dd49716926c70edf95. 0.3.34-ZIP/Sidecar entfernt, Artwork erhalten. Keine Tests ausgeführt. Geschwindigkeit/Startlatenz/Stopp bleiben Zielprüfpunkte; Coverfehler im Audio-Stream-Monitor-/Skin-Pfad separat offen.

### Zielgerätelog 0.3.35, 15:29–15:30

WAV-Kopf mit 48 kHz/2 Kanälen und Decoder pcm_s16le sichtbar; HTTP liefert fortlaufend etwa 960.000 Byte je fünf Sekunden. Keine bisherigen HTTP-Stat-/Read-Timeouts im ausgewerteten Abschnitt. Das belegt Formatöffnung und Datenfluss, noch keine vom Nutzer bestätigte korrekte Geschwindigkeit.

Pauseproblem: Um 15:29:58.976 trifft Soloist playback_changed=paused ein; Kodi pausiert um 15:29:59.171, interner Pausecallback wird erwartungsgemäß unterdrückt. Danach führt der Add-on-Status Soloist wieder als playing, während Kodi bei 32,032 s pausiert bleibt. Der Stillstandszähler steigt dadurch auf 1/3 bzw. 2/3. Das ist kein belegter Audio-Stall: Statuszusammenführung und Recovery-Pausenerkennung müssen geprüft werden. Um 15:30:16 meldet Soloist aktiv=false, Kodi stoppt, danach erfolgt erneute Aktivierung/Playeröffnung. Keine automatische Recovery als Auslöser in diesen Zeilen belegt. Start bis onAVStarted dauert beim zweiten Öffnen ungefähr 4,8 Sekunden. Cover-/Monitorproblem separat offen. Keine Codeänderung oder neue Veröffentlichung aus dieser Logprüfung.

### Nutzerbestätigung und lokale Bedienkorrektur nach 0.3.35

Der Nutzer bestätigt: Ton ist korrekt, Bedienung wirkt insgesamt träge. Damit ist die WAV-Geschwindigkeitskorrektur erstmals hörbar bestätigt; keine vollständige Stabilitätsfreigabe.

Konkreter Fortsetzenfehler: `isPlaying()` bleibt bei pausiertem Kodi-Player wahr. Die bisherige Bedingung previous_status=paused UND not isPlaying konnte den pausierten Player deshalb nicht fortsetzen. Lokaler Folgeentwurf führt `kodi_paused` anhand von Playercallbacks und eigenen Pause-/Fortsetzenaufrufen, setzt ihn bei Start/Stopp/Ende zurück und verwendet ihn zum Fortsetzen. Pausierte Player werden nicht als Uhrstillstand gezählt oder durch Audio-Recovery verändert. Positions-/Lautstärkeereignisse mit unverändertem Status/Aktivzustand erzeugen keine unnötigen synchronen ListItem-/updateInfoTag-Aufrufe mehr; Diagnose/Statuszusammenführung bleiben davor aktiv.

Der Initialstart benötigt weiterhin mehrere Sekunden zwischen GET und onAVStarted. Aus dem großen konfigurierten FileCache allein folgt keine konkrete Verzögerung; keine globale Cacheänderung oder unbestätigte Kodi-Einstellung implementiert. Cover-/Monitor- und PulseAudio-Modullistenfehler bleiben offen. Folgeentwurf noch nicht gepackt/veröffentlicht, Tests nicht ausgeführt.

### Bedienpaket 0.3.36 vorbereitet

Fortsetzen verwendet den expliziten Kodi-Pausenzustand statt not isPlaying. Callback- und intern ausgelöste Pausen/Fortsetzungen setzen denselben Zustand; Start/Stopp/Ende setzen ihn zurück. Absichtliche Pausen zählen nicht als Uhrstillstand und lösen keine Audioverlust-Recovery aus. Unveränderte Positions-/Lautstärkeereignisse aktualisieren keine Kodi-Metadaten. Audioflussprobe zeigt pausiert ausdrücklich an. Startlatenz bleibt offen; es wurde kein unbestätigter Cache-/Analyseparameter geändert. WAV-/Stereo-Audioweg aus der vom Nutzer klanglich bestätigten 0.3.35 bleibt erhalten.

ZIP lokal: 2766507 Bytes; SHA-256 2a9e94075d4806ef54d4213ff36911dbff619fb98ba1c04737ec45b2a23fa73e. Syntax, ZIP-CRC und Diff geprüft; keine Tests ausgeführt. Noch nicht veröffentlicht; bestätigter Dienststopp für den Feed fehlt. Cover-/Audio-Stream-Monitor sowie PulseAudio-Modullistenformat bleiben gesondert offen.

- 0.3.36 nach bestätigtem Dienststopp veröffentlicht, BG-Piers-Commit cdd6a7b3f7216e87e9448ddd3c07fe4c8174779a. Finale ZIP nach Ergänzung der Pausenanzeige: 2.766.507 Bytes, SHA-256 2a9e94075d4806ef54d4213ff36911dbff619fb98ba1c04737ec45b2a23fa73e. Online-Version, XML/gzip, MD5 07aa74f4bfd4321505988e1bc5e835ed sowie ZIP-Bytegleichheit/Sidecar geprüft. 0.3.35-ZIP/Sidecar entfernt; Artwork erhalten. GPT-6-Luna-Code-Review ohne blockierenden Befund; keine Tests ausgeführt. Startlatenz, Cover/Monitor und Modulformat bleiben offen.

- Zielprüfung 0.3.36: Installation 15:46:36 Logzeit bestätigt; HTTP-GET ab 15:46:54.758, onAVStarted 15:46:59.291 (ca. 4,5 s). Bis 15:47:59 fortlaufendes Nichtnull-PCM ohne erneute HTTP-Timeouts, nach Anlauf keine Paketlücken/Queue-Verwerfungen und Kodi-Uhrstillstand 0/3. Im Abschnitt nach 0.3.36-Installation fehlen Pause-/Fortsetzencallbacks; frühere Pause um 15:36 gehört noch zu 0.3.35 und ist kein Abnahmetest von 0.3.36. Coverproblem weiter sichtbar: Audio Stream Monitor setzt RadioMonitor.Logo erneut auf Add-on-Icon. Modullisten-JSON-Fehler ebenfalls unverändert. Keine neue Codeänderung/Veröffentlichung aus dieser Logprüfung.

- 0.3.36 Pause/Fortsetzen im Zielgerätelog bestätigt: Soloist paused um 15:48:54.486, Kodi paused um 15:48:54.815 (329 ms ab protokolliertem Soloist-Ereignis). Soloist playing um 15:48:58.831, Kodi resumed um 15:48:59.317 (486 ms). Gleicher HTTP-GET id=2 bleibt offen, keine Player-Wiederöffnung, kein HTTP-Timeout oder falscher Stall-Recovery. Danach Kodi-Zeit fortlaufend und Stillstandproben 0/3. Diese Zeitwerte messen Ereignis-zu-Callback, nicht Handy-Tastendruck-zu-hörbarer-Reaktion. Während der Pause werden weiterhin PCM-/Nullsamples über HTTP geliefert; mögliche hörbare Verzögerung durch bereits gepufferte Samples bleibt gesondert zu prüfen.

- Nutzer bestätigt nach Pause/Fortsetzen mit 0.3.36: kaum hörbare Verzögerung. Im selben Versuch bleiben WebSocket und HTTP-GET verbunden; nach Fortsetzen fortlaufendes Nichtnull-PCM, keine Queue-Verwerfungen/Paketlücken, Stillstandproben 0/3. Artist Slideshow erhält Pause/Resumed-Ereignisse; das belegt keine erfolgreiche Bildanzeige. MusicBrainz-Zuordnung wird nach Fortsetzen bestätigt. Die unterdrückten internen Pause-/Resume-Callbacks verhindern Rückkopplung an Spotify und sind hier erwartetes Verhalten.

### Folgearbeit nach erfolgreicher Hörprobe

Pause/Fortsetzen und Ton vom Nutzer als gut bestätigt. Lokale Ursachenkorrektur der Altlastenbereinigung: PulseAudio 17 get_module_info_callback liefert im JSON-Modulobjekt keine index-Eigenschaft (Primärquelle https://raw.githubusercontent.com/pulseaudio/pulseaudio/v17.0/src/utils/pactl.c, Zeilen 895–905). Die bisherige Bereinigung hätte selbst bei gültigem JSON keine Modulnummer an unload-module übergeben. Zusätzlich scheitert das Zielgerät schon am JSON-Parsing der Modulliste.

Der Folgeentwurf liest nur Module über `pactl list short modules` (TSV mit ID, Name, Argumenten), validiert die Zeilen vollständig vor dem Entladen und übernimmt unverändert die Schutzbedingungen für verwendete/Standard-Sinks und exakte Soloist-Namens-/Modulzuordnung. Die bisherigen Sicherheitsassertions wurden nicht abgeschwächt; ihre Fixture bildet nun die dokumentierte Kurzliste ab. Syntax und Diff geprüft, keine Tests ausgeführt. Änderung noch nicht gepackt/veröffentlicht. Zielgerätabfrage direkt über MCP ist aufgrund dessen Read-only-Allowlist nicht erlaubt; es wurden keine Zielressourcen verändert.

Coverintegration: Audio Stream Monitor README beschreibt alle HTTP/HTTPS-Audiostreams als Scope. Das erfasst Soloists lokalen WAV-Eingang und ist damit ein konkreter Kandidat für die unerwünschte Radio-Darstellung. Prüfung einer eng begrenzten Soloist-Ausnahme im Monitor läuft; keine Skin-XML-Änderung und keine Monitor-Veröffentlichung erfolgt.

### 0.3.37: nur Soloist, Modullistenkorrektur

Nutzerentscheidung: Audio Stream Monitor und Metis unverändert lassen. Coverkorrektur bleibt eine nicht freigegebene Übergabe in docs/Soloist_ASM_Coverkorrektur.md. Soloist 0.3.37 korrigiert ausschließlich die Modullistenauswertung zur Bereinigung ungenutzter eigener PulseAudio-Sinks. Gegenüber ZIP 0.3.36 ändern sich nur audio.py und die Manifestversion. Schutz aktiver/Standard-Sinks bleibt bestehen; kein Klang-/Transport-/Steuerungswechsel. ZIP 2766738 Bytes, SHA-256 44e8a5be4d61a47d98d3e42e06b52fcd052af7f10ac75dadcd028ba3c6eb448a. Syntax, XML, CRC und Paketvergleich statisch geprüft; keine Tests ausgeführt. Paket lokal bereit; Veröffentlichung wartet auf bestätigten Dienststopp.

- 0.3.37 nach bestätigtem Dienststopp veröffentlicht: BG-Piers-Commit 4460894cbde1c1be00cc2b7b948cc5fdfa1ce7a6. Finale ZIP 2.766.738 Bytes, SHA-256 44e8a5be4d61a47d98d3e42e06b52fcd052af7f10ac75dadcd028ba3c6eb448a. Feedversion/XML/gzip/MD5 6151a7d6682a5058038e9e3b7097b142 und ZIP-Bytegleichheit/SHA-Sidecar online geprüft. 0.3.36-ZIP/Sidecar entfernt; Monitor und Skin unverändert. Keine Tests ausgeführt.

- Nutzer betont Coverregression seit dem gemeldeten Update auf 0.3.34. Paketvergleich .33→.34 bestätigt unveränderte Coverauswahl, service.py und soloist_websocket.py; relevante Änderung ist setMimeType + setContentLookup(False) in jedem ListItem. Die Monitor-Logo-Priorität erklärt den sichtbaren Ersatz, aber allein nicht den Zeitpunkt des Auftretens. Deshalb Coverproblem nicht als ausschließlich externer Fehler abschließen: mögliche Wechselwirkung der Soloist-Änderung mit Kodi/Monitor weiter untersuchen. Keine Rücknahme der wirksamen MIME-/Inhaltsabfragekorrektur ohne Alternative; keine Monitor-/Skinänderungen autorisiert.

### Zielgerätelog 0.3.37: Sprünge, Lautstärke und Internetradio

Nutzer meldet weiterhin falsches Cover und Zeiten sowie deutlich verzögert hörbare Sprünge und Spotify-Gerätelautstärke. Der gute Pause-/Fortsetzenversuch ist keine Abnahme dieser weiteren Aktionen. Installation 0.3.37 ist im Log bestätigt.

Um 16:05:47.792 protokolliert Soloist nach buffering wieder playing; Position danach 50.529 s, während Kodi um 16:05:48.561 weiter 78.337 s meldet. Weitere Soloist-Positionssprünge auf ca. 205 s und 84 s lassen Kodi ebenfalls unverändert als fortlaufenden Stream zählen. Der HTTP-GET id=2 bleibt bestehen. Kodi meldet Gesamtdauer 0 und nicht suchbar. Das ist keine funktionierende Titelzeit-Synchronisierung: Der WAV-Eingang trägt PCM-Format, aber keine Spotify-Titel-/Seekgrenzen. Die Unterschiede der beiden Uhren dürfen auch nicht als gemessene Audioverzögerung ausgegeben werden.

ASM erkennt /soloist.wav als Stream und setzt RadioMonitor.Logo auf das Add-on-Icon. Die reine HTTP-Klassifikation bestand vor 0.3.34; die gemeldete visuelle Regression wird trotzdem weiter als solche behandelt. Nur Soloist-Änderungen sind autorisiert. Kein Property-/Skin-/Monitor-Patch hinzugefügt.

Kodi aktiviert CFileCache mit 67.108.864 Byte Kapazität. Der Soloist-Python-Puffer bleibt begrenzt; keine Queue-Verwerfungen oder Paketlücken im stabilen Abschnitt um die Sprünge. Daraus lässt sich kein konkreter Kodi-Pufferfüllstand und keine hörbare Latenz ableiten. Die vorhandenen volume_changed-Hinweise belegen Ereigniseingang, aber die Daten enthalten keine Messung der hörbaren Lautstärkereaktion. Bereits gepuffertes PCM hinter dem Python-Sender ist eine plausible gemeinsame Ursache für verzögertes Seek-/Gain-Audio.

Ab 16:06:41 pausiert Kodi innerhalb ca. 197 ms nach Soloist paused. Nach dem auslaufenden RTP liefert der HTTP-Handler weiterhin generierte Stille; das gehört zum aktuellen Dauerstream, nicht automatisch zu einem neuen Fehler. Keine HTTP-Timeouts oder nachgewiesene GIL-Selbstblockierung in diesem Abschnitt.

Nächster belastbarer Schritt: Transport-/Puffergrenzen prüfen, bevor neue Zeit- oder Recoverykorrekturen gebaut werden. Kodi CFile::Open steuert FileCache über C++-Readflags und globale Einstellungen; ein wirksamer Python-ListItem-/HTTP-URL-Schalter ist bisher nicht belegt (Quelle https://raw.githubusercontent.com/xbmc/xbmc/master/xbmc/filesystem/File.cpp). Keine pauschale cache=no-Option oder neue Player-Reopens auf Verdacht einbauen. Ein lokaler statt HTTP-basierter WAV-Eingang wäre als separater Machbarkeitskandidat zu untersuchen, nicht als fertiger Fix ausgeben. Native Titelzeiten bleiben auch dann eine zusätzliche Grenze. Kein neues Paket und keine Tests aus dieser Logprüfung.

### Puffer-Messung als lokaler Folgeentwurf

Vor einem weiteren Transportwechsel wurde die Messung erweitert: Jeder aktive HTTP-GET führt eigene Audio-/Stille-Sendebytes, Python-Queue, gerade in sendall befindliche PCM-Bytes und maximale sendall-Dauer. Die bestehende Fünf-Sekunden-Probe protokolliert zusätzlich eine Pufferübersicht mit GET-ID/Alter und unter Linux TIOCOUTQ. Höchstens vier Reader werden einzeln aufgeführt; die Gesamtzahl bleibt sichtbar. Die Datenmenge wird bei 192.000 Byte/s in Audio-Millisekunden umgerechnet, ausdrücklich nicht in hörbare Verzögerung. TCP-Ausgangsdaten umfassen ungesendete und unbestätigte Bytes; ACK bestätigt höchstens den empfangenden Kernel. Ein unbekannter/nicht verfügbarer ioctl-Wert wird als unbekannt ausgegeben.

Soloist position_sync, volume_changed, playback_changed und track_changed erhalten bei aktivierter Add-on-Diagnose eine fortlaufende Ereignismarke mit begrenzten numerischen Positions-/Tempo-/Lautstärkefeldern und demselben Reader-Snapshot. Keine rohen Events, Samples oder Zugangsdaten. Keine zusätzliche synchrone Kodi-Abfrage. Die bestehenden Kodi-Zeitproben liefern den Vergleichspunkt, nicht die native Titelposition. HTTP-Zähler schließen den WAV-Kopf aus; TCP-Ausgangszähler können Headerbytes enthalten. Queue-/Sendewerte sind Momentaufnahmen, kein atomarer schichtenübergreifender Snapshot. Mehrere GETs bleiben explizit nicht dem hörbaren Player zugeordnet.

Kodi Player.GetProperties bietet cachepercentage, aber keine verlässlich in Bytes/Zeit umrechenbare Pufferfüllung für diesen unendlich langen WAV-Stream. Deshalb kein vermeintlicher Sekundenwert aus Cache-Prozenten. Öffentliches xbmc.Player hat keinen Cache-Byte-Getter. Quellen: https://github.com/xbmc/xbmc/blob/master/xbmc/interfaces/json-rpc/PlayerOperations.cpp ; https://github.com/xbmc/xbmc/blob/master/xbmc/interfaces/legacy/Player.h ; https://www.man7.org/linux/man-pages/man7/tcp.7.html .

Die Messung verändert weder Transportroute, Format, Lautstärke, Wiedergabetempo noch Cacheeinstellungen. Python-Syntax/Diff statisch geprüft, keine Tests ausgeführt. Folgepaket noch nicht veröffentlicht. Die tatsächliche Hörlatenz braucht weiterhin eine korrelierte Nutzerbeobachtung; diese Instrumentierung lokalisiert Rückstau und ersetzt keine Loopback-Aufnahme des physischen Ausgangs.

### 0.3.38 Pufferdiagnose bereit

Die zusätzlichen Sender-/Ereignismesswerte sind als 0.3.38 gebaut. GPT-6-Luna-Review fand keine Lock-Inversion, aber eine Messlücke bei fehlgeschlagenem sendall: Timeout-/Fehlerdauer wird nun im finally ebenfalls als Maximum erfasst und im GET-Abschluss ausgegeben. Letzter erfolgreicher Versand besitzt zusätzlich eine Altersangabe. In_sendall kann sich mit TCP-Ausgangsbytes überlappen; beide dürfen nicht addiert werden. Markerposition/Tempo/Lautstärke werden nur als endliche numerische Werte protokolliert.

ZIP 2767890 Bytes; SHA-256 d81309dc6e8fad15597e2ab5e428a78e9d155da8475e6c5f9b87350bd590b9e5. Syntax, Manifest, CRC und Quellgleichheit statisch geprüft; keine Tests ausgeführt. Paket misst Rückstau, behebt die Audioverzögerung noch nicht. Veröffentlichung ausstehend; Dienststopp erforderlich.

Vorgesehener Zielablauf: Dienst frisch starten, einen Titel etwa 15 Sekunden laufen lassen, genau einmal in Spotify springen und die hörbare Reaktion grob zeitlich beobachten; danach mindestens 10 Sekunden warten, die Spotify-Gerätelautstärke einmal ändern und wieder die hörbare Reaktion beobachten. Keine rasche Folge mehrerer Sprünge; dadurch bleiben Ereignismarken und Hörbeobachtung zuordenbar. Anschließend aktuelles Kodi-Log auswerten, auch vor/nach Pause auf Stille-Vorlauf achten.

### Zielgerätelog 0.3.38 – 19. November, ca. 03:28–03:31

Quelle: per CoreELEC-MCP vollständig gelesenes /storage/.kodi/temp/kodi.old.log (Logzeit, Nutzer nennt ca. 03:30). Manifeststart bestätigt 0.3.38. Ein dauerhafter GET id=2 von 03:28:21.080 bis 03:31:39.411; weitere kurzlebige GETs bei ASM-Proben. AV-Start 03:28:25.691, ca. 4,6 s nach GET. WAV pcm_s16le korrekt geöffnet.

Lautstärkeereignisse 03:28:38.410 (47) und .662 (100), Positionssprünge 03:28:48.923 auf ca. 95 s, 03:29:00.686 auf ca. 54,6 s und 03:30:22.911 auf ca. 130 s. Bei diesen Marken Python-Queue 0–1280 B, TCP-Ausgang meist 0–7680 B, keine Queue-Verwerfungen. Das belegt keinen mehrsekündigen Senderstau an diesen Messpunkten. Der Start-Maximalwert sendall=950,8 ms ist kumulativ und kein Beleg für anhaltende Blockierung. Hörbare Reaktionszeit bleibt ohne korrelierte Hörbeobachtung unbekannt.

Konkreter Pausenfehler im Datenpfad: Soloist paused 03:29:08.447, Kodi-Pausecallback 03:29:08.645; Fortsetzen 03:29:45.582, Kodi resumed .731. Während Kodis ca. 37 s Pause sendet derselbe GET weiter. Generierte Stille steigt von 3840 B auf 6128640 B am Fortsetzen-Marker (Differenz 6124800 B = 31,9 s bei 192000 B/s). TCP-Ausgang bleibt in den Proben klein, Queue leer, keine Verwerfungen. Der Empfänger nimmt also Daten trotz pausierter Wiedergabe an; tatsächliche Kodi-Cachebelegung ist nicht gemessen. Zweite Pause 03:29:59.656 bis 03:30:04.143: Stille steigt weiter auf 6144000 B. Insgesamt 6147840 B generierte Stille im GET-Endzähler. Diese Stille ist Nutzdateninhalt des WAV-Stroms und besitzt keinerlei Pause-/Verwerfungsmarkierung für Kodi. Ein dauerhaft stabiler Livepfad muss absichtliche Pause von aktivem RTP-Ausfall unterscheiden und verhindern, dass Pausenstille oder veraltetes PCM als künftige Wiedergabe gespeichert wird. Nur Queueleeren im Python-Sender kann bereits angenommene Empfängerdaten nicht zurückholen. Konkreter Reset-/Pausenpfad ist vor Implementierung auf Kodi-API-Grenzen zu prüfen; kein Reopen-Fix behauptet.

Metadatenwechsel auf Small Town Boy um 03:31:36.796 ohne neue Playeröffnung. Kodi-Uhr bleibt Streamzeit, Gesamtdauer 0, nicht suchbar. Um 03:31:39.411 Verbindung vom Leser zurückgesetzt, danach Kodi stopped und Add-on-pause an Soloist (03:31:40.273); das Log allein beweist keinen spontanen Absturz statt Nutzerstopp. WebSocket blieb verbunden, keine Befehlswarteschlange. ASM setzt 03:28:22.175 das Soloist-Add-on-Icon als Radio-Logo: Coverkonflikt weiter bestätigt.

Keine Tests ausgeführt, keine neue ZIP erstellt. Nächste Arbeit: Pausen-/Stille-Lebenszyklus und Kodi-Empfängerpuffer gemeinsam korrigieren; unveränderte monotone Kodi-Uhr nicht als Spotify-Titelzeit oder gemessene Hörlatenz interpretieren.

### Lokaler Pausenentwurf nach 0.3.38 (19. November 2026)

Umgesetzt, noch nicht veröffentlicht: Bestätigtes Soloist paused beendet die aktuelle Live-PCM-Antwort statt Kodi bei weiter laufendem HTTP zu pausieren. Der Übergang wird vor dem Socketabschluss markiert; Audio-Queue und neue Reader sind gesperrt, ankommendes RTP wird weiter diagnostiziert, aber nicht für spätere Wiedergabe gesammelt. Erst danach wird ausschließlich die nachgewiesene eigene Kodi-Quelle gestoppt. Erwartetes EOF/Error/Stopped startet keine Fehler-Recovery und sendet keine zusätzliche Spotify-Pause.

Fortsetzen wartet auf den Kodi-Stoppcallback (oder nachweislich schon gestoppten/fremden Player). Nach Abarbeitung der WebSocket-Ereignisse öffnet die Hauptschleife ausschließlich bei aktuellem Soloist playing/aktiv und freiem Kodi-Player einen neuen WAV-Reader mit aktuellen Metadaten. Kein Timer behauptet einen erfolgreichen Start: onAVStarted bestätigt die Quelle; vorhandener Starttimeout bleibt aktiv. Fehlende Stoppbestätigung wird nach drei Sekunden einmal geloggt; kein neuer Stream wird darübergelegt. Fremde Wiedergabe bleibt geschützt und verwendet den vorhandenen Meldungs-/Spotify-Pausepfad.

Bewusste technische Grenze: Spotify bleibt semantisch pausiert, Kodi besitzt währenddessen jedoch keinen nativ pausierten Musikplayer. Fortsetzen per Spotify oder Soloist-Menü öffnet neu und verursacht die bisher gemessene Anlaufzeit von ca. 4,6 s erneut. Native Kodi-Playtaste kann dann nicht als Fortsetzen dieses gestoppten WAV-Streams gelten. Das ist keine vollständige Erfüllung des Stabilitäts-/Bedienziels und keine Beseitigung der initialen Seek-/Lautstärkelatenz. Der lokale Entwurf korrigiert die belegte Ursache der zusätzlich anwachsenden Pausenstille; physischer Ausgang, PulseAudio-Puffer und Codec-Anlauf müssen weiterhin am Ziel geprüft werden. Keine Änderung an ASM/Metis, HTTP-/WAV-Format oder globalen Cacheeinstellungen.

Primärquellen: Kodi Player.h dokumentiert pause als Toggle und stop/play, keinen Audiopuffer-Flush (https://github.com/xbmc/xbmc/blob/master/xbmc/interfaces/legacy/Player.h). PAPlayer::CloseAllStreams zerstört Decoder/Streams beim vollständigen Abschluss (https://github.com/xbmc/xbmc/blob/master/xbmc/cores/paplayer/PAPlayer.cpp). Daraus folgt der Abschluss-/Neuöffnungsansatz, keine garantierte Zielgerätwirkung.

Zwei Regressionstests ergänzt, nicht ausgeführt: Pausensperre verwirft PCM/unterbindet neue WAV-Bodys; schneller Play-Eingang vor Stoppbestätigung öffnet nichts, erwartetes EOF/Error löst keine Recovery aus, Stoppcallback erlaubt danach neue Wiedergabe ohne Rückkopplungsbefehl. Bestehende Queue-Assertions bleiben erhalten; Fixture initialisiert die neue Ausgabesperre. Syntax und Diff statisch geprüft, Zielprüfung ausstehend.

- 0.3.39 lokal gebaut: 2769206 Bytes, SHA-256 92915d493b37af6ffc290a84b8660fc3b5f16f82bff1a789b8790bf29c2f510c. Paketstamm/Manifest/CRC/Quellgleichheit sowie Python-AST und Diff statisch geprüft; keine Tests ausgeführt. Luna-Review fand fehlende Stoppcallback-Abdeckung: nach mindestens drei Sekunden wird nur bei tatsächlich stehendem Kodi-Player per Statusabfrage bestätigt; bei laufendem Player bleibt die Ausgabe geschlossen. stop()-Ausnahmen werden konkret geloggt, keine unkontrollierten Wiederholungen. Ein gesondertes Erwartungsflag grenzt eigene Pausenstopps von fremden Callbacks ab. Dritter Regressionstest für fehlenden Callback und laufenden/gestoppten Player ergänzt, nicht ausgeführt. Veröffentlichung noch ausstehend, aktueller Dienststopp nicht bestätigt.

- 0.3.39 nach erneut ausdrücklich bestätigtem Dienststopp veröffentlicht: BG-Piers-Commit 7ffcb9cc32ed398d139b10f1d111f43cba638844. ZIP 2769206 Bytes, SHA-256 92915d493b37af6ffc290a84b8660fc3b5f16f82bff1a789b8790bf29c2f510c. Feedversion/XML/gzip/MD5 e55fcc53dc9ec0a6f7d5ff480df0dac0 und ZIP-Bytegleichheit/SHA-Sidecar online geprüft. 0.3.38-ZIP/Sidecar entfernt, Artwork erhalten. Lokale Pausekorrektur mit Sperre/Abschluss und bestätigtem Neuöffnen; Zielgerätprüfung und Anlaufzeitbewertung stehen aus. Keine Tests ausgeführt.

### Anlaufrecherche während ausstehender 0.3.39-Zielprüfung

Aktuelles CoreELEC-Log am 19. November endet bei dieser Abfrage um 14:15:39 Logzeit und dokumentiert bisher nur den Start mit 0.3.38; kein Start/Versuch von 0.3.39 ist daraus nachgewiesen. Daraus folgt weder ein Installationsfehler noch ein Ergebnis der noch angeforderten Hörprobe.

Primärquellen separat geprüft: Kodi master VideoPlayerCodec.cpp erzeugt InputStream/Demuxer, öffnet Audiocodec, versucht anschließend TagLib-Tags und ermittelt das Ausgabeformat. PAPlayer::PrepareStream füllt zusätzlich den AudioEngine-Puffer. FFmpeg n8.0 WAVDemuxer set_spdif liest bei PCM bis zu 65536 B zur SPDIF-Erkennung (nominal 341 ms bei 192000 B/s); das allein erklärt ca. 4,6 s nicht. avformat_find_stream_info besitzt zwar eine Default-Analysegrenze von 5 s, beendet die Analyse aber früher, sobald alle Codecparameter vorliegen. Deshalb ist die Gleichsetzung der beobachteten Startzeit mit analyzeduration=5 s nicht belegt. Keine vermeintliche URL-/ListItem-Analyseoption ergänzt. Quellenmaster ist keine Bestätigung der exakten installierten Kodi-Binärversion.

Quellen: https://github.com/xbmc/xbmc/blob/master/xbmc/cores/paplayer/VideoPlayerCodec.cpp ; https://github.com/xbmc/xbmc/blob/master/xbmc/cores/paplayer/PAPlayer.cpp ; https://github.com/FFmpeg/FFmpeg/blob/n8.0/libavformat/wavdec.c ; https://github.com/FFmpeg/FFmpeg/blob/n8.0/libavformat/demux.c .

Offene Nachweise zum Gesamtziel: 0.3.39 muss die lange Pause ohne anwachsenden Stille-Nachlauf und ohne Stopphänger bestehen. Sprünge/Lautstärke benötigen weiterhin korrelierte Hörbeobachtungen; Queue-/TCP-Werte messen keinen Hardwareausgang. Metadaten-/Tonübereinstimmung bei automatischem Titelwechsel ist nicht abgenommen. Recovery-Erfolg erfordert sichtbare Zustandsbestätigung und tatsächlichen Ton, nicht nur onAVStarted. Updates bei laufendem Add-on sind nicht freigegeben: Der manuelle bestätigte Dienststopp ist der erprobte Wartungsweg und erfüllt noch keine automatische sichere Aktualisierung im laufenden Betrieb. Cover/ASM-Konflikt und native Titelzeiten bleiben offen; keine Änderungen an Monitor/Skin autorisiert. Keine Tests ausgeführt, kein weiteres Paket gebaut.

### Lokale Lifecycle-Nachkorrektur nach Veröffentlichung von 0.3.39

Codeprüfung findet drei Resetpunkte: expliziter Add-on-Menü-Stopp, beobachtetes Prozessende und tatsächlich neuer Prozessstart. Dort werden paused_stream_detached/pause_stop_expected und pending_audio_recovery nun zurückgesetzt. Ohne diese Bereinigung könnte eine noch ausstehende Startbestätigung nach absichtlichem Dienststopp später eine unzutreffende Starttimeout-Meldung auslösen; eine alte Pausenmarkierung könnte in den nächsten Prozesslauf übernommen werden. already_running setzt den Zustand ausdrücklich nicht zurück, weil eine laufende echte Pause erhalten bleiben muss.

Nur lokaler Quellstand; veröffentlichtes 0.3.39-ZIP bleibt unverändert und entspricht weiterhin seiner dokumentierten Prüfsumme. Keine neue Version/ZIP/Feedänderung, keine Tests ausgeführt. Python-AST/Diff statisch geprüft. Diese Nachkorrektur wird mit dem nächsten durch Zielbefunde begründeten Paket gebündelt. Zielprüfung von 0.3.39 bleibt ausstehend; aktuelle Logabfrage enthält weiterhin keine Installation/Probe dieser Version.

### Zielgerätelog 0.3.39 – 19. November, 14:23–14:26

Installation 0.3.39 um 14:23:46.238 bestätigt; der bisherige Blocker „kein Zielversuch im lesbaren Log“ ist damit aufgehoben. Erster GET id=2 beginnt 14:24:43.625, onAVStarted 14:24:48.693 (5,068 s). Ein Positionssprung auf ca. 94,1 s wird 14:25:00.776 übernommen, die native Kodi-Uhr bleibt Streamzeit. Volumeereignisse 44/100 um 14:25:09.310/.811 werden empfangen. Das misst weiterhin nicht die hörbare Seek-/Lautstärkereaktion.

Soloist paused 14:25:22.074: GET id=2 endet im selben Logmillisekundenwert mit Grund „Audioausgabe gesperrt“. Kodi-Stoppaufruf protokolliert 14:25:23.114, stopped-Callback bestätigt 14:25:23.589. Kein GET während dieser Pause; Position_sync 14:25:23.116 meldet GETs=0. Soloist playing 14:25:30.598 (Pause etwa 8,52 s, kein 30-s-Versuch). Hauptschleife fordert 14:25:30.602 neuen WAV-Stream an, GET id=12 beginnt .623. onAVStarted bestätigt 14:25:35.678 (5,055 s nach GET / 5,080 s nach playing). Danach kontinuierlich Nichtnull-PCM und fortlaufende Kodi-Uhr, Stillstandproben 0/3, Queue-Verwerfungen 0. WebSocket bleibt verbunden; keine Rückkopplungs-Pause oder neue Recovery-Schleife im ausgewerteten Abschnitt.

Zweite Soloist-Pause 14:25:57.469, GET id=12 endet .470, Stoppcallback 14:25:58.934. Kein anschließendes Fortsetzen bis zum gelesenen Logende 14:26:04.721. Die Hauptreader enthalten nur 7680 B bzw. 3840 B generierte Stille über die gesamte jeweilige aktive Laufzeit (40/20 ms nominal), keine während der Pause anwachsenden Megabyte wie mit 0.3.38. Damit sind Sperre/Abschluss/Neuöffnung im echten Gerätelog bestätigt. Hörbarer Erfolg und längere Pause bleiben mangels Nutzerbeobachtung unbestätigt; keine Stabilitätsfreigabe. Anlaufzeit ca. 5 s weiterhin offener Bedienfehler. Keine neuen Code-/Paketänderungen und keine Tests ausgeführt aus dieser Logprüfung.
