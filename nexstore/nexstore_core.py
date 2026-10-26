"""nexStore catalog, package and install logic (no GTK; unit-testable).

Formats (unchanged, shared with techmaster2013/nexHTML/store):
  catalog.json  {"schema": "nexpkg-catalog-v1", "packages": [entry, ...]}
                entry: id, name, version, description, icon (emoji), package (URL)
  <id>.nexpkg   {"format": "nexpkg", "version": 1, "id", "name", "versionName",
                 "description", "icon", "entry" (HTML URL), "permissions": []}

An install downloads the package metadata and its HTML entry into
~/.local/share/nexstore/apps/<id>/ so installed apps run offline, and writes a
desktop launcher. Installs from earlier nexStore versions (manifest only, remote
entry) keep working and are offered as an update.
"""

import json
import os
import re
import shutil
import socket
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CATALOG_URL = os.environ.get(
    "NEXSTORE_CATALOG_URL",
    "https://raw.githubusercontent.com/techmaster2013/nexHTML/main/store/catalog.json",
)
CATALOG_SCHEMA = "nexpkg-catalog-v1"
USER_AGENT = "nexStore/2 (nexOS)"
TIMEOUT = 10
MAX_CATALOG_BYTES = 1 << 20
MAX_PACKAGE_BYTES = 256 << 10
MAX_APP_BYTES = 8 << 20
APP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _xdg(var, default):
    return Path(os.environ.get(var) or Path.home() / default)


DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "nexstore"
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache") / "nexstore"
APPS_DIR = DATA_DIR / "apps"
WEBDATA_DIR = DATA_DIR / "webdata"
LAUNCHER_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "applications"
ICON_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "icons/hicolor/scalable/apps"
CATALOG_CACHE = CACHE_DIR / "catalog.json"


class StoreError(Exception):
    """An error with a message suitable for showing to the user."""


# --- network ---------------------------------------------------------------

def _allowed_url(url, base_scheme="https"):
    scheme = urllib.parse.urlsplit(url).scheme
    # file:// only when the catalog itself is local (development and tests).
    return scheme == "https" or (scheme == "file" and base_scheme == "file")


def fetch(url, limit, base_scheme="https"):
    """Download url (https, or file for a local catalog) and return bytes."""
    if not isinstance(url, str) or not _allowed_url(url, base_scheme):
        raise StoreError(f"Refusing to download from an insecure or invalid address: {url!r}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    host = urllib.parse.urlsplit(url).hostname or "the server"
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise StoreError(f"{host} answered {exc.code} {exc.reason} for {url}") from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, socket.gaierror):
            raise StoreError(f"Can't find {host}. Check your internet connection.") from exc
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise StoreError(f"{host} took too long to respond.") from exc
        if isinstance(reason, ssl.SSLError):
            raise StoreError(f"Secure connection to {host} failed ({reason}).") from exc
        if isinstance(reason, FileNotFoundError):
            raise StoreError(f"Not found: {url}") from exc
        raise StoreError(f"Can't reach {host}: {reason}") from exc
    except (socket.timeout, TimeoutError) as exc:
        raise StoreError(f"{host} took too long to respond.") from exc
    except OSError as exc:
        raise StoreError(f"Network error talking to {host}: {exc}") from exc
    if len(data) > limit:
        raise StoreError(f"{url} is larger than nexStore allows ({limit // 1024} KiB).")
    return data


def fetch_json(url, limit, base_scheme="https"):
    data = fetch(url, limit, base_scheme)
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StoreError(f"{url} is not valid JSON ({exc}).") from exc


# --- catalog ---------------------------------------------------------------

def valid_app_id(value):
    return isinstance(value, str) and bool(APP_ID_RE.match(value))


def _text(value, limit):
    if not isinstance(value, str):
        return ""
    value = "".join(ch for ch in value if ch.isprintable())
    return value.strip()[:limit]


def normalize_entry(raw):
    """Return (entry, None) for a usable catalog entry or (None, reason)."""
    if not isinstance(raw, dict):
        return None, "entry is not an object"
    app_id = raw.get("id")
    if not valid_app_id(app_id):
        return None, f"invalid id {app_id!r}"
    version = raw.get("version")
    if isinstance(version, (int, float)):
        version = str(version)
    if not isinstance(version, str) or not version.strip():
        return None, f"{app_id}: missing version"
    package = raw.get("package")
    entry = {
        "id": app_id,
        "name": _text(raw.get("name"), 60) or app_id,
        "version": _text(version, 32),
        "description": _text(raw.get("description"), 300),
        "icon": _text(raw.get("icon"), 8),
        "package": package if isinstance(package, str) else "",
    }
    return entry, None


