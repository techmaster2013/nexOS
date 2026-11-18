#!/usr/bin/env python3
"""nexOS Installer: installs the running live system to a disk.

Steps: Welcome, Region, Keyboard, Disk, Account, Review, Install. The window
only collects choices; nexos-install-backend (run as root through sudo in the
live session, or pkexec) does the work and reports progress as JSON lines.
Only "erase disk" installs are offered; dual boot and custom partitions stay
with Debian Installer ("Advanced install" in the boot menu).
"""

import json
import os
import re
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
import zoneinfo
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

APP_ID = "io.nexOS.Installer"
BACKEND = "/usr/lib/nexos-installer/nexos-install-backend"
RELEASE_FILE = "/usr/lib/nexos/release.conf"
MIN_DISK = 16 * 1024 ** 3
STEPS = ["Welcome", "Region", "Keyboard", "Disk", "Account", "Review", "Install"]
USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
HOSTNAME_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$")
RESERVED_USERS = {"root", "daemon", "bin", "sys", "sync", "games", "man", "lp", "mail", "news",
                  "uucp", "proxy", "www-data", "backup", "list", "irc", "nobody", "messagebus",
                  "gdm", "sshd", "polkitd"}

# (locale, name, keyboard layout, keyboard variant, time zone)
LANGUAGES = [
    ("en_US.UTF-8", "English (United States)", "us", "", "America/New_York"),
    ("en_GB.UTF-8", "English (United Kingdom)", "gb", "", "Europe/London"),
    ("en_CA.UTF-8", "English (Canada)", "us", "", "America/Toronto"),
    ("en_AU.UTF-8", "English (Australia)", "us", "", "Australia/Sydney"),
    ("en_IN.UTF-8", "English (India)", "in", "eng", "Asia/Kolkata"),
    ("en_IE.UTF-8", "English (Ireland)", "ie", "", "Europe/Dublin"),
    ("ar_EG.UTF-8", "العربية (مصر)", "ara", "", "Africa/Cairo"),
    ("ar_SA.UTF-8", "العربية (السعودية)", "ara", "", "Asia/Riyadh"),
    ("cs_CZ.UTF-8", "Čeština", "cz", "", "Europe/Prague"),
    ("da_DK.UTF-8", "Dansk", "dk", "", "Europe/Copenhagen"),
    ("de_DE.UTF-8", "Deutsch (Deutschland)", "de", "", "Europe/Berlin"),
    ("de_AT.UTF-8", "Deutsch (Österreich)", "at", "", "Europe/Vienna"),
    ("de_CH.UTF-8", "Deutsch (Schweiz)", "ch", "", "Europe/Zurich"),
    ("el_GR.UTF-8", "Ελληνικά", "gr", "", "Europe/Athens"),
    ("es_ES.UTF-8", "Español (España)", "es", "", "Europe/Madrid"),
    ("es_MX.UTF-8", "Español (México)", "latam", "", "America/Mexico_City"),
    ("es_AR.UTF-8", "Español (Argentina)", "latam", "", "America/Argentina/Buenos_Aires"),
    ("fi_FI.UTF-8", "Suomi", "fi", "", "Europe/Helsinki"),
    ("fr_FR.UTF-8", "Français (France)", "fr", "", "Europe/Paris"),
    ("fr_CA.UTF-8", "Français (Canada)", "ca", "", "America/Montreal"),
    ("fr_BE.UTF-8", "Français (Belgique)", "be", "", "Europe/Brussels"),
    ("he_IL.UTF-8", "עברית", "il", "", "Asia/Jerusalem"),
    ("hi_IN.UTF-8", "हिन्दी", "in", "", "Asia/Kolkata"),
    ("hu_HU.UTF-8", "Magyar", "hu", "", "Europe/Budapest"),
    ("id_ID.UTF-8", "Bahasa Indonesia", "us", "", "Asia/Jakarta"),
    ("it_IT.UTF-8", "Italiano", "it", "", "Europe/Rome"),
    ("ja_JP.UTF-8", "日本語", "jp", "", "Asia/Tokyo"),
    ("ko_KR.UTF-8", "한국어", "kr", "", "Asia/Seoul"),
    ("nb_NO.UTF-8", "Norsk bokmål", "no", "", "Europe/Oslo"),
    ("nl_NL.UTF-8", "Nederlands", "nl", "", "Europe/Amsterdam"),
    ("pl_PL.UTF-8", "Polski", "pl", "", "Europe/Warsaw"),
    ("pt_BR.UTF-8", "Português (Brasil)", "br", "", "America/Sao_Paulo"),
    ("pt_PT.UTF-8", "Português (Portugal)", "pt", "", "Europe/Lisbon"),
    ("ro_RO.UTF-8", "Română", "ro", "", "Europe/Bucharest"),
    ("ru_RU.UTF-8", "Русский", "ru", "", "Europe/Moscow"),
    ("sk_SK.UTF-8", "Slovenčina", "sk", "", "Europe/Bratislava"),
    ("sv_SE.UTF-8", "Svenska", "se", "", "Europe/Stockholm"),
    ("th_TH.UTF-8", "ไทย", "th", "", "Asia/Bangkok"),
    ("tr_TR.UTF-8", "Türkçe", "tr", "", "Europe/Istanbul"),
    ("uk_UA.UTF-8", "Українська", "ua", "", "Europe/Kyiv"),
    ("vi_VN.UTF-8", "Tiếng Việt", "vn", "", "Asia/Ho_Chi_Minh"),
    ("zh_CN.UTF-8", "中文（简体）", "cn", "", "Asia/Shanghai"),
    ("zh_TW.UTF-8", "中文（繁體）", "tw", "", "Asia/Taipei"),
]

