#!/usr/bin/env python3

import json
import os
import pathlib
import shutil
import sys
import urllib.request
from urllib.parse import urlparse, parse_qs

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, WebKit2, GLib


APP_ID = "io.nexOS.nexStore"

CATALOG_URL = (
    "https://raw.githubusercontent.com/"
    "techmaster2013/nexHTML/main/store/catalog.json"
)

PACKAGE_BASE = (
    "https://raw.githubusercontent.com/"
    "techmaster2013/nexHTML/main/store/packages"
)

APP_BASE = (
    "https://techmaster2013.github.io/"
    "nexHTML/store/apps"
)

DATA_HOME = pathlib.Path(
    os.environ.get(
        "XDG_DATA_HOME",
        pathlib.Path.home() / ".local/share",
    )
)

INSTALL_DIR = DATA_HOME / "nexstore" / "apps"
APPLICATIONS_DIR = DATA_HOME / "applications"


def http_json(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "nexStore/1.0"},
    )

    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def safe_app_id(app_id):
    if not isinstance(app_id, str) or not app_id or not app_id[0].isalnum():
        raise ValueError("empty app id")

    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."

    if any(char not in allowed for char in app_id):
        raise ValueError("invalid app id")

    return app_id


def app_directory(app_id):
    return INSTALL_DIR / safe_app_id(app_id)


def desktop_path(app_id):
    return APPLICATIONS_DIR / f"nexapp-{safe_app_id(app_id)}.desktop"


def installed_manifest(app_id):
    path = app_directory(app_id) / "manifest.json"

    if not path.exists():
        return None

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def installed_ids():
    if not INSTALL_DIR.exists():
        return []

    result = []

    for directory in INSTALL_DIR.iterdir():
        if not directory.is_dir():
            continue

        if (directory / "manifest.json").exists():
            result.append(directory.name)

    return sorted(result)


def desktop_escape(value):
    return str(value).replace("\\", "\\\\").replace("\n", " ")


def create_desktop_launcher(manifest):
    app_id = safe_app_id(manifest["id"])
    name = desktop_escape(manifest.get("name", app_id))
    description = desktop_escape(
        manifest.get("description", f"{name} for nexOS")
    )

    APPLICATIONS_DIR.mkdir(parents=True, exist_ok=True)

    launcher = desktop_path(app_id)

    launcher.write_text(
        "\n".join([
            "[Desktop Entry]",
            "Type=Application",
            f"Name={name}",
            f"Comment={description}",
            f"Exec=nexstore --app {app_id}",
            "Icon=applications-internet",
            "Terminal=false",
            "Categories=Game;Utility;",
            f"StartupWMClass=nexapp-{app_id}",
            "StartupNotify=true",
            "",
        ]),
        encoding="utf-8",
    )

    launcher.chmod(0o755)


