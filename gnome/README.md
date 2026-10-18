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

## Kernel update after physical Build 6 boot

Build 6 physically booted on the IdeaBook, but amdgpu initialization failed
under kernel 6.12 and output was limited to 800x600. This does not validate the
intended desktop presentation. The new [backports kernel work](../boot/KERNEL.md)
preserves this GNOME layer, Plymouth and nexStore. Follow that document for
kernel selection, rebuild and physical graphics verification.

## Next build and runtime validation

The first Build 6 attempt failed at package installation because live-build
skipped non-executable `auto/` helpers and generated `testing main` sources.
The helpers now have executable Git modes. Configuration explicitly pins all
build/installer suites to Trixie and enables main, contrib, non-free and
non-free-firmware with Debian security sources. A preflight rejects stale
configuration before nexStore staging or the image build.

All six originally reported missing package names exist in Trixie. The
`network-manager-gnome` transitional package is replaced with its real
`network-manager-applet` and `nm-connection-editor` packages in main.
`firmware-linux`, `firmware-linux-nonfree`, `firmware-misc-nonfree` remain in
non-free-firmware. `broadcom-sta-dkms` and `fonts-ubuntu` remain in non-free.
Kernel headers and DKMS remain installed for wl; `wireless-tools` and explicit
`firmware-brcm80211` add the relevant wireless utilities and Broadcom/Cypress
firmware for brcmfmac/brcmsmac. The latter is not a substitute for wl. No Ubuntu
repository or disabled signature/security checks are needed.

Validation used Debian's Trixie live-build package in a fresh container: actual
`lb config` dispatch, generated suites/components, rejection of stale suites or
missing components, and successful APT simulation of every package in both
package lists against signed Trixie/updates/security indexes. This does not
verify package installation, DKMS compilation, an ISO build or a boot.

A subsequent retry exposed a retained `cache/bootstrap` root from Forky/testing
and no CA certificate bundle inside that root. `lb clean --all` preserves that
cache. Use `lb clean --purge` for this recovery, not `--all`. `auto/config` now
includes `ca-certificates` in debootstrap itself so HTTPS works before package
lists are installed, and sets `APT::Update::Error-Mode=any` so failed index
refreshes stop at their real cause. The preflight checks bootstrap options and
rejects cached roots with the wrong codename or a missing certificate bundle.
`dctrl-tools` is a normal Trixie main package used internally by live-build;
adding it to the desktop package list would not fix unavailable APT indexes.
The recovery was checked in an isolated Debian container: HTTPS without CAs
failed as expected, installing certificates allowed HTTPS index refresh and a
real `dctrl-tools` install, debootstrap's resolved package set included CAs,
the stale-cache guards rejected wrong-suite and certificate-less roots, and
`lb clean --all` retained the test cache while `--purge` removed it. A full
bootstrap, ISO build and physical boot remain unverified.

The Fedora host has Podman but no native `lb`. Retry from this repository with
the command below. Clean the failed tree first; remove only live-build's ignored
generated config files so old testing/main defaults cannot survive regeneration:

```sh
cd ~/nexOS
sudo podman run --rm --privileged \
  -v "$PWD:/work" -w /work docker.io/library/debian:trixie /bin/sh -ec '
    apt-get update
    apt-get install -y live-build debootstrap ca-certificates apt-utils \
      xorriso squashfs-tools isolinux syslinux-common grub-pc-bin \
      grub-efi-amd64-bin mtools dosfstools cpio
    lb clean --purge
    rm -f config/bootstrap config/chroot config/binary config/common config/source
    lb config
    lb build
  '
```

This retry has not been run as part of the repository/package validation.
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