TIPS = [
    ("start-here-symbolic", "nexMenu",
     "Press the Super key or the nex button to open nexMenu: search, pinned apps, recent files and power."),
    ("document-edit-symbolic", "nexEM",
     "Right-click the nex button and choose nexEM to move the taskbar icons, resize or float the taskbar."),
    ("focus-windows-symbolic", "Task View",
     "The Task View button shows every open window and your workspaces."),
    ("view-app-grid-symbolic", "Apps",
     "Software installs desktop apps and updates; nexStore adds nex web apps."),
    ("software-update-available-symbolic", "Updates",
     "nexOS is built on Debian 13 and keeps receiving Debian's security updates."),
    ("utilities-terminal-symbolic", "Pack",
     "Pack is preinstalled: one command line for apt, Flatpak and other package managers."),
]

CSS = """
.nex-sidebar {
  background-image: linear-gradient(165deg, #2a2342 0%, #18162a 55%, #121019 100%);
  color: #f2f0fa;
  padding: 28px 18px;
}
.nex-sidebar .nex-brand { font-weight: 800; font-size: 20px; letter-spacing: -0.5px; }
.nex-sidebar .nex-brand-sub { color: #aba6c0; font-size: 12px; }
.nex-step { padding: 8px 12px; border-radius: 8px; color: #8f8aa6; }
.nex-step.done { color: #cfcae2; }
.nex-step.current {
  color: #ffffff; font-weight: bold;
  background-image: linear-gradient(90deg, rgba(139,123,255,0.35), rgba(95,155,255,0.12));
  box-shadow: inset 3px 0 0 #8b7bff;
}
.nex-step-number {
  min-width: 22px; min-height: 22px; border-radius: 11px;
  background: rgba(255,255,255,0.08); font-size: 11px; font-weight: bold;
}
.nex-step.current .nex-step-number { background: #8b7bff; color: white; }
.nex-step.done .nex-step-number { background: rgba(139,123,255,0.35); }
.nex-page-title { font-size: 26px; font-weight: 800; letter-spacing: -0.5px; }
.nex-page-subtitle { color: alpha(currentColor, 0.65); }
.nex-hero-title { font-size: 34px; font-weight: 800; letter-spacing: -1px; }
.nex-bottom-bar { padding: 14px 24px; border-top: 1px solid alpha(currentColor, 0.08); }
.nex-warning {
  padding: 12px 14px; border-radius: 10px;
  background: alpha(#ff7b5c, 0.14); border: 1px solid alpha(#ff7b5c, 0.35);
}
.nex-note {
  padding: 12px 14px; border-radius: 10px;
  background: alpha(#8b7bff, 0.10); border: 1px solid alpha(#8b7bff, 0.25);
}
.nex-tip {
  padding: 18px; border-radius: 14px;
  background-image: linear-gradient(135deg, alpha(#8b7bff, 0.20), alpha(#5f9bff, 0.10));
  border: 1px solid alpha(#8b7bff, 0.30);
}
.nex-tip-title { font-weight: bold; font-size: 16px; }
.nex-progress trough { min-height: 10px; border-radius: 5px; }
.nex-progress progress {
  min-height: 10px; border-radius: 5px;
  background-image: linear-gradient(90deg, #a48dff, #5f9bff);
}
.nex-percent { font-size: 40px; font-weight: 800; letter-spacing: -1px; }
.nex-log { font-family: monospace; font-size: 11px; }
button.nex-primary {
  background-image: linear-gradient(90deg, #8b7bff, #5f9bff); color: white;
  font-weight: bold; padding: 8px 22px; border-radius: 8px;
}
button.nex-primary:disabled { background-image: none; background-color: alpha(currentColor, 0.1); color: alpha(currentColor, 0.4); }
button.nex-danger { background-color: #d94a3d; color: white; font-weight: bold; padding: 8px 22px; border-radius: 8px; }
"""


def read_release():
    info = {}
    try:
        for line in Path(RELEASE_FILE).read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                info[key.strip()] = shlex.split(value)[0] if value.strip() else ""
    except (OSError, ValueError):
        pass
    return info


def keyboard_layouts():
    """[(layout, description, [(variant, description), ...])] from XKB's rules."""
    layouts = []
    try:
        root = ElementTree.parse("/usr/share/X11/xkb/rules/evdev.xml").getroot()
    except (OSError, ElementTree.ParseError):
        return [("us", "English (US)", [])]
    for layout in root.iter("layout"):
        config = layout.find("configItem")
        name, description = config.findtext("name"), config.findtext("description")
        variants = []
        for variant in layout.iter("variant"):
            vconfig = variant.find("configItem")
            variants.append((vconfig.findtext("name"), vconfig.findtext("description")))
        layouts.append((name, description, variants))
    return sorted(layouts, key=lambda item: item[1].casefold())


def live_medium_disk():
    try:
        source = subprocess.run(["findmnt", "-no", "SOURCE", "/run/live/medium"], capture_output=True,
                                text=True, timeout=5).stdout.strip()
        if not source.startswith("/dev/"):
            return None
        parent = subprocess.run(["lsblk", "-no", "PKNAME", source], capture_output=True, text=True,
                                timeout=5).stdout.strip().splitlines()
        return f"/dev/{parent[0]}" if parent and parent[0] else source
    except (OSError, subprocess.TimeoutExpired):
        return None


