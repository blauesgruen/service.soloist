# Coding-Regeln – Kodi Soloist Native

Diese Regeln gelten für den gesamten Add-on-Code. Ziel ist ein kleines, verständliches und belastbares Kodi-Service-Add-on. Die Plattform-Supportmatrix aus Etappe 1 ist maßgeblich; ähnliche Architektur allein bedeutet keine Unterstützung.

## Vor jeder Änderung

1. Lies ziel.md, CODING_RULES.md, Etappenplan.md und ETAPPENSTATUS.md.
2. Arbeite nur an der aktiven Etappe. Prüfe zuerst, ob Funktion, Einstellung, Helfer oder Test bereits vorhanden ist.
3. Lies die betroffenen Tests und ihre Assertions, bevor Du bestehendes Verhalten änderst.
4. Simuliere den Änderungspfad und Randfälle. Trenne belegte Fakten von offenen Annahmen.

## Einfachheit und Abhängigkeiten

- Löse konkrete Anforderungen mit der kleinsten passenden Änderung.
- Verwende zuerst die Kodi-API und Pythons Standardbibliothek.
- Füge eine externe Abhängigkeit nur hinzu, wenn ein konkreter Bedarf besteht, keine passende Kodi-/Standardbibliothekslösung existiert und Lizenz sowie Plattformkompatibilität geprüft sind.
- Keine Frameworks, Dependency-Injection-Systeme, Event-Busse, generischen Plugin-Registries oder abstrakten Fabriken ohne nachgewiesenen Bedarf.
- Erzeuge keine zusätzliche Klasse, Datei, Konfiguration oder Einstellung nur für eine mögliche spätere Erweiterung.
- Eine Abstraktion ist nur zulässig, wenn sie mindestens zwei reale Aufrufer vereinheitlicht oder eine notwendige Testgrenze schafft.
- Teile Module nach tatsächlicher Verantwortung, nicht vorsorglich nach jeder Funktion. Kleine, zusammengehörige Logik darf in einer Datei bleiben.
- Implementiere eine Plattform erst nach bestandenem Machbarkeits-Gate. Keine Platzhalter-Backends, die Unterstützung vortäuschen.

Vor einer neuen Abhängigkeit, Abstraktion oder Einstellung sind diese Fragen zu beantworten:

1. Welche aktuelle Anforderung braucht sie?
2. Gibt es dafür bereits eine Kodi- oder Standardbibliotheksfunktion?
3. Ist eine kleinere Lösung ausreichend?

## Architektur und Kodi-Grenzen

- Kodi-Module wie xbmc, xbmcgui, xbmcaddon und xbmcvfs bleiben an Kodi-Einstiegspunkten und UI-Grenzen. Fachlogik soll ohne Kodi importierbar und testbar bleiben, sofern dafür keine aufwendige Sonderarchitektur nötig ist.
- Die Kodi-Oberfläche steuert nicht direkt Kindprozesse oder Audio-Ressourcen. Sie ruft die dafür zuständige Laufzeitfunktion auf.
- Gemeinsame Einstellungen, sichtbare Texte, Statusübergänge und Audioformate haben jeweils eine maßgebliche Quelle.
- Keine Modul-Globals, Kodi-Funktionen oder Kodi-Skins nachträglich umschreiben oder patchen.
- Betriebssystemunterschiede werden erst implementiert, wenn die jeweilige Plattform freigegeben ist. Dann liegen die Unterschiede eng begrenzt an einer passenden Prozess- oder Audio-Grenze; keine verstreuten Betriebssystem-Abfragen in der gesamten Anwendung.
- Verwende nur APIs und Python-Funktionen, die mit den in der Supportmatrix festgelegten Kodi-Versionen kompatibel sind.

## Prozess, Dateisystem und Sicherheit

