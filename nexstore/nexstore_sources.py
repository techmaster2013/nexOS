"""nexStore's curated catalog and its non-web sources (no GTK; unit-testable).

catalog.json (next to this file, shipped with nexOS) lists apps from:
  flatpak  Flathub, installed system-wide like GNOME Software does. nexOS's
           Flatpak polkit rule lets administrators (group sudo) do that
           without a password.
  deb      Debian packages through PackageKit (pkcon); GNOME Shell asks for
           the administrator password.
nex web apps come from the nexHTML catalog (nexstore_core) and are merged in
by the window.

Names, summaries, descriptions, icons and screenshots come from Flathub's
public API (https://flathub.org/api/v2/appstream/<id>), cached for a week; a
deb app may name a Flathub "twin" for its pictures. Everything works without
them, using the catalog's emoji and text.
"""

import html.parser
import json
import os
import pty
import re
import subprocess
import time
from pathlib import Path

import nexstore_core as core

CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"
CATALOG_SCHEMA = "nexstore-catalog-v1"
FLATHUB_API = "https://flathub.org/api/v2/appstream/"
FLATHUB_CACHE = core.CACHE_DIR / "flathub"
FLATHUB_TTL = 7 * 24 * 3600
MAX_META_BYTES = 2 << 20
FLATPAK_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$")
DEB_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9.+-]+$")
SOURCES = ("flatpak", "deb")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class _Text(html.parser.HTMLParser):
    """AppStream description markup (<p>, <ul>/<ol><li>, inline tags) to blocks."""

    def __init__(self):
        super().__init__()
        self.blocks, self.kind, self.parts = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "li"):
            self.flush()
            self.kind = tag

    def handle_endtag(self, tag):
        if tag in ("p", "li"):
            self.flush()

    def handle_data(self, data):
        self.parts.append(data)

    def flush(self):
        text = re.sub(r"\s+", " ", "".join(self.parts)).strip()
        if text:
            self.blocks.append({"type": self.kind or "p", "text": text[:1200]})
        self.kind, self.parts = None, []


def description_blocks(markup):
    if not isinstance(markup, str):
        return []
    parser = _Text()
    parser.feed(markup)
    parser.close()
    parser.flush()
    return parser.blocks[:30]


# --- catalog -------------------------------------------------------------------

def app_key(source, ref):
    return f"{source}:{ref}"


