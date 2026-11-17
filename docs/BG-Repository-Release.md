# Soloist im BG-Repository veröffentlichen

Diese Anleitung beschreibt den erprobten GitHub-MCP-Ablauf zum Veröffentlichen eines Kodi-Piers-Pakets in `blauesgruen/BG-Repository`.

## Sicherheitsbedingung

Vor dem Eintragen einer neuen Version in `piers/addons.xml` muss verhindert sein, dass Kodi sie während des laufenden Dienstes automatisch installiert. Kodis Updatevorgabe ist standardmäßig „Install updates automatically“; eine gelistete Version wird damit mindestens täglich installiert. Das Add-on-Menü „Kodi-Add-on-Update vorbereiten“ stoppt Soloist nur, wenn es vor einem manuellen Update ausdrücklich ausgeführt wird. Es kann die automatische Kodi-Installation nicht abfangen und ist für sich allein daher kein Schutz vor Auto-Updates. Für den unterstützten Releaseweg muss Kodi auf „Notify, but don't install updates“ stehen; danach wird die Vorbereitung ausgeführt und die im Kodi-Dialog angebotene Version installiert. Eine Alternative ist ein bestätigter Wartungszustand, in dem Add-on und Wiedergabe bereits beendet sind. Wenn der Gerätezustand nicht feststeht, eine Version nicht in `piers/addons.xml` indexieren: der Index macht sie für Kodi installierbar.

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