def install_app(app_id):
    app_id = safe_app_id(app_id)

    manifest = http_json(
        f"{PACKAGE_BASE}/{app_id}.nexpkg"
    )

    if (
        manifest.get("format") != "nexpkg"
        or manifest.get("id") != app_id
    ):
        raise ValueError("invalid nexStore package")

    # nexHTML packages are HTML apps hosted by nexHTML.
    # The local manifest makes installation persistent, while the
    # generated .desktop launcher makes the app visible to GNOME.
    manifest["entry"] = f"{APP_BASE}/{app_id}.html"

    target = app_directory(app_id)
    target.mkdir(parents=True, exist_ok=True)

    (target / "manifest.json").write_text(
        json.dumps(
            manifest,
            indent=2,
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )

    create_desktop_launcher(manifest)

    return manifest


def uninstall_app(app_id):
    app_id = safe_app_id(app_id)

    target = app_directory(app_id)
    launcher = desktop_path(app_id)

    if target.exists():
        shutil.rmtree(target)

    try:
        launcher.unlink()
    except FileNotFoundError:
        pass


class AppWindow(Gtk.ApplicationWindow):
    def __init__(self, manifest, application=None):
        super().__init__(application=application)

        self.manifest = manifest

        app_id = manifest.get("id", "app")
        name = manifest.get("name", app_id)

        self.set_title(name)
        self.set_default_size(900, 620)
        self.set_size_request(420, 300)

        try:
            self.set_wmclass(
                f"nexapp-{app_id}",
                f"nexapp-{app_id}",
            )
        except Exception:
            pass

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

        self.web.connect(
            "decide-policy",
            self.on_decide_policy,
        )

        self.web.connect(
            "load-changed",
            self.on_load_changed,
        )

        self.add(self.web)

        ui = (
            pathlib.Path(__file__).resolve().parent
            / "ui"
            / "index.html"
        )

        self.web.load_uri(ui.as_uri())
        self.show_all()

    def run_js(self, code):
        try:
            self.web.run_javascript(
                code,
                None,
                None,
                None,
            )
        except Exception:
            pass

    def send_installed_state(self):
        payload = json.dumps(installed_ids())

        self.run_js(
            "window.nexStoreSetInstalled && "
            f"window.nexStoreSetInstalled({payload});"
        )

    def on_load_changed(self, webview, load_event):
        if load_event == WebKit2.LoadEvent.FINISHED:
            self.send_installed_state()

    def notify(self, message, ok=True):
        payload = json.dumps(str(message))
        state = "true" if ok else "false"

        self.run_js(
            "window.nexStoreStatus && "
            f"window.nexStoreStatus({payload}, {state});"
        )

    def on_decide_policy(
        self,
        webview,
        decision,
        decision_type,
    ):
        if (
            decision_type
            != WebKit2.PolicyDecisionType.NAVIGATION_ACTION
        ):
            return False

        request = decision.get_request()
        uri = request.get_uri()

        if not uri.startswith("nexstore://"):
            return False

        decision.ignore()

        parsed = urlparse(uri)

        action = (
            parsed.netloc
            or parsed.path.lstrip("/")
        )

        params = parse_qs(parsed.query)
        app_id = params.get("id", [""])[0]

        if action == "install" and app_id:
            GLib.idle_add(
                self.do_install,
                app_id,
            )

        elif action == "open" and app_id:
            GLib.idle_add(
                self.do_open,
                app_id,
            )

        elif action == "uninstall" and app_id:
            GLib.idle_add(
                self.do_uninstall,
                app_id,
            )

        elif action == "installed":
            GLib.idle_add(
                self.send_installed_state,
            )

        elif action == "refresh":
            self.web.reload()

        return True

    def do_install(self, app_id):
        try:
            manifest = install_app(app_id)

            self.notify(
                f"installed "
                f"{manifest.get('name', app_id)}"
            )

            self.send_installed_state()

        except Exception as exc:
            self.notify(
                f"install failed: {exc}",
                False,
            )

        return False

    def do_open(self, app_id):
        try:
            manifest = installed_manifest(app_id)

            if manifest is None:
                self.notify(
                    "app is not installed",
                    False,
                )
                return False

            AppWindow(manifest, self.get_application())

        except Exception as exc:
            self.notify(
                f"open failed: {exc}",
                False,
            )

        return False

    def do_uninstall(self, app_id):
        try:
            manifest = installed_manifest(app_id)
            name = (
                manifest.get("name", app_id)
                if manifest
                else app_id
            )

            uninstall_app(app_id)

            self.notify(
                f"uninstalled {name}"
            )

            self.send_installed_state()

        except Exception as exc:
            self.notify(
                f"uninstall failed: {exc}",
                False,
            )

        return False


class NexStore(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID
        )

        self.window = None

    def do_activate(self):
        if self.window is None:
            self.window = StoreWindow(self)

        self.window.present()


def run_installed_app(app_id):
    manifest = installed_manifest(app_id)

    if manifest is None:
        print(
            f"nexStore: {app_id} is not installed",
            file=sys.stderr,
        )
        return 1

    win = AppWindow(manifest)

    win.connect(
        "destroy",
        Gtk.main_quit,
    )

    Gtk.main()

    return 0


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--app":
        return run_installed_app(sys.argv[2])

    app = NexStore()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