def list_disks():
    try:
        output = subprocess.run(
            ["lsblk", "--json", "--bytes", "-o",
             "NAME,PATH,SIZE,MODEL,VENDOR,TYPE,TRAN,RM,RO,HOTPLUG,FSTYPE,LABEL,PARTLABEL"],
            capture_output=True, text=True, timeout=10).stdout
        devices = json.loads(output)["blockdevices"]
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return []
    live = live_medium_disk()
    disks = []
    for device in devices:
        if device["type"] != "disk" or re.match(r"(loop|zram|ram|sr|fd)", device["name"]):
            continue
        reason = None
        if device["path"] == live:
            reason = "nexOS is running from this drive"
        elif device["ro"]:
            reason = "Read-only"
        elif device["size"] < MIN_DISK:
            reason = "Too small (nexOS needs 16 GB)"
        disks.append({**device, "reason": reason})
    return disks


def disk_name(disk):
    """A readable name: model and vendor, ignoring raw IDs like virtio's "0x1af4"."""
    parts = [part.strip() for part in (disk.get("vendor") or "", disk.get("model") or "")
             if part.strip() and not re.fullmatch(r"0x[0-9a-fA-F]+", part.strip())]
    name = re.sub(r"\s+", " ", " ".join(parts)).strip()
    if name:
        return name
    return {"virtio": "Virtual disk", "nvme": "NVMe drive", "usb": "USB drive",
            "sata": "SATA drive", "mmc": "Memory card"}.get((disk.get("tran") or "").lower(), "Disk")


def describe_contents(disk):
    parts = []
    for child in disk.get("children") or []:
        fstype = child.get("fstype") or ""
        label = child.get("label") or child.get("partlabel") or ""
        if fstype == "ntfs":
            kind = "Windows" if not label or "windows" in label.lower() else label
        elif fstype in ("apfs", "hfsplus"):
            kind = "macOS"
        elif fstype == "vfat" and child.get("size", 0) < 2 * 1024 ** 3:
            kind = "EFI"
        elif fstype in ("ext4", "btrfs", "xfs", "crypto_LUKS"):
            kind = "Linux" if fstype != "crypto_LUKS" else "Encrypted"
        else:
            kind = label or fstype or "Unknown"
        parts.append(f"{kind} ({GLib.format_size(child.get('size', 0))})")
    return ", ".join(parts) if parts else "Empty"


def on_battery():
    try:
        supplies = list(Path("/sys/class/power_supply").iterdir())
    except OSError:
        return False
    mains = [s for s in supplies if (s / "type").read_text().strip() == "Mains"]
    has_battery = any((s / "type").read_text().strip() == "Battery" for s in supplies)
    return has_battery and bool(mains) and not any((s / "online").read_text().strip() == "1" for s in mains)


def memory_bytes():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    return 0


def heading(title, subtitle=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_bottom=18)
    label = Gtk.Label(label=title, xalign=0, wrap=True)
    label.add_css_class("nex-page-title")
    box.append(label)
    if subtitle:
        sub = Gtk.Label(label=subtitle, xalign=0, wrap=True)
        sub.add_css_class("nex-page-subtitle")
        box.append(sub)
    return box


