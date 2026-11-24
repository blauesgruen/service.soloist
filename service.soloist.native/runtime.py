"""Download and validate the official Spotify Soloist Linux build for this system."""

import datetime
import os
import re
import ssl
import struct
import subprocess
import tarfile
import tempfile
import urllib.request
import zlib
from urllib.parse import urlparse


DOWNLOAD_BASE = "https://soloist-builds.spotifycdn.com/soloist_release_{}.tar.gz"
# Spotify's Linux packages: ELF class (1 = 32-bit, 2 = 64-bit), ELF machine
# and the platform reported by `soloist --version` (checked 23.11.2026, 1.4.0).
PLATFORMS = {
    "arm64": {"elf_class": 2, "machine": 183, "version": "linux/aarch64",
              "label": "Linux ARM64"},
    "arm32": {"elf_class": 1, "machine": 40, "version": "linux/arm",
              "label": "Linux ARM (32 Bit)"},
    "x86_64": {"elf_class": 2, "machine": 62, "version": "linux/x86_64",
               "label": "Linux x86-64"},
}
DEFAULT_PLATFORM = "arm64"
# Spotify: every Soloist build runs 90 days, then exits with code 10.
SOLOIST_LIFETIME_DAYS = 90
REFRESH_BEFORE_DAYS = 30
EXPIRED_EXIT_CODE = 10
DOWNLOAD_URL = DOWNLOAD_BASE.format(DEFAULT_PLATFORM)
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_BINARY_BYTES = 128 * 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 30
VERSION_TIMEOUT_SECONDS = 10


class SoloistRuntimeError(Exception):
    """A safe, user-displayable runtime installation error."""


class UnsupportedPlatformError(SoloistRuntimeError):
    """Spotify offers no Soloist build for this system's programs."""


class MissingLibraryError(SoloistRuntimeError):
    """The system lacks a shared library Soloist needs (e.g. libatomic)."""

    def __init__(self, library):
        super().__init__("Dem System fehlt die Bibliothek {}".format(library))
        self.library = library


def _elf_identity(path):
    """Return (ELF class, machine) of a little-endian ELF file, or None."""
    try:
        with open(path, "rb") as elf_file:
            header = elf_file.read(20)
    except OSError:
        return None
    if len(header) < 20 or header[:4] != b"\x7fELF" or header[5] != 1:
        return None
    return header[4], struct.unpack("<H", header[18:20])[0]


def _platform_for(identity):
    for name, platform in PLATFORMS.items():
        if identity == (platform["elf_class"], platform["machine"]):
            return name
    return None


def detect_platform(executable="/proc/self/exe", machine=None, pointer_bits=None):
    """Return the Soloist package matching the programs on this system.

    Uses the running program (Kodi) rather than the kernel: several CoreELEC
    and LibreELEC images run a 64-bit kernel with 32-bit programs, where only
    the arm32 build can start.
    """
    name = _platform_for(_elf_identity(executable))
    if name:
        return name
    machine = (machine if machine is not None else os.uname().machine).lower()
    bits = pointer_bits if pointer_bits is not None else struct.calcsize("P") * 8
    if machine in ("aarch64", "arm64", "armv8l") or machine.startswith("armv7"):
        return "arm64" if bits == 64 else "arm32"
    if machine in ("x86_64", "amd64") and bits == 64:
        return "x86_64"
    raise UnsupportedPlatformError(
        "Spotify bietet Soloist für dieses System nicht an ({}, {} Bit)".format(machine, bits)
    )


def binary_matches_platform(binary_path, platform):
    spec = PLATFORMS[platform]
    return _elf_identity(binary_path) == (spec["elf_class"], spec["machine"])


def _validate_elf(binary_path, platform=DEFAULT_PLATFORM):
    if not binary_matches_platform(binary_path, platform):
        raise SoloistRuntimeError("Das Spotify-Binary ist kein {}-Programm".format(
            PLATFORMS[platform]["label"]))


def _validate_aarch64_elf(binary_path):
    _validate_elf(binary_path, "arm64")


