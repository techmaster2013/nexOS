#!/usr/bin/env python3
"""nexStore: the nexOS app store.

  nexstore            open the store
  nexstore --app ID   run an installed nex web app in its own window

One storefront for three sources: Flatpak apps from Flathub and Debian
packages from the curated catalog (nexstore_sources), and nex web apps from the
nexHTML catalog (nexstore_core). The store UI (ui/) is a local page; network,
file and package work runs in worker threads, so the window never freezes.
Messages: page -> Python via the "nexstore" script message handler, Python ->
page via window.nexStore.render()/notify().
"""

import json
import os
import subprocess
import sys
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gio, GLib, Gtk, WebKit2  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nexstore_core as core  # noqa: E402
import nexstore_sources as sources  # noqa: E402

APP_ID = "io.nexOS.nexStore"
UI_INDEX = Path(__file__).resolve().parent / "ui" / "index.html"
WEB_PREFIX = "web:"


def harden(webview):
    settings = webview.get_settings()
    # NEXSTORE_DEBUG=1 prints page errors to stdout while developing.
    debug = bool(os.environ.get("NEXSTORE_DEBUG"))
    settings.set_enable_developer_extras(debug)
    settings.set_allow_file_access_from_file_urls(False)
    settings.set_allow_universal_access_from_file_urls(False)
    settings.set_javascript_can_open_windows_automatically(False)
    settings.set_enable_write_console_messages_to_stdout(debug)


def open_externally(window, uri):
    try:
        Gtk.show_uri_on_window(window, uri, Gtk.get_current_event_time())
    except GLib.Error as exc:
        print(f"nexStore: cannot open {uri}: {exc.message}", file=sys.stderr)


def run_js(webview, script):
    try:
        webview.evaluate_javascript(script, -1, None, None, None, None, None)
    except (AttributeError, TypeError):  # WebKitGTK < 2.40
        webview.run_javascript(script, None, None, None)


def is_live_session():
    try:
        return "boot=live" in Path("/proc/cmdline").read_text().split()
    except OSError:
        return False


def theme_icon_uri(desktop_file):
    """file:// URI of a launcher's icon in the current icon theme, or ''."""
    try:
        info = Gio.DesktopAppInfo.new_from_filename(desktop_file)
        icon = info.get_icon() if info else None
        if icon is None:
            return ""
        found = Gtk.IconTheme.get_default().lookup_by_gicon(icon, 128, 0)
        return Path(found.get_filename()).as_uri() if found and found.get_filename() else ""
    except (GLib.Error, TypeError):
        return ""