def parse_catalog(data):
    """Validate a decoded catalog. Returns (entries, skipped_reasons)."""
    if not isinstance(data, dict) or not isinstance(data.get("packages"), list):
        raise StoreError("The catalog has no package list.")
    schema = data.get("schema")
    if schema != CATALOG_SCHEMA:
        raise StoreError(f"Unsupported catalog format {schema!r}; nexStore reads {CATALOG_SCHEMA}.")
    entries, skipped, seen = [], [], set()
    for raw in data["packages"]:
        entry, reason = normalize_entry(raw)
        if entry and entry["id"] in seen:
            entry, reason = None, f"{entry['id']}: duplicate id"
        if entry:
            seen.add(entry["id"])
            entries.append(entry)
        else:
            skipped.append(reason)
    return entries, skipped


def load_catalog(url=None):
    """Fetch the catalog, falling back to the last good copy when offline.

    Returns a dict: entries, skipped, source ("network"|"cache"), fetched_at
    (epoch seconds) and error (message when the network copy failed).
    """
    url = url or CATALOG_URL
    try:
        raw = fetch_json(url, MAX_CATALOG_BYTES, urllib.parse.urlsplit(url).scheme)
        entries, skipped = parse_catalog(raw)
    except StoreError as exc:
        cached = _read_cached_catalog(url)
        if cached is None:
            raise
        cached["error"] = str(exc)
        return cached
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _write_atomic(CATALOG_CACHE, json.dumps({"url": url, "fetched_at": time.time(), "catalog": raw}))
    return {"entries": entries, "skipped": skipped, "source": "network",
            "fetched_at": time.time(), "error": None}


def _read_cached_catalog(url):
    try:
        cached = json.loads(CATALOG_CACHE.read_text(encoding="utf-8"))
        if cached.get("url") != url:
            return None
        entries, skipped = parse_catalog(cached["catalog"])
    except (OSError, ValueError, KeyError, TypeError, StoreError):
        return None
    return {"entries": entries, "skipped": skipped, "source": "cache",
            "fetched_at": cached.get("fetched_at"), "error": None}


def catalog_base(url):
    """The store/ directory URL that holds packages/ and apps/."""
    return url.rsplit("/", 1)[0] + "/"


# --- versions --------------------------------------------------------------

def _version_key(version):
    parts = re.findall(r"\d+|[A-Za-z]+", str(version))
    return [(0, int(p)) if p.isdigit() else (1, p) for p in parts]


def is_newer(candidate, installed):
    if not installed:
        return True
    if str(candidate) == str(installed):
        return False
    return _version_key(candidate) > _version_key(installed)


# --- installed apps --------------------------------------------------------

def app_dir(app_id):
    if not valid_app_id(app_id):
        raise StoreError(f"Invalid app id {app_id!r}.")
    return APPS_DIR / app_id


