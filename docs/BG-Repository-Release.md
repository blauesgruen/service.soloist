# Soloist im BG-Repository veröffentlichen

Diese Anleitung beschreibt den erprobten GitHub-MCP-Ablauf zum Veröffentlichen eines Kodi-Piers-Pakets in `blauesgruen/BG-Repository`.

## Sicherheitsbedingung

Vor dem Eintragen einer neuen Version in `piers/addons.xml` muss verhindert sein, dass Kodi sie während des laufenden Dienstes automatisch installiert. Kodis Updatevorgabe ist standardmäßig „Install updates automatically“; eine gelistete Version wird damit mindestens täglich installiert. Das Add-on-Menü „Kodi-Add-on-Update vorbereiten“ stoppt Soloist nur, wenn es vor einem manuellen Update ausdrücklich ausgeführt wird. Es kann die automatische Kodi-Installation nicht abfangen und ist für sich allein daher kein Schutz vor Auto-Updates. Für den unterstützten Releaseweg muss Kodi auf „Notify, but don't install updates“ stehen; danach wird die Vorbereitung ausgeführt und die im Kodi-Dialog angebotene Version installiert. Eine Alternative ist ein bestätigter Wartungszustand, in dem Add-on und Wiedergabe bereits beendet sind. Wenn der Gerätezustand nicht feststeht, eine Version nicht in `piers/addons.xml` indexieren: der Index macht sie für Kodi installierbar.

Der Nutzer berichtet am 18. November 2026, dass ein Kodi-Update problemlos funktioniert, wenn er den Soloist-Dienst zuvor im Kodi-Addon-Dialog stoppt. Für manuelle Updates soll er den Dienst stoppen, das Update im Add-on-Dialog installieren und den Dienst anschließend wieder starten. Das ergänzt den erprobten Wartungsablauf; automatische Updates bleiben ein gesonderter Fall, weil sie den manuellen Stopp nicht verlässlich abwarten.

## Paket und Feed vorbereiten

1. Add-on-Version in `service.soloist.native/addon.xml` festlegen und ZIP unter `build/service.soloist.native-<version>.zip` erzeugen.
2. ZIP prüfen: Manifestversion, Add-on-Stammordner, CRC, enthaltene Icon-/Fanart-Dateien und Ausschluss von `__pycache__`/`.pyc` kontrollieren. SHA-256 berechnen.
3. Aktuellen `main`-Head des BG-Repository lesen. Für Änderungen immer den aktuellen Commit als Parent und dessen Tree als Basis verwenden.
4. `piers/addons.xml` um einen `<addon>`-Eintrag mit passender Größe und relativem ZIP-Pfad ergänzen. Bestehende Einträge erhalten.
5. Aus dem aktualisierten XML `piers/addons.xml.gz` und `piers/addons.xml.md5` neu erzeugen. ZIP-Prüfsumme als `piers/service.soloist.native/service.soloist.native-<version>.zip.sha256` speichern. Aktualisiertes `icon.png` und `fanart.png` kommen in denselben Add-on-Unterordner.

## GitHub-MCP-Commit

Der erfolgreiche Veröffentlichungsweg nutzt `github_create_blob`, `github_create_tree`, `github_create_commit` und `github_update_ref`:

1. Binärdateien als Base64-Blobs hochladen (`encoding: "base64"`). Bei großen ZIP-/PNG-Dateien Base64 lokal in handhabbare Textblöcke teilen, die Blöcke unverändert zusammensetzen und erst dann `github_create_blob` aufrufen. Die Reihenfolge und Padding-Zeichen am Ende müssen erhalten bleiben.
2. Textdateien als UTF-8-Blobs hochladen.
3. Einen neuen Tree mit `base_tree_sha` des aktuellen `main`-Trees erstellen. Nur die geänderten Pfade als Tree-Elemente angeben (`mode: "100644"`, `type: "blob"`, Blob-SHA). So bleiben alle übrigen Repository-Dateien erhalten.
4. Commit mit dem neuen Tree und dem aktuellen `main`-Commit als `parent_sha` erstellen.
5. `main` mit `github_update_ref` aktualisieren; `expected_sha` auf den zuvor gelesenen Head setzen und `force: false` verwenden. Bei abgelehntem Lease den neuen Head erneut lesen und die Veröffentlichung auf dessen Tree/Commit-Basis neu aufbauen.
6. Nach dem Commit den `main`-Head, den neuen Versions-Eintrag im `piers/addons.xml`, ZIP-Pfad, ZIP-SHA-256 und Artwork-Pfade über GitHub erneut lesen.

## Hinweise aus dem 0.3.20-Release

- Erfolgreicher Feed-Commit: `939f88f04f159470e45c2117e2908adfa4b2ce8a`.
- Der zuvor vorbereitete Tree-SHA muss im GitHub-Repository existieren. Ein Tree, der nur lokal erzeugt wurde, kann nicht direkt als `tree_sha` für `github_create_commit` verwendet werden; zuerst müssen seine Blobs und der Tree über den GitHub-MCP angelegt werden.
- Ein Shell-`git push` kann trotz erfolgreichem Fetch an fehlenden GitHub-Shell-Zugangsdaten scheitern. Für die Veröffentlichung den GitHub-MCP-Weg verwenden, statt die Zugangsdaten in der Shell zu konfigurieren.
- Für Kodi-konforme Artwork-Auflösung Dateien unter `piers/<addon-id>/` neben ZIP und SHA-256 ablegen; nicht im Piers-Root.

## Hinweise aus dem 0.3.28-Release

- Der Nutzer bestätigte vor dem Feed-Update, dass auf CoreELEC kein Dienst und keine Wiedergabe lief. Der Release wurde damit im bestätigten Wartungszustand veröffentlicht.
- Feed-Commit: `a2c15fc9d808da1c5fa3eba2cad8dc05a06e80ef`.
- Das ZIP ist `piers/service.soloist.native/service.soloist.native-0.3.28.zip` (2.762.190 Bytes; SHA-256 `777a8638699af1dbf6721fcb54ef2469b9129e92ac9fab34299568585f2f6734`). Die aktualisierten XML-, gzip- und MD5-Dateien sowie der ZIP-Prüfsummeneintrag wurden nach dem Commit über GitHub erneut gelesen und mit den erstellten Inhalten verglichen.
- Dieses Release besteht die lokale Projektsuite mit 33 Tests, wurde aber noch nicht auf CoreELEC abgespielt. Die Feed-Veröffentlichung ist keine Stabilitätsfreigabe.

## Release 0.3.29 (18. November 2026)

- 35 lokale Tests bestehen. Das ZIP wurde auf Manifestversion, Dateien, CRC und SHA-256 geprüft.
- ZIP: `build/service.soloist.native-0.3.29.zip`, 2.762.408 Bytes; SHA-256 `62175614ed94eba12fd83fe211bc6a927b4800135722a67cf0825bfc2c121d11`.
- Feed-Commit: `602ce2409de8daada67b7cb956f993a9db07d23e`; ältere Releases wurden im Folgecommit `b597f3d4bd1ae7b180a7813bcafded7a8504b38c` aus Index und Repository entfernt. Der Feed listet jetzt ausschließlich Soloist 0.3.29.
- ZIP-Prüfsumme `piers/service.soloist.native/service.soloist.native-0.3.29.zip.sha256` und die aktualisierten XML-, gzip- und MD5-Dateien wurden nach Veröffentlichung erneut gelesen. Artworkdateien blieben bestehen.
- Das Zielgerät lief bei Veröffentlichung; 0.3.29 ist noch nicht dort installiert oder geprüft. Die Feed-Veröffentlichung belegt keine Audio-Stabilität.

## Release 0.3.30 (18. November 2026)

- 36 lokale Tests bestehen; `git diff --check` ist sauber.
- ZIP `build/service.soloist.native-0.3.30.zip`: 14 Add-on-Dateien, 2.763.202 Bytes; Kodi verlangt den Ordner `service.soloist.native/` als ZIP-Stamm. Dieser Aufbau, Manifest, CRC, Icon/Fanart und Ausschluss von Python-Caches sind geprüft. SHA-256: `9a65bddae1dd867a9e621a7d2f5a0ac85f569626a32cc3a1756d0bfe2dd36102`.
- Enthält sichere Bereinigung ungenutzter Alt-Sinks und benennt den aktuellen internen Sink `Soloist_Capture_INTERNAL`.
- Kodi lehnte den ersten ZIP-Aufbau als `invalid package` ab, weil der Add-on-Ordner als äußerster ZIP-Ordner fehlte. Die korrigierte ZIP mit Stammordner wurde anschließend veröffentlicht.
- Korrigierter BG-Repository-Commit: `fa6c4bcee354709f12f287bd5d646cea310e2355`. Der Feed listet ausschließlich 0.3.30; 0.3.29-ZIP und Prüfsumme wurden entfernt. Indexversion, ZIP-Pfad, Größe `2763202`, MD5 `96140f4f4fee7ed04144ed26877129d8` und SHA-256 wurden über GitHub zurückgelesen und geprüft. Artwork bleibt bestehen.
- Die Installation auf CoreELEC muss erneut angestoßen und geprüft werden.

## Release 0.3.31 (18. November 2026)

- Ursache des CoreELEC-Vorfalls: Kodi ließ den HTTP-Leser nach fehlendem PCM bis zum Timeout offen; `onPlayBackEnded` ließ zusätzlich die Playerbesitzmarkierung gesetzt. Gleichzeitig war Kodis gewählter Hardwareausgang `Device not found`.
- Lokale Korrektur hält HTTP PCM bei RTP-Lücken mit zeitgetakteten Nullframes bedienbar und gleicht den Player nach Streamende über einen frischen Soloist-Status neu ab.
- Hardware-Ausgangsauswahl bleibt Kodi-Konfiguration und wird durch das Add-on nicht global verändert.
- ZIP `build/service.soloist.native-0.3.31.zip`: 14 Add-on-Dateien mit `service.soloist.native/` als äußerstem Ordner, 2.763.426 Bytes; CRC, Manifestversion, Icon/Fanart und Cache-Ausschluss geprüft. SHA-256 `dc392b06e6bd2c71a1ee0d4dbf1875970a22d1e137a2e45df41ab2afebf3758f`.
- BG-Repository-Commit `2cd55a503b1a7df4c6bce3298b611373f22471c5`. Der Feed listet nur 0.3.31; 0.3.30-ZIP und Prüfsumme wurden entfernt. Indexversion, Größe `2763426`, MD5 `866c4acce918183d8e1c8ca8a40ca78e` und ZIP-SHA-256 wurden online zurückgelesen.
- Tests wurden nicht ausgeführt. CoreELEC-Zielprüfung erforderlich; Kodi meldet weiterhin ein fehlendes Hardware-Ausgabegerät.

## Release 0.3.32 (18. November 2026)

- CoreELEC-Lauf mit 0.3.31: kein Ton; nach dem Kodi-Stop-Key wiederholte Lese-Timeouts am lokalen `/soloist.pcm`-Endpunkt. Das belegt eine blockierte oder nicht bediente HTTP-PCM-Lesestrecke, unterscheidet im Log aber nicht zwischen fehlendem RTP, Null-PCM und hängendem HTTP-Schreibweg.
- 0.3.32 setzt für HTTP-Socket-Schreibvorgänge einen 0,5-Sekunden-Timeout und protokolliert vom HTTP-Handler selbst alle fünf Sekunden gesendete PCM-/Stille-Bytes sowie RTP- und Null-/Nichtnull-PCM-Zähler. Ein festhängender Kodi-Leser führt damit zum zeitnahen Schließen der Verbindung; die Datenzeile zeigt getrennt, ob tatsächlich Nichtnull-Audio am Relay ankommt. Beim Service-Shutdown werden offene PCM-Sockets vor Kodi-Playeraufrufen geschlossen. `Player.stop()` erfolgt nur bei nachgewiesener Wiedergabe der add-on-eigenen HTTP-Quelle und wird bei stehendem/fremdem Kodi-Player ausgelassen.
- Paket ist keine bestätigte Lösung. Es wurden keine Tests ausgeführt; Kodi/CoreELEC muss Ton und Stoppverhalten noch bestätigen.
- ZIP: `build/service.soloist.native-0.3.32.zip`, 14 Dateien, 2.764.435 Bytes; äußerer Stammordner, CRC, Manifestversion 0.3.32 und Cache-Ausschluss geprüft. SHA-256: `d7c127ab3b41e9e88227954aef4728fbe60d5b600e76c9001736ec34d070ad58`. Python-AST, XML-Manifest und `git diff --check` sind sauber; keine Testsuite ausgeführt.
- BG-Repository-Commit `9a753ed2cb3809f9bc4d16408e1bf78185d7527d`. Der Feedindex bietet 0.3.32 mit 2.764.435 Bytes an; MD5 `01925171d0444c6911b24a5f35db96b3`; ZIP-SHA-256-Datei wurde online zurückgelesen. Alte 0.3.31-ZIP und Sidecar wurden aus dem Feed entfernt; Icon und Fanart bleiben bestehen.

