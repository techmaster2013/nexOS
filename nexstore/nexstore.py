#!/usr/bin/env python3
"""nexStore: browse, install, update and run nex HTML apps on nexOS.

  nexstore            open the store
  nexstore --app ID   run an installed app in its own window

The store UI (ui/) is a local page; all network and file work happens here in
worker threads (nexstore_core), so a slow or missing network never freezes the
window. Messages: page -> Python via the "nexstore" script message handler,
Python -> page via window.nexStore.render()/notify().
"""

import json
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk, WebKit2  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nexstore_core as core  # noqa: E402

APP_ID = "io.nexOS.nexStore"
UI_INDEX = Path(__file__).resolve().parent / "ui" / "index.html"


def harden(webview):
    settings = webview.get_settings()
    settings.set_enable_developer_extras(False)
    settings.set_allow_file_access_from_file_urls(False)
    settings.set_allow_universal_access_from_file_urls(False)
    settings.set_javascript_can_open_windows_automatically(False)
    settings.set_enable_write_console_messages_to_stdout(False)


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


class StoreWindow(Gtk.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="nexStore")
        self.set_default_size(1000, 720)
        self.set_size_request(560, 480)
        self.set_icon_name(APP_ID)
        self.entries = {}
        self.catalog = None
        self.catalog_error = None
        self.busy = {}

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
            kind, app_id = message.get("type"), message.get("id")
        except (ValueError, AttributeError):
            return
        if kind in ("ready", "refresh"):
            self.refresh()
        elif kind in ("install", "update") and app_id in self.entries:
            self.run_task(app_id, "installing" if kind == "install" else "updating",
                          lambda: core.install(self.entries[app_id]),
                          lambda manifest: f"{manifest['name']} is installed.")
        elif kind == "uninstall" and core.valid_app_id(app_id):
            name = self.display_name(app_id)
            self.run_task(app_id, "removing", lambda: core.uninstall(app_id),
                          lambda _result: f"{name} was removed.")
        elif kind == "open" and core.valid_app_id(app_id):
            self.open_app(app_id)

    def send(self, function, payload):
        run_js(self.web, f"window.nexStore && window.nexStore.{function}({json.dumps(payload)});")

    def push_state(self):
        installed = core.installed_apps()
        entries = list(self.entries.values())
        state = {
            "status": "loading" if self.catalog is None else "ready",
            "apps": core.state_for(entries, installed, catalog_known=self.catalog is not None),
            "busy": self.busy,
        }
        if self.catalog:
            state.update(source=self.catalog.get("source"), fetchedAt=self.catalog.get("fetched_at"),
                         error=self.catalog.get("error"), skipped=self.catalog.get("skipped", []))
        elif self.catalog_error:
            state.update(status="error", error=self.catalog_error)
        self.send("render", state)

    def notify(self, message, ok=True):
        self.send("notify", {"message": message, "ok": ok})

    def display_name(self, app_id):
        manifest = core.read_manifest(app_id) or {}
        return manifest.get("name") or self.entries.get(app_id, {}).get("name") or app_id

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
        self.catalog, self.catalog_error = None, None
        self.push_state()

        def done(result, error):
            if error:
                self.catalog_error = error
            else:
                self.catalog = result
                self.entries = {entry["id"]: entry for entry in result["entries"]}
            self.push_state()
            return False
        self.in_thread(core.load_catalog, done)

    def run_task(self, app_id, label, work, success):
        if app_id in self.busy:
            return
        self.busy[app_id] = label
        self.push_state()

        def done(result, error):
            self.busy.pop(app_id, None)
            self.push_state()
            self.notify(error or success(result), ok=error is None)
            return False
        self.in_thread(work, done)

    def open_app(self, app_id):
        if core.read_manifest(app_id) is None:
            self.notify("That app is not installed.", ok=False)
            return
        try:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--app", app_id],
                             start_new_session=True)
        except OSError as exc:
            self.notify(f"Couldn't start the app: {exc}", ok=False)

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
