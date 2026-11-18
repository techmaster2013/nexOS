# nexOS

nexOS is a desktop Linux distribution built on **Debian 13 (Trixie)** for
**x86-64**. It keeps what makes Debian useful (apt, Debian's repositories and
security updates, a standard filesystem layout) and adds its own desktop,
boot experience, hardware support and apps.

- nexGNOME: GNOME 48 with the nexShell extension — a bottom taskbar and
  nexMenu that feel familiar coming from Windows 11, nexEM to edit the
  taskbar, the dark nexOS theme, nexGlass icons, wallpapers and fonts
- nexOS Installer: a graphical installer in the live session (erase disk,
  optional encryption, works offline); Debian Installer stays for advanced setups
- A newer kernel and firmware from Debian's official `trixie-backports`, for
  recent AMD laptops, plus the Broadcom `wl` driver for older MacBooks
- nexStore, the app store: Flathub apps and games (Chrome, Discord, Spotify,
  Steam, VS Code, Bottles...), Debian system tools and nex web apps in one
  storefront; GNOME Software handles system and firmware updates
- nexHTML-styled boot menus, GRUB theme and boot splash, installer banner and first-login welcome
- [Pack](https://github.com/techmaster2013/pack) preinstalled as `pack`

**Status: in development (Build 6).** Images build and have booted on real
hardware, but nexOS is not ready to be anyone's only operating system.

## Status

| Area | State |
| --- | --- |
| Live ISO (UEFI and BIOS, overlayfs) with Debian Installer (graphical) | Implemented |
| nexOS Installer (live session; erase disk, LUKS2, UEFI/BIOS, offline) | Implemented; VM-tested, needs hardware test |
| Debian Trixie base, all four archive components, security/updates/backports | Implemented |
| Backports kernel + headers + firmware, tracked on installed systems | Implemented; GPU fix on the IdeaPad awaits hardware test |
| Broadcom `wl` (BCM4360 etc.) via DKMS with a Linux 7.2 patch | Implemented; awaits MacBook Air test |
| nexGNOME: nexShell, dconf defaults, wallpapers, fonts | Implemented |
| Plymouth theme (boot, shutdown, disk unlock) | Implemented |
| nexStore (Flathub, Debian and nex web apps: browse, install, update, remove) | Implemented; Flathub/Debian installs VM-tested |
| nexOS Welcome (first login) | Implemented |
| Updates: GNOME Software for apt + Flatpak + firmware | Implemented (Debian components) |
| Pack (multi-package-manager frontend), preinstalled | Implemented; pinned upstream commit + nexOS patch in `patches/pack/` |
| nexOS branding over Debian's (boot menus, GRUB, Plymouth, login, desktop-base) | Implemented; see [docs/branding.md](docs/branding.md) for what stays Debian |
| nexBrowse | Planned: a Linux port of Velune. Firefox ESR is the browser until then |
| nexConnect (nexPhone OS pairing, files, notifications) | Planned; see [docs/nexconnect.md](docs/nexconnect.md) |
| myVenura account integration | Planned; not required for anything |
| nexOS package repository | None yet; all packages come from Debian |

## Build

```sh
scripts/check.sh    # static checks, seconds, no root
scripts/build.sh    # full ISO build (sudo podman on non-Debian hosts)
scripts/test-iso.sh # boot the result in QEMU/KVM
```

The build keeps live-build's package cache in `cache/` between builds. Details,
options and what each step verifies: [docs/building.md](docs/building.md).

## Hardware

| Machine | Notes |
| --- | --- |
| Lenovo IdeaPad 5 2-in-1 14AGP11 (Ryzen AI 7 445, Radeon 840M `1002:1902`) | Debian's 6.12 kernel left `amdgpu` unbound (800x600). nexOS now ships the backports 7.2 kernel and AMD firmware with early KMS. **Needs physical confirmation** of native 1920x1200, touchscreen, suspend. |
| MacBook Air 13" 2017 (MacBookAir7,2, BCM4360) | `b43` cannot drive the BCM4360 AC PHY; nexOS ships `wl` via `broadcom-sta-dkms`. **Needs physical confirmation** of Wi-Fi. |

Known limitations:

- `broadcom-sta-dkms` blacklists `b43`, `b44`, `bcma`, `brcmsmac` and `ssb`
  system-wide; old b43-only Wi-Fi and BCM4401 Ethernet need the blacklist
  edited. With Secure Boot on, `wl` loads only after enrolling the DKMS key.
  See [docs/kernel.md](docs/kernel.md).
- A future backports kernel can break the `wl` DKMS build until Debian
  updates the driver; apt reports it when it happens.
- NVIDIA GPUs use nouveau, loaded after the initramfs; there is no
  proprietary NVIDIA driver setup.

After booting new hardware, run the checks at the end of
[docs/kernel.md](docs/kernel.md).

## How the pieces fit

```
firmware ─ GRUB (Debian signed shim) ─ backports kernel + initramfs
        ─ Plymouth "nexos" ─ GDM ─ GNOME 48 + nexShell ─ apps
```

- **Packages:** everything is a Debian package from `deb.debian.org`;
  `config/archives/nexos-kernel.pref` prefers `trixie-backports` only for the
  kernel, firmware and `wl`. The same file is installed in
  `/etc/apt/preferences.d/`, so installed systems keep following it.
- **Installer:** nexOS Installer (live session) and Debian Installer's live
  installer (boot menu, "Advanced install") both copy the live root
  filesystem, remove live-only packages, install GRUB from the ISO's pool and
  run `nexos-apt-sources` so apt has every Debian suite even after an offline
  install. See [docs/installer.md](docs/installer.md).
- **Updates:** GNOME Software (PackageKit for apt, Flatpak, fwupd) notifies and
  installs; `sudo apt update && sudo apt full-upgrade` works as on Debian.
- **nexStore** is the main storefront: a curated catalog of Flathub apps
  (installed system-wide like GNOME Software does) and Debian packages (through
  PackageKit), with Flathub's icons, screenshots and descriptions, plus nex web
  apps from the [nexHTML catalog](https://github.com/techmaster2013/nexHTML).
  See [nexstore/README.md](nexstore/README.md).
- **Release identity:** `release.conf` is the only place the version is set.
  It ends up in `/etc/os-release`, `/usr/lib/nexos/`, the ISO label and the
  installer's disc info; `/usr/lib/nexos/build-info` records the commit and date.

## Repository layout

| Path | Contents |
| --- | --- |
| `auto/`, `config/` | live-build configuration, hooks, packages, files for the image |
| `scripts/` | `build.sh`, `check.sh`, `test-iso.sh`, build checks, builder container |
| `nexstore/` | nexStore app and tests |
| `nexos-welcome/` | first-login welcome app |
| `nexos-installer/` | nexOS Installer (window and root backend) |
| `branding/` | `render-assets.py` (icons, boot/GRUB/Plymouth images, installer banner, logos) |
| `patches/` | pinned third-party sources and nexOS patches (Pack) |
| `docs/` | [building](docs/building.md), [kernel & Broadcom](docs/kernel.md), [desktop](docs/desktop.md), [installer](docs/installer.md), [branding & names](docs/branding.md), [nexConnect](docs/nexconnect.md) |
| `release.conf` | nexOS name and version |
| `index.html` | project landing page |

## Related projects

- **nexHTML**: the original web-based nexOS concept; hosts the nexStore catalog
- **nexPhone OS**: the phone OS (prototype hardware: PiPhone); nexConnect will link it to nexOS
- **Velune**: the browser that will become nexBrowse on Linux
- **nexite**: a separate chat project (not the browser)

---

Built because apparently making an operating system sounded like a reasonable project.
