# Analyse: Spotify Web API als Ergänzung zu Soloist

Stand 23. November 2026, Etappe 5. Reine Analyse, keine Umsetzung. Anlass: Playlist-Sprünge laufen über Soloist nur als Folge von `skip_next`; Zurück erreicht über Kodi praktisch nie den vorherigen Titel; Soloist liefert kein Abbild der Spotify-Playlist.

## Was Soloist kann und was nicht

Laut offizieller Soloist-WebSocket-Doku: `get_queue` (vorherige und kommende Einträge, `limit`, `0` = alle verfügbaren), `play` mit optionaler URI, `skip_next`, `skip_prev`, `seek`, Lautstärke, Shuffle/Repeat, `add_to_queue`. Kein Befehl springt zu einem bestimmten Eintrag (keine UID, kein Index, kein Offset), `skip_next`/`skip_prev` haben keine Anzahl, `play` startet einen Kontext nicht ab einem bestimmten Titel. Kein Playlist-Name, keine Gesamtliste außerhalb der Queue.

Am Gerät belegt (0.3.65): Ein Sprung über 5 Titel dauert mit Pause und `skip_next`-Folge 0,75 s bis zum Spotify-Ziel, danach ca. 1,4 s bis Kodi den neuen Stream spielt. Zurück startet den Titel neu, weil Spotify beim Eintreffen schon 4,7–6,9 s gespielt hat (Kodi hört ca. 2–3 s hinterher).

## Was die Web API zusätzlich böte

Quellen: developer.spotify.com, Referenzseiten und Änderungsprotokolle (Februar, März, Mai, Juli 2026), abgerufen am 23.11.2026.

| Bedarf | Web-API-Endpunkt | Nutzen |
|---|---|---|
| Direkter Sprung | `PUT /me/player/play?device_id=…` mit `context_uri` + `offset.uri` oder `offset.position` | Startet Playlist/Album direkt ab dem gewählten Titel auf dem Soloist-Gerät; keine Zwischentitel, ein Befehl. `offset` nur bei Album oder Playlist. |
| Zurück immer zum Vorgänger | dasselbe mit dem Vorgänger als `offset` | Unabhängig von Spotifys 3-Sekunden-Regel. |
| Ganze Playlist anzeigen | `GET /playlists/{id}/items` (max. 50 je Seite) | Nur für Playlists, die dem Nutzer gehören oder bei denen er Mitwirkender ist. |
| Warteschlange | `GET /me/player/queue` | Entspricht etwa Soloists `get_queue`. |
| Gerät finden | `GET /me/player/devices` | Liefert die `device_id` des Soloist-Geräts – sofern es gelistet wird. |

## Einschränkungen

1. **Premium:** Player-Endpunkte nur mit Premium; im Entwicklungsmodus muss zusätzlich der App-Besitzer Premium haben, sonst funktioniert die App nicht.
2. **Entwicklungsmodus:** höchstens 5 Nutzer je App, jeder auf einer Allowlist. Erweitertes Kontingent seit 15.05.2025 nur für Organisationen mit ≥250k monatlichen Nutzern. Für ein verteiltes Add-on heißt das: jeder Nutzer registriert eine eigene App (Client-ID), ähnlich dem heutigen Soloist-API-Schlüssel. Kontingente werden seit Juli 2026 je Entwicklerkonto gezählt.
3. **Playlist-Inhalte:** Seit Februar 2026 liefert `/playlists/{id}/items` nur eigene oder gemeinsam bearbeitete Playlists (sonst 403). Von Spotify kuratierte und algorithmische Playlists (z. B. Mixe, Editorials) sind für neue/Entwicklungs-Apps seit 27.11.2024 gesperrt. Gefolgte Playlists anderer Nutzer: 403. Ein vollständiges Abbild gibt es also nur für eigene Playlists; sonst bliebe die Soloist-Queue die Quelle.
4. **Gerät:** „Some device models are not supported and will not be listed“; `is_restricted=true` bedeutet, dass das Gerät keine Web-API-Befehle annimmt. Ob das Soloist-Gerät gelistet und steuerbar ist, ist nicht dokumentiert und muss geprüft werden.
5. **Reihenfolge:** Spotify garantiert keine Ausführungsreihenfolge zwischen Player-Endpunkten; das betrifft auch das Zusammenspiel mit parallel gesendeten Soloist-Befehlen.
6. **Anmeldung:** Für Apps ohne sicher speicherbares Geheimnis empfiehlt Spotify Authorization Code mit PKCE; einen Geräte-Code-Ablauf gibt es nicht. Redirect-URIs müssen HTTPS sein, HTTP nur für Loopback-IPs (`http://127.0.0.1:PORT`), `localhost` ist verboten, LAN-Adressen über HTTP damit nicht erlaubt. Auf einem Fernseher bedeutet das: Die Anmeldung erfolgt in einem Browser auf einem anderen Gerät, dessen Loopback-Redirect Kodi nicht erreicht. Machbar wäre eine einmalige Einrichtung (z. B. Code aus der Adresszeile übertragen oder eine HTTPS-Seite, die den Code anzeigt); das ist mit Fernbedienung umständlich. Danach hält ein Refresh-Token die Anmeldung.
7. **Stabilität der Plattform:** Spotify hat die Web API 2024, 2025 und 2026 mehrfach eingeschränkt (entfernte Endpunkte, Nutzergrenze, Playlist-Zugriff). Weitere Einschränkungen sind möglich.
8. **Kodi-Seite unverändert:** Auch mit direktem Sprung öffnet Kodi den Stream neu (ca. 1,4 s). Die Web API beschleunigt nur den Spotify-Teil, der mit 0,75 s bereits kurz ist.

## Bewertung nach CODING_RULES

- Bedarf: Zurück zum Vorgänger und Sprünge ohne Zwischentitel sind konkrete Anforderungen; ein Playlist-Abbild nur eingeschränkt erreichbar (Punkt 3).
- Kleinere Lösung: Für Zurück gibt es eine kleinere Soloist-Lösung (zweites `skip_prev` nach bestätigtem Neustart). Sprünge funktionieren bereits schnell.
- Neue Abhängigkeit: keine Bibliothek nötig (Standardbibliothek reicht), aber neue Zugangsdaten (Client-ID, Refresh-Token) mit sicherer Speicherung, eine neue Einrichtung und eine zweite Steuerquelle neben Soloist.

## Empfehlung

Die Web API löst die Kernprobleme nicht entscheidend besser als die vorhandenen oder kleineren Soloist-Wege, bringt aber Anmelde-, Datenschutz- und Plattformrisiken. Empfehlung: vorerst nicht umsetzen. Stattdessen Zurück über ein zweites `skip_prev` lösen und bei Bedarf mehr kommende Titel aus `get_queue` anzeigen.

Falls die Web API trotzdem verfolgt werden soll, zuerst ein Machbarkeitstest ohne Add-on-Änderung: eigene App im Developer Dashboard, einmalige PKCE-Anmeldung auf einem PC, dann prüfen, (a) ob das Soloist-Gerät in `/me/player/devices` erscheint und nicht `is_restricted` ist, (b) ob `PUT /me/player/play` mit `context_uri` und `offset` auf dem Soloist-Gerät den gewählten Titel ohne Zwischentitel startet, (c) wie sich manuell eingereihte Titel dabei verhalten.

## Entscheidung

23. November 2026: Der Nutzer hat entschieden, die Spotify Web API nicht einzusetzen („Kein api“). Soloist bleibt die einzige Steuer- und Queue-Quelle.