def _download_archive(archive_path, opener=None, platform=DEFAULT_PLATFORM, progress=None):
    open_url = opener or urllib.request.urlopen
    request = urllib.request.Request(
        DOWNLOAD_BASE.format(platform),
        headers={"User-Agent": "Kodi-Soloist-Native"},
    )
    context = ssl.create_default_context()
    total = 0
    try:
        response = open_url(
            request,
            timeout=DOWNLOAD_TIMEOUT_SECONDS,
            context=context,
        )
        with response, open(archive_path, "wb") as archive_file:
            final_url = response.geturl()
            parsed_url = urlparse(final_url)
            if (
                parsed_url.scheme.lower() != "https"
                or parsed_url.hostname != "soloist-builds.spotifycdn.com"
            ):
                raise SoloistRuntimeError(
                    "Der Download endete außerhalb der offiziellen Spotify-Quelle"
                )
            try:
                expected = int(response.headers.get("Content-Length") or 0)
            except (AttributeError, TypeError, ValueError):
                expected = 0
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if progress is not None:
                    progress("download", total, expected)
                if total > MAX_ARCHIVE_BYTES:
                    raise SoloistRuntimeError(
                        "Das Spotify-Archiv überschreitet die Größenbegrenzung"
                    )
                archive_file.write(chunk)
    except SoloistRuntimeError:
        raise
    except Exception as error:
        raise SoloistRuntimeError("Der Download von Spotify ist fehlgeschlagen") from error
    if total == 0:
        raise SoloistRuntimeError("Spotify hat ein leeres Archiv geliefert")


def _extract_binary(archive_path, candidate_path):
    try:
        with tarfile.open(archive_path, mode="r|gz") as archive:
            binary_count = 0
            seen_names = set()
            total_size = 0
            member_count = 0
            for member in archive:
                member_count += 1
                if member_count > 3:
                    raise SoloistRuntimeError(
                        "Spotify-Archiv enthält eine ungültige Anzahl Dateien"
                    )
                name = member.name
                if (
                    not name
                    or name.startswith("/")
                    or ".." in name.split("/")
                    or "\\" in name
                ):
                    raise SoloistRuntimeError("Spotify-Archiv enthält einen ungültigen Pfad")
                if name in seen_names:
                    raise SoloistRuntimeError("Spotify-Archiv enthält doppelte Einträge")
                seen_names.add(name)
                total_size += member.size
                if (
                    member.size < 0
                    or member.size > MAX_BINARY_BYTES
                    or total_size > MAX_ARCHIVE_BYTES
                ):
                    raise SoloistRuntimeError("Spotify-Archiv überschreitet die Größenbegrenzung")
                if name == "soloist":
                    if not member.isfile():
                        raise SoloistRuntimeError("Spotify-Archiv enthält kein reguläres Binary")
                    binary_count += 1
                    if member.size <= 0 or member.size > MAX_BINARY_BYTES:
                        raise SoloistRuntimeError("Das Spotify-Binary hat eine ungültige Größe")
                    source = archive.extractfile(member)
                    if source is None:
                        raise SoloistRuntimeError("Das Spotify-Binary kann nicht gelesen werden")
                    with source, open(candidate_path, "wb") as candidate:
                        remaining = member.size
                        while remaining:
                            chunk = source.read(min(1024 * 1024, remaining))
                            if not chunk:
                                raise SoloistRuntimeError("Das Spotify-Binary ist unvollständig")
                            candidate.write(chunk)
                            remaining -= len(chunk)
                        if source.read(1):
                            raise SoloistRuntimeError(
                                "Das Spotify-Binary ist größer als im Archiv angegeben"
                            )
                elif name not in ("CHANGELOG.md", "THIRD_PARTY_LICENSES.txt"):
                    raise SoloistRuntimeError("Spotify-Archiv enthält einen unerwarteten Eintrag")
                elif not member.isfile():
                    raise SoloistRuntimeError("Spotify-Archiv enthält einen unerwarteten Dateityp")

            if member_count == 0 or binary_count != 1:
                raise SoloistRuntimeError("Spotify-Archiv enthält nicht genau ein Soloist-Binary")
        os.chmod(candidate_path, 0o700)
    except SoloistRuntimeError:
        raise
    except (OSError, EOFError, tarfile.TarError, zlib.error) as error:
        raise SoloistRuntimeError(
            "Das Spotify-Archiv ist beschädigt oder ungültig ({})".format(
                type(error).__name__
            )
        ) from error