def load_catalog(path=CATALOG_PATH):
    """The curated catalog: entries by key, plus categories/featured/collections."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != CATALOG_SCHEMA:
        raise core.StoreError(f"Unsupported nexStore catalog {data.get('schema')!r}.")
    categories = [c for c in data.get("categories", []) if isinstance(c, dict) and c.get("id")]
    category_ids = {c["id"] for c in categories}
    apps = {}
    for raw in data.get("apps", []):
        source, ref = raw.get("source"), raw.get("ref")
        if source == "flatpak" and not FLATPAK_ID_RE.match(ref or ""):
            continue
        if source == "deb" and not DEB_NAME_RE.match(ref or ""):
            continue
        if source not in SOURCES:
            continue
        twin = raw.get("flathub") if source == "deb" else ref
        apps[app_key(source, ref)] = {
            "id": app_key(source, ref), "source": source, "ref": ref,
            "flathub": twin if twin and FLATPAK_ID_RE.match(twin) else None,
            "name": core._text(raw.get("name"), 60) or ref,
            "summary": core._text(raw.get("summary"), 160),
            "emoji": core._text(raw.get("emoji"), 8),
            "category": raw.get("category") if raw.get("category") in category_ids else "system",
        }
    featured = [key for key in data.get("featured", []) if key in apps]
    return {"apps": apps, "categories": categories, "featured": featured,
            "collections": [c for c in data.get("collections", []) if isinstance(c, dict)]}


# --- Flathub metadata ---------------------------------------------------------

def _pick_size(sizes, width):
    usable = [s for s in sizes if isinstance(s, dict) and str(s.get("src", "")).startswith("https://")]
    if not usable:
        return None
    return min(usable, key=lambda s: abs(int(s.get("width") or 0) - width))["src"]


def _license(value):
    if not isinstance(value, str) or not value:
        return ""
    return "Proprietary" if value.startswith("LicenseRef-proprietary") else value[:60]


def parse_flathub(data):
    """Keep what the store shows from a Flathub appstream document."""
    if not isinstance(data, dict):
        return {}
    shots = []
    for shot in data.get("screenshots") or []:
        if isinstance(shot, dict):
            full, thumb = _pick_size(shot.get("sizes") or [], 1248), _pick_size(shot.get("sizes") or [], 624)
            if full:
                shots.append({"full": full, "thumb": thumb or full, "caption": core._text(shot.get("caption"), 120)})
    urls = data.get("urls") if isinstance(data.get("urls"), dict) else {}
    homepage = urls.get("homepage")
    icon = data.get("icon")
    return {
        "name": core._text(data.get("name"), 60),
        "summary": core._text(data.get("summary"), 160),
        "developer": core._text(data.get("developer_name"), 60),
        "license": _license(data.get("project_license")),
        "homepage": homepage if isinstance(homepage, str) and homepage.startswith("https://") else "",
        "icon": icon if isinstance(icon, str) and icon.startswith("https://") else "",
        "description": description_blocks(data.get("description")),
        "screenshots": shots[:8],
    }


def flathub_meta(app_id, allow_stale=True):
    """Parsed Flathub metadata for app_id (cached), or {} when unavailable."""
    if not FLATPAK_ID_RE.match(app_id or ""):
        return {}
    cache = FLATHUB_CACHE / f"{app_id}.json"
    cached = None
    try:
        cached = json.loads(cache.read_text(encoding="utf-8"))
        if time.time() - cached.get("fetched_at", 0) < FLATHUB_TTL:
            return cached.get("meta", {})
    except (OSError, ValueError, AttributeError):
        cached = None
    try:
        meta = parse_flathub(core.fetch_json(FLATHUB_API + app_id, MAX_META_BYTES))
    except core.StoreError:
        return cached.get("meta", {}) if cached and allow_stale else {}
    core._write_atomic(cache, json.dumps({"fetched_at": time.time(), "meta": meta}))
    return meta


# --- commands --------------------------------------------------------------------

def _run(argv, timeout=60):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise core.StoreError(f"{argv[0]} failed: {exc}") from exc
    return result


def run_streaming(argv, progress=None, tty=False):
    """Run argv, calling progress(percent) for "NN%" or "Percentage: NN" output.

    tty=True gives it a pseudo-terminal: flatpak only draws its progress bar
    on a terminal.
    """
    master = None
    try:
        if tty:
            master, slave = pty.openpty()
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=slave, stderr=slave,
                                       env=dict(os.environ, COLUMNS="120", LINES="40"))
            os.close(slave)
        else:
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT)
    except OSError as exc:
        raise core.StoreError(f"Couldn't start {argv[0]}: {exc}") from exc

    def chunks():
        while True:
            try:
                data = os.read(master, 4096) if tty else process.stdout.read1(4096)
            except OSError:  # EIO: the terminal closed with the process
                return
            if not data:
                return
            yield data

    output, buffer = [], b""
    try:
        for chunk in chunks():
            buffer += chunk
            *lines, buffer = re.split(rb"[\r\n]", buffer)
            for raw in lines:
                line = ANSI_RE.sub("", raw.decode(errors="replace")).strip()
                if not line:
                    continue
                output.append(line)
                match = re.search(r"Percentage:\s*(\d{1,3})\b", line) or re.search(r"\b(\d{1,3})%", line)
                if progress and match and 0 <= int(match.group(1)) <= 100:
                    progress(int(match.group(1)))
    finally:
        if master is not None:
            os.close(master)
    if process.wait() != 0:
        tail = [line for line in output if line][-3:]
        raise core.StoreError(" ".join(tail) or f"{argv[0]} failed with exit code {process.returncode}.")
    return output


# Flatpak ---------------------------------------------------------------------------

def flatpak_installed():
    """{app id: installation} for installed Flatpak apps ("system" or "user")."""
    result = _run(["flatpak", "list", "--app", "--columns=application,installation"])
    installed = {}
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and FLATPAK_ID_RE.match(parts[0]):
            installed[parts[0]] = "user" if parts[1].strip() == "user" else "system"
    return installed


def flatpak_updates():
    """Ids of installed Flatpak apps with an update available (needs the network)."""
    updates = set()
    for scope in ("--system", "--user"):
        result = _run(["flatpak", "remote-ls", scope, "--updates", "--app", "--columns=application"], timeout=120)
        if result.returncode == 0:
            updates.update(line.strip() for line in result.stdout.splitlines() if FLATPAK_ID_RE.match(line.strip()))
    return updates


def flatpak_install(app_id, progress=None):
    _check_flatpak(app_id)
    run_streaming(["flatpak", "install", "--system", "-y", "flathub", app_id], progress, tty=True)


def flatpak_update(app_id, scope, progress=None):
    _check_flatpak(app_id)
    run_streaming(["flatpak", "update", f"--{scope}", "-y", app_id], progress, tty=True)


def flatpak_uninstall(app_id, scope):
    _check_flatpak(app_id)
    run_streaming(["flatpak", "uninstall", f"--{scope}", "--noninteractive", "-y", app_id])


def _check_flatpak(app_id):
    if not FLATPAK_ID_RE.match(app_id or ""):
        raise core.StoreError(f"Invalid Flatpak id {app_id!r}.")


# Debian ----------------------------------------------------------------------------

def deb_installed(names):
    """Names of the given Debian packages that are installed."""
    names = [n for n in names if DEB_NAME_RE.match(n)]
    if not names:
        return set()
    result = _run(["dpkg-query", "-W", "-f=${Package}\t${db:Status-Abbrev}\n", *names])
    return {line.split("\t")[0] for line in result.stdout.splitlines()
            if "\t" in line and line.split("\t")[1].startswith("ii")}


def deb_install(name, progress=None):
    _check_deb(name)
    # A stale package cache is the usual reason an install can't find a package.
    subprocess.run(["pkcon", "refresh"], capture_output=True, timeout=300)
    run_streaming(["pkcon", "install", "--noninteractive", name], progress)


def deb_uninstall(name):
    _check_deb(name)
    run_streaming(["pkcon", "remove", "--noninteractive", name])


def deb_desktop_files(name):
    """Launchers a Debian package ships, for opening it after install."""
    _check_deb(name)
    result = _run(["dpkg-query", "-L", name])
    return [line for line in result.stdout.splitlines()
            if line.startswith("/usr/share/applications/") and line.endswith(".desktop")]


def _check_deb(name):
    if not DEB_NAME_RE.match(name or ""):
        raise core.StoreError(f"Invalid package name {name!r}.")
