# Etappe 2 – Kodi-API-Verträge

Diese Verträge beschreiben ausschließlich das Kodi-Grundgerüst. Sie enthalten
keine Soloist-, Spotify- oder Audiofunktion.

## Service-Einstieg

- Kodi lädt `service.soloist.native/service.py` über den Extension-Point
  `xbmc.service`.
- Der Service bezieht seine Add-on-Instanz über `xbmcaddon.Addon()`.
- Das Profil kommt ausschließlich aus `getAddonInfo("profile")` und wird mit
  `xbmcvfs.translatePath()` in einen lokalen Pfad übersetzt. Der Service legt
  das Profilverzeichnis bei Bedarf mit `xbmcvfs.mkdirs()` an.
- `xbmc.Monitor.waitForAbort(1)` ist die Abbruchgrenze. Kodi-Shutdown beendet
  die Warteschleife; der Service startet und beendet keine Kindprozesse.
- `show_startup_notification` ist eine optionale boolesche Kodi-Einstellung,
  standardmäßig `false`. Ist sie aktiv, zeigt der Service eine lokalisierte
  Statusmeldung.

## Status-Script

- Kodi lädt `service.soloist.native/menu.py` über `xbmc.python.script`; der
  Extension-Point stellt das Script als `executable` im Kodi-Menü bereit.
- `show_status()` zeigt mit `xbmcgui.Dialog.ok()` den Implementierungsstand.
  Der Dialog verspricht keine Spotify-Verbindung oder Audiowiedergabe.

## Plattform- und Versionsmetadaten

- `addon.xml` nennt `linux` als Betriebssystemplattform und fordert
  `xbmc.python` ab API-Version `3.0.0` an.
- Das Projektziel (CoreELEC 22 RC1 / Kodi 22 RC1 / Odroid N2+ / AArch64) steht
  in den Add-on-Metadaten. Das ist kein Supportlabel. Die Kodi-Version wird
  über die `xbmc.python`-API-Abhängigkeit nicht exakt auf Kodi 22 begrenzt;
  Kodi 22 bleibt das einzige Implementierungsziel.
- Die tatsächliche Installation und der Service-Lifecycle müssen auf Kodi 22
  geprüft werden; die Python-Test-Stubs ersetzen diese Plattformprüfung nicht.
