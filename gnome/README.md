# Build 6 nexGNOME

nexGNOME is the upstream Debian Trixie GNOME 48 session, with nexShell as a
system-installed, user-disableable extension. No replacement compositor or
custom session mode is required. GNOME's overview, lock screen, notifications,
calendar, accessibility, keyboard indicator and real Quick Settings remain intact.

## Desktop source

- `config/includes.chroot/usr/share/gnome-shell/extensions/nexshell@nexos/`:
  bottom shelf, searchable application menu (all apps / favorites), Files and
  Settings shortcuts, workspace access and one shelf settings submenu.
- Shelf favorites come from GNOME settings; running apps are appended, with
  focus/running indicators. Clicking a focused single-window app minimizes it;
  other clicks restore/activate or cycle windows. Horizontal scrolling handles
  overflow. The shelf reserves workspace space and hides for fullscreen and
  overview. Super remains GNOME search; Super+E opens shelf settings.
- Dark neutral purple surfaces, blue/purple wallpaper and purple accent, modest
  corner radii and surface transparency. Text and icons remain opaque. The top
  bar uses GNOME's live system indicators rather than decorative fake status.
- Native Adwaita/libadwaita handles rounded client-side windows. Top-right
  minimize/maximize/close is a window-manager default; applications with their
  own decorations can differ. No unsafe Mutter patches or forced window masks.

## Defaults and installation

`/etc/dconf/profile/user` combines the writable user database with `local` system
defaults. `local.d` sets fonts, dark theme/accent, wallpaper, window buttons,
favorites and extension enablement. No locks or user database snapshots are
shipped. Fresh live and installed accounts inherit the same defaults; existing
user overrides intentionally win. Reset individual overrides when testing an
old persistent home. No first-login script races the settings daemon.

The package list explicitly includes GDM, dconf CLI, desktop schemas, Adwaita
icons and the GTK dark theme. The 0400 chroot hook compiles the extension schema
strictly, updates dconf, checks extension-default inheritance and verifies GDM,
the stock Wayland session and the staged nexStore launcher. It labels the
existing GNOME session nexGNOME, keeping its original executable/environment.
Package upgrades may restore the upstream session label; customization does not
depend on that label.

`auto/build` stages nexStore before live-build copies `includes.chroot`. Both
nexShell and the dconf database live in the squashfs root, which Debian
Installer's live-installer copies to the installed system. There is no live-only
extension installer. Live-config's GDM component configures live autologin at
boot; no permanent autologin configuration is shipped for installed users.
The system branding hook now identifies Build 6 as nexOS rather than nexTest.
Boot configuration, Plymouth and nexStore implementation are otherwise preserved.

## Checks performed before building

Run `sh gnome/check.sh [target-schema-directory]`. For accurate compatibility
checks use the schemas extracted from Trixie's `gnome-shell-common`,
`gsettings-desktop-schemas` and `mutter-common` packages. The checker compiles
schemas in a temporary directory, parses the extension using GJS, compiles the
dconf defaults, checks every value's target type/range and reads them through an
isolated fresh-user dconf profile. It also checks shell syntax, metadata, the system profile and wallpaper paths.
It does not alter the host desktop. Passing these checks does **not** prove
GNOME can load the extension or that layout/input/fullscreen behavior is correct.

## Next build and runtime validation

No Build 6 ISO has been built or booted for this change. The Fedora host has
Podman but no native `lb`. From this repository, use a Debian build environment:

```sh
sudo podman run --rm --privileged \
  -v "$PWD:/work" -w /work debian:trixie /bin/sh -ec '
    apt-get update
    apt-get install -y live-build debootstrap ca-certificates apt-utils \
      xorriso squashfs-tools isolinux syslinux-common grub-pc-bin \
      grub-efi-amd64-bin mtools dosfstools cpio
    lb clean --all
    lb config
    lb build
  '
```

This is the next build command, not a command run by the desktop source checks.
It downloads packages, runs privileged build mounts and creates ignored artifacts.
Do not use the generated chroot/binary trees as source. Before committing, inspect
`git status --short` and `git diff --check`.

Boot the resulting `live-image-amd64.hybrid.iso` in a VM and then on the physical
FedoraPad. Inspect `gnome-shell --version`, `gnome-extensions info nexshell@nexos`,
`gsettings get org.gnome.shell enabled-extensions` and
`journalctl -b --grep='nexShell|nexshell|JS ERROR'`. Observe the actual desktop:
menu search/keyboard/Escape/outside-click, scrolling app list and shelf overflow,
launch/minimize/restore/window cycling across workspaces, real network/audio/
battery, notifications, titlebar buttons, maximized/fullscreen/overview, monitor
changes and lock/unlock. Disable/re-enable the extension to check cleanup and
GNOME fallback. Inspect at 1366x768 and a HiDPI scale.

Install to a disposable VM disk through the live installer; reboot without the
ISO into a fresh account. Repeat the extension, defaults and visual checks.
Only after both live and installed boots should the desktop be called verified.