def read_manifest(app_id):
    try:
        manifest = json.loads((app_dir(app_id) / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, StoreError):
        return None
    if not isinstance(manifest, dict) or manifest.get("id") != app_id:
        return None
    return manifest


def installed_apps():
    """Installed manifests keyed by id; unreadable installs are skipped."""
    result = {}
    if not APPS_DIR.is_dir():
        return result
    for path in sorted(APPS_DIR.iterdir()):
        if path.is_dir() and valid_app_id(path.name):
            manifest = read_manifest(path.name)
            if manifest:
                result[path.name] = manifest
    return result


def local_entry(app_id):
    """Path to the offline copy of an installed app, or None (legacy install)."""
    path = app_dir(app_id) / "app.html"
    return path if path.is_file() else None


def installed_version(manifest):
    # nexStore 1 stored the raw .nexpkg, whose "version" is the format version.
    return manifest.get("catalogVersion") or manifest.get("versionName") or ""


def state_for(entries, installed, catalog_known=True):
    """Merge catalog and installed state for the UI.

    catalog_known=False (no catalog could be loaded) lists installed apps
    without claiming they left the catalog.
    """
    apps = []
    catalog_ids = set()
    for entry in entries:
        catalog_ids.add(entry["id"])
        manifest = installed.get(entry["id"])
        item = dict(entry, installed=bool(manifest), update=False, installedVersion=None)
        if manifest:
            item["installedVersion"] = installed_version(manifest)
            item["update"] = (is_newer(entry["version"], item["installedVersion"])
                              or local_entry(entry["id"]) is None)
        apps.append(item)
    for app_id, manifest in installed.items():
        if app_id not in catalog_ids:
            apps.append({
                "id": app_id, "name": manifest.get("name") or app_id,
                "version": installed_version(manifest), "installedVersion": installed_version(manifest),
                "description": manifest.get("description", ""), "icon": manifest.get("icon", ""),
                "installed": True, "update": False, "removedFromCatalog": catalog_known,
            })
    return apps


def install(entry, catalog_url=None):
    """Download and install (or update) one catalog entry. Returns the manifest."""
    catalog_url = catalog_url or CATALOG_URL
    scheme = urllib.parse.urlsplit(catalog_url).scheme
    app_id = entry["id"]
    target = app_dir(app_id)
    base = catalog_base(catalog_url)

    package, errors = None, []
    for url in _unique([entry.get("package"), f"{base}packages/{app_id}.nexpkg"]):
        try:
            package = fetch_json(url, MAX_PACKAGE_BYTES, scheme)
            break
        except StoreError as exc:
            errors.append(str(exc))
    if package is None:
        raise StoreError(f"Couldn't download the {entry['name']} package. " + errors[-1])
    if not isinstance(package, dict) or package.get("format") != "nexpkg" or package.get("id") != app_id:
        raise StoreError(f"The {entry['name']} package is invalid (format or id mismatch).")

    html, source = None, None
    for url in _unique([package.get("entry"), f"{base}apps/{app_id}.html"]):
        try:
            html = fetch(url, MAX_APP_BYTES, scheme)
            source = url
            break
        except StoreError as exc:
            errors.append(str(exc))
    if html is None:
        raise StoreError(f"Couldn't download {entry['name']}. " + errors[-1])
    if b"<" not in html[:4096]:
        raise StoreError(f"{entry['name']} did not download as an HTML app.")

    manifest = {
        "format": "nexpkg",
        "version": package.get("version", 1),
        "id": app_id,
        "name": _text(package.get("name"), 60) or entry["name"],
        "versionName": _text(package.get("versionName"), 32) or entry["version"],
        "catalogVersion": entry["version"],
        "description": _text(package.get("description"), 300) or entry["description"],
        "icon": _text(package.get("icon"), 8) or entry["icon"],
        "author": _text(package.get("author"), 60),
        "permissions": package.get("permissions") if isinstance(package.get("permissions"), list) else [],
        "entry": source,
        "installedAt": time.time(),
    }

    # Stage next to the target and swap, so a failed update keeps the old app.
    APPS_DIR.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{app_id}-", dir=APPS_DIR))
    try:
        (staging / "app.html").write_bytes(html)
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
        old = None
        if target.exists():
            old = target.with_name(f".{app_id}-old")
            shutil.rmtree(old, ignore_errors=True)
            target.rename(old)
        staging.rename(target)
        if old:
            shutil.rmtree(old, ignore_errors=True)
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise StoreError(f"Couldn't save {entry['name']}: {exc}") from exc
    write_launcher(manifest)
    return manifest


def uninstall(app_id):
    target = app_dir(app_id)
    if target.exists():
        shutil.rmtree(target)
    shutil.rmtree(WEBDATA_DIR / app_id, ignore_errors=True)
    for path in (launcher_path(app_id), ICON_DIR / f"nexapp-{app_id}.svg"):
        try:
            path.unlink()
        except FileNotFoundError:
            pass


# --- desktop integration ---------------------------------------------------

def launcher_path(app_id):
    return LAUNCHER_DIR / f"nexapp-{app_id}.desktop"


def _desktop_string(value):
    value = "".join(ch for ch in str(value) if ch.isprintable())
    return value.replace("\\", "\\\\")


def write_launcher(manifest):
    app_id = manifest["id"]
    if not valid_app_id(app_id):
        raise StoreError(f"Invalid app id {app_id!r}.")
    icon = "io.nexOS.nexStore"
    if manifest.get("icon"):
        ICON_DIR.mkdir(parents=True, exist_ok=True)
        _write_atomic(ICON_DIR / f"nexapp-{app_id}.svg", emoji_icon_svg(manifest["icon"]))
        icon = f"nexapp-{app_id}"
    LAUNCHER_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={_desktop_string(manifest['name'])}",
        f"Comment={_desktop_string(manifest.get('description') or 'nexStore app')}",
        f"Exec=nexstore --app {app_id}",
        f"Icon={icon}",
        "Terminal=false",
        "Categories=Utility;",
        f"StartupWMClass=nexapp-{app_id}",
        "X-nexStore-App=true",
        "",
    ]
    _write_atomic(launcher_path(app_id), "\n".join(lines))


def emoji_icon_svg(emoji):
    from xml.sax.saxutils import escape
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <rect x="8" y="8" width="112" height="112" rx="26" fill="#25213a"/>
  <rect x="8.5" y="8.5" width="111" height="111" rx="25.5" fill="none" stroke="#ffffff" stroke-opacity="0.12"/>
  <text x="64" y="86" font-size="60" text-anchor="middle" font-family="Noto Color Emoji, sans-serif">{escape(emoji)}</text>
</svg>
"""


# --- helpers ---------------------------------------------------------------

def _unique(urls):
    seen = []
    for url in urls:
        if isinstance(url, str) and url and url not in seen:
            seen.append(url)
    return seen


def _write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
