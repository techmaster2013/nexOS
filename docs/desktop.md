# Desktop (nexGNOME)

nexGNOME is Debian Trixie's GNOME 48 session plus nexOS configuration: the
nexShell extension, system dconf defaults, wallpapers, fonts and nexOS apps.
There is no forked shell, compositor or custom session mode, so GNOME's
overview, lock screen, notifications, Quick Settings and accessibility stay
intact, and disabling nexShell falls back to stock GNOME.

## nexShell

`config/includes.chroot/usr/share/gnome-shell/extensions/nexshell@nexos/`

- Bottom shelf: application menu, favorites from GNOME settings plus running
  apps with focus/running indicators, and an overview button. Clicking a
  focused single-window app minimizes it; other clicks activate or cycle
  windows. Overflowing apps scroll horizontally without a scrollbar. The shelf
  reserves screen space and hides in fullscreen and the overview. Sessions
  start on the desktop rather than in the overview GNOME opens at login.
- Application menu: search, all apps / favorites, Files, Settings and a shelf
  settings submenu (height, width, reset). `Super+Shift+E` opens it with shelf
  settings expanded (`Super+E` stays GNOME's Home folder shortcut; `Super`
  stays GNOME search).
- Look: dark neutral-purple surfaces, purple accent, modest radii, opaque
  text and icons. GNOME draws window decorations; the window-button layout is
  a WM default (`:minimize,maximize,close`).
- Targets `shell-version: ["48"]` only. A GNOME major upgrade requires testing
  the extension before adding the new version.

## Defaults

`/etc/dconf/profile/user` stacks the user database over the `local` system
database built from `config/includes.chroot/etc/dconf/db/local.d/`:

| File | Sets |
| --- | --- |
| `00-nexos-fonts` | Ubuntu font family (Debian `fonts-ubuntu`, non-free) |
| `01-nexos-desktop` | dark style, purple accent, nexGlass icons, wallpapers, lock screen, window buttons, tap-to-click, battery %, weekday in clock, centered new windows |
| `02-nexos-shell` | nexShell enabled, favorites (Firefox ESR, Files, Terminal, nexStore, Settings) |

No keys are locked and no per-user database is shipped, so users' own changes
always win and live and installed users get the same defaults. The `0400`
hook compiles the extension schema strictly, runs `dconf update` and checks a
fresh user inherits the extension setting.

Terminal-only tools (`htop`, `vim`) are hidden from the app menu by shadow
launchers in `/usr/local/share/applications/`.

## Applications

One application per everyday task, all from Debian: Firefox ESR, Files
(Nautilus), Terminal, Text Editor, Image Viewer (Loupe), Document Viewer
(Papers), Video Player (Showtime), Archive Manager (File Roller),
Calculator, Disks, System Monitor, Software (GNOME Software with Flatpak and
fwupd plugins) and Settings. nexOS adds nexStore, nexOS Welcome and
[Pack](https://github.com/techmaster2013/pack) (`pack setup` on first use; apt
stays native, other ecosystems run in Podman environments that Pack creates).

nexOS Welcome (`nexos-welcome/`) autostarts once per user (dismissal stamp:
`~/.config/nexos/welcome-done`) and can be reopened from the app menu.

## Checks

`scripts/check.sh` compiles the schemas, parses the extension with GJS and
verifies every dconf default against the target GNOME schemas (taken from the
last build's `chroot/` when readable) through an isolated fresh-user profile.
It does not prove that GNOME loads the extension or that layout and input
behave correctly.

## Runtime validation (VM, then hardware)

Boot the ISO and check `gnome-extensions info nexshell@nexos` (State: ACTIVE)
and `journalctl -b --grep='nexshell|JS ERROR'`. Then exercise: menu search,
keyboard navigation, Escape and outside clicks; shelf overflow; launch,
minimize, restore and window cycling across workspaces; network, audio and
battery indicators; notifications; maximized/fullscreen/overview; monitor
changes; lock/unlock; disable and re-enable the extension. Inspect at
1366x768, 1440x900 (MacBook Air) and 1920x1200 (IdeaPad) and at a HiDPI scale.
Repeat on an installed system with a fresh account.