## Release 0.3.33 (18. November 2026)

- Diagnosepaket nach erfolglosem Zieltest von 0.3.32: weiterhin kein hörbarer Ton; Kodi-Stopp hängt. Kein Audiofix behauptet.
- Jede lokale HTTP-Anfrage wird mit prozessweit eindeutiger Kennung geloggt. `HEAD` wird als Probe ohne Body, `GET` als offene PCM-Antwort erfasst. GET-Handler protokolliert Beginn, erstes erfolgreiches PCM-/Stillesample-`sendall`, Abschlussgrund, Dauer, PCM-/Stille-Bytes, verworfene Queue-Bytes und globale RTP-/PCM-Zählerstände.
- `sendall()`-Erfolg belegt nur lokale Kernelannahme, keinen Kodi-Lesezugriff oder hörbaren Ton. Keine Titel, Audioinhalte oder Zugangsdaten werden protokolliert.
- Der Nutzer berichtet, dass der manuelle Kodi-Updateweg nach Stoppen des Soloist-Dienstes problemlos funktioniert. Zielgeräte-Update zur Diagnose nur nach Stoppen des Dienstes im Kodi-Addon-Dialog installieren.
- ZIP `build/service.soloist.native-0.3.33.zip`: 14 Dateien, 2.765.078 Bytes; äußeres Add-on-Verzeichnis, Manifestversion, Artwork, CRC und Cache-Ausschluss geprüft. SHA-256 `42a42e92eb58022ff5daf628f1d735db5625a061674887cefe7b187277db7a61`; ZIP-MD5 `d0af2629b843c5c823ff1dba0039d144`.
- Tests wurden nicht ausgeführt. Python-AST, XML-Manifest, ZIP-Struktur/CRC und `git diff --check` wurden geprüft.
- BG-Repository-Commit `6a94407743d11fe3dd5ea58df04e9ecc4b880451`. Feedindex listet 0.3.33 mit 2.765.078 Bytes; `addons.xml.md5` ist `17648b7975b441e92c810ec0221b55c1`. ZIP-SHA-256-Sidecar und komprimierter Kodi-Index wurden zurückgelesen; der 0.3.32-ZIP und sein Sidecar wurden entfernt, Icon/Fanart bleiben bestehen. Paket: [service.soloist.native-0.3.33.zip](https://github.com/blauesgruen/BG-Repository/blob/main/piers/service.soloist.native/service.soloist.native-0.3.33.zip).


- 0.3.34 veröffentlicht im BG-Piers-Feed, Commit fbdc8bbe74c7a34a46bf26a626072a268c89e891. Online-Feedversion, XML-MD5 und heruntergeladene ZIP (Bytevergleich/SHA-256) geprüft. Vorversion 0.3.33 und SHA-Sidecar entfernt; Artwork erhalten. Keine Tests ausgeführt, Zielbestätigung ausstehend. Veröffentlichung auf erneuten Nutzerauftrag „fahre fort“; ein tatsächlicher Dienststopp wurde nicht ausdrücklich bestätigt, deshalb vor Installation erforderlich.

- 0.3.35 nach ausdrücklicher Bestätigung des beendeten Soloist-Dienstes veröffentlicht: BG-Piers-Commit c1797d81c60313b4ab9da375ca130444464cbad1. Feedversion, gzip/XML-Gleichheit, MD5 380b923b09f767acc0b41060b8f43514 und ZIP-Bytegleichheit/SHA-256 online zurückgelesen. ZIP 2.766.297 Bytes, SHA-256 265f87c7ff17d4753ef18e1ffe4e6bc91fc090c4f15864dd49716926c70edf95. 0.3.34-ZIP/Sidecar entfernt, Artwork erhalten. Keine Tests ausgeführt. Geschwindigkeit/Startlatenz/Stopp bleiben Zielprüfpunkte; Coverfehler im Audio-Stream-Monitor-/Skin-Pfad separat offen.

- 0.3.36 nach bestätigtem Dienststopp veröffentlicht, BG-Piers-Commit cdd6a7b3f7216e87e9448ddd3c07fe4c8174779a. Finale ZIP nach Ergänzung der Pausenanzeige: 2.766.507 Bytes, SHA-256 2a9e94075d4806ef54d4213ff36911dbff619fb98ba1c04737ec45b2a23fa73e. Online-Version, XML/gzip, MD5 07aa74f4bfd4321505988e1bc5e835ed sowie ZIP-Bytegleichheit/Sidecar geprüft. 0.3.35-ZIP/Sidecar entfernt; Artwork erhalten. GPT-6-Luna-Code-Review ohne blockierenden Befund; keine Tests ausgeführt. Startlatenz, Cover/Monitor und Modulformat bleiben offen.

- 0.3.37 nach bestätigtem Dienststopp veröffentlicht: BG-Piers-Commit 4460894cbde1c1be00cc2b7b948cc5fdfa1ce7a6. Finale ZIP 2.766.738 Bytes, SHA-256 44e8a5be4d61a47d98d3e42e06b52fcd052af7f10ac75dadcd028ba3c6eb448a. Feedversion/XML/gzip/MD5 6151a7d6682a5058038e9e3b7097b142 und ZIP-Bytegleichheit/SHA-Sidecar online geprüft. 0.3.36-ZIP/Sidecar entfernt; Monitor und Skin unverändert. Keine Tests ausgeführt.

- Nutzer betont Coverregression seit dem gemeldeten Update auf 0.3.34. Paketvergleich .33→.34 bestätigt unveränderte Coverauswahl, service.py und soloist_websocket.py; relevante Änderung ist setMimeType + setContentLookup(False) in jedem ListItem. Die Monitor-Logo-Priorität erklärt den sichtbaren Ersatz, aber allein nicht den Zeitpunkt des Auftretens. Deshalb Coverproblem nicht als ausschließlich externer Fehler abschließen: mögliche Wechselwirkung der Soloist-Änderung mit Kodi/Monitor weiter untersuchen. Keine Rücknahme der wirksamen MIME-/Inhaltsabfragekorrektur ohne Alternative; keine Monitor-/Skinänderungen autorisiert.

- 0.3.38 nach ausdrücklich bestätigtem Dienststopp veröffentlicht: BG-Piers-Commit d4743ced1e4983e5be579420af4aa3416d264401. ZIP 2,767,890 Bytes, SHA-256 d81309dc6e8fad15597e2ab5e428a78e9d155da8475e6c5f9b87350bd590b9e5. Feedversion, XML/gzip, MD5 15d0556c1b13df97f09f275069ffc2c4 und ZIP-Bytegleichheit/SHA-Sidecar online geprüft. 0.3.37-ZIP/Sidecar entfernt, Artwork erhalten. Diagnoseversion für Audioverzögerung mit HTTP-/TCP-Pufferproben und Ereignismarken; keine bestätigte Verzögerungs- oder Coverkorrektur. Keine Tests ausgeführt.

- 0.3.39 nach erneut ausdrücklich bestätigtem Dienststopp veröffentlicht: BG-Piers-Commit 7ffcb9cc32ed398d139b10f1d111f43cba638844. ZIP 2769206 Bytes, SHA-256 92915d493b37af6ffc290a84b8660fc3b5f16f82bff1a789b8790bf29c2f510c. Feedversion/XML/gzip/MD5 e55fcc53dc9ec0a6f7d5ff480df0dac0 und ZIP-Bytegleichheit/SHA-Sidecar online geprüft. 0.3.38-ZIP/Sidecar entfernt, Artwork erhalten. Lokale Pausekorrektur mit Sperre/Abschluss und bestätigtem Neuöffnen; Zielgerätprüfung und Anlaufzeitbewertung stehen aus. Keine Tests ausgeführt.

- 0.3.40: GPT-6-Luna-Review ohne konkreten Blocker im TCP-/WAV-/Pause-/Shutdown-Pfad. Offene Gerätefrage: welcher Kodi-Player-Core audio/wav über tcp wählt und wie groß die Hörlatenz bleibt. Wichtig: Kodi klassifiziert tcp weiterhin als Internetstream; es wird kein falsches IsInternetStream=false gesetzt. Der konkret geprüfte ASM-Code entscheidet enger anhand HTTP/HTTPS bzw. PVR/RTSP und hat bestehende Aufräumpfade für andere Quellen; deshalb ist die Coververbesserung plausibel, aber nicht vom Review oder Quellvergleich als Zielerfolg bewiesen. Keine Tests ausgeführt.

- Veröffentlichung vorbereitet, noch NICHT im Kodi-Feed freigegeben: ZIP-/Feed-/Prüfsummen-Blobs und Tree im BG-Repository erzeugt, vorbereiteter Commit 9cc356fb79fee886246365654123d0dad543b5ca, Tree e61433c2b64113d57867c26b6e5155d20aa127fb. Parent/main derzeit 7ffcb9cc32ed398d139b10f1d111f43cba638844. Paket 2769147 Bytes, SHA-256 1e600e6548bd134c5d61cf63a2d4b7777472c987f32bd4454ba92d1ec3c2cf77; vorbereitete XML-MD5 f0b968c273fcc5dfa6d3f56c56c18e96. Branch-Ref bewusst noch nicht bewegt: aktuelle Dienststoppbestätigung ausstehend, Frage per Nutzerabfrage gestellt. Nach Bestätigung nur main mit expected_sha=Parent auf vorbereiteten Commit setzen (kein force), anschließend online ZIP/XML/gzip/MD5 zurücklesen. Bei geändertem Head auf dessen Basis neu aufbauen. Keine neue ZIP bauen, sofern der Quellstand unverändert bleibt.

- 0.3.40 nach ausdrücklich bestätigtem Dienststopp im Kodi-Feed veröffentlicht: BG-Piers-Commit 9cc356fb79fee886246365654123d0dad543b5ca. ZIP 2769147 Bytes, SHA-256 1e600e6548bd134c5d61cf63a2d4b7777472c987f32bd4454ba92d1ec3c2cf77. Online-Feedversion/XML/gzip/MD5 f0b968c273fcc5dfa6d3f56c56c18e96 und ZIP-Bytegleichheit/SHA-Sidecar geprüft. Ältere 0.3.39-ZIP/Sidecar entfernt, Artwork erhalten. Direkter TCP-WAV-Transport; CoreELEC-Abnahme von Ton/Cover/Hörlatenz und Player-Core steht aus. Keine Tests ausgeführt.

- 0.3.41 für schnelle Feed-Freigabe vorbereitet (noch NICHT auf main): Commit dc6766b65a9a077f1cb317fc3c407e188066b354, Tree d7eafcb7b742608ff7af3fafbdfd1398141bade1, Parent/main 9cc356fb79fee886246365654123d0dad543b5ca. ZIP 2769628 Bytes, SHA-256 b959806a9132e92c2dadcada6d94916bb24b2af4e19d5ec60608cd68a555d042; Index-MD5 26105bd9821ca6518000f2b93b90fa16. Blobs/Tree/Commit im BG-Repository vorhanden, aber noch kein Ref-Update. Nach erneuter Dienststoppbestätigung main mit expected_sha=Parent auf vorbereiteten Commit setzen, dann ZIP/XML/gzip/MD5 online zurücklesen. Bei verändertem Head auf neue Basis aufsetzen. Aktuelle Anfrage zur Dienststoppbestätigung ist gestellt. Keine neue ZIP nötig, solange der Quellstand unverändert ist.

- 0.3.41 nach ausdrücklich bestätigtem Dienststopp im BG-Piers-Feed veröffentlicht: Commit dc6766b65a9a077f1cb317fc3c407e188066b354. ZIP 2769628 Bytes, SHA-256 b959806a9132e92c2dadcada6d94916bb24b2af4e19d5ec60608cd68a555d042. Online-Feedversion, XML/gzip, MD5 26105bd9821ca6518000f2b93b90fa16, ZIP-Bytegleichheit und SHA-Sidecar geprüft. 0.3.40-ZIP/Sidecar entfernt, Artwork erhalten. Behebt lokalen fatalen TCP-Rückstauabschluss; CoreELEC-Dauerlaufprüfung steht aus. Keine Tests ausgeführt.

- 0.3.42 nach ausdrücklich bestätigtem Dienststopp im BG-Piers-Feed veröffentlicht: Commit a1dc146a11e750557236fe1c1c00d5b8bf5e2e88. ZIP 2770134 Bytes, SHA-256 5608c0a1f4e532a02b6c79570190645947923861360696de89aea9d3f7da5816. Feedversion/XML/gzip/MD5 6d54e28b0ada0bb6bee88500db69558e und ZIP-Bytegleichheit/SHA-Sidecar online geprüft. 0.3.41-ZIP/Sidecar entfernt, Artwork erhalten. Explizite VideoPlayer-Auswahl per unterstütztem Player.Open; keine globale Kodi-Änderung. CoreELEC-Prüfung auf einen TCP-Reader pro Start, kürzere Start-/Fortsetzzeit, unveränderte Metadaten/Cover/Hintergrundbilder und ausbleibende Queue-Verwerfungen steht aus. Keine automatisierten Tests ausgeführt.


### Veröffentlichung 0.3.43 – 19. November 2026

Nach aktueller ausdrücklicher Dienststoppbestätigung im BG-Piers-Feed veröffentlicht: Commit 615054f3b8aa2e29b76cc8736f917faa7a49816a, Tree 9df8173ba43485e510f222fbe2b4eb62c0b779d2. ZIP build/service.soloist.native-0.3.43.zip, 2769724 B, SHA-256 e6b22d7b7021a07a2d18b02144a31c2394fa551d4247756a1da78fc5f741e44e. Index-MD5 b37b4194a7b241761eb4dfa5cbbdcbe5. Online main-Head, Feedversion, ZIP-Pfad/Größe, XML/gzip/MD5, ZIP-Bytegleichheit und SHA-Sidecar geprüft. Alte 0.3.42-ZIP/Sidecar aus Feed-Repository entfernt; Artwork unverändert. Im Paket ändern sich gegenüber 0.3.42 nur audio.py und Manifestversion. Syntax/AST, git diff --check, Paketstamm, CRC, Artwork und Quellgleichheit geprüft. GPT-6-Luna-Review bestätigt Format-/Konvertierungs-/Queuekonsistenz ohne konkreten Blocker. Keine automatisierten Tests ausgeführt. Hörbare Verbesserung, tatsächliche Float-Dekodierung und Stabilität auf CoreELEC noch offen.


### Veröffentlichung 0.3.44 – 19. November 2026

Nach aktueller ausdrücklicher Dienststoppbestätigung im BG-Piers-Feed veröffentlicht: Commit 022363889056606cd92b2d59ee06748c4dd66b74, Tree 7fb8c359ac175bca3d2eb35f632a68f6f4f98e11. ZIP build/service.soloist.native-0.3.44.zip, 2770504 B, SHA-256 37103fe7167ced4bbe8ceb158f752bc284e730a5a7a304ba0d084d11073ac4d5. Feed-MD5 157d97bb6375997b4d7c9af0fa126f79. Online main-Head, Feedversion/Pfad/Größe, XML/gzip/MD5, ZIP-Bytegleichheit und SHA-Sidecar geprüft. Alte 0.3.43-ZIP/Sidecar entfernt; Artwork erhalten. Gegenüber 0.3.43 ändern sich im Paket nur audio.py, Manifestversion und der auf PCM verallgemeinerte Fortsetz-Diagnosetext in service.py. Syntax/AST, git diff --check, ZIP-Stamm, CRC, Artwork und Quellgleichheit statisch geprüft.

GPT-6-Luna-Review ohne konkreten Container-/Zeitstempelblocker. Sein Hinweis auf fehlende Paketdauer wurde noch vor dem Paketbau über explizite BlockGroup/BlockDuration geschlossen und nachgeprüft. Andere Unteragentenmodelle nicht eingesetzt. Tests ergänzt, nicht ausgeführt: ausdrückliche Testfreigabe weiterhin nicht erteilt; die Dienststoppbestätigung und das Weiterarbeiten ersetzen sie nicht. Zielprüfung auf kürzeren Anlauf und hörbare Seek-/Volume-Latenz, Tonqualität, Pause/Fortsetzen, Titelwechsel, Cover/Hintergrundbilder und Langzeitstabilität bleibt offen. Neue Logmarke Matroska-Zeitprobe liefert nächste PTS, Framezahl und Containerbytes zusätzlich zu den vorhandenen PCM-/RTP-/Callback-Diagnosen.


### Veröffentlichung 0.3.45 – 19. November 2026

Nach erneutem Weiterarbeitsauftrag und anschließend ausdrücklich bestätigtem Dienststopp im BG-Piers-Feed veröffentlicht: Commit e20556d39a03129c560920ebd1e94bb459ed8aa1, Tree 69b5bbdbd95e839e500a511835d9f20261de1f80. ZIP build/service.soloist.native-0.3.45.zip, 2773542 B, 15 Add-on-Dateien, SHA-256 acfc2bb924e18381d76b4138c56bd665a5e1b384c04a5b53d0374851cc3cc82d. Feed-MD5 42806a5c3b44372941a535de6e8f308c. Online main-Head, Feedversion/Pfad/Größe, XML/gzip/MD5, ZIP-Bytegleichheit, SHA-Sidecar und Übereinstimmung der neuen InputStream-Abhängigkeit/Plugin-Erweiterung zwischen Feed und ZIP geprüft. 0.3.44-ZIP/Sidecar aus öffentlichem Repository entfernt; lokale Vorgängerpakete erhalten. Artwork unverändert.

Syntax/AST, git diff --check, Manifest, ZIP-Stamm, CRC, Artwork und Quellgleichheit statisch geprüft. Keine automatisierten Tests ausgeführt; Dienststoppbestätigung war keine Testfreigabe. Beide Reviews ausschließlich GPT-6 Luna; finaler Review bestätigt kohärente MBID-Maps in allen Öffnungspfaden und keine weiteren konkret gefundenen Codeblocker. Änderungen im Paket gegenüber 0.3.44: Manifest, audio.py (gezielte Diagnose), service.py (Resolver/Metadaten-Lifecycle), stream.py (neu), resources/settings.xml (explizites RunScript fürs vorhandene Menü). Kein Kodi-/CoreELEC-/ASM-/Skin-Patch und kein eigener C++-Build.

Zielprüfung noch offen: bestätigte Auswahl von inputstream.ffmpegdirect (auf Ziel zuvor 22.2.11.2), echte Realtime-Klassifikation, erster Titel/Interpret/Cover bereits beim Start, Interpreten-Hintergrund, hörbare Seek-/Volume-Reaktion, Tonfehler/Verlustzähler, Pause/Fortsetzen und Titelwechsel. Keine Garantie für Bilder aus nicht vorhandenen Provider-/Cache-Daten und keine native Synchronisierung der Spotify-Titelzeit. Für künftige Loglesung tail statt unbeschränktem cat verwenden, weil MCP große Ausgaben bei etwa 1 MiB abschneidet.


### 0.3.46 gebaut und Veröffentlichung vorbereitet, noch NICHT freigegeben

Paket build/service.soloist.native-0.3.46.zip, 2773756 B, 15 Dateien, SHA-256 921b4ab3a5a77c00049d09beaf4ffb4e2fafc71717238254abe33f87a6f8acc6. Syntax/AST, git diff --check, Manifest, ZIP-Stamm, CRC und Quellgleichheit geprüft; keine Tests ausgeführt. Gegen 0.3.45 ändern sich im Paket nur service.py und Manifestversion, Audio/Resolver/Artwork sind bytegleich.

ZIP-/Feed-/Prüfsummenblobs, Tree 7947505f31c800886e8e0f62a86edbf879de28d8 und Commit c6440a7c9b1b15968827d6289bd096417c84390a im BG-Repository vorbereitet. Parent/main derzeit e20556d39a03129c560920ebd1e94bb459ed8aa1; erwartete Feed-MD5 105a6fee85a2d26bae883cd12681b0b9. main wurde bewusst NICHT bewegt: aktuelle Dienststoppbestätigung fehlt, Frage wurde gestellt. Nach Bestätigung nur github_update_ref main mit expected_sha=Parent, sha=vorbereitetem Commit und force=false; dann ZIP/XML/gzip/MD5/Größe/Sidecar online zurücklesen. Bei geändertem Head neu aufbauen. Keine erneute ZIP bauen, wenn der Quellstand unverändert ist. Die frühere Stoppbestätigung galt 0.3.45; seitdem wurde auf dem Ziel wieder Musik gespielt.


### Veröffentlichung 0.3.46 – nach aktueller Dienststoppbestätigung

Vorbereiteten Commit c6440a7c9b1b15968827d6289bd096417c84390a nach erneut ausdrücklich bestätigtem Dienststopp per expected_sha=e20556d39a03129c560920ebd1e94bb459ed8aa1 und force=false auf BG-Repository main freigegeben. Keine neue ZIP gebaut. Online main-Head, Version 0.3.46, XML/gzip/MD5 105a6fee85a2d26bae883cd12681b0b9, ZIP-Pfad/Größe 2773756 B, ZIP-Bytegleichheit und SHA-Sidecar 921b4ab3a5a77c00049d09beaf4ffb4e2fafc71717238254abe33f87a6f8acc6 geprüft. Ältere 0.3.45-ZIP/Sidecar entfernt; Artwork erhalten. Keine Tests ausgeführt. Zielprüfung des korrigierten Metadatenpfads und der Hintergrundbilder steht aus; native Songzeiten bleiben separat offen.


### Veröffentlichung 0.3.47 – nach Nutzerbestätigung Bild/Ton und Dienststopp

Nach ausdrücklich bestätigtem passendem Bild/Ton in 0.3.46 und gestopptem Dienst im BG-Piers-Feed veröffentlicht: Commit a995ade6afaeae4031007d2089af494b893e01bd, Tree 19b349d90c029d8eae13f74b41ceb00d57856731. ZIP build/service.soloist.native-0.3.47.zip, 2776250 B, 15 Dateien, SHA-256 496b5f28e3d3396caaa6b73ee4b1aa201cd4da77169d58240cb739211ca9b38f. Feed-MD5 aff64c7c0116e020370b166695ac2028. Online main-Head, Feedversion/Pfad/Größe, XML/gzip/MD5, ZIP-Bytegleichheit und SHA-Sidecar geprüft. 0.3.46-ZIP/Sidecar entfernt; lokale Vorgänger für Rollback und Artwork unverändert erhalten.

Statisch geprüft: AST/Syntax aller Python-Dateien, git diff --check, Manifest, ZIP-Stamm, CRC, Artwork und Quellgleichheit. Zusätzlicher statischer AST-Vergleich mit 0.3.46 belegt identische PCM-Formatkonstanten, Matroska-Header und Clustererzeugung, _send_pcm, _queue_pcm, Pulse-Setup und Pausengate. Änderungen im Paket nur Manifest/audio.py/service.py/stream.py. Tests ergänzt, weiterhin nicht ausgeführt. Beide Reviews ausschließlich GPT-6 Luna. Kernelmetadata-Fallback und Fehlerpfad-Zeitmessungen nach Review ergänzt; kleine CLOCK_REALTIME-Sprünge ausdrücklich nicht als zuverlässig erkannt behauptet.

Zielabnahme noch offen: weiterhin passender Titel/Interpret/Cover/Bild und Ton bei Start/Titelwechsel/Pause/Fortsetzen; hörbare Bedienlatenz und kleine Tonfehler; neue RTP-Kernelprobe mit tatsächlicher Socketpuffergröße, Verfügbarkeitsflags, Kernel-Dropzähler und Alter bis Python sowie API-Aufbau-/Update-/Abfragezeiten. Unbekannte Zusatzdaten bleiben unbekannt, keine Nullverlustbehauptung bei deaktivierter/nicht verfügbarer Metadatenoption. Kein Rückwechsel auf den früher stallenden nativen RTP-Pfad, keine Puffervergrößerung, keine System-/Skin-/ASM-Änderung. Native Spotify-Titelzeit weiterhin nicht in Kodi synchronisiert.


### Veröffentlichung 0.3.48 – abgeschlossen, Zielabnahme ausstehend

Nach ausdrücklicher aktueller Dienststoppbestätigung im BG-Piers-Feed veröffentlicht: Commit e9d2092359f5a849adc7a5db07824963c9fa6fc5, Parent a995ade6afaeae4031007d2089af494b893e01bd; main per expected_sha und force=false aktualisiert. ZIP build/service.soloist.native-0.3.48.zip: 2783456 B, 17 Dateien, SHA-256 ba600645940dea1247546b40063211d9f6d2b01a15e0a0eb3c7c6d3153d3c9d8. Feed-MD5 0c77858b0a5156c8726490b91ffc7f7a. Alte öffentliche 0.3.47-ZIP/Sidecar entfernt, Artwork und andere Add-ons erhalten; lokale Vorgänger bleiben für Rollback verfügbar.

GitHub-main und Dateien am exakten Commit geprüft. Zunächst lieferte GitHub Pages noch 0.3.47; am 20. November wurde auch der von Kodi tatsächlich verwendete Pages-Feed https://blauesgruen.github.io/BG-Repository/piers/addons.xml mit 0.3.48 zurückgelesen. Dort XML/gzip-Gleichheit, MD5, ZIP-Pfad/Größe, ZIP-Bytegleichheit zum lokalen Paket und SHA-Sidecar bestätigt. Update jetzt über Kodi verfügbar, keine manuelle ZIP-Kopie nötig.

Statische Prüfung: AST/Syntax, git diff --check, Manifest, Paketstamm, CRC, Quellgleichheit und beide Artwork-Dateien. Kritische PCM-/Matroska-/RTP-/Pausefunktionen gegenüber 0.3.47 per AST unverändert bestätigt. Neue Prozess-/IPC- und Seek-Regressionstests ergänzt, aber entsprechend Nutzeranweisung NICHT ausgeführt. GPT-6-Luna-Reviews durchgeführt. Keine Behauptung einer bestandenen CoreELEC-Laufzeitprüfung der neuen Prozessgrenze; System-Python-READY, Audioqualität, Volume/Seek, Übergänge/Bilder, Pause/Fortsetzen und Dienststopp sind die nächsten Zielprüfpunkte. Native korrekte Songzeiten und die zusätzliche Kodi-Live-Reserve bleiben offen. Im Soloist-Quellrepository keine neuen Commits/Pushes; vorhandener uncommitteter Stand bleibt erhalten.

## Lokaler Kandidat 0.3.49 und Windows-Git-Übergabe

Native Queue-Nachbarn sind lokal implementiert; Zielabnahme und Feed-Veröffentlichung stehen aus. 20 Queue-, 3 Resolver- und 54 Runtime-/Lifecycle-Tests wurden ausdrücklich erlaubt und bestanden. Hauptordner wegen gleichzeitigem Nutzer-Merge unverändert lassen; Merge und Push erledigt der Nutzer selbst über Windows/Netzlaufwerk. Vor einer Übernahme uncommittete frühe Queue-Dateien sichern. Separater Korrekturcommit 57f6346 beseitigt die im Nutzer-Merge d56ebdf committed Konfliktmarker und stellt den aktuellen Quellstand wieder her. Anschließend den Queue-Commit übernehmen. Keine alte 0.3.28-Seite über die aktuelle Audioimplementierung kopieren. Öffentlicher Feed weiterhin 0.3.48; dieser Eintrag ist keine Freigabe oder Behauptung eines bereits hochgeladenen Updates.


### Veröffentlichung 0.3.49 – Dienststopp bestätigt

Am 20. November 2026 nach ausdrücklicher aktueller Dienststoppbestätigung im BG-Piers-Feed veröffentlicht: Commit 64f421c8f87eb016176a6323d713776caffcb0ab, Parent e9d2092359f5a849adc7a5db07824963c9fa6fc5, Tree 68b6ea08e4465c728a83435040251ef65b4d727d. main per expected_sha und force=false aktualisiert. Kein Push oder Merge des Soloist-Quellrepositories; dessen Übernahme erledigt der Nutzer unter Windows.

Vorhandenes Paket ohne Neubau verwendet: build/service.soloist.native-0.3.49.zip, 2791948 Bytes, 18 Dateien, SHA-256 f035831ac12e2f6e025c2e2ddce4318c415921f3ed8890fb22ff7d33f7aa5f92. Feed-MD5 f20e62cc14fa3635550dedf81de72463. Alte öffentliche 0.3.48-ZIP/Sidecar entfernt; Artwork und alle anderen Add-ons unverändert erhalten, lokales Rollbackpaket bleibt. ZIP-CRC, Manifest, AST und Bytegleichheit mit Quellbranch 6e95059 vor Upload bestätigt. Online main-Head, Version/Pfad/Größe, XML/gzip/MD5 und ZIP-/SHA-Gleichheit am exakten Commit bestätigt. GitHub Pages lieferte zunächst noch 0.3.48. Anschließend auch den tatsächlichen Kodi-Feed https://blauesgruen.github.io/BG-Repository/piers/addons.xml mit 0.3.49 geprüft: XML/gzip/MD5, Paketpfad/Größe, ZIP-Bytegleichheit und SHA-Sidecar bestätigt. Das Update ist damit über Kodi verfügbar.

Gezielte Tests waren ausdrücklich erlaubt: 20 Queue-, 3 Resolver- und 54 Runtime-/Lifecycle-Tests bestanden. Keine vollständige Projektsuite. Native Vor-/Zurück-Steuerung und natürliche Titelwechsel brauchen die dokumentierte CoreELEC-Abnahme; native Songzeiten bleiben ungelöst. inputstream-player=videodefaultplayer ist sowohl auf nativen Playlist-Einträgen als auch im Resolver gesetzt, damit Previous nicht zum Audio-Defaultplayer zurückfällt. Keine Änderungen an Kodi, Skin oder anderen Add-ons.

### Lokales Folgepaket 0.3.50 nach fehlgeschlagener Navigation in 0.3.49

Noch nicht veröffentlicht. Enthält die Ursachenbehebung für nicht erkannte Previous-Neustarts (veralteter Rohanker), ungültig werdende Resolveradressen, nicht erneut auflösbaren ursprünglichen Starteintrag und falsche Nachbarzuordnung während des Umbaus. Stabile versionierte Slots, bestätigtes Swap/Retag, gemeinsame Soloist-Positionsschätzung und wahrheitsgemäßer Current-Track-Pfad bei unbestätigter Aktion. Details und Logbelege im Etappe-4/5-Dokument. Native Songzeiten unverändert offen.

Paket build/service.soloist.native-0.3.50.zip: 2794034 Bytes, 18 Dateien, SHA-256 57ca00d46f1b10931bc45512407351698f13037202594998f6eb0b831f6edc20. ZIP/CRC/Manifest/Quellgleichheit und AST/Diff geprüft. 33 Queue-, 3 Resolver-, 54 Runtime- und 4 Service-/Strukturtests im freigegebenen gezielten Umfang bestanden; keine vollständige Projektsuite. Die vier zusätzlichen Service-/Strukturtests prüfen den geänderten Service-Start-/Shutdown-Pfad einschließlich Queue-Cleanup. GPT-6-Luna-Reviews durchgeführt; konkrete Swap-Race aus dem Review durch Current-Track-Pfad ohne Skip während einer ausstehenden Mutation und einen passenden Regressionstest behoben. ACKs enthalten in Soloists API weiterhin nur den Befehlsnamen; die Zuordnung ist lokale Bestätigungsdiagnose, während tatsächliche Navigation unabhängig anhand des Ziel-/Positionszustands bestätigt wird.

Vor einer Feedfreigabe ist ein neuer ausdrücklich bestätigter Dienststopp nötig. Der bestätigte Stopp vor 0.3.49 wurde durch den Zieltest überholt. Am Hauptordner, Nutzer-Merge und Source-Push wurde nichts geändert. Korrekturbranch codex/native-queue-fix-0.3.50 enthält die lokalen Code-/Dokumentationsänderungen; Veröffentlichung im BG-Feed ist ein eigener Schritt.


### Veröffentlichung 0.3.50 – aktuelle Dienststoppbestätigung

Nach erneuter ausdrücklicher Dienststoppbestätigung am 20. November 2026 im BG-Piers-Feed freigegeben: Commit c51688b6382f80b5297b16320917dde07c75a274, Parent 64f421c8f87eb016176a6323d713776caffcb0ab, Tree df592a412200d6e21b767bd4d7882f19c048c7c7; main per expected_sha und force=false bewegt. Keine Änderungen am Nutzer-Hauptordner und kein Push/Merge des Soloist-Quellrepositories. Lokaler Korrekturcommit b000d09 bleibt im Branch codex/native-queue-fix-0.3.50.

Vorhandenes Paket ohne Neubau hochgeladen: build/service.soloist.native-0.3.50.zip, 2794034 Bytes, 18 Dateien, SHA-256 57ca00d46f1b10931bc45512407351698f13037202594998f6eb0b831f6edc20. Feed-MD5 906073e643661d1f03dcee19ac13fc15. Alte öffentliche 0.3.49-ZIP/Sidecar entfernt; andere Add-ons und Artwork unverändert, lokale ältere Pakete bleiben für Rollback. GitHub-Commit online auf Manifest/Pfad/Größe, XML/gzip/MD5 und ZIP-/SHA-Bytegleichheit geprüft. Der tatsächliche Kodi-Pages-Feed lieferte zunächst 0.3.49. Anschließend auch dort 0.3.50 mit XML/gzip/MD5, Paketpfad/Größe, ZIP-Bytegleichheit und SHA-Sidecar bestätigt. Update über Kodi verfügbar.

Gezielte Tests ausdrücklich freigegeben und bestanden: 33 Queue, 3 Streamresolver, 54 Runtime/Lifecycle, 4 Service/Struktur; insgesamt 94, keine vollständige Projektsuite. Code-/Logursache und Reviewkorrektur im Etappe-4/5-Dokument festgehalten. Keine CoreELEC-Abnahme von 0.3.50 behaupten. Native Titelzeiten bleiben offen; bestehende Audiofunktionen/-klassen AST-identisch gegenüber 0.3.49. Nächste Zielprüfung: Previous bei weit gespieltem Titel mit altem Positionsanker, richtige drei Titel nach aktuellem Neustart, zweites Previous tatsächlich zum Vorgänger und anschließendes Next ohne Wiedergabestopp; schnelle Aktion während Swap, natürlicher Übergang und Pause/Fortsetzen.


### Lokales Korrekturpaket 0.3.51 – bereits aufgelöste native Slots

Noch nicht veröffentlicht. Erkennt den Kodi-Started-/AVStarted-Pfad für eigene Slots auch ohne erneuten Resolver. Frischer Soloist-Status und Queue, höchstens ein relativer Skip, Ziel- und AV-Bestätigung getrennt, kein zusätzlicher Player.Open. Resolver-Pfad wird nicht doppelt gesteuert. Eigene Quelle/Playlist und Ursprungspfad werden nach Started im Service gelesen; frühes bestätigtes Recenter hält den aktuellen Dreierslot mittig. Audio-Worker, PCM und WebSocket-Transportdateien bytegleich zu 0.3.50.

Paket build/service.soloist.native-0.3.51.zip: 2796250 Bytes, 18 Dateien; SHA-256 a8a18ebd83d17332620f20c371cc8c48244294f5abc581e94d5a28689ac253ea. ZIP/CRC/Manifest/AST/Quellgleichheit und Diff geprüft. 49 Queue-, 3 Resolver-, 54 Runtime-/Lifecycle- und 4 Service-/Strukturtests im gezielt freigegebenen Umfang bestanden: 110, keine vollständige Projektsuite. GPT-6-Luna-Reviews durchgeführt; Insert-Grant-Fenster geschlossen. Native AV-Ereignisse enthalten keine Reader-ID, lokale Generation ersetzt diesen fehlenden API-Vertrag nicht; überlappende schnelle Aktionen brauchen Zielprüfung. Der letzte Stoppauslöser in 0.3.50 bleibt offen.

Aktuelle ausdrückliche Dienststoppbestätigung liegt aus der Rückmeldung zum letzten Test vor; seither keine neue Wiedergabe gemeldet. Keine erneute Bestätigung allein wegen verstrichener Bearbeitungszeit verlangen. Quellcode im getrennten Branch codex/native-queue-cache-0.3.51 committen; Source-Merge und -Push bleiben beim Nutzer. Danach vorgesehenen GitHub-MCP-Feedweg verwenden, tatsächlichen Pages-Feed nachprüfen und Vorgänger-ZIP nur öffentlich entfernen.


### Veröffentlichung 0.3.51 – Kodi-Feed bestätigt

Nach fortbestehender ausdrücklicher Dienststoppbestätigung veröffentlicht: BG-Commit b0251eaedd5e25536d04fcf53cf4c12e9d1fa1c7, Parent c51688b6382f80b5297b16320917dde07c75a274, Tree 5883981be149e17b530f6e4d13b855bb12580564. main per expected_sha und force=false aktualisiert. Das bereits gebaute Paket ohne Neubau verwendet: 2796250 Bytes, 18 Dateien, SHA-256 a8a18ebd83d17332620f20c371cc8c48244294f5abc581e94d5a28689ac253ea. Feed-MD5 6a503dc70bf49345d52be28c83c72026.

GitHub-Commit und tatsächlicher Kodi-Pages-Feed online geprüft: Version 0.3.51, Pfad/Größe, XML/gzip/MD5 und ZIP-Bytegleichheit/SHA-Sidecar. Alte öffentliche 0.3.50-ZIP/Sidecar entfernt, andere Add-ons und Artwork erhalten; lokale Vorgänger bleiben für Rollback. Update über Kodi verfügbar. Source-Implementierungscommit 3d5ee7e lokal im Branch codex/native-queue-cache-0.3.51; kein Source-Push oder Merge, Nutzer-Hauptordner bleibt unberührt.

110 gezielte Tests bestanden (49 Queue, 3 Resolver, 54 Runtime/Lifecycle, 4 Service/Struktur), keine vollständige Projektsuite. Noch keine CoreELEC-Abnahme. Zielprüfung: wiederholtes Next/Previous über bereits zuvor gespielte Slots, aktuelle/benachbarte Titel richtig, keine ungewollten Stopps, schnelle Folgeaktion während Wechsel, natürlicher Titelwechsel sowie echte Pause/Stopp. Native Songzeiten bleiben offen. Genauer letzter Stoppauslöser des 0.3.50-Laufs bleibt ebenfalls offen; keine vorgetäuschte Reader-Epoch-Schnittstelle und kein pauschales Stop-Ignorieren.


### Kandidat 0.3.52 – aktueller Dienststopp bestätigt

Queue-Steuerung und Playerstart entkoppelt; bis 21 echte Einträge ohne Swap, höchstens 20 Folgeaktionen seriell, keine Änderung am Audiotransport. 131 gezielte Tests bestanden; keine vollständige Projektsuite, keine CoreELEC-Abnahme. Nutzer hat auf „Weiter“ erneut ausdrücklich bestätigt: Dienst ist gestoppt. Einmal bauen, Paket validieren, lokal committen und über den dokumentierten GitHub-MCP-Weg freigeben; Quelle nicht pushen/mergen. Vorversion nur öffentlich aus dem Feed entfernen, lokal für Rollback behalten. Veröffentlichung erst nach bestätigtem GitHub-Ref-Update und tatsächlicher Pages-Prüfung behaupten.


### Veröffentlichung 0.3.52 und erste Zielrückmeldung

BG-Commit 70b430bb7e77f5f178fefd29e06c1e27e319b5ca, Parent b0251eaedd5e25536d04fcf53cf4c12e9d1fa1c7, Tree 665efe15acdf1f5d887a45d4f9bc41aab4624d9c. main mit expected_sha und force=false aktualisiert. Bestehendes geprüftes Paket ohne weiteren Neubau: 2795526 Bytes, 18 Dateien, SHA256 e9406b77dc60b6746a76dd86546b3fa57bb23c5781d7ee371c7427565aa0ed34; Feed-MD5 33269148ebeded728477a46215f975c3. GitHub und anschließend tatsächlicher Kodi-Pages-Feed mit Version/Pfad/Größe/XML/gzip/MD5/ZIP-Bytegleichheit/SHA bestätigt. Öffentliche 0.3.51-ZIP/Sidecar entfernt, Artwork und alle anderen Add-ons erhalten; lokale Vorgänger bleiben. Lokaler Source-Commit d8d3314, Branch codex/native-control-0.3.52; kein Source-Push/Merge.

Nutzer hat 0.3.52 inzwischen getestet: bisher kein unbeabsichtigter Abbruch, Skip etwas verbessert, aber nicht flüssig und Titelinformationen beim Springen instabil. Zusätzlich Soloist-Meldung beim Filmstart. Aktuelles Log ab 19:19 enthält installierte 0.3.52 und Filmstart 19:44:01.384 (fremde Quelle), AV19:44:04.896 ebenfalls fremd, 19:44:11.501 unnötige Soloist-Recovery-Anfrage und 19:44:12.002 deren Verwerfen mangels aktiver Soloist-Wiedergabe. Ursache im Code: Started-Callback setzt unabhängig vom Playerbesitz reader_deadline; fremdes AV räumt sie nicht auf. Eigene Kontrolle darf für fremde Medien keine Deadline, Fehlermeldung oder Recovery anlegen.

Neue Wiedergabe und Filmstart heben die frühere Dienststoppbestätigung für weitere Feed-Updates auf. 0.3.52 bleibt veröffentlicht; Folgekorrektur erst konkret vorbereiten, dann erneut aktuellen Dienststopp bestätigen lassen. Die instabile Titelanzeige bleibt getrennt zu analysieren. Keine Stabilitätsfreigabe.


### Paket 0.3.53 fertig – wartet auf neuen Dienststopp

Lokaler Implementierungscommit 9ae2dfb auf codex/source-ownership-0.3.53. Paket build/service.soloist.native-0.3.53.zip ist fertig: 2795943 Bytes, 18 Dateien, SHA256 3eb2b9db1723f421cf7c0cb38da50b64c4e08bdd92bc6129dfbe98e116543295. Manifest/AST/CRC/Stammordner/Artwork und Bytegleichheit aller ZIP-Dateien zum lokalen Quellstand geprüft. Audio-/Worker-/Pulse- und WebSocket-Dateien sind gegenüber 0.3.52 bytegleich. 139 gezielte Tests bestanden, keine vollständige Projektsuite und keine 0.3.53-CoreELEC-Abnahme.

Die neue Dienststoppfrage wurde nach Fertigstellung des Pakets gestellt. Bis zur Antwort bleibt der Feed auf 0.3.52. Bei ausdrücklicher neuer Bestätigung vorhandenes Paket ohne Neubau über GitHub MCP veröffentlichen, genaue aktuelle Parent-Ref vorher lesen/expected_sha verwenden, öffentliche 0.3.52-ZIP/Sidecar entfernen und tatsächlichen Kodi-Pages-Feed samt ZIP prüfen. Source nicht pushen oder mergen. Keine bloße Zeitüberschreitung als Zustimmung behandeln.


### Veröffentlichung 0.3.53 – erneuter Dienststopp bestätigt

Auf neue ausdrückliche Bestätigung „Soloist ist gestoppt“ veröffentlicht. BG-Commit 60eca1098fa9ca92448603a53640ac8c36701256, Parent 70b430bb7e77f5f178fefd29e06c1e27e319b5ca, Tree a20dca41937a093e963e312eb44910e8653445ee. main mit expected_sha und force=false aktualisiert. Das bereits fertige Paket ohne Neubau verwendet: 2795943 Bytes, 18 Dateien, SHA256 3eb2b9db1723f421cf7c0cb38da50b64c4e08bdd92bc6129dfbe98e116543295. Feed-MD5 1ff9afd7869811f224fa204f84247a22.

GitHub-Commit sowie anschließend tatsächlicher Kodi-Pages-Feed geprüft: Version 0.3.53, Paketpfad/Größe, XML/gzip/MD5 und ZIP-Bytegleichheit/SHA-Sidecar bestätigt. Öffentliche 0.3.52-ZIP/Sidecar entfernt; Artwork und andere Add-ons erhalten, lokale Vorgänger bleiben für Rollback. Kein Source-Push oder Merge; Implementierungscommit 9ae2dfb bleibt lokal auf codex/source-ownership-0.3.53. Update über Kodi verfügbar.

139 gezielte Tests waren bereits bestanden; bei Veröffentlichung nicht erneut ausgeführt. Paketintegrität erneut geprüft. Keine CoreELEC-Abnahme von 0.3.53: Film-/Radiostart ohne Soloist-Meldung, aktuelle Titelinfos bei schnellen Sprüngen, Pause/Fortsetzen und Rückkehr aus fremden Medien sind die nächsten Zielprüfungen. Native Songzeiten und die Kodi-Neuöffnung pro nativer Titelauswahl bleiben offen.


### Paket 0.3.54 bereit – Veröffentlichung wartet auf Dienststopp

service.soloist.native-0.3.54.zip: 2797820 Bytes, 18 Dateien, SHA256 eb2e7b75063e9805f0cd121077a207734a922b269002c6055efab8f56f889347. Manifest/AST/CRC/Stammordner/Artwork/Quellgleichheit geprüft. 164 gezielte Tests bestanden; keine vollständige Projektsuite und keine CoreELEC-Abnahme. Vorhandenes Paket ohne Neubau veröffentlichen, sobald der Nutzer erneut ausdrücklich den beendeten Soloist-Dienst bestätigt. Sein letzter Wiedergabestopp im0.3.53-Lauf ist keine solche Dienststoppbestätigung. Feed bis dahin0.3.53. Source weder pushen noch mergen.


### Veröffentlichung 0.3.54 – Dienststopp erneut bestätigt

Nach neuer ausdrücklicher Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit ace2efd3eab3faeb33d88773ecb6c96cc9545b59, Parent60eca1098fa9ca92448603a53640ac8c36701256, Tree7a3dce283b7f6b9a4dbdf189051ae62589adea04; main mit expected_sha und force=false aktualisiert. Bestehendes Paket ohne Neubau verwendet:2797820Bytes,18Dateien,SHA256 eb2e7b75063e9805f0cd121077a207734a922b269002c6055efab8f56f889347. Feed-MD5 07dcf884a3930ffc173efcfe78f3a425.

GitHub-Commit und danach tatsächlicher Kodi-Pages-Feed auf Version/Pfad/Größe/XML/gzip/MD5 sowie ZIP-Bytegleichheit/SHA-Sidecar geprüft. Öffentliche0.3.53-ZIP/Sidecar entfernt, Artwork und andere Add-ons erhalten; lokale ältere Pakete bleiben für Rollback. Source-Implementierungscommit ac920e2 bleibt lokal auf codex/transition-order-0.3.54; kein Source-Push oder Merge. Update über Kodi verfügbar.

164 gezielte Tests waren bestanden, bei dieser Veröffentlichung keine erneuten Testläufe. Paketintegrität erneut bestätigt. Noch keine CoreELEC-Abnahme: KodiNext/Previous mit hörbarem/angezeigtem Zwischentitel, begrenzte Folgeaktionen, separat Handy-Seek, Pause/Fortsetzen und fremder Filmstart prüfen. Native Songzeiten, PCM-Trackidentität und die vorab nicht abfangbare Öffnung bereits aufgelöster Kodi-Slots bleiben offen. Keine Stabilitätsfreigabe.


### Veröffentlichung 0.3.55 – 21. November 2026

Nach erneuter ausdrücklicher Dienststoppbestätigung veröffentlicht. BG-Commit 290203c7420b5a4a63888daf68329b45781d2677, Parent ace2efd3eab3faeb33d88773ecb6c96cc9545b59, Tree 397c5d27a484ec193bd3ff88621644d57af98e20. ZIP unverändert aus dem geprüften Build: 2798401 Bytes, SHA256 9049a49b4dd5cc3c78668188c65dd6c291396f65b17f514041d51eabb256bf2f; XML-MD5 388ce17a35ec6d6e1f84d71cce8780dc. Nur Soloist-Paket/Prüfsumme und XML/gzip/MD5 aktualisiert, alte öffentliche 0.3.54-ZIP/Prüfsumme entfernt; lokale Archive, Artwork und andere Add-ons erhalten. Ref mit expected_sha und force=false aktualisiert. Raw-Commit-Dateien samt exakter ZIP-Bytegleichheit geprüft. Auch der tatsächliche Kodi-Pages-Feed liefert 0.3.55: Version/Pfad/Größe, XML/gzip/MD5 und ZIP-Bytegleichheit/SHA erfolgreich bestätigt.

Quellimplementierung lokal in 0a9fcf9 auf codex/control-latency-0.3.55; kein Source-Push oder Merge. 171 gezielte Tests bestanden, keine weiteren Testläufe bei Veröffentlichung. Keine CoreELEC-Abnahme von0.3.55; native Songzeiten, übrige Kodi-Öffnungs-/Previous-Latenz und Artist-Slideshow bleiben offene Zielprüfpunkte.


### Veröffentlichung 0.3.56 – 22. November 2026

Nach erneuter ausdrücklicher Dienststoppbestätigung veröffentlicht. BG-Commit f6d344458015fd0b2a2ec6182ce197028c7d71b9, Parent 290203c7420b5a4a63888daf68329b45781d2677, Tree f1c122e508d22ee44addfff2265763d6dcc0722b. ZIP unverändert aus dem geprüften Build: 2799075 Bytes, SHA256 424d2b5c720cd8d3c8a42836e8d1a5a8533dc86522f5da5279b2a36170f71154; XML-MD5 900ea936dba61549d0628b7a4f5e6f19. Remote-Ausgangsindex vor Veröffentlichung bytegleich mit der vorbereiteten Basis geprüft. Nur Soloist-ZIP/Prüfsumme und XML/gzip/MD5 geändert, alte öffentliche0.3.55-ZIP/Prüfsumme entfernt; lokale Archive, Artwork und andere Add-ons erhalten. Ref mit expected_sha und force=false aktualisiert. Raw-Commit-Dateien einschließlich ZIP-Bytegleichheit geprüft. Auch tatsächlicher Kodi-Pages-Feed0.3.56 bestätigt: Version/Pfad/Größe, XML/gzip/MD5 sowie ZIP-Bytegleichheit/SHA erfolgreich geprüft.

Quellimplementierung lokal in9af474e auf codex/native-selection-0.3.56; kein Source-Push/Merge. 186 gezielte Tests zuvor bestanden, keine weiteren Tests bei Veröffentlichung. CoreELEC-Abnahme offen: erste native Auswahl beim Aufbau, Next/Previous und Reaktionszeiten, App-Bedienung und Pause/Fortsetzen. Native Cache-Neuöffnung/Previous-Semantik, Songzeiten und native Kodi-Hintergrundbilder bleiben offen. Diese Version enthält keine Fanart-/Hintergrundbildkorrektur.


### Veröffentlichung 0.3.57 – 22. November 2026

Nach bestätigtem Dienststopp und anschließendem ausdrücklichem Ja zu den Bild-/Resolver-Tests veröffentlicht.182 gezielte Tests bestanden, bei der Veröffentlichung keine weiteren Testläufe. BG-Commit62115af48d29080a3051c03c8045c8f11a9b52ed, Parentf6d344458015fd0b2a2ec6182ce197028c7d71b9, Treeb0c94fce9776aef8ef87e432ab778c127f8fcdf3. ZIP aus unverändertem geprüften Build:2802727 Bytes,19 Dateien; SHA256e4d6c49c8d6f2370d8eb9402b0b23e56dd1a62bfc752a9acefe3b382c83f3972; XML-MD507b600d01d2ef9fa688c22457b2676f9. Remote-Ausgangsindex vor Veröffentlichung mit vorbereiteter Basis bytegleich geprüft. ZIP/Prüfsumme und XML/gzip/MD5 aktualisiert, alte öffentliche0.3.56-ZIP/Prüfsumme entfernt; lokale Archive, Artwork und andere Add-ons erhalten. Ref mit expected_sha und force=false aktualisiert. Raw-Commit samt ZIP-Bytegleichheit bestätigt. Auch tatsächlicher Kodi-Pages-Feed0.3.57 bestätigt: Version/Pfad/Größe, XML/gzip/MD5 und ZIP-Bytegleichheit/SHA erfolgreich geprüft.

Quellimplementierung775b3e4, Ursachen-Dokumentation5f7d849, Prüf-/Paketdokumentation1c84046, Branch codex/library-fanart-0.3.57; kein Source-Push/Merge. Keine CoreELEC-Abnahme: deaktivierte ArtistSlideshow, bekannter DB-Künstler mitFanart, dann Künstler ohneBild und zurück; Spotify-Cover und App/Kodi-Steuerung/Pause/Fortsetzen prüfen. Native Songzeiten und Previous-/Cache-Semantik weiterhin offen. Frühere Angaben zu ausstehender Testfreigabe und fehlenderZIP sind historisch.

### Veröffentlichung 0.3.58 – 22. November 2026

Nach ausdrücklicher Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit 17c2fac, Parent 62115af48d29080a3051c03c8045c8f11a9b52ed. Erstmals per Shell-git über gh-Login im Container (normaler Push ohne Force, schlägt bei geändertem Head fehl) statt GitHub-MCP. ZIP unverändert aus dem geprüften Build: 2804873 Bytes, 19 Dateien, SHA256 50f0d1c9fc4ee6ddffa405fb46300f6d8b17394b674ddb8a9a511d457a8804e6; XML-MD5 0ff921ebeb8abb9db9e94088ea4bbfe6. Nur Soloist-ZIP/Prüfsumme und XML/gzip/MD5 geändert, öffentliche 0.3.57-ZIP/Prüfsumme entfernt (404 bestätigt); Artwork und andere Add-ons erhalten. GitHub-Raw-Dateien und tatsächlicher Kodi-Pages-Feed bytegleich zurückgelesen.

Quellstand: Branch codex/process-output-0.3.58 (Commit 3245453) in main gemergt (0f0e955) und nach origin gepusht; Add-on-Dateien auf main bytegleich mit der ZIP. Keine Tests bei Veröffentlichung ausgeführt (196 gezielte Tests zuvor bestanden). Keine CoreELEC-Abnahme; Langlauf über die bisherige Ausfallzeit steht aus.

### Veröffentlichung 0.3.59 – 22. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit bdfb727, Parent 17c2fac. ZIP 2805437 Bytes, 19 Dateien, SHA256 074b3a7881063f3eb2902e5fbb8d07249f6ed3fe25b9841d1fb69cc43eeffec9; XML-MD5 c830f24d8b16d4e1022df5109fe2a7f0. Gegenüber 0.3.58 nur addon.xml, menu.py und beide strings.po geändert (Quellcommit 3098e02): Menü ohne Wiedergabe/Pause/Vorheriger/Nächster, Update-Dialog-IDs korrigiert, de_de-msgids auf Englisch (Kodi zeigte deutsche Menüpunkte sonst englisch), ungenutzte Texte entfernt. 0.3.58-ZIP/Prüfsumme bewusst noch im Repository belassen, weil auf dem Gerät eine 0.3.58-Installation als hängend gemeldet wurde; nicht mehr im Index. Kodi-Pages-Feed bytegleich zurückgelesen. 235 Tests: 1 vorbestehender Fehler (test_audio_process playback_gate), sonst grün. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.60 – 22. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit f03eee0, Parent bdfb727. ZIP 2806738 Bytes, 19 Dateien, SHA256 9098782aa9f41b51fdaf374d4129a721894b6b8d02f0a48157848c4ca8c086db; XML-MD5 e02a82ef648759e4a1742e9dbdf07b9e. Quellcommit a68a89d: Audiodiagnose standardmäßig aus; gesunde Wiedergabe nur noch minütlich und bei Titelwechsel zusammengefasst, Auffälligkeiten sofort und alle 30 s plus Erholungszeile; RTP-Zeilen zusammengelegt; Soloist-SDK-Zeilen ohne ANSI-Codes, UTC-Uhr und Polsterung. Öffentliche 0.3.58- und 0.3.59-ZIPs samt Prüfsummen entfernt (404 bestätigt). Kodi-Pages-Feed bytegleich zurückgelesen. 240 Tests, 1 vorbestehender Fehler (test_audio_process playback_gate). Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.61 – 22. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit 57385aa, Parent f03eee0. ZIP 2807605 Bytes, 19 Dateien, SHA256 f4e90e9c7fdfd892d021dba33759514ac30c20c1ff37a788ab92ce3f5894d0f7; XML-MD5 85700b1a64511906d87d6d478908af48. Quellcommit 0c46cdf: Songzeit-Window-Properties für Skins (docs/Skin_Zeitanzeige.md); gegenüber 0.3.60 nur addon.xml und service.py geändert. Öffentliche 0.3.60-ZIP/Prüfsumme entfernt (404 bestätigt). Kodi-Pages-Feed bytegleich zurückgelesen. 246 Tests, 1 vorbestehender Fehler. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.62 „Soloist for Spotify“ – 22. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit bceaf67, Parent 57385aa. ZIP 2807684 Bytes, 19 Dateien, SHA256 86297f8e9dd10bb0fd1dbcaa5f81c1f2de30b6ad52b50d41c18951c89a13358b; XML-MD5 5d37a030da7ee42c9d236cbec8c26a3f. Quellcommit 6155ecc: Add-on-Name „Soloist for Spotify“ statt „Kodi Soloist Native“, ID unverändert; Zusammenfassung und Beschreibung beginnen mit Spotify Connect. Feed-Eintrag aus dem neuen Manifest neu aufgebaut (Name, summary, description, Version, Größe, Pfad); Index-XML gültig, 9 Add-ons. Öffentliche 0.3.61-ZIP/Prüfsumme entfernt (404 bestätigt). Kodi-Pages-Feed bytegleich zurückgelesen. 246 Tests grün.

### Veröffentlichung 0.3.63 – 23. November 2026

Nach Bestätigung „Der Dienst ist gestoppt“ veröffentlicht. BG-Commit 78f00ee, Parent bceaf67. ZIP 2808443 Bytes, 19 Dateien, SHA256 cbceb4a7c81a1ed13f01995cc90da422308ae7507b908463f30238b52f2338fe; XML-MD5 0f7c5de93092bc8b831ba99f6523387a. Gegenüber 0.3.62 nur addon.xml, queue_bridge.py und stream.py geändert (Quellcommit bf03417): Playlist-Sprung nach vorne als serielle, einzeln bestätigte skip_next; Playlist mit 1 vergangenem und bis zu 10 kommenden Titeln. 0.3.62-ZIP/Prüfsumme entfernt (404 bestätigt); Artwork und andere Add-ons erhalten. Kodi-Pages-Feed bytegleich zurückgelesen. 254 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.64 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. Erster BG-Commit 312fd86 tauschte ZIP/Prüfsumme, ließ addons.xml aber auf 0.3.63 (fehlerhafte Größenabfrage im Skript, Abbruch nicht erkannt); Korrekturcommit eae3d9c wenige Minuten später, Index zeigt seitdem auf 0.3.64. In diesem Zeitfenster bot der Feed 0.3.63 mit fehlender ZIP an. ZIP 2809752 Bytes, 19 Dateien, SHA256 92295df6be80d8a317cb99c75e3e349c5852bc9eee9f1732996f0be8cfd5ac02; XML-MD5 753c8507658cfc075d12c3c8daa39cfe. Quellcommit 3a022ab: Sprung ab 2 Zeilen mit Soloist-Pause, schnellere Schritte. Kodi-Pages-Feed bytegleich zurückgelesen. 258 Tests bestanden. Keine CoreELEC-Abnahme. Für künftige Releases: Indexänderung vor dem Commit prüfen (Skript bricht bei fehlgeschlagener Ersetzung ab).

### Veröffentlichung 0.3.65 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit 82776b1, Parent eae3d9c. Index vor dem Commit geprüft (Ersetzungen gezählt, Skript bricht sonst ab). ZIP 2809841 Bytes, 19 Dateien, SHA256 6e7b6ec8ae82f9d444a44fa22cff3c92503e72fe8b53a2bcf38c445ab8a42888; XML-MD5 1fc29bd1d286c23a0b21612499b413c9. Quellcommit 3da57c2: wartende Resolveranfrage eines Sprungs wird während der eigenen Soloist-Pause nicht mehr abgelehnt. 0.3.64-ZIP/Prüfsumme entfernt (404 bestätigt). Kodi-Pages-Feed bytegleich zurückgelesen. 258 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.66 – 23. November 2026

Nach Bestätigung „Der Dienst ist gestoppt“ veröffentlicht. BG-Commit 6c64f5e, Parent 82776b1. Index vor dem Commit geprüft. ZIP 2810124 Bytes, 19 Dateien, SHA256 61d1a6b4223a6e7b492d12ddf01262aa7925b2b893ebd3868949105179edc677; XML-MD5 137a57aa271d097ea0762ae38b1d0d2e. Quellcommit 24f4b07: Kodi-Zurück führt immer zum vorherigen Titel (zweites skip_prev nach bestätigtem Neustart). 0.3.65-ZIP/Prüfsumme entfernt (404 bestätigt). Kodi-Pages-Feed bytegleich zurückgelesen. 258 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.67 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit nach 6c64f5e (siehe BG-Repository-Log). Index vor dem Commit geprüft. ZIP 2810660 Bytes, 19 Dateien, SHA256 f177c5bfce612f83579315743a4ea68ab5a70085533a9dd7d233ca095d223466; XML-MD5 615ff57be9710b0fae879ca3d2b5bbb8. Quellcommit a92ff02: Diagnose für fehlenden vorherigen Playlist-Eintrag, keine Verhaltensänderung. 0.3.66-ZIP/Prüfsumme entfernt. 261 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.68 – 23. November 2026

Nach Bestätigung „ja“ (Dienst gestoppt) veröffentlicht. BG-Commit cae5beb, Parent 1baddf8. Index vor dem Commit geprüft. ZIP 2812119 Bytes, 19 Dateien, SHA256 4c0cfabd054200004044eb144f3fbceac175fb13ab8da0234fe6fad3a0e608a0; XML-MD5 f73acb28e9f4356409c51ed2f6f44ab8. Quellcommits 5f3c58f und b1f4841: Playlist-Auswahl bei gestoppter Kodi-Wiedergabe und pausiertem Soloist; kein Neubeschriften unveränderter Playlist-Einträge (Flackern). 0.3.67-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 271 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.69 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit c0feb81, Parent cae5beb. Index vor dem Commit geprüft. ZIP 2812354 Bytes, 19 Dateien, SHA256 c8bb9a8fb07baaa2cf8bda34a1b542d8500f6ae3fe65be7631a3e8708cebddb4; XML-MD5 b73ef9618ead3e5cb38289348d7a46eb. Quellcommit 2cd9b7a: Playlist-Zeilen werden vollständig beschriftet eingefügt (PlayList.add), Label im Kodi-Format „Interpret – Titel“. 0.3.68-ZIP/Prüfsumme entfernt. 274 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.70 – 23. November 2026

Nach Angabe „Der Dienst läuft nicht“ veröffentlicht. BG-Commit 7ef615e. Index vor dem Commit geprüft. ZIP 2812416 Bytes, 19 Dateien, SHA256 b38295d50051c0b55101c6d83cde94a13080fcf1e6c5dec513ab958c54a4b52f. Quellcommit 0813790: Skin-Property Soloist.Elapsed. 0.3.69-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 274 Tests bestanden.

### Veröffentlichung 0.3.71 – 23. November 2026

Auf ausdrücklichen Auftrag „Committen, pushen und veröffentlichen“ (Dienst lief laut Nutzer nicht). BG-Commit 02925fe. Index vor dem Commit geprüft. ZIP 2813116 Bytes, 19 Dateien, SHA256 19d1efb5129c07ced166fbb815d1f337f0150323880326bc5b72e43c342e6033. Quellcommit 6e56a75: nicht bedienbare Playlist-Auswahl beendet Kodis Fehlerkette sofort; Einträge einer beendeten Sitzung werden entfernt. 0.3.70-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 279 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.72 – 23. November 2026

Nach Bestätigung „ja gestoppt“ veröffentlicht. BG-Commit 41cdf28. Index vor dem Commit geprüft. ZIP 2813242 Bytes, 19 Dateien, SHA256 c72e2661bef3e936f52a4bed20592cde6efdbc49de5e390e5093c8d7f557ac2e. Quellcommit 8a14b1e: offenes Playlist-Fenster wird nach dem Einfügen neu geladen. 0.3.71-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 281 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.73 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit db39775, Parent 41cdf28. Index vor dem Commit geprüft; neben Version/Größe/Pfad diesmal auch beide Beschreibungen (de/en) aus der addon.xml übernommen. ZIP 2813478 Bytes, 19 Dateien, SHA256 7ea7448d9ae152881175c04a2293f2b0c16b5f2510f77b44477a38d9f6ec7b82. Quellcommit b995353: Beschreibung App- vs. Kodi-Bedienung, Diagnose für Playlist-Neuladen. 0.3.72-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 282 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.74 – 23. November 2026

Nach Bestätigung „dienst ist jetzt gestoppt“ veröffentlicht. BG-Commit 9559e31. Index vor dem Commit geprüft. ZIP 2813862 Bytes, 19 Dateien, SHA256 c989d02611803ae3bbb449c8434e2ed0552f9447f34768abe804d736ad33cc30. Quellcommits 82d2adb und 6471e8d: offenes Playlist-Fenster wird nach Neubeschriftung neu geladen; Fenstererkennung über aktuelle Fenster-ID und IsVisible, Fenster-/Dialog-ID im Log. 0.3.73-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 285 Tests bestanden. Keine CoreELEC-Abnahme.

### Veröffentlichung 0.3.75 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit 117580b. Index vor dem Commit geprüft. ZIP 2813912 Bytes, 19 Dateien, SHA256 0ddbca0c419d2a94fa9940787575d42d2da95a9fd4f0542f39219e8f3c13c67a. Quellcommit 956272d: offenes Playlist-Fenster nach dem Leeren eigener Einträge neu laden. 0.3.74-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 286 Tests bestanden. Zieltest 0.3.74 (18:39–18:44): Rückwechsel mit offenem Fenster erkannt und neu geladen; Wechsel weg ohne Neuladen (hiermit behoben); Titelwechsel bei offenem Fenster noch ungetestet.

### Veröffentlichung 0.3.76 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit c6f7943. Index vor dem Commit geprüft. ZIP 2814012 Bytes, 19 Dateien, SHA256 e633a615e642347f20bcb14378a6ae752e1c2464b9abf240c742c2e01957af71. Quellcommit ba87cac: offenes Playlist-Fenster wird einmal pro fertig aufgebauter Playlist neu geladen (kein zehnfaches Cover-Flackern); Tippfehler „Audiadiagnose“ korrigiert. 0.3.75-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 287 Tests bestanden.

### Veröffentlichung 0.3.77 – 23. November 2026

Nach Bestätigung „Dienst ist gestoppt“ veröffentlicht. BG-Commit b75da07. Index vor dem Commit geprüft. ZIP 2814239 Bytes, 19 Dateien, SHA256 d931f8357bbfb61b541fcd86e2793be376ffe00dcffd0cb21019ca7b9afca801. Quellcommit 2152bab: alle fehlenden Playlist-Einträge in einem Durchgang einfügen, ein Neuladen. 0.3.76-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 288 Tests bestanden.

### Veröffentlichung 0.3.78 – 23. November 2026

Nach Angabe „Der Dienst auf CoreELEC ist aus“ veröffentlicht. BG-Commit 484057d. Index vor dem Commit geprüft. ZIP 2815877 Bytes, 19 Dateien, SHA256 099d2efd6445283a3902695cd67def925c229e4ca9921af9523466fc7320d8c2. Quellcommit 7d1dbd2: Soloist-Paket je System (arm64/arm32/x86_64), Meldungen für nicht unterstütztes System und fehlendes libatomic. 0.3.77-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 298 Tests bestanden.

### Veröffentlichung 0.3.79 – 23. November 2026

Ohne Stopp-Rückfrage veröffentlicht (Nutzerfreigabe vom 23.11.2026). BG-Commit e181b46. Index vor dem Commit geprüft. ZIP 2818997 Bytes, 20 Dateien (neu: soloist_update.py), SHA256 b3f5a5904b9c5cb277d3afd2d3e0919dfa9a1595694b9bcdda83308a7572e077. Quellcommit 4c0e704: Soloist-Binary automatisch aktualisieren (90-Tage-Grenze, Exit-Code 10). 0.3.78-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 311 Tests bestanden.

### Veröffentlichung 0.3.80 – 24. November 2026

Ohne Stopp-Rückfrage veröffentlicht (Nutzerfreigabe vom 23.11.2026). BG-Commit 8a26be1. Index vor dem Commit geprüft. ZIP 2819941 Bytes, 20 Dateien, SHA256 7ad6074f8d0f45b6a26cdbd88b74c1f1c9130e2e499978cc217d93cb78c9ac0e. Quellcommit 633aed1: Fortschrittsdialog beim Soloist-Download. 0.3.79-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 315 Tests bestanden.

### Veröffentlichung 0.3.81 – 24. November 2026

Ohne Stopp-Rückfrage veröffentlicht (Nutzerfreigabe vom 23.11.2026). BG-Commit 7c127ec. Index vor dem Commit geprüft. ZIP 2820156 Bytes, 20 Dateien, SHA256 30cd8485a3b4dd3c8b766e0c8e48a02ebac0c3edbad46a7ba2c2739637f6fe28. Quellcommit d202280: Bestätigungsfenster nach Download und Start, Menüstart im Log. 0.3.80-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 318 Tests bestanden.

### Veröffentlichung 0.3.82 – 24. November 2026

Ohne Stopp-Rückfrage veröffentlicht (Nutzerfreigabe vom 23.11.2026). BG-Commit 2648bcc. Index vor dem Commit geprüft. ZIP 2820848 Bytes, 20 Dateien, SHA256 fbf7764f0a5ffa9009ae0be00eecfde3c4c1d73f44247ced9471f81c2c004685. Quellcommit 3e5dff0: PulseAudio-Prüfung vor Download und Start mit klaren Meldungen. 0.3.81-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 325 Tests bestanden.

### Veröffentlichung 0.3.83 – 24. November 2026

Ohne Stopp-Rückfrage veröffentlicht (Nutzerfreigabe vom 23.11.2026). BG-Commit 5e6ddc8. Index vor dem Commit geprüft. ZIP 2822996 Bytes, 20 Dateien, SHA256 6245e89c5d9504ed8251f407b49e436bc71b11420d34f3232606b98c0290a16e. Quellcommit 4be8bee: libatomic aus Debian 13 für Systeme ohne libatomic (LibreELEC 64 Bit). 0.3.82-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 332 Tests bestanden.

### Veröffentlichung 0.3.84 – 24. November 2026

Ohne Stopp-Rückfrage veröffentlicht (Nutzerfreigabe vom 23.11.2026). BG-Commit 034b09b. Index vor dem Commit geprüft. ZIP 2823167 Bytes, 20 Dateien, SHA256 bbc83040062befd6645bcbea0ffbf955d4a2b42c7fd164bb0be243d7b51f8823. Quellcommit ef8eb70: libatomic beim Start für vorhandenes Soloist nachladen. 0.3.83-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 334 Tests bestanden.

### Veröffentlichung 0.3.85 – 24. November 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit bcf32a5. Index vor dem Commit geprüft. ZIP 2823597 Bytes, 20 Dateien, SHA256 d13708da3fecb7102bb283e92d46a7830689a36f08ccbf16d38d4ec3bf7b8a3b. Quellcommit d010cb9: Beschreibung mit Voraussetzungen, Zusammenfassung, `<news>`; keine Codeänderung. 0.3.84-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 334 Tests bestanden.

Nachtrag 0.3.85: Der Feed-Index enthielt noch Zusammenfassung und Beschreibung von 0.3.84, weil das Veröffentlichungsskript nur Version, Größe und Pfad ersetzte (seit wann die Metadaten zurückhingen, ist nicht geprüft). BG-Commit 1344768 übernimmt den vollständigen Metadatenblock aus der addon.xml von 0.3.85 (inkl. `<news>`), Größe und Pfad unverändert; Feed bytegleich zurückgelesen. **Ab jetzt:** Bei jeder Veröffentlichung den ganzen `<addon id="service.soloist.native">`-Block aus der addon.xml der neuen Version in den Index übernehmen und nur `<size>`/`<path>` ergänzen.

### Veröffentlichung 0.3.86 – 25. November 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit f3c719e. Ganzer Metadatenblock aus addon.xml übernommen (neues Verfahren), Index vor dem Commit geprüft. ZIP 2826377 Bytes, 21 Dateien (neu: volume_sync.py), SHA256 2c8bef3ec0784c8bdda4e3869b0ea8b0385a643dc7f3a8a40c3644a0e9846f4c. Quellcommit b52f0ba: Audioweg 44,1 kHz, Spotify-Lautstärke steuert Kodi, Soloist-Stream 100 %. 0.3.85-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 344 Tests bestanden.

### Veröffentlichung 0.3.87 – 25. November 2026

Nach ausdrücklicher Freigabe („Lege die ZIP ins Repo“) veröffentlicht. BG-Commit 7d6b43f. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP 2827001 Bytes, 21 Dateien, SHA256 f9b3c7bd91dcb471945c6f8eb4ebc2ec22f7b0d29a24c1b58ac4e8e6ed22c1bc. Quellcommit 96dca4e: Soloist-Lautstärke wird vor der 16-Bit-Wandlung ausgeglichen statt zurückgesetzt (Float-Sink, inverse Verstärkung am RTP-Aufnahmestrom). 0.3.86-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 348 Tests bestanden.

### Veröffentlichung 0.3.88 – 25. November 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit 19e5ebe. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP 2827481 Bytes, 21 Dateien, SHA256 4189e1609bbd857c286ded945df1d1b5c00541b7042a37905a5559c37b911d87. Quellcommit f6297da: RTP-Verstärkung startet neutral, Ausgleich läuft durchgehend bzw. neutral bei abgeschalteter Option; Soloists Normalisierungszeilen im Log. 0.3.87-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 352 Tests bestanden.

### Veröffentlichung 0.3.89 – 25. November 2026

Nach ausdrücklicher Freigabe („Ja, danach direkt ins Repo“) veröffentlicht. BG-Commit 0a4adda. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien gebaut (volume_sync.py entfernt), 2824948 Bytes, 20 Dateien, SHA256 1b840ccee980d552a84555de52568568f09af11cacbbe51503a18d4a9d9b414d. Quellcommit 9446f09: Lautstärke-Kopplung entfernt, RTP-Verstärkung beim Setup neutral, Einstellungen live. 0.3.88-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 340 Tests bestanden.

### Veröffentlichung 0.3.90 – 25. November 2026

Nach ausdrücklicher Freigabe („lege die zip ins repo“) veröffentlicht. BG-Commit 3b33295. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP 2825085 Bytes, 20 Dateien, SHA256 1486cc73391a42e55a4004de0166f182ae61a9dfd2857d38e160b5c48437189a. Quellcommit 5b8605e: Diagnose der Quellqualität (Codec, Sample-Format, Bitrate) im Log. 0.3.89-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 340 Tests bestanden.

### Veröffentlichung 0.3.91 – 25. November 2026

Nach ausdrücklicher Freigabe („ja, leg es ins repo“) veröffentlicht, nachdem der Nutzer dieselbe ZIP manuell auf dem N2+ getestet hatte (24 Bit per parec, pcm_s24le in Kodi, Quell-Labels in Metis). BG-Commit a38d315. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP 2829793 Bytes, 21 Dateien (neu: source_quality.py), SHA256 4088ef632840c9c92cf4b2da4e0e6284caa56ad5d31c1c3aa1d7dbd81cbd5f60 (identisch mit der getesteten Datei). Quellcommit d17151d. 0.3.90-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 358 Tests bestanden.

### Veröffentlichung 0.3.92 – 26. November 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit 79293d3. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2831055 Bytes, 21 Dateien, SHA256 f84ea0bbff4dfe06358c1427836510b450eb4f013059d6642f264c598626f150. Quellcommit e1b63e1: „Weiter“ auf langsamen Geräten (PlaylistMoved statt Abschalten), offene Anfrage mit laufendem Stream bei Abschalten, Stillefüllung erst nach 250 ms, Fehlertext im Log, gebündelte Fensterabfrage-Diagnose. 0.3.91-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 367 Tests bestanden.

### Veröffentlichung 0.3.93 – 26. November 2026

Nach ausdrücklicher Freigabe („Update hochladen“) veröffentlicht. BG-Commit 0e45c46. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2831438 Bytes, 21 Dateien, SHA256 23c00fa2de01084a7b2df412f143a1f3a745f5af38b27b8e6ccb3616b2b7d00f. Quellcommit eaa2ed5: liegengebliebene eigene Playlist-Zeilen werden beim Sitzungsstart übernommen. 0.3.92-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 369 Tests bestanden.

### Veröffentlichung 0.3.94 – 26. November 2026

Nach ausdrücklicher Freigabe („Ja, in repo“) veröffentlicht. BG-Commit 00f6fab. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2831904 Bytes, 21 Dateien, SHA256 04abce4e78a0a612b5918609a8147b102e74fbab6cd33a0cbd3d1daf4ca003c2. Quellcommit 52872cc: eigene Alteinträge werden vor Player.Open aus Kodis Musik-Playlist entfernt. 0.3.93-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 373 Tests bestanden.

### Veröffentlichung 0.3.95 – 26. November 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit 44f5a5b. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2833694 Bytes, 21 Dateien, SHA256 b18daff084993bc9ad60e692d4bf350cf7c1e77a65384e5328f1556ca2a4ad3a. Quellcommit f6995e9: Playlist-Position (JSON-Insert vor der laufenden Zeile), nicht blockierender Shutdown, toter Default-Sink entfernt, Warte-Diagnose. Vorher live am Odroid C2 geprüft (Playlist 2,9 s, Shutdown 0,33 s). 0.3.94-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 379 Tests bestanden.

### Veröffentlichung 0.3.96 – 29. November 2026

Nach ausdrücklicher Freigabe („ja, zip danach direkt veröffentlichen“) veröffentlicht. BG-Commit 6fb601a. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2834574 Bytes, 21 Dateien, SHA256 7bfa65dbdf22480f03a16d904a9121903dd735fb7bf3f14d8362b04fba611952. Quellcommit 6106a18: Soloist-Cache begrenzt (Einstellung cache_size_mb, Standard 500 MB, --cache-size). 0.3.95-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 383 Tests bestanden.

### Veröffentlichung 0.3.97 – 29. November 2026

Nach ausdrücklicher Freigabe („Ja, ins Repo“) veröffentlicht. BG-Commit 9aaf08c. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2835669 Bytes, 21 Dateien, SHA256 dbb2ae061b997d4736c551d33c2bbe535b02162991c41a4a9f0e81eef0116db2. Quellcommit c788df9: „Cache leeren“ (Einstellungen und Menü), Cache-Standard 100 MB. 0.3.96-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 386 Tests bestanden.

### Veröffentlichung 0.3.98 – 30. November 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit 91def29. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2836831 Bytes, 21 Dateien, SHA256 54d41abbebc165cc98c8d270962a230d61606a24c4047ae5530e0134726e80cf. Quellcommits 0a4433b (eigenes Kürzen des Soloist-Caches auf die Grenze, da Soloist `--cache-size` nicht einhält) und f56e740 (Info-Log an den Schalter „Audiodiagnose“ gebunden). 0.3.97-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 393 Tests bestanden.

### Veröffentlichung 0.3.99 – 6. Dezember 2026

Nach ausdrücklicher Freigabe („Ja lege sie ins Repo“) veröffentlicht. BG-Commit 51af595. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2836952 Bytes, 21 Dateien, SHA256 4afbcae65073f4e919fb8bef0a66e57c207acaa04b35f49052d462a1d5b65477. Quellcommit 28db782: Soloist startet mit `--initial-volume 100` (Soloist-Standard 40 %). 0.3.98-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 394 Tests bestanden.

### Veröffentlichung 0.3.100 – 7. Dezember 2026

Nach ausdrücklicher Freigabe („ja, version ins repo legen“) veröffentlicht. BG-Commit e1dd02e. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2838193 Bytes, 21 Dateien, SHA256 5710e7c3f3e27b501e55c306035780299b7a054609cc143a3cba9b3b686b0392. Quellcommit 35d4c35: API key via setup-api-key. 0.3.99-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 399 Tests bestanden.

### Hinweis: Git-Historie umgeschrieben – 7. Dezember 2026

Vor dem Öffentlich-Schalten wurden in beiden Repositories (service.soloist und BG-Repository) die Autor- und Committer-Adressen auf die GitHub-noreply-Adresse umgeschrieben (Freigabe des Nutzers). Inhalte und Dateistände sind unverändert, aber alle Commit-Kennungen sind neu. Die in diesem Dokument, im CHANGELOG und in `docs/projekt/ETAPPENSTATUS.md` genannten Kennungen bis einschließlich 0.3.100 (z. B. BG-Commit e1dd02e, Quellcommit 35d4c35) beziehen sich auf die alte Historie. Neuer Stand nach dem Umschreiben: service.soloist b6eb1ad, BG-Repository 02e8666.

### Veröffentlichung 0.3.102 – 13. Dezember 2026

Nach ausdrücklicher Freigabe („ja, bringe es ins repo“) veröffentlicht. BG-Commit e99ec9e. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2845313 Bytes, 24 Dateien, SHA256 2ef5c9c27c7ea17711d72091515e041dfae6765fea42b3db0145ae1805e05cb9. Quellcommit 9488266: artist logo and photo via fanart.tv, QR code for the API key (0.3.101). 0.3.100-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 415 Tests bestanden.

### Veröffentlichung 0.3.103 – 13. Dezember 2026

Nach ausdrücklicher Freigabe („ja“) veröffentlicht. BG-Commit 42b43e4. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2848987 Bytes, 25 Dateien, SHA256 8d101862ca6e81e4d196f3bbbdce7fac30918e10cc510de6eb362ec1778b1eb9. Quellcommit 63b7b47: artist photo without an API key (Kodi library, Wikidata). 0.3.102-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 422 Tests bestanden.

### Veröffentlichung 0.3.104 – 13. Dezember 2026

Nach ausdrücklicher Freigabe („ja“) veröffentlicht. BG-Commit dd10b1b. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2849622 Bytes, 25 Dateien, SHA256 2c547517f6f4509906871028125f7abf251ffaa204c303977b1e76eaee85a1db. Quellcommit 3bd66de: clearer artwork error logs, quick retry when servers are busy. 0.3.103-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 425 Tests bestanden.

### Veröffentlichung 0.3.105 – 13. Dezember 2026

Nach ausdrücklicher Freigabe („ja, ins repo legen“) veröffentlicht. BG-Commit 237a732. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2850314 Bytes, 25 Dateien, SHA256 e9d1b5b463349371566f6c0e28a4c1facb5fde56d79177a03dbd2c218e458ecd. Quellcommit 518a512: album year to Kodi when Soloist provides a date. 0.3.104-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 429 Tests bestanden.

### Veröffentlichung 0.3.106 – 13. Dezember 2026

Nach ausdrücklicher Freigabe („ja, lege es ins repo“) veröffentlicht. BG-Commit e140f2e. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2850756 Bytes, 25 Dateien, SHA256 506fb098b50fc5e93ac105fac72b994f27dff66bc445be927b36056501355e49. Quellcommit 027d618: empty Kodi artist answer is a miss, image sources in the diagnostics log. 0.3.105-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 432 Tests bestanden.

### Veröffentlichung 0.3.107 – 18. Dezember 2026

Nach ausdrücklicher Freigabe („Ja, ins Repo legen.“) veröffentlicht. BG-Commit ebcfe06. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2855814 Bytes, 26 Dateien, SHA256 b51a62c853214a09ea4da2414b259ce60d5326187ef89540843b4e5899fc1194. Quellcommit 20757cb: CD art as skin property. 0.3.106-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 442 Tests bestanden.

### Veröffentlichung 0.3.108 – 18. Dezember 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit 9250d38. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2855937 Bytes, 26 Dateien, SHA256 732be3fe5ed984264f9491bd41863a508e7899b0a559402e38bd5ff1358094de. Quellcommit 391b7dd: no longer listed as a music add-on. 0.3.107-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 442 Tests bestanden.

### Veröffentlichung 0.3.109 – 18. Dezember 2026

Nach ausdrücklicher Freigabe („ja“) veröffentlicht. BG-Commit 73f7a7f. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2856533 Bytes, 26 Dateien, SHA256 d15b432ae5ec9d2d13ad67f3401ab484e87a6ddbad8248d5a7b5961faaaa35c2. Quellcommit 37cda5e: keep CD art while Soloist metadata is incomplete. 0.3.108-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 446 Tests bestanden.

### Veröffentlichung 0.3.112 – 18. Dezember 2026

Nach ausdrücklicher Freigabe („.112 ins gb repo“) veröffentlicht. BG-Commit 2a1c6da. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2862818 Bytes, 27 Dateien, SHA256 eb827f61eb47e80dce61172a9b3aa07bcd1d1c071b45d147fbd0e0b1970d5f9d. Quellcommit 9a44b15: up to ten artist photos, CD art matching, band info. 0.3.109-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 458 Tests bestanden.

### Veröffentlichung 0.3.113 – 18. Dezember 2026

Nach ausdrücklicher Freigabe („Ja“) veröffentlicht. BG-Commit a5f2b52. Ganzer Metadatenblock aus addon.xml übernommen, Index vor dem Commit geprüft. ZIP aus den versionierten Dateien, 2863729 Bytes, 27 Dateien, SHA256 0a4af88e039c22b69f242c9d6245dc35d0d049a889ae8cf3491d7f4a02e6fb41. Quellcommit 4b07ed5: CD art despite busy MusicBrainz, reasons in the log. 0.3.112-ZIP/Prüfsumme entfernt. Kodi-Pages-Feed bytegleich zurückgelesen. 461 Tests bestanden.
