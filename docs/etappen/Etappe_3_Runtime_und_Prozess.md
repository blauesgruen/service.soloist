# Etappe 3 – Laufzeit, Schlüssel und Prozesslebenszyklus

## Umfang

Diese Implementierung richtet die offizielle Spotify-Soloist-Linux-AArch64-Laufzeit ein, speichert den persönlichen API-Schlüssel und verwaltet den vom Kodi-Service gestarteten Prozess. Die lokale Implementierung ist vorhanden; Python-Tests und praktische Start-/Stop-Prüfung auf dem Zielgerät stehen noch aus.

## Persistente Pfade

Der Kodi-Service löst `special://profile/addon_data/service.soloist.native/` mit `xbmcvfs.translatePath()` auf. Darunter liegen:

- `credentials/api_key`: persönlicher Schlüssel, atomar gespeichert, Datei-Modus `0600`, Verzeichnis-Modus `0700`.
- `soloist/bin/soloist`: zur Laufzeit geladenes, von Spotify stammendes AArch64-Binary.
- `soloist/data/`: Soloist-Gerätezustand und Connect-Sitzung.
- `soloist/cache/`: temporärer Wiedergabe-Cache.
- `soloist/runtime/`: temporäre Downloadarchive und lokale SDP-Beschreibung; Archive und SDP-Datei werden nach Verwendung entfernt.
- `runtime/`: reservierter Downloadpfad der Runtime-Installation; temporäre Archive werden nach erfolgreicher oder fehlgeschlagener Installation entfernt.

Der Schlüssel ist nicht verschlüsselt. Er wird beim Start als `--api-key`-Prozessargument an Soloist übergeben, weil die offizielle CLI dies verlangt. Dadurch kann er während des Betriebs in lokalen Prozessinformationen sichtbar sein. Er erscheint nicht in Kodi-Einstellungen, Add-on-Logs, Statusdialogen oder dem Kodi-ZIP. Soloist-Ausgabe wird vor einer möglichen Kodi-Logzeile gegen den Klartextschlüssel redigiert.

## Download und Prüfung

- Die Quelle ist fest auf Spotifys dokumentiertes ARM64-Archiv über HTTPS gesetzt; die Standard-Zertifikatsprüfung bleibt aktiv.
- Download- und Binary-Größen sind begrenzt.
- Das tar.gz-Archiv wird nicht allgemein entpackt. Es werden nur die dokumentierten flachen Dateien akzeptiert; ausschließlich die reguläre Datei `soloist` wird extrahiert.
- ELF-Klasse, Byte-Reihenfolge und `EM_AARCH64` werden geprüft.
- Das Kandidaten-Binary muss `--version` erfolgreich ausführen und `linux/aarch64` melden.
- Erst danach wird das Binary mit `os.replace()` im Add-on-Datenverzeichnis aktiviert. Ein vorheriges Binary bleibt bei Download- oder Validierungsfehlern erhalten.
- Spotify veröffentlicht in den geprüften Dokumenten keine erwartete Prüfsumme. TLS und Struktur-/Architekturprüfung werden deshalb nicht als kryptografische Signaturprüfung bezeichnet.

## Prozessvertrag

- Nur der `xbmc.service`-Prozess besitzt das `subprocess.Popen`-Objekt und beendet genau dieses Kind.
- Der Script-Einstiegspunkt sendet Start-/Stopp-Aufträge über Kodi-Fenstereigenschaften. API-Schlüssel werden nicht über diesen IPC-Kanal übertragen.
- Ein zweiter Start wird abgewiesen, solange das gehaltene Prozessobjekt läuft.
- Der Prozess verwendet Argumentlisten, eigene Daten-/Cachepfade und wird bei Kodi-Shutdown mit `terminate()`, danach bei Timeout mit `kill()` beendet.
- Soloist wird mit `--ws 127.0.0.1:0` gestartet. `ws.addr` und `ws.port` werden nur akzeptiert, wenn der Endpunkt Loopback ist.
- Der Prozess erhält `PULSE_SINK` für den zufällig benannten Add-on-Sink; Daten und Cache werden explizit unter dem Add-on-Datenpfad gehalten.
- Die Audio- und WebSocket-Implementierung ist in `docs/etappen/Etappe_4_5_WebSocket_Audio_Kodi.md` beschrieben. Sie ist noch nicht auf CoreELEC praktisch abgenommen.

## Kodi-Einrichtung

Das Script-Menü bietet Status, Start/Einrichtung, Stopp sowie Änderung und Löschung des API-Schlüssels. Die Schlüssel-Eingabe nutzt Kodi `Dialog.input()` mit maskierter Eingabe. Ein fehlendes Binary wird nur nach ausdrücklicher Bestätigung aus Kodi heruntergeladen.

Die Option `show_startup_notification` bleibt aus der Etappe 2 erhalten. Ihr Standard ist `false`; daher ist beim Kodi-Start standardmäßig keine Meldung zu erwarten.