def page_container(*children):
    """A scrolling, width-clamped page."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=32, margin_bottom=24,
                  margin_start=36, margin_end=36)
    for child in children:
        box.append(child)
    clamp = Adw.Clamp(maximum_size=640, child=box)
    return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)


def note(text, css="nex-note", icon="dialog-information-symbolic"):
    box = Gtk.Box(spacing=12)
    box.add_css_class(css)
    box.append(Gtk.Image.new_from_icon_name(icon))
    label = Gtk.Label(label=text, xalign=0, wrap=True, hexpand=True, use_markup=True)
    box.append(label)
    return box


class InstallerWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Install nexOS")
        self.set_default_size(980, 680)
        self.release = read_release()
        self.layouts = keyboard_layouts()
        self.timezones = sorted(zone for zone in zoneinfo.available_timezones()
                                if "/" in zone and not zone.startswith(("Etc/", "SystemV/", "posix/", "right/")))
        self.disks = []
        self.selected_disk = None
        self.username_edited = False
        self.installing = False
        self.backend = None

        root = Gtk.Box()
        root.append(self.build_sidebar())
        main = Adw.ToolbarView()
        header = Adw.HeaderBar(show_title=False)
        main.add_top_bar(header)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, vexpand=True, hexpand=True)
        self.pages = [self.build_welcome(), self.build_region(), self.build_keyboard(), self.build_disk(),
                      self.build_account(), self.build_review(), self.build_progress()]
        for name, page in zip(STEPS, self.pages):
            self.stack.add_named(page, name)
        self.stack.add_named(self.build_done(), "Done")
        self.stack.add_named(self.build_failed(), "Failed")
        self.toasts = Adw.ToastOverlay(child=self.stack)
        main.set_content(self.toasts)
        main.add_bottom_bar(self.build_bottom_bar())
        main.set_hexpand(True)
        root.append(main)
        self.set_content(root)
        self.connect("close-request", self.on_close_request)
        self.go(0)

    # --- frame ------------------------------------------------------------------

    def build_sidebar(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, width_request=232)
        box.add_css_class("nex-sidebar")
        brand = Gtk.Box(spacing=10, margin_bottom=28)
        logo = Gtk.Image.new_from_icon_name("nexos")
        logo.set_pixel_size(40)
        brand.append(logo)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        title = Gtk.Label(label="nexOS", xalign=0)
        title.add_css_class("nex-brand")
        names.append(title)
        sub = Gtk.Label(label=f"Installer · {self.release.get('NEXOS_VERSION_NAME', '')}".rstrip(" ·"), xalign=0)
        sub.add_css_class("nex-brand-sub")
        names.append(sub)
        brand.append(names)
        box.append(brand)
        self.step_rows = []
        for index, name in enumerate(STEPS):
            row = Gtk.Box(spacing=12)
            row.add_css_class("nex-step")
            number = Gtk.Label(label=str(index + 1), halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            number.add_css_class("nex-step-number")
            row.append(number)
            row.append(Gtk.Label(label=name, xalign=0))
            box.append(row)
            self.step_rows.append((row, number))
        spacer = Gtk.Box(vexpand=True)
        box.append(spacer)
        foot = Gtk.Label(label=f"Built on Debian {self.release.get('NEXOS_DEBIAN_VERSION', '13')}", xalign=0)
        foot.add_css_class("nex-brand-sub")
        box.append(foot)
        return box

    def build_bottom_bar(self):
        bar = Gtk.Box(spacing=10)
        bar.add_css_class("nex-bottom-bar")
        self.quit_button = Gtk.Button(label="Quit")
        self.quit_button.add_css_class("flat")
        self.quit_button.connect("clicked", lambda *_: self.close())
        bar.append(self.quit_button)
        bar.append(Gtk.Box(hexpand=True))
        self.back_button = Gtk.Button(label="Back")
        self.back_button.connect("clicked", lambda *_: self.go(self.step - 1))
        bar.append(self.back_button)
        self.next_button = Gtk.Button(label="Continue")
        self.next_button.add_css_class("nex-primary")
        self.next_button.connect("clicked", self.on_next)
        bar.append(self.next_button)
        self.bottom_bar = bar
        return bar

    def go(self, step):
        step = max(0, min(step, len(STEPS) - 1))
        self.step = step
        name = STEPS[step]
        if name == "Disk":
            self.refresh_disks()
        if name == "Review":
            self.fill_review()
        self.stack.set_visible_child_name(name)
        for index, (row, number) in enumerate(self.step_rows):
            for css in ("current", "done"):
                row.remove_css_class(css)
            if index < step:
                row.add_css_class("done")
                number.set_label("✓")
            else:
                number.set_label(str(index + 1))
            if index == step:
                row.add_css_class("current")
        self.back_button.set_visible(0 < step < STEPS.index("Install"))
        self.quit_button.set_visible(step < STEPS.index("Install"))
        install_step = name == "Review"
        self.next_button.set_label("Install" if install_step else "Continue")
        for css in ("nex-primary", "nex-danger"):
            self.next_button.remove_css_class(css)
        self.next_button.add_css_class("nex-danger" if install_step else "nex-primary")
        self.bottom_bar.set_visible(name != "Install")
        self.validate()

    def validate(self, *_):
        name = STEPS[self.step]
        ok, message = True, None
        if name == "Disk":
            ok = self.selected_disk is not None
            if ok and self.encrypt.get_active():
                passphrase = self.passphrase.get_text()
                if len(passphrase) < 8:
                    ok, message = False, "The passphrase needs at least 8 characters."
                elif passphrase != self.passphrase_confirm.get_text():
                    ok, message = False, "The passphrases don't match."
            self.disk_error.set_label(message or "")
            self.disk_error.set_visible(bool(message) and bool(self.passphrase.get_text()))
        elif name == "Account":
            ok, message = self.account_problem()
            self.account_error.set_label(message or "")
            self.account_error.set_visible(bool(message) and self.account_touched)
        self.next_button.set_sensitive(ok)

    def on_next(self, *_):
        if STEPS[self.step] == "Review":
            self.confirm_install()
        else:
            self.go(self.step + 1)

    # --- pages ------------------------------------------------------------------------

    def build_welcome(self):
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_bottom=8)
        logo = Gtk.Image.new_from_icon_name("nexos")
        logo.set_pixel_size(96)
        logo.set_halign(Gtk.Align.START)
        hero.append(logo)
        title = Gtk.Label(label="Install nexOS", xalign=0)
        title.add_css_class("nex-hero-title")
        hero.append(title)
        version = self.release.get("NEXOS_VERSION_NAME", "")
        text = Gtk.Label(xalign=0, wrap=True, label=(
            f"This puts nexOS {version} on your computer's disk so it starts without the USB drive. "
            "It takes about 10 minutes. You can keep using the live system while it installs.").replace("  ", " "))
        text.add_css_class("nex-page-subtitle")
        hero.append(text)

        checks = Adw.PreferencesGroup(title="Before you start")
        disks = list_disks()
        usable = any(not disk["reason"] for disk in disks)
        memory = memory_bytes()
        rows = [
            ("drive-harddisk-symbolic", "A disk of 16 GB or more",
             "Found" if usable else "No suitable disk found — connect one before installing", usable),
            ("drive-multidisk-symbolic", "Memory",
             f"{GLib.format_size(memory)}" + ("" if memory >= 2 * 1024 ** 3 else " — 2 GB or more is recommended"),
             memory >= 2 * 1024 ** 3),
            ("battery-full-charging-symbolic", "Power",
             "Running on battery — plug in to be safe" if on_battery() else "OK", not on_battery()),
            ("network-wireless-symbolic", "Internet", "Not needed: everything installs from this drive", True),
        ]
        for icon, title_text, subtitle, good in rows:
            row = Adw.ActionRow(title=title_text, subtitle=subtitle)
            row.add_prefix(Gtk.Image.new_from_icon_name(icon))
            state = Gtk.Image.new_from_icon_name("object-select-symbolic" if good else "dialog-warning-symbolic")
            state.add_css_class("success" if good else "warning")
            row.add_suffix(state)
            checks.add(row)
        return page_container(hero, checks, note(
            "Back up anything you want to keep. Installing <b>erases the disk you choose</b>."))

    def build_region(self):
        group = Adw.PreferencesGroup()
        self.language = Adw.ComboRow(title="Language", subtitle="Used for menus, dates and numbers",
                                     model=Gtk.StringList.new([name for _, name, *_ in LANGUAGES]),
                                     enable_search=True)
        self.language.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self.language.add_prefix(Gtk.Image.new_from_icon_name("preferences-desktop-locale-symbolic"))
        group.add(self.language)
        self.timezone = Adw.ComboRow(title="Time zone", model=Gtk.StringList.new(
            [zone.replace("_", " ") for zone in self.timezones]), enable_search=True)
        self.timezone.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self.timezone.add_prefix(Gtk.Image.new_from_icon_name("preferences-system-time-symbolic"))
        group.add(self.timezone)
        current = os.environ.get("LANG", "en_US.UTF-8").replace(".utf8", ".UTF-8")
        index = next((i for i, (code, *_) in enumerate(LANGUAGES) if code == current), 0)
        self.language.set_selected(index)
        self.apply_language_defaults(index)
        self.language.connect("notify::selected", lambda row, _: self.apply_language_defaults(row.get_selected()))
        self.timezone.connect("notify::selected", lambda *_: self.update_clock_preview())
        self.update_clock_preview()
        return page_container(heading("Language and region", "Pick how nexOS talks to you and what time it is."),
                              group, note("You can add more languages later in Settings → System → Region & Language."))

    def apply_language_defaults(self, index):
        _, _, layout, variant, zone = LANGUAGES[index]
        if zone in self.timezones:
            self.timezone.set_selected(self.timezones.index(zone))
        if hasattr(self, "layout_row"):
            self.select_layout(layout, variant)
        else:
            self.pending_layout = (layout, variant)

    def update_clock_preview(self):
        zone = self.timezones[self.timezone.get_selected()]
        try:
            now = GLib.DateTime.new_now(GLib.TimeZone.new_identifier(zone))
            self.timezone.set_subtitle(f"Local time: {now.format('%A %H:%M')}")
        except (TypeError, GLib.Error):
            self.timezone.set_subtitle("")

    def build_keyboard(self):
        group = Adw.PreferencesGroup()
        self.layout_row = Adw.ComboRow(title="Keyboard layout", enable_search=True,
                                       model=Gtk.StringList.new([description for _, description, _ in self.layouts]))
        self.layout_row.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self.layout_row.add_prefix(Gtk.Image.new_from_icon_name("input-keyboard-symbolic"))
        group.add(self.layout_row)
        self.variant_row = Adw.ComboRow(title="Variant", enable_search=True)
        self.variant_row.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        group.add(self.variant_row)
        test_group = Adw.PreferencesGroup(title="Try it",
                                          description="The live session switches to this layout so you can test it.")
        self.test_entry = Adw.EntryRow(title="Type here to test your keyboard")
        test_group.add(self.test_entry)
        self.layout_row.connect("notify::selected", lambda *_: self.on_layout_changed())
        self.variant_row.connect("notify::selected", lambda *_: self.apply_live_layout())
        layout, variant = getattr(self, "pending_layout", ("us", ""))
        self.select_layout(layout, variant)
        return page_container(heading("Keyboard", "Choose the layout that matches the keys on your keyboard."),
                              group, test_group)

    def select_layout(self, layout, variant=""):
        index = next((i for i, (name, *_) in enumerate(self.layouts) if name == layout), None)
        if index is None:
            index = next((i for i, (name, *_) in enumerate(self.layouts) if name == "us"), 0)
        self.layout_row.set_selected(index)
        self.on_layout_changed(variant)

    def on_layout_changed(self, variant=""):
        _, _, variants = self.layouts[self.layout_row.get_selected()]
        self.variant_row.set_model(Gtk.StringList.new(["Default"] + [description for _, description in variants]))
        names = [name for name, _ in variants]
        self.variant_row.set_selected(names.index(variant) + 1 if variant in names else 0)
        self.variant_row.set_sensitive(bool(variants))
        self.apply_live_layout()

    def keyboard_choice(self):
        layout, description, variants = self.layouts[self.layout_row.get_selected()]
        selected = self.variant_row.get_selected()
        variant, variant_description = variants[selected - 1] if 0 < selected <= len(variants) else ("", "")
        return layout, variant, variant_description or description

    def apply_live_layout(self):
        layout, variant, _ = self.keyboard_choice()
        source = f"{layout}+{variant}" if variant else layout
        try:
            settings = Gio.Settings.new("org.gnome.desktop.input-sources")
            settings.set_value("sources", GLib.Variant("a(ss)", [("xkb", source)]))
        except GLib.Error:
            pass

    def build_disk(self):
        self.disk_group = Adw.PreferencesGroup(title="Install nexOS on")
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Look for disks again")
        refresh.add_css_class("flat")
        refresh.connect("clicked", lambda *_: self.refresh_disks())
        self.disk_group.set_header_suffix(refresh)
        self.disk_rows = []

        security = Adw.PreferencesGroup(title="Security")
        self.encrypt = Adw.SwitchRow(title="Encrypt the disk",
                                     subtitle="Protects your files if the computer is lost. "
                                              "You type a passphrase every time it starts.")
        self.encrypt.add_prefix(Gtk.Image.new_from_icon_name("channel-secure-symbolic"))
        security.add(self.encrypt)
        self.passphrase = Adw.PasswordEntryRow(title="Encryption passphrase", visible=False)
        self.passphrase_confirm = Adw.PasswordEntryRow(title="Confirm passphrase", visible=False)
        security.add(self.passphrase)
        security.add(self.passphrase_confirm)
        self.encrypt.connect("notify::active", self.on_encrypt_toggled)
        for row in (self.passphrase, self.passphrase_confirm):
            row.connect("changed", self.validate)
        self.disk_error = Gtk.Label(xalign=0, visible=False)
        self.disk_error.add_css_class("error")
        self.erase_warning = note("Choose a disk. <b>Everything on it will be erased</b>, including other "
                                  "operating systems and files.", "nex-warning", "dialog-warning-symbolic")
        advanced = note("Want to keep Windows next to nexOS, or set up partitions yourself? Restart and choose "
                        "<b>Advanced install (Debian Installer)</b> in the boot menu.")
        return page_container(heading("Where should nexOS go?", "nexOS uses the whole disk."),
                              self.erase_warning, self.disk_group, security, self.disk_error, advanced)

    def on_encrypt_toggled(self, row, _):
        for entry in (self.passphrase, self.passphrase_confirm):
            entry.set_visible(row.get_active())
        if row.get_active():
            # Focusing scrolls the new fields into view on short screens.
            GLib.idle_add(lambda: self.passphrase.grab_focus() and GLib.SOURCE_REMOVE)
        self.validate()

    def refresh_disks(self):
        for row in self.disk_rows:
            self.disk_group.remove(row)
        self.disk_rows = []
        self.disks = list_disks()
        first = None
        previous = self.selected_disk["path"] if self.selected_disk else None
        self.selected_disk = None
        for disk in self.disks:
            row = Adw.ActionRow(title=f"{disk_name(disk)} — {GLib.format_size(disk['size'])}")
            transport = (disk.get("tran") or "").upper()
            details = f"{disk['path']}" + (f" · {transport}" if transport else "")
            row.set_subtitle(f"{details} · {disk['reason']}" if disk["reason"] else
                             f"{details} · Contains: {describe_contents(disk)}")
            removable = disk.get("rm") or disk.get("hotplug")
            row.add_prefix(Gtk.Image.new_from_icon_name(
                "drive-removable-media-symbolic" if removable else "drive-harddisk-symbolic"))
            check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
            if first:
                check.set_group(first)
            else:
                first = check
            check.connect("toggled", self.on_disk_toggled, disk)
            row.add_suffix(check)
            row.set_activatable_widget(check)
            row.set_sensitive(not disk["reason"])
            self.disk_group.add(row)
            self.disk_rows.append(row)
            if not disk["reason"] and (disk["path"] == previous or (previous is None and self.selected_disk is None)):
                check.set_active(True)
        if not self.disks:
            row = Adw.ActionRow(title="No disks found", subtitle="Connect a disk and press refresh.")
            self.disk_group.add(row)
            self.disk_rows.append(row)
        self.validate()

    def on_disk_toggled(self, check, disk):
        if check.get_active():
            self.selected_disk = disk
            self.validate()

    def build_account(self):
        group = Adw.PreferencesGroup()
        self.fullname = Adw.EntryRow(title="Your name")
        self.username = Adw.EntryRow(title="Username")
        self.hostname = Adw.EntryRow(title="Computer name", text="nexos")
        self.password = Adw.PasswordEntryRow(title="Password")
        self.password_confirm = Adw.PasswordEntryRow(title="Confirm password")
        for row in (self.fullname, self.username, self.hostname, self.password, self.password_confirm):
            group.add(row)
            row.connect("changed", self.on_account_changed)
        self.username.connect("changed", self.on_username_edited)
        self.autologin = Adw.SwitchRow(title="Log in automatically",
                                       subtitle="Skip the password at startup. Less secure on a laptop.")
        options = Adw.PreferencesGroup()
        options.add(self.autologin)
        self.account_error = Gtk.Label(xalign=0, visible=False, wrap=True)
        self.account_error.add_css_class("error")
        self.account_touched = False
        return page_container(heading("Create your account", "This account can install apps and change settings "
                                      "(it uses sudo; the root account stays locked)."),
                              group, options, self.account_error)

    def on_account_changed(self, row):
        self.account_touched = True
        if row is self.fullname and not self.username_edited:
            suggestion = re.sub(r"[^a-z0-9]", "", (self.fullname.get_text().split() or [""])[0].lower())
            if suggestion and not suggestion[0].isalpha():
                suggestion = "u" + suggestion
            self.setting_username = True
            self.username.set_text(suggestion[:32])
            self.setting_username = False
        self.validate()

    def on_username_edited(self, *_):
        if not getattr(self, "setting_username", False):
            self.username_edited = bool(self.username.get_text())

    def account_problem(self):
        username = self.username.get_text()
        password = self.password.get_text()
        if not self.fullname.get_text().strip():
            return False, "Enter your name."
        if not USERNAME_RE.match(username):
            return False, "Usernames start with a letter and use only lowercase letters, numbers, - and _."
        if username in RESERVED_USERS:
            return False, f"“{username}” is reserved by the system; choose another username."
        if not HOSTNAME_RE.match(self.hostname.get_text()):
            return False, "Computer names use letters, numbers and hyphens (up to 63)."
        if not password:
            return False, "Choose a password."
        if password != self.password_confirm.get_text():
            return False, "The passwords don't match."
        return True, None

    def build_review(self):
        self.review_group = Adw.PreferencesGroup()
        self.review_rows = {}
        for key, icon, title in [
            ("disk", "drive-harddisk-symbolic", "Disk"), ("encryption", "channel-secure-symbolic", "Encryption"),
            ("language", "preferences-desktop-locale-symbolic", "Language"),
            ("timezone", "preferences-system-time-symbolic", "Time zone"),
            ("keyboard", "input-keyboard-symbolic", "Keyboard"), ("account", "avatar-default-symbolic", "Account"),
            ("computer", "computer-symbolic", "Computer name"),
        ]:
            row = Adw.ActionRow(title=title)
            row.add_prefix(Gtk.Image.new_from_icon_name(icon))
            row.add_css_class("property")
            self.review_group.add(row)
            self.review_rows[key] = row
        self.review_warning = note("", "nex-warning", "dialog-warning-symbolic")
        return page_container(heading("Ready to install", "Check your choices. Nothing has changed yet."),
                              self.review_group, self.review_warning)

    def fill_review(self):
        disk = self.selected_disk
        if not disk:
            return
        rows = self.review_rows
        rows["disk"].set_subtitle(f"Erase {disk['path']} ({GLib.format_size(disk['size'])}) — "
                                  f"{self.disk_name(disk)}")
        rows["encryption"].set_subtitle("On (LUKS2)" if self.encrypt.get_active() else "Off")
        rows["language"].set_subtitle(LANGUAGES[self.language.get_selected()][1])
        rows["timezone"].set_subtitle(self.timezones[self.timezone.get_selected()].replace("_", " "))
        rows["keyboard"].set_subtitle(self.keyboard_choice()[2])
        rows["account"].set_subtitle(f"{self.fullname.get_text()} ({self.username.get_text()})"
                                     + (", logs in automatically" if self.autologin.get_active() else ""))
        rows["computer"].set_subtitle(self.hostname.get_text())
        label = self.review_warning.get_last_child()
        label.set_markup(f"Installing <b>erases everything</b> on {GLib.markup_escape_text(self.disk_name(disk))} "
                         f"({GLib.markup_escape_text(describe_contents(disk))}).")

    @staticmethod
    def disk_name(disk):
        return disk_name(disk)

    def build_progress(self):
        self.progress_step = Gtk.Label(label="Starting…", xalign=0)
        self.progress_step.add_css_class("title-3")
        self.progress_percent = Gtk.Label(label="0%", xalign=0)
        self.progress_percent.add_css_class("nex-percent")
        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.add_css_class("nex-progress")
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for widget in (heading("Installing nexOS", "This takes about 10 minutes. Don't turn off the computer."),
                       self.progress_percent, self.progress_step, self.progress_bar):
            top.append(widget)

        self.tip_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=400)
        for index, (icon, title, text) in enumerate(TIPS):
            tip = Gtk.Box(spacing=16)
            tip.add_css_class("nex-tip")
            image = Gtk.Image.new_from_icon_name(icon)
            image.set_pixel_size(32)
            tip.append(image)
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            heading_label = Gtk.Label(label=title, xalign=0)
            heading_label.add_css_class("nex-tip-title")
            texts.append(heading_label)
            texts.append(Gtk.Label(label=text, xalign=0, wrap=True))
            tip.append(texts)
            self.tip_stack.add_named(tip, str(index))

        self.log_buffer = Gtk.TextBuffer()
        log_view = Gtk.TextView(buffer=self.log_buffer, editable=False, cursor_visible=False, monospace=True,
                                wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8, bottom_margin=8,
                                left_margin=8, right_margin=8)
        log_view.add_css_class("nex-log")
        self.log_view = log_view
        scroller = Gtk.ScrolledWindow(child=log_view, min_content_height=180)
        scroller.add_css_class("card")
        details = Gtk.Expander(label="Details", child=scroller)
        return page_container(top, self.tip_stack, details)

    def build_done(self):
        page = Adw.StatusPage(icon_name="object-select-symbolic", title="nexOS is installed",
                              description="Restart and remove the USB drive when the screen goes dark.")
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        restart = Gtk.Button(label="Restart now")
        restart.add_css_class("nex-primary")
        restart.connect("clicked", lambda *_: subprocess.Popen(["systemctl", "reboot"]))
        later = Gtk.Button(label="Keep trying nexOS")
        later.connect("clicked", lambda *_: self.get_application().quit())
        buttons.append(later)
        buttons.append(restart)
        page.set_child(buttons)
        return page

    def build_failed(self):
        self.failed_page = Adw.StatusPage(icon_name="dialog-error-symbolic", title="Installation failed")
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        save = Gtk.Button(label="Save log to Home")
        save.connect("clicked", self.save_log)
        retry = Gtk.Button(label="Back to disk choice")
        retry.add_css_class("nex-primary")
        retry.connect("clicked", lambda *_: self.go(STEPS.index("Disk")))
        buttons.append(save)
        buttons.append(retry)
        self.failed_page.set_child(buttons)
        return self.failed_page

    # --- install ---------------------------------------------------------------------------

    def confirm_install(self):
        disk = self.selected_disk
        dialog = Adw.AlertDialog(
            heading="Erase this disk and install nexOS?",
            body=f"Everything on {self.disk_name(disk)} ({disk['path']}, {GLib.format_size(disk['size'])}) "
                 "will be permanently deleted.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("install", "Erase and Install")
        dialog.set_response_appearance("install", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _dialog, response: response == "install" and self.start_install())
        dialog.present(self)

    def config(self):
        layout, variant, _ = self.keyboard_choice()
        return {
            "disk": self.selected_disk["path"],
            "encrypt": self.encrypt.get_active(),
            "passphrase": self.passphrase.get_text() if self.encrypt.get_active() else "",
            "locale": LANGUAGES[self.language.get_selected()][0],
            "keyboard": {"layout": layout, "variant": variant},
            "timezone": self.timezones[self.timezone.get_selected()],
            "fullname": self.fullname.get_text().strip(),
            "username": self.username.get_text(),
            "password": self.password.get_text(),
            "hostname": self.hostname.get_text(),
            "autologin": self.autologin.get_active(),
        }

    def backend_argv(self):
        if os.geteuid() == 0:
            return [BACKEND]
        if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0:
            return ["sudo", "-n", BACKEND]
        return ["pkexec", BACKEND]

    def start_install(self):
        self.go(STEPS.index("Install"))
        self.installing = True
        self.log_buffer.set_text("")
        self.set_progress(0, "Starting…")
        # GNOME would otherwise mount the new partitions of a USB target disk.
        try:
            self.media = Gio.Settings.new("org.gnome.desktop.media-handling")
            self.automount = self.media.get_boolean("automount")
            self.media.set_boolean("automount", False)
        except GLib.Error:
            self.media = None
        self.tip_index = 0
        self.tip_timer = GLib.timeout_add_seconds(8, self.next_tip)
        # Keep the session awake and logged in while the disk is being written.
        self.inhibit_cookie = self.get_application().inhibit(
            self, Gtk.ApplicationInhibitFlags.IDLE | Gtk.ApplicationInhibitFlags.SUSPEND
            | Gtk.ApplicationInhibitFlags.LOGOUT, "Installing nexOS")
        try:
            self.backend = Gio.Subprocess.new(self.backend_argv(),
                                              Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE)
        except GLib.Error as error:
            self.finish(False, f"Couldn't start the installer backend: {error.message}")
            return
        payload = (json.dumps(self.config()) + "\n").encode()
        self.backend.get_stdin_pipe().write_bytes(GLib.Bytes.new(payload), None)
        self.backend.get_stdin_pipe().close(None)
        self.reader = Gio.DataInputStream.new(self.backend.get_stdout_pipe())
        self.result = None
        self.read_line()

    def read_line(self):
        self.reader.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_line)

    def on_line(self, stream, result):
        try:
            line, _ = stream.read_line_finish_utf8(result)
        except GLib.Error as error:
            line = None
            self.append_log(f"read error: {error.message}")
        if line is None:
            self.backend.wait_async(None, lambda *_: self.on_backend_exit())
            return
        try:
            message = json.loads(line)
        except ValueError:
            self.append_log(line)
            self.read_line()
            return
        kind = message.get("type")
        if kind == "progress":
            self.set_progress(message.get("fraction", 0), message.get("step", ""))
        elif kind == "log":
            self.append_log(message.get("text", ""))
        elif kind == "done":
            self.result = (True, None)
        elif kind == "error":
            self.result = (False, message.get("message", "Unknown error"))
        self.read_line()

    def on_backend_exit(self):
        if self.result is None:
            status = self.backend.get_exit_status() if self.backend.get_if_exited() else -1
            self.result = (False, "The installer backend stopped unexpectedly"
                                  + (" (authorization was refused?)" if status in (126, 127) else "")
                                  + f" (exit status {status}).")
        self.finish(*self.result)

    def set_progress(self, fraction, step):
        self.progress_bar.set_fraction(fraction)
        self.progress_percent.set_label(f"{int(fraction * 100)}%")
        if step:
            self.progress_step.set_label(step)

    def append_log(self, text):
        end = self.log_buffer.get_end_iter()
        self.log_buffer.insert(end, text + "\n")
        mark = self.log_buffer.create_mark(None, self.log_buffer.get_end_iter(), False)
        self.log_view.scroll_mark_onscreen(mark)
        self.log_buffer.delete_mark(mark)

    def next_tip(self):
        self.tip_index = (self.tip_index + 1) % len(TIPS)
        self.tip_stack.set_visible_child_name(str(self.tip_index))
        return GLib.SOURCE_CONTINUE

    def finish(self, success, message):
        self.installing = False
        if getattr(self, "tip_timer", 0):
            GLib.source_remove(self.tip_timer)
            self.tip_timer = 0
        if self.media is not None:
            self.media.set_boolean("automount", self.automount)
        if getattr(self, "inhibit_cookie", 0):
            self.get_application().uninhibit(self.inhibit_cookie)
            self.inhibit_cookie = 0
        if success:
            self.stack.set_visible_child_name("Done")
        else:
            self.failed_page.set_description(GLib.markup_escape_text(message or "Unknown error")
                                             + "\n\nNothing else on your computer was changed besides the "
                                               "chosen disk. Save the log to report the problem.")
            self.stack.set_visible_child_name("Failed")
        self.bottom_bar.set_visible(False)

    def save_log(self, *_):
        path = Path.home() / "nexos-installer.log"
        start, end = self.log_buffer.get_bounds()
        try:
            path.write_text(self.log_buffer.get_text(start, end, False))
            self.toasts.add_toast(Adw.Toast(title=f"Saved to {path}"))
        except OSError as error:
            self.toasts.add_toast(Adw.Toast(title=f"Couldn't save the log: {error.strerror}"))

    def on_close_request(self, *_):
        if self.installing:
            self.toasts.add_toast(Adw.Toast(title="nexOS is being installed. Please wait until it finishes."))
            return True
        return False


class InstallerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_startup(self):
        Adw.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        window = self.get_active_window() or InstallerWindow(self)
        window.present()


def main(argv):
    if not Path("/run/live/medium").is_dir() and "--any-system" not in argv:
        print("nexOS Installer runs from the nexOS live system.", file=sys.stderr)
    argv = [arg for arg in argv if arg != "--any-system"]
    return InstallerApp().run(argv)


if __name__ == "__main__":
    GLib.set_prgname(APP_ID)
    raise SystemExit(main(sys.argv))
