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
