#!/usr/bin/env python3
import json
import os
import pathlib
import sys
import urllib.request
from urllib.parse import urlparse, parse_qs

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, WebKit2, GLib

APP_ID = "io.nexOS.nexStore"
CATALOG_URL = "https://raw.githubusercontent.com/techmaster2013/nexHTML/main/store/catalog.json"
PACKAGE_BASE = "https://raw.githubusercontent.com/techmaster2013/nexHTML/main/store/packages"
APP_BASE = "https://techmaster2013.github.io/nexHTML/store/apps"
DATA_HOME = pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local/share"))
INSTALL_DIR = DATA_HOME / "nexstore" / "apps"


def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "nexStore/1.0"})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def installed_manifest(app_id):
    path = INSTALL_DIR / app_id / "manifest.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def install_app(app_id):
    manifest = http_json(f"{PACKAGE_BASE}/{app_id}.nexpkg")
    if manifest.get("format") != "nexpkg" or manifest.get("id") != app_id:
        raise ValueError("invalid nexStore package")

    # nexHTML packages are intentionally HTML-only. Keep the package metadata
    # locally and launch the matching HTML app in the nexStore web runtime.
    manifest["entry"] = f"{APP_BASE}/{app_id}.html"
    target = INSTALL_DIR / app_id
    target.mkdir(parents=True, exist_ok=True)
    (target / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


class AppWindow(Gtk.ApplicationWindow):
    def __init__(self, application, manifest):
        super().__init__(application=application)
        self.manifest = manifest
        self.set_title(manifest.get("name", manifest.get("id", "nex app")))
        self.set_default_size(900, 620)
        self.set_size_request(420, 300)

        web = WebKit2.WebView()
        settings = web.get_settings()
        settings.set_enable_javascript(True)
        web.load_uri(manifest["entry"])
        self.add(web)
        self.show_all()


class StoreWindow(Gtk.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application)
        self.set_title("nexStore")
        self.set_default_size(980, 700)
        self.set_size_request(640, 480)

        self.web = WebKit2.WebView()
        settings = self.web.get_settings()
        settings.set_enable_javascript(True)
        self.web.connect("decide-policy", self.on_decide_policy)
        self.add(self.web)

        ui = pathlib.Path(__file__).resolve().parent / "ui" / "index.html"
        self.web.load_uri(ui.as_uri())
        self.show_all()

    def run_js(self, code):
        try:
            self.web.run_javascript(code, None, None, None)
        except Exception:
            pass

    def notify(self, message, ok=True):
        payload = json.dumps(str(message))
        state = "true" if ok else "false"
        self.run_js(f"window.nexStoreStatus && window.nexStoreStatus({payload}, {state});")

    def on_decide_policy(self, webview, decision, decision_type):
        if decision_type != WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            return False

        request = decision.get_request()
        uri = request.get_uri()
        if not uri.startswith("nexstore://"):
            return False

        decision.ignore()
        parsed = urlparse(uri)
        action = parsed.netloc or parsed.path.lstrip("/")
        params = parse_qs(parsed.query)
        app_id = params.get("id", [""])[0]

        if action == "install" and app_id:
            GLib.idle_add(self.do_install, app_id)
        elif action == "open" and app_id:
            GLib.idle_add(self.do_open, app_id)
        elif action == "refresh":
            self.web.reload()
        return True

    def do_install(self, app_id):
        try:
            manifest = install_app(app_id)
            self.notify(f"installed {manifest.get('name', app_id)}")
            self.run_js(f"window.nexStoreInstalled && window.nexStoreInstalled({json.dumps(app_id)});")
        except Exception as exc:
            self.notify(f"install failed: {exc}", False)
        return False

    def do_open(self, app_id):
        try:
            manifest = installed_manifest(app_id)
            if manifest is None:
                manifest = install_app(app_id)
            AppWindow(self.get_application(), manifest)
        except Exception as exc:
            self.notify(f"open failed: {exc}", False)
        return False


class NexStore(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.window = None

    def do_activate(self):
        if self.window is None:
            self.window = StoreWindow(self)
        self.window.present()


def main():
    app = NexStore()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