- Docker ist ausgeschlossen, solange ziel.md nicht ausdrücklich geändert wird.
- Das Soloist-Binary wird ausschließlich zur Laufzeit direkt von Spotify geladen. Es wird weder kopiert noch in Git oder Kodi-Artefakte aufgenommen.
- Schreibe persistente Daten unter das mit Kodi-APIs aufgelöste Add-on-Datenverzeichnis. Keine dauerhaft fest codierten Systempfade und keine Änderungen an Systemdateien oder globalen Audioeinstellungen.
- Starte Prozesse mit Argumentlisten, nicht mit zusammengesetzten Shell-Befehlen. Keine ungeprüften Nutzereingaben in Befehle einfügen.
- Verfolge ausschließlich den selbst gestarteten Prozess über das Prozessobjekt. Prozesse nicht anhand eines Namens beenden.
- Beende eigene Prozesse und PulseAudio-Module kontrolliert und räume nur Ressourcen auf, die das Add-on selbst angelegt hat.
- Schlüssel, Sitzungsdaten, Cookies und sensible Prozessargumente erscheinen nie in Logs, Statusanzeigen, Tests oder Build-Artefakten. Dokumentiere technische Grenzen der Schlüsselübergabe.
- WebSocket nur an Loopback binden. Eingehende Daten begrenzen und validieren; Verbindungsfehler dürfen Kodi nicht blockieren.
- Downloads nur über HTTPS mit Zertifikatsprüfung. Archive vor dem Entpacken auf Pfade, Typen und Größe prüfen; Updates atomar aktivieren und bei Fehlern zurückrollen.
- Keine Telemetrie und keine unnötigen Schreibzugriffe.

## Einstellungen und sichtbare Texte

- Einstellungen nur für Entscheidungen, die Nutzerinnen und Nutzer tatsächlich treffen müssen. Technische Details bleiben verborgen, solange sie keine Diagnose oder Konfiguration erfordern.
- Jede Einstellung besitzt einen klaren Default, gültige Werte und dokumentierte Auswirkung.
- Sichtbare Texte liegen zentral in den Kodi-Sprachdateien, Deutsch und Englisch. Keine parallelen Textkopien in Python-Modulen.
- Deutsch wird in der Höflichkeitsform formuliert. Meldungen nennen Zustand und nächsten sinnvollen Schritt.
- Keine Skin-XML-Dateien verändern. Die UI verwendet unterstützte Kodi-Dialoge und Add-on-Mechanismen.

## Fehlerbehandlung und Protokollierung

- Erwartbare Fehler wie fehlende Bibliothek, Netzwerkfehler, ungültiges Archiv, nicht erreichbare WebSocket-API oder Prozessabbruch werden konkret unterschieden.
- Fehler nicht stillschweigend verschlucken. Wiederholungsversuche müssen begrenzt sein und dürfen keine Endlosschleifen erzeugen.
- Logs enthalten genügend technische Ursache für Diagnose, aber keine Geheimnisse oder unnötigen personenbezogenen Daten.
- Kodi-Hauptthread und UI-Aufrufe nicht durch Netzwerkzugriff, Download oder blockierende Prozesskommunikation aufhalten.

## Tests und Dokumentation

- Neue fachliche Logik erhält passende automatisierte Tests. Tests verwenden simulierte externe Dienste und enthalten keine echten Zugangsdaten.
- Kodi-API-Stubs nur für notwendige Tests verwenden; keine zweite Kodi-Laufzeit nachbauen.
- Plattform-, Audio-, Installations- und Shutdown-Verhalten wird zusätzlich auf dem tatsächlichen Ziel geprüft. Unit-Tests ersetzen diese Prüfung nicht.
- Tests nicht abschwächen oder entfernen, um eine Änderung passend zu machen.
- Unterstützte Systeme nur nach bestandenem plattformspezifischem Test ausweisen. Nicht geprüfte Ergebnisse bleiben ausdrücklich offen.
- Ändern sich Bedienung, Einstellungen, Architektur, Sicherheit oder Prüfablauf, werden die zugehörigen Dokumente im selben Arbeitsschritt aktualisiert.
- Am Ende jeder Etappe ETAPPENSTATUS.md mit Änderungen, Prüfungen, offenen Punkten und Startauftrag für das nächste frische Context-Fenster aktualisieren.

## Python-Stil

- Vier Leerzeichen pro Einrückung; PEP 8 als Grundstil.
- Funktionen und Variablen in snake_case, Klassen in CapWords, Konstanten in UPPER_CASE.
- Typangaben an Modulgrenzen und bei nicht offensichtlichen Datenformen verwenden, sofern sie mit der festgelegten Kodi-Python-Version kompatibel sind. Keine Annotationen nur aus Pflichtgefühl.
- Docstrings für öffentliche oder schwer verständliche Schnittstellen. Kommentare erklären Gründe und Randbedingungen, nicht den unmittelbar lesbaren Code.
- Erwartete Fehler gezielt abfangen. Allgemeines Exception-Fangen nur an Service-/Thread-Grenzen, dort mit sicherer Diagnose und ohne Geheimnisse.
- Keine dynamischen Importe, eval/exec oder kompakten Tricks, wenn normale Kontrolllogik verständlicher ist.
- Kein Formatter- oder Linter-Framework nur für Stil einführen. Ein vorhandenes Projektwerkzeug wird wiederverwendet.
