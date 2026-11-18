#!/usr/bin/env python3
"""nexOS Welcome: a one-window first-login guide.

  nexos-welcome              open the window
  nexos-welcome --autostart  open only if this user has not dismissed it

No account, network or telemetry is required; every row works offline and only
opens the regular system tools.
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

APP_ID = "io.nexOS.Welcome"
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nexos"
DONE_STAMP = CONFIG_DIR / "welcome-done"
RELEASE_FILES = ("/usr/lib/nexos/release.conf", "/usr/lib/nexos/build-info")


def read_release():
    info = {}
    for path in RELEASE_FILES:
        try:
            for line in Path(path).read_text(encoding="utf-8").splitlines():
                key, sep, value = line.partition("=")
                if sep and not line.lstrip().startswith("#"):
                    info[key.strip()] = shlex.split(value)[0] if value.strip() else ""
        except (OSError, ValueError):
            pass
    return info


def is_live_session():
    try:
        return "boot=live" in Path("/proc/cmdline").read_text().split()
    except OSError:
        return False


def launch(*argv):
    try:
        subprocess.Popen(argv, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


class WelcomeWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Welcome to nexOS")
        self.set_default_size(620, 720)
        self.style = Adw.StyleManager.get_default()
        self.interface = Gio.Settings.new("org.gnome.desktop.interface")
        release = read_release()

        page = Adw.PreferencesPage()
        page.add(self.header(release))
        page.add(self.setup_group())
        if is_live_session():
            page.add(self.live_group())
        page.add(self.footer())

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        self.toasts = Adw.ToastOverlay(child=page)
        toolbar.set_content(self.toasts)
        self.set_content(toolbar)
        self.connect("close-request", self.on_close)

    # --- sections -------------------------------------------------------------

    def header(self, release):
        group = Adw.PreferencesGroup()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6, margin_bottom=6)
        logo = Gtk.Image.new_from_icon_name("nexos")
        logo.set_pixel_size(88)
        box.append(logo)
        title = Gtk.Label(label="Welcome to nexOS")
        title.add_css_class("title-1")
        box.append(title)
        name = release.get("NEXOS_VERSION_NAME", "")
        debian = release.get("NEXOS_DEBIAN_VERSION", "")
        detail = " · ".join(part for part in (
            name, f"built on Debian {debian}" if debian else "") if part)
        if detail:
            sub = Gtk.Label(label=detail)
            sub.add_css_class("dim-label")
            box.append(sub)
        intro = Gtk.Label(label="A few things you may want to set up. Everything here is optional "
                                "and can be changed later in Settings.", wrap=True, justify=Gtk.Justification.CENTER)
        intro.set_margin_top(6)
        box.append(intro)
        group.add(box)
        return group

    def setup_group(self):
        group = Adw.PreferencesGroup(title="Get started")

        appearance = Adw.ActionRow(title="Appearance", subtitle="Choose a light or dark desktop")
        appearance.add_prefix(Gtk.Image.new_from_icon_name("preferences-desktop-appearance-symbolic"))
        toggle_box = Gtk.Box(css_classes=["linked"], valign=Gtk.Align.CENTER)
        self.dark = Gtk.ToggleButton(label="Dark")
        light = Gtk.ToggleButton(label="Light", group=self.dark)
        (self.dark if self.style.get_dark() else light).set_active(True)
        self.dark.connect("toggled", self.on_scheme_toggled)
        toggle_box.append(self.dark)
        toggle_box.append(light)
        appearance.add_suffix(toggle_box)
        group.add(appearance)

        self.network = Adw.ActionRow(title="Internet")
        self.network.add_prefix(Gtk.Image.new_from_icon_name("network-wireless-symbolic"))
        self.network.add_suffix(self.button("Network Settings", "gnome-control-center", "wifi"))
        group.add(self.network)
        monitor = Gio.NetworkMonitor.get_default()
        monitor.connect("network-changed", lambda *_: self.update_network(monitor))
        self.update_network(monitor)

        updates = Adw.ActionRow(title="Updates",
                                subtitle="System, firmware and Flatpak updates are managed by Software")
        updates.add_prefix(Gtk.Image.new_from_icon_name("software-update-available-symbolic"))
        updates.add_suffix(self.button("Check for Updates", "gnome-software", "--mode=updates"))
        group.add(updates)

        apps = Adw.ActionRow(title="Apps and games", subtitle=self.flatpak_status())
        apps.add_prefix(Gtk.Image.new_from_icon_name("view-app-grid-symbolic"))
        store = self.button("Open nexStore", "nexstore")
        store.add_css_class("suggested-action")
        apps.add_suffix(store)
        group.add(apps)
        return group

    def live_group(self):
        group = Adw.PreferencesGroup(title="You are running the live system")
        row = Adw.ActionRow(
            title="Install nexOS",
            subtitle="Changes made here are not saved. nexOS Installer puts nexOS on this "
                     "computer's disk in about 10 minutes.")
        row.add_prefix(Gtk.Image.new_from_icon_name("drive-harddisk-symbolic"))
        row.set_subtitle_lines(0)
        install = self.button("Install nexOS", "nexos-installer")
        install.add_css_class("suggested-action")
        row.add_suffix(install)
        group.add(row)
        return group

    def footer(self):
        group = Adw.PreferencesGroup()
        self.show_again = Adw.SwitchRow(title="Show this window at every login")
        group.add(self.show_again)
        done = Gtk.Button(label="Start Using nexOS", halign=Gtk.Align.CENTER, margin_top=12)
        done.add_css_class("suggested-action")
        done.add_css_class("pill")
        done.connect("clicked", lambda *_: self.close())
        group.add(done)
        return group

    # --- helpers --------------------------------------------------------------

    def button(self, label, *argv):
        button = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
        button.connect("clicked", lambda *_: launch(*argv) or
                       self.toasts.add_toast(Adw.Toast(title=f"Couldn't open {label}")))
        return button

    def update_network(self, monitor):
        connected = monitor.get_connectivity() == Gio.NetworkConnectivity.FULL
        self.network.set_subtitle("Connected" if connected else
                                  "Not connected — nexOS works offline; connect for updates and apps")

    @staticmethod
    def flatpak_status():
        try:
            remotes = subprocess.run(["flatpak", "remotes", "--columns=name"], capture_output=True,
                                     text=True, timeout=5).stdout.split()
        except (OSError, subprocess.TimeoutExpired):
            return "Flatpak is not available"
        if "flathub" in remotes:
            return "Chrome, Discord, Spotify, Steam and more from Flathub, plus nex web apps"
        return "Flathub is not configured; nex web apps are available"

    def on_scheme_toggled(self, button):
        dark = button.get_active()
        self.interface.set_string("color-scheme", "prefer-dark" if dark else "default")
        # GTK 3 apps follow the theme name rather than the color scheme.
        self.interface.set_string("gtk-theme", "Adwaita-dark" if dark else "Adwaita")

    def on_close(self, *_):
        try:
            if self.show_again.get_active():
                DONE_STAMP.unlink(missing_ok=True)
            else:
                CONFIG_DIR.mkdir(parents=True, exist_ok=True)
                DONE_STAMP.write_text("dismissed\n")
        except OSError:
            pass
        return False


class WelcomeApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        window = self.get_active_window() or WelcomeWindow(self)
        window.present()


def main(argv):
    if "--autostart" in argv:
        if DONE_STAMP.exists():
            return 0
        argv = [arg for arg in argv if arg != "--autostart"]
    return WelcomeApp().run(argv)


if __name__ == "__main__":
    GLib.set_prgname(APP_ID)
    raise SystemExit(main(sys.argv))
