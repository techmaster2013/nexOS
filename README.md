# nexOS

nexOS is a Linux distribution based on Debian 13 (Trixie).

## what nexOS is

nexOS is meant to be a lightweight, customized Debian-based desktop with a clean GNOME setup, good hardware support, and its own branding/apps instead of just being a stock Debian install.

current goals include:

- Debian 13 / Trixie base
- amd64 / x86_64
- lightweight customized GNOME desktop
- NetworkManager + PipeWire
- Flatpak support
- Broadcom Wi-Fi support out of the box
- custom nexOS Plymouth boot splash
- nexStore
- nexOS branding throughout the system

## status

nexOS is currently under development.

it can build as a Debian live ISO, but the project is still being tested and things may break. the current work is focused on getting a complete, reliable live userspace booting on real hardware before treating builds as usable releases.

The Build 6 kernel now tracks Debian Trixie backports with matching headers and
AMD firmware. See [kernel selection and the clean rebuild command](boot/KERNEL.md).
The IdeaBook's 800x600/amdgpu failure under 6.12 remains pending physical
verification with the rebuilt image.

## related nex projects

- **nexHTML** — the original nexOS concept, built as a website / web OS mockup
- **nexSite** — a separate web project that came from the nexHTML era
- **nexOS** — the actual Debian-based Linux distribution in this repo

## repo layout

- `auto/` — live-build configuration helpers
- `config/package-lists/` — packages included in the live system
- `config/hooks/` — build-time configuration and branding hooks
- `config/includes.chroot/` — files copied directly into the live filesystem
- `boot/` — boot-related project files / notes
- `branding/` — branding-related project files / notes
- `gnome/` — GNOME customization work / notes
- `nexstore/` — nexStore work / notes

## build

nexOS uses Debian `live-build`.

```bash
sudo lb clean --purge
sudo rm -f config/bootstrap config/chroot config/binary config/common config/source
sudo lb config
sudo lb build
```

The `auto/config`, `auto/build` and `auto/clean` helpers must retain their
executable Git modes. The generated settings must use `trixie` and all four
components: `main contrib non-free non-free-firmware`. `auto/config` and
`auto/build` check these settings; do not edit generated files to repair an old
`testing main` configuration. The commands above purge the cached bootstrap
as well as remove and regenerate configuration. A cached root from another suite must not be reused.
For the Fedora Podman retry command and package validation details, see
[Build 6 build instructions](gnome/README.md#next-build-and-runtime-validation).

Package caches can be retained for ordinary unchanged-suite rebuilds, but the
recovery command above deliberately purges them. `lb clean --all` alone preserves
`cache/bootstrap`, including its distribution and installed packages.

---

built because apparently making an operating system sounded like a reasonable project.

## Reconciled ZorinBook desktop work

The live image includes nexShell (GNOME 48), wallpapers, Ubuntu fonts, fastfetch
branding, and the nexStore runtime dependencies. The existing Plymouth theme
and live-build `noauto` helpers are preserved. ISO labels now use nexOS and the
live root uses overlayfs.

The backup's `--security false`, `--firmware-chroot false`, and
`--firmware-binary false` overrides are deliberately omitted: security updates
and live-build's automatic firmware support keep their defaults. Generated
configuration, standard live-build hook symlinks, build outputs, and Python
caches are excluded. The backup's older staged nexStore files are replaced at
build time from `nexstore/`. Its alternative Plymouth script and unused PNGs
are omitted to preserve the current theme.

Reconciliation alone does not verify an ISO build, boot, Plymouth rendering,
GNOME 48 extension behavior, or the online nexStore catalog. Those require
testing on the target Debian build/runtime environment.
