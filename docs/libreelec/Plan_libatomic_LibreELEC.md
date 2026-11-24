# Plan: libatomic in LibreELEC (Weg 1)

Stand 23. November 2026. Entscheidung des Nutzers: „ok, weg 1. plane und simuliere“. Hintergrund steht in `docs/Plan_Weitere_Plattformen.md`, Abschnitt „Befunde“.

## Status

24.11.2026: **Am Gerät bestätigt** – LibreELEC 13 auf Odroid C2 (Kodi 22.0 RC2) läuft mit 0.3.84 stabil.

24.11.2026, später: Nutzertest auf LibreELEC 13 (Odroid C2, Kodi 22.0 RC2): „libatomic fehlt“. Nutzer erwartet, dass das Add-on die Bibliothek lädt → **Weg 2 umgesetzt (0.3.83)**: Bei fehlendem `libatomic.so.1` lädt das Add-on `libatomic1` 14.2.0-19 aus Debian 13 (deb.debian.org, Ersatz snapshot.debian.org/file/<sha1>), prüft SHA256 von Paket und Bibliothek, entpackt per `xzcat` (Kodi-Python ohne lzma; Busybox auf LibreELEC hat xzcat) nach `<Datenordner>/soloist/lib/` und setzt `LD_LIBRARY_PATH` nur für Soloist. Das ist eine kontrollierte Bibliothekskopie im Sinne von `ziel.md` (feste Version, feste Prüfsumme, offizielle Quelle, System unverändert). Ende-zu-Ende simuliert: echter Debian-Download aller drei Architekturen, Soloist 1.4.0 arm64 startet damit.

24.11.2026: **Abgelehnt, PR geschlossen.** Maintainer heitbaum verwies auf #11902 (Oktober 2026, gleicher Vorschlag wegen Soloist, bei der Recherche übersehen). Begründung dort: kein libatomic auf aarch64/x86_64 für ein einzelnes Closed-Source-Programm (zweiter gcc-Bau nötig). Soloist braucht libatomic nur wegen zu großer `std::atomic`-Strukturen (Audio-Streamer, Lautstärke-Normalisierung); das muss Spotify beheben (statisch linken oder Strukturen ändern). PR #12074 mit Dank geschlossen; Spotify-Issue spotify/soloist#16 mit 👍 und Kommentar unterstützt (1.4.0 braucht libatomic weiterhin). Das Add-on bleibt unverändert: Es meldet fehlendes libatomic und übernimmt eine korrigierte Soloist-Version automatisch (ab 0.3.79). Weg 2 nur auf ausdrücklichen Wunsch.

23.11.2026: Pull Request eingereicht: https://github.com/LibreELEC/LibreELEC.tv/pull/12074 (Branch `gcc-libatomic-aarch64-x86_64` im Fork `blauesgruen/LibreELEC.tv`, Commit `d646d83a`, Basis `master` `b0e66050`). Das Add-on wählt ab 0.3.78 das passende Paket und meldet fehlendes libatomic.

## Ziel

LibreELEC baut `libatomic.so.1` auch für aarch64 und x86_64 und liefert es im Image mit. Dann starten die offiziellen Soloist-Pakete ohne Zusatz, wie heute auf CoreELEC 22.

## Simulation (23.11.2026)

Ohne LibreELEC-Gerät nachgestellt: je Architektur ein Minimalsystem aus offiziellen Debian-13-Paketen (`libc6` 2.41, `libgcc-s1` und `libatomic1` 14.2.0, Prüfsummen gegen den Debian-Index geprüft). Gestartet mit dem jeweiligen Lader und `--library-path`. ARM lief über `qemu-user` 10.0 aus Debian 13. Ausgeführt wurde `soloist --version` aus Soloist 1.4.0.7.

| Paket | ohne libatomic | mit libatomic |
|---|---|---|
| x86_64 | Exit 127: `libatomic.so.1: cannot open shared object file` | Exit 0: `soloist 1.4.0.7 … (linux/x86_64)` |
| arm64 | Exit 127, gleicher Fehler | Exit 0: `… (linux/aarch64)` |
| arm32 | Exit 127, gleicher Fehler | Exit 0: `… (linux/arm)` |

Folgerungen:

- `libatomic` ist auf LibreELEC 13 mit aarch64 und x86_64 das einzige fehlende Stück, um Soloist zu starten. glibc 2.44 deckt die benötigte Version 2.38 ab. Die übrigen Bibliotheken bringt jedes LibreELEC mit.
- Die Versionsausgabe je Paket ist jetzt bekannt (`linux/x86_64`, `linux/aarch64`, `linux/arm`). Das Add-on kann sie in `runtime.py` statt des festen `linux/aarch64` prüfen.
- Größe der Bibliothek: x86_64 etwa 30 KB, aarch64 etwa 68 KB.

Grenzen der Simulation: Sie zeigt, dass das Programm startet, nicht dass Ton kommt. Ton, PulseAudio-Routing und Kodi-Wiedergabe lassen sich erst auf einem LibreELEC-Gerät prüfen. Der LibreELEC-Bau selbst wurde nicht nachgestellt (vollständige Toolchain, mehrere Stunden). Geprüft wurde nur, dass der Patch auf den aktuellen Stand passt und welche Werte er je Architektur setzt:

| TARGET_ARCH | vorher | nachher |
|---|---|---|
| arm, riscv64 | libatomic an, static an | unverändert |
| aarch64, x86_64 | libatomic aus | **libatomic an**, static aus |
| andere | aus | unverändert |

## Die Änderung

Datei: `docs/libreelec/0001-gcc-enable-libatomic-for-aarch64-and-x86_64.patch`. Gegen `LibreELEC.tv` `master` (letzter Commit an der Datei `4e25f511`) geprüft, `git apply --check` erfolgreich.

```diff
   arm | riscv64)
     OPTS_LIBATOMIC="--enable-libatomic"
     OPTS_STATIC="--enable-static"
     ;;
+  aarch64 | x86_64)
+    OPTS_LIBATOMIC="--enable-libatomic"
+    OPTS_STATIC="--disable-static"
+    ;;
```

- Der vorhandene Block `makeinstall_target` kopiert `libatomic.so*` ins Image, sobald libatomic aktiv ist. Weitere Änderungen sind nicht nötig.
- Bewusst kleiner als die CoreELEC-Änderung: Statische Bibliotheken bleiben aus, und es gibt keine zusätzliche Kopie in den Sysroot. Für Soloist reicht die Bibliothek im Image. Ob Add-ons, die gegen libatomic linken, die Kopie im Sysroot brauchen (CoreELEC hat sie ergänzt), ist ungeprüft und wird im Review oder per Testbau geklärt.

## Ablauf

1. **Vorabprüfung:** Beitragsregeln von LibreELEC lesen (`CONTRIBUTING.md`, Pull-Request-Vorlage). Klären, ob eine Diskussion im Forum oder ein Issue vor dem Pull Request erwartet wird.
2. **Fork und Branch:** Fork von `LibreELEC/LibreELEC.tv` unter `blauesgruen`, Branch `gcc-libatomic-aarch64-x86_64`, Patch anwenden, Commit mit dem Text aus der Patch-Datei.
3. **Pull Request** gegen `master` (Ziel LibreELEC 13). Die Begründung steht unten als Entwurf. Optional ein Backport auf `libreelec-12.2`; das hilft aber nicht, solange das Add-on Kodi 22 voraussetzt.
4. **Review begleiten.** Erwartbare Einwände und Antworten:
   - *„Wir haben in #9391 stattdessen das Add-on angepasst.“* Dort ging es um selbst gebaute Add-ons; fremde, fertig gebaute Programme kann man nicht anpassen. CoreELEC hat libatomic aus demselben Grund aktiviert (Hyperion.ng).
   - *„Dann linken Add-ons plötzlich gegen libatomic.“* Das ist gewollt und auf arm schon heute so. Die Bibliothek liegt dann im Image.
   - *Größe:* 30–70 KB.
5. **Nach dem Merge:** Mit einem LibreELEC-Nightly auf einem Testgerät die Abnahme aus `Plan_Weitere_Plattformen.md` durchführen.

Jeder Schritt nach außen (Fork, Push, Issue, Pull Request) erst nach ausdrücklicher Freigabe durch den Nutzer.

## Begleitende Änderungen im Add-on (unabhängig vom Merge)

1. **Paketauswahl** nach der Architektur der Programme auf dem System (Programmkopf von `/proc/self/exe`): `arm64`, `arm32` oder `x86_64`. Prüfung über das Programmformat und die oben belegte Versionsausgabe.
2. **Klare Meldung bei fehlendem libatomic:** Bricht `soloist --version` mit `libatomic.so.1` ab, heißt die Meldung: „Diesem System fehlt libatomic. LibreELEC liefert es für dieses Gerät noch nicht mit.“ Kein Abbruch mit unverständlichem Fehler.
3. Tests mit Stubs für alle drei Architekturen und den libatomic-Fehler.

Auf CoreELEC 22 ändert sich dadurch nichts.

## Entwurf Pull-Request-Text (Englisch)

> **gcc: enable libatomic for aarch64 and x86_64**
>
> Prebuilt third-party binaries for aarch64 and x86_64 commonly link against `libatomic.so.1`, for example Spotify's official Soloist Connect client (all Linux builds: arm, aarch64, x86_64) and Hyperion.ng. On LibreELEC they currently fail to start with `error while loading shared libraries: libatomic.so.1`, because libatomic is only built for arm and riscv64. The library is part of GCC and shipped by default on all major distributions.
>
> This builds and installs the shared libatomic for aarch64 and x86_64 as well; static libraries stay disabled there. Image size grows by about 30 KB (x86_64) to 70 KB (aarch64). CoreELEC made the equivalent change for aarch64 in CoreELEC/CoreELEC@0a50bce6.
>
> Tested: Soloist 1.4.0 `--version` fails without libatomic and runs with it on x86_64, aarch64 and arm (glibc 2.41 userland).

## Risiken

- LibreELEC kann ablehnen (siehe #9391). Rückfall wäre Weg 2 (libatomic durch das Add-on laden). Dafür bräuchte es eine Entscheidung zu `ziel.md`.
- Bis zum Merge und einer Veröffentlichung mit der Änderung bleibt LibreELEC auf 64 Bit nicht unterstützt.