class StoreWindow(Gtk.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="nexStore")
        self.set_default_size(1180, 780)
        self.set_size_request(640, 520)
        self.set_icon_name(APP_ID)
        try:
            self.curated = sources.load_catalog()
            self.curated_error = None
        except (OSError, ValueError, core.StoreError) as exc:
            self.curated = {"apps": {}, "categories": [], "featured": [], "collections": []}
            self.curated_error = f"The built-in catalog could not be read: {exc}"
        self.meta = {}
        self.flatpaks = {}
        self.debs = set()
        self.updates = set()
        self.deb_icons = {}
        self.scanned = False
        self.web_entries = {}
        self.web_catalog = None
        self.web_error = None
        self.busy = {}
        self.progress = {}
        self.push_pending = False
        self.live = is_live_session()

        manager = WebKit2.UserContentManager()
        manager.connect("script-message-received::nexstore", self.on_message)
        manager.register_script_message_handler("nexstore")
        self.web = WebKit2.WebView.new_with_user_content_manager(manager)
        harden(self.web)
        self.web.connect("decide-policy", self.on_decide_policy)
        self.web.connect("context-menu", lambda *args: True)
        self.add(self.web)
        self.web.load_uri(UI_INDEX.as_uri())
        self.show_all()

    # --- page communication -------------------------------------------------

    def on_message(self, _manager, result):
        try:
            message = json.loads(result.get_js_value().to_string())
            kind, key = message.get("type"), message.get("id")
        except (ValueError, AttributeError):
            return
        if kind in ("ready", "refresh"):
            self.refresh()
        elif kind in ("install", "update", "uninstall") and isinstance(key, str):
            self.start_action(kind, key)
        elif kind == "open" and isinstance(key, str):
            self.open_app(key)
        elif kind == "updateAll":
            for app_key in sorted(self.updates_pending()):
                self.start_action("update", app_key)
        elif kind == "systemUpdates":
            self.launch_argv(["gnome-software", "--mode=updates"])

    def send(self, function, payload):
        run_js(self.web, f"window.nexStore && window.nexStore.{function}({json.dumps(payload)});")

    def push_state(self):
        # Coalesce bursts (metadata arriving, progress ticks) into one render.
        if not self.push_pending:
            self.push_pending = True
            GLib.timeout_add(120, self._push_now)

    def _push_now(self):
        self.push_pending = False
        state = {
            "status": "ready" if self.scanned else "loading",
            "apps": self.curated_apps() + self.web_apps(),
            "categories": self.curated["categories"],
            "featured": self.curated["featured"],
            "collections": self.curated["collections"],
            "busy": self.busy,
            "progress": self.progress,
            "error": self.curated_error,
            "live": self.live,
            "web": {"status": "loading" if self.web_catalog is None and not self.web_error else
                    ("error" if self.web_catalog is None else "ready"),
                    "error": self.web_error or (self.web_catalog or {}).get("error"),
                    "source": (self.web_catalog or {}).get("source"),
                    "fetchedAt": (self.web_catalog or {}).get("fetched_at")},
        }
        self.send("render", state)
        return False

    def notify(self, message, ok=True):
        self.send("notify", {"message": message, "ok": ok})

    # --- state ------------------------------------------------------------------

    def curated_apps(self):
        apps = []
        for key, entry in self.curated["apps"].items():
            meta = self.meta.get(entry["flathub"], {}) if entry["flathub"] else {}
            if entry["source"] == "flatpak":
                installed = entry["ref"] in self.flatpaks
            else:
                installed = entry["ref"] in self.debs
            icon = meta.get("icon") or (self.deb_icons.get(entry["ref"], "") if installed else "")
            apps.append({
                "id": key, "source": entry["source"], "name": entry["name"],
                "summary": entry["summary"] or meta.get("summary", ""),
                "category": entry["category"], "emoji": entry["emoji"], "icon": icon,
                "developer": meta.get("developer", ""), "license": meta.get("license", ""),
                "homepage": meta.get("homepage", ""), "description": meta.get("description", []),
                "screenshots": meta.get("screenshots", []),
                "installed": installed, "update": key in self.updates_pending(),
            })
        return apps

    def web_apps(self):
        installed = core.installed_apps()
        merged = core.state_for(list(self.web_entries.values()), installed,
                                catalog_known=self.web_catalog is not None)
        return [{
            "id": WEB_PREFIX + app["id"], "source": "web", "name": app["name"],
            "summary": app.get("description", ""), "category": "web", "emoji": app.get("icon", ""),
            "icon": "", "developer": "nexHTML", "license": "", "homepage": "",
            "description": [{"type": "p", "text": app.get("description", "")}] if app.get("description") else [],
            "screenshots": [], "installed": app["installed"], "update": app["update"],
            "version": app.get("version", ""), "removedFromCatalog": app.get("removedFromCatalog", False),
        } for app in merged]

    def updates_pending(self):
        pending = {sources.app_key("flatpak", ref) for ref in self.updates if ref in self.flatpaks}
        for app in core.state_for(list(self.web_entries.values()), core.installed_apps()):
            if app["installed"] and app["update"]:
                pending.add(WEB_PREFIX + app["id"])
        return pending

    # --- work -----------------------------------------------------------------

    def in_thread(self, work, done):
        def runner():
            try:
                result, error = work(), None
            except core.StoreError as exc:
                result, error = None, str(exc)
            except Exception as exc:  # keep the UI alive on unexpected failures
                result, error = None, f"Unexpected error: {exc}"
            GLib.idle_add(done, result, error)
        threading.Thread(target=runner, daemon=True).start()

    def refresh(self):
        self.push_state()
        self.web_catalog, self.web_error = None, None

        def web_done(result, error):
            if error:
                self.web_error = error
            else:
                self.web_catalog = result
                self.web_entries = {entry["id"]: entry for entry in result["entries"]}
            self.push_state()
            return False
        self.in_thread(core.load_catalog, web_done)
        self.scan_installed(check_updates=True)
        self.load_metadata()

    def scan_installed(self, check_updates=False):
        refs = [e["ref"] for e in self.curated["apps"].values() if e["source"] == "deb"]

        def work():
            try:
                flatpaks = sources.flatpak_installed()
            except core.StoreError:
                flatpaks = {}
            return flatpaks, sources.deb_installed(refs)

        def done(result, error):
            if result:
                self.flatpaks, self.debs = result
                for name in self.debs:
                    if name not in self.deb_icons:
                        files = []
                        try:
                            files = sources.deb_desktop_files(name)
                        except core.StoreError:
                            pass
                        self.deb_icons[name] = theme_icon_uri(files[0]) if files else ""
            self.scanned = True
            self.push_state()
            if check_updates and self.flatpaks:
                self.in_thread(sources.flatpak_updates, self.updates_done)
            return False
        self.in_thread(work, done)

    def updates_done(self, result, error):
        if result is not None:
            self.updates = result
            self.push_state()
        return False

    def load_metadata(self):
        twins = sorted({e["flathub"] for e in self.curated["apps"].values() if e["flathub"]})

        def fetch_all():
            with ThreadPoolExecutor(max_workers=8) as pool:
                for app_id, meta in zip(twins, pool.map(sources.flathub_meta, twins)):
                    GLib.idle_add(self.meta_arrived, app_id, meta)
        threading.Thread(target=fetch_all, daemon=True).start()

    def meta_arrived(self, app_id, meta):
        if meta:
            self.meta[app_id] = meta
            self.push_state()
        return False

    def task_for(self, kind, key):
        """(label, work(progress), success message) for an action, or None."""
        if key.startswith(WEB_PREFIX):
            web_id = key[len(WEB_PREFIX):]
            entry = self.web_entries.get(web_id)
            if kind in ("install", "update") and entry:
                return ("Installing" if kind == "install" else "Updating",
                        lambda progress: core.install(entry), f"{entry['name']} is installed.")
            if kind == "uninstall" and core.valid_app_id(web_id):
                name = (core.read_manifest(web_id) or {}).get("name") or web_id
                return "Removing", lambda progress: core.uninstall(web_id), f"{name} was removed."
            return None
        entry = self.curated["apps"].get(key)
        if not entry:
            return None
        ref, name = entry["ref"], entry["name"]
        if entry["source"] == "flatpak":
            scope = self.flatpaks.get(ref, "system")
            if kind == "install":
                return "Installing", lambda p: sources.flatpak_install(ref, p), f"{name} is installed."
            if kind == "update":
                return "Updating", lambda p: sources.flatpak_update(ref, scope, p), f"{name} is up to date."
            return "Removing", lambda p: sources.flatpak_uninstall(ref, scope), f"{name} was removed."
        if kind == "install":
            return "Installing", lambda p: sources.deb_install(ref, p), f"{name} is installed."
        if kind == "uninstall":
            return "Removing", lambda p: sources.deb_uninstall(ref), f"{name} was removed."
        return None

    def start_action(self, kind, key):
        task = self.task_for(kind, key)
        if task is None or key in self.busy:
            return
        label, work, success = task
        self.busy[key] = label
        self.progress.pop(key, None)
        self.push_state()

        def progress(percent):
            def update():
                self.progress[key] = percent
                self.push_state()
                return False
            GLib.idle_add(update)

        def done(_result, error):
            self.busy.pop(key, None)
            self.progress.pop(key, None)
            if error is None and kind == "update":
                self.updates.discard(key.split(":", 1)[1])
            self.notify(error or success, ok=error is None)
            self.scan_installed()
            return False
        self.in_thread(lambda: work(progress), done)

    def launch_argv(self, argv):
        try:
            subprocess.Popen(argv, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError as exc:
            self.notify(f"Couldn't start {argv[0]}: {exc}", ok=False)
            return False

    def open_app(self, key):
        if key.startswith(WEB_PREFIX):
            web_id = key[len(WEB_PREFIX):]
            if core.read_manifest(web_id) is None:
                self.notify("That app is not installed.", ok=False)
                return
            self.launch_argv([sys.executable, str(Path(__file__).resolve()), "--app", web_id])
            return
        entry = self.curated["apps"].get(key)
        if not entry:
            return
        try:
            if entry["source"] == "flatpak":
                # Not the .desktop file: many are DBusActivatable, and the session
                # bus doesn't know services installed since login.
                self.launch_argv(["flatpak", "run", entry["ref"]])
                return
            else:
                files = sources.deb_desktop_files(entry["ref"])
                info = Gio.DesktopAppInfo.new_from_filename(files[0]) if files else None
                if info is None:
                    self.notify(f"{entry['name']} has no window to open; it may be a command-line tool.", ok=False)
                    return
            info.launch([], None)
        except (GLib.Error, core.StoreError) as exc:
            self.notify(f"Couldn't open {entry['name']}: {exc}", ok=False)

    def on_decide_policy(self, _webview, decision, decision_type):
        if decision_type not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                                 WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        if uri.startswith(UI_INDEX.parent.as_uri()) and decision_type == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            return False
        decision.ignore()
        if uri.startswith("https://"):
            open_externally(self, uri)
        return True


class NexStore(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.window = None

    def do_activate(self):
        if self.window is None:
            self.window = StoreWindow(self)
        self.window.present()


# --- installed app runner ----------------------------------------------------

ERROR_PAGE = """<!doctype html><meta charset="utf-8"><style>
body{{margin:0;height:100vh;display:grid;place-items:center;background:#16151f;color:#eceaf4;
font:15px Ubuntu,system-ui,sans-serif}}main{{max-width:460px;padding:24px}}p{{color:#aaa5c0}}</style>
<main><h2>{title}</h2><p>{detail}</p></main>"""


class AppWindow(Gtk.Window):
    def __init__(self, manifest, uri):
        super().__init__(title=manifest.get("name") or manifest["id"])
        self.app_uri = uri
        self.set_default_size(900, 640)
        self.set_size_request(360, 280)
        self.set_icon_name(f"nexapp-{manifest['id']}")
        self.web = WebKit2.WebView.new_with_context(self.make_context(manifest["id"]))
        harden(self.web)
        self.web.connect("decide-policy", self.on_decide_policy)
        self.web.connect("load-failed", self.on_load_failed)
        self.add(self.web)
        self.web.load_uri(uri)
        self.show_all()

    @staticmethod
    def make_context(app_id):
        # Separate storage per app: file:// pages would otherwise share one origin.
        base = core.WEBDATA_DIR / app_id
        try:
            manager = WebKit2.WebsiteDataManager(base_data_directory=str(base / "data"),
                                                 base_cache_directory=str(base / "cache"))
            return WebKit2.WebContext.new_with_website_data_manager(manager)
        except (TypeError, AttributeError):
            return WebKit2.WebContext.get_default()

    def on_decide_policy(self, _webview, decision, decision_type):
        if decision_type not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                                 WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        same_page = urllib.parse.urldefrag(uri)[0] == urllib.parse.urldefrag(self.app_uri)[0]
        if same_page and decision_type == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            return False
        decision.ignore()
        if uri.startswith("https://"):
            open_externally(self, uri)
        return True

    def on_load_failed(self, webview, _event, uri, error):
        if error.matches(WebKit2.NetworkError.quark(), WebKit2.NetworkError.CANCELLED):
            return False
        detail = ("This app was installed by an older nexStore and needs the network. "
                  "Open nexStore and choose Update to keep a copy that works offline."
                  if uri.startswith("https://") else GLib.markup_escape_text(error.message))
        webview.load_alternate_html(ERROR_PAGE.format(title="Can't open this app", detail=detail), uri, None)
        return True


def run_app(app_id):
    manifest = core.read_manifest(app_id) if core.valid_app_id(app_id) else None
    if manifest is None:
        print(f"nexStore: {app_id} is not installed", file=sys.stderr)
        return 1
    local = core.local_entry(app_id)
    uri = local.as_uri() if local else manifest.get("entry", "")
    if not (local or uri.startswith("https://")):
        print(f"nexStore: {app_id} has no usable entry; reinstall it", file=sys.stderr)
        return 1
    # On Wayland the app id comes from prgname; it must match nexapp-ID.desktop.
    GLib.set_prgname(f"nexapp-{app_id}")
    GLib.set_application_name(manifest.get("name") or app_id)
    window = AppWindow(manifest, uri)
    window.connect("destroy", Gtk.main_quit)
    Gtk.main()
    return 0


def main(argv):
    if len(argv) == 3 and argv[1] == "--app":
        return run_app(argv[2])
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__.strip().split("\n\n")[0])
        return 0
    return NexStore().run(argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
