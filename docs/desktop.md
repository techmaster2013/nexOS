# Desktop (nexGNOME)

nexGNOME is Debian Trixie's GNOME 48 session plus nexOS configuration: the
nexShell extension, system dconf defaults, wallpapers, fonts and nexOS apps.
There is no forked shell, compositor or custom session mode, so GNOME's
overview, lock screen, notifications, Quick Settings and accessibility stay
intact, and disabling nexShell falls back to stock GNOME.

## nexShell

`config/includes.chroot/usr/share/gnome-shell/extensions/nexshell@nexos/`

The layout is meant to feel familiar to Windows 11 users (one bottom taskbar,
a start menu on the Super key, tray and two-line clock at the right) while
looking like nexOS rather than Windows or stock GNOME: ink surfaces, a
violet-to-blue accent, 6–14px radii instead of GNOME's pills, and the nex
button tile.

| Module | Does |
| --- | --- |
| `extension.js` | wires the parts together; Super opens nexMenu (GNOME's overlay-key handler is blocked, not replaced); hides the overview dash; notifications top-right |
| `taskbar.js` | the taskbar: workspace dots, nex button, search, Task View (the overview), pinned + running apps, tray, clock, show-desktop sliver, tooltips and right-click menus |
| `nexMenu.js` | nexMenu: search (apps and GNOME Settings panels, then "search everything" in the overview), pinned grid, all apps A–Z, recent files, account, lock/sign out/sleep/restart/shut down |
| `nexEM.js` | nexEM, the taskbar edit mode (below) |
| `wobbly.js` | wobbly windows: a `Clutter.DeformEffect` whose 4×4 spring net (a bicubic Bézier patch) trails and jiggles while a window is dragged, then settles and removes itself |
| `stylesheet.css` | the nexOS look for all of the above and for GNOME's own popups, Quick Settings, calendar and notifications |

- **Top bar:** hidden and untracked (no strut). Its status indicators
  (Quick Settings, keyboard, accessibility, recording...) and the date menu
  move into the taskbar tray, including ones GNOME adds later; their menus
  open upwards. Everything returns to the top bar on disable, so the lock
  screen (where extensions are disabled) and "nexShell off" are stock GNOME.
- **Apps:** taskbar pins are GNOME's `favorite-apps`; nexMenu pins are the
  extension's `menu-pinned`. Click opens, focuses, minimizes the focused
  window or cycles windows; middle-click opens a new window; right-click has
  new window, pin/unpin and close. In nexMenu, right-click an app for pin
  actions.
- **nex button:** click toggles nexMenu; right-click opens a quick menu with
  **nexEM** first, then Files, Terminal, System Monitor, Disks, Software,
  Settings, Search, Run a command and Show desktop.
- **nexEM:** `Super+Shift+E`, the nex button's right-click menu or the
  taskbar's right-click menu. Outlines the taskbar and shows a card with live
  controls: position (center/left), docked/floating, size, opacity, corner
  radius (floating), which buttons show, and whether Super opens nexMenu or
  the overview. While it is open, clicking a taskbar app selects it to move
  left/right, pin or unpin. Reset returns the layout keys to defaults.
- **Wobbly windows:** on by default (`wobbly-windows`, also in nexEM under
  Effects). Follows the user's "Reduce Animation" setting
  (`org.gnome.desktop.interface enable-animations`) rather than St's
  effective value, which GNOME also forces off under software rendering; the
  effect still works in VMs there, just at a lower frame rate.
- Hot corners are off (`01-nexos-desktop`); Task View and Super cover them.
- Targets `shell-version: ["48"]` only. A GNOME major upgrade requires testing
  the extension before adding the new version.

### Testing without an ISO build

GNOME Shell 48 from a previous build's `chroot/` runs headless in a container
(`--headless --wayland --no-x11 --virtual-monitor 1366x768`) with a system
D-Bus, `/run/systemd/seats` removed (so it uses the dummy login manager) and
the extension copied into place; a small helper extension can then run
scripted actions and take screenshots with `Shell.Screenshot`. Note that such
a container sees the host's disks: never run the installer backend there.
`Shell.Screenshot` in that headless setup does not capture deform effects
(windows with wobbly or page-curl effects come out invisible); check those in a
VM, where they render.

## Defaults

`/etc/dconf/profile/user` stacks the user database over the `local` system
database built from `config/includes.chroot/etc/dconf/db/local.d/`:

| File | Sets |
| --- | --- |
| `00-nexos-fonts` | Ubuntu font family (Debian `fonts-ubuntu`, non-free) |
| `01-nexos-desktop` | dark style, purple accent, nexGlass icons, wallpapers, lock screen, window buttons, tap-to-click, battery %, weekday in clock, centered new windows |
| `02-nexos-shell` | nexShell enabled, favorites (Firefox ESR, Files, Terminal, nexStore, Settings) |
| `03-nexos-live` | live image only: pins nexOS Installer first on the taskbar and in nexMenu; the installer deletes it |

No keys are locked and no per-user database is shipped, so users' own changes
always win and live and installed users get the same defaults (apart from
`03-nexos-live`). The `0400`
hook compiles the extension schema strictly, runs `dconf update` and checks a
fresh user inherits the extension setting.

Terminal-only tools (`htop`, `vim`) are hidden from the app menu by shadow
launchers in `/usr/local/share/applications/`.

## Applications

One application per everyday task, all from Debian: Firefox ESR, Files
(Nautilus), Terminal, Text Editor, Image Viewer (Loupe), Document Viewer
(Papers), Video Player (Showtime), Archive Manager (File Roller),
Calculator, Disks, System Monitor, Software (GNOME Software with Flatpak and
fwupd plugins) and Settings. nexOS adds nexStore (the app store for Flathub
apps, Debian tools and nex web apps; see [nexstore/README.md](../nexstore/README.md)), nexOS Welcome and
[Pack](https://github.com/techmaster2013/pack) (`pack setup` on first use; apt
stays native, other ecosystems run in Podman environments that Pack creates).

nexOS Welcome (`nexos-welcome/`) autostarts once per user (dismissal stamp:
`~/.config/nexos/welcome-done`) and can be reopened from nexMenu. In the live
session it has an "Install nexOS" button; see [installer.md](installer.md).

## Checks

`scripts/check.sh` compiles the schemas, parses the extension with GJS and
verifies every dconf default against the target GNOME schemas (taken from the
last build's `chroot/` when readable) through an isolated fresh-user profile.
It does not prove that GNOME loads the extension or that layout and input
behave correctly.

## Runtime validation (VM, then hardware)

Boot the ISO and check `gnome-extensions info nexshell@nexos` (State: ACTIVE)
and `journalctl -b --grep='nexshell|JS ERROR'`. Then exercise: menu search,
keyboard navigation, Escape and outside clicks; Super; nexEM; taskbar overflow; launch,
minimize, restore and window cycling across workspaces; network, audio and
battery indicators; notifications; maximized/fullscreen/overview; monitor
changes; lock/unlock; disable and re-enable the extension. Inspect at
1366x768, 1440x900 (MacBook Air) and 1920x1200 (IdeaPad) and at a HiDPI scale.
Repeat on an installed system with a fresh account.