def _check_version(binary_path, runner=None, platform=DEFAULT_PLATFORM):
    run = runner or subprocess.run
    try:
        result = run(
            [binary_path, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except Exception as error:
        raise SoloistRuntimeError(
            "Das Soloist-Binary kann auf diesem Gerät nicht gestartet werden"
        ) from error
    output = result.stdout or ""
    missing = re.search(r"error while loading shared libraries: ([\w.+-]+\.so[\w.]*)", output)
    if result.returncode != 0 and missing:
        raise MissingLibraryError(missing.group(1))
    if result.returncode != 0 or PLATFORMS[platform]["version"] not in output.lower():
        raise SoloistRuntimeError("Spotify lieferte kein startfähiges {}-Binary".format(
            PLATFORMS[platform]["label"]))
    return output.strip()


def install_soloist(data_dir, opener=None, runner=None, platform=None, progress=None):
    """Download, validate, and atomically install Soloist under add-on data."""
    platform = platform or detect_platform()
    root = os.path.join(data_dir, "soloist")
    binary_dir = os.path.join(root, "bin")
    runtime_dir = os.path.join(data_dir, "runtime")
    final_path = os.path.join(binary_dir, "soloist")
    archive_path = None
    candidate_path = None
    try:
        os.makedirs(binary_dir, mode=0o700, exist_ok=True)
        os.makedirs(runtime_dir, mode=0o700, exist_ok=True)
        os.chmod(binary_dir, 0o700)
        os.chmod(runtime_dir, 0o700)
        archive_descriptor, archive_path = tempfile.mkstemp(
            prefix="soloist-", suffix=".tar.gz", dir=runtime_dir
        )
        os.close(archive_descriptor)
        candidate_descriptor, candidate_path = tempfile.mkstemp(
            prefix=".soloist-", dir=binary_dir
        )
        os.close(candidate_descriptor)
        _download_archive(archive_path, opener=opener, platform=platform, progress=progress)
        if progress is not None:
            progress("verify", 0, 0)
        _extract_binary(archive_path, candidate_path)
        _validate_elf(candidate_path, platform)
        version = _check_version(candidate_path, runner=runner, platform=platform)
        os.replace(candidate_path, final_path)
        return final_path, version
    except SoloistRuntimeError:
        raise
    except OSError as error:
        raise SoloistRuntimeError("Kodi-Datenpfad ist nicht beschreibbar") from error
    finally:
        for temporary_path in (archive_path, candidate_path):
            if temporary_path is None:
                continue
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass


def build_date(version_text):
    """Build date from `soloist --version`, e.g. `... build 1795456923 (20261123) ...`."""
    match = re.search(r"\((\d{4})(\d{2})(\d{2})\)", version_text or "")
    if not match:
        return None
    try:
        return datetime.date(*(int(part) for part in match.groups()))
    except ValueError:
        return None


def expiry_date(version_text):
    built = build_date(version_text)
    return built + datetime.timedelta(days=SOLOIST_LIFETIME_DAYS) if built else None


def refresh_state(version_text, today=None):
    """"ok", "due" (less than REFRESH_BEFORE_DAYS left), "expired" or "unknown"."""
    expires = expiry_date(version_text)
    if expires is None:
        return "unknown"
    today = today or datetime.date.today()
    if today >= expires:
        return "expired"
    if (expires - today).days <= REFRESH_BEFORE_DAYS:
        return "due"
    return "ok"


def installed_version(binary_path, platform=DEFAULT_PLATFORM, runner=None):
    """`soloist --version` of the installed binary (raises SoloistRuntimeError)."""
    return _check_version(binary_path, runner=runner, platform=platform)
