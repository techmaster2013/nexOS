# nexOS

nexOS is a real Linux distribution based on Debian 13 (Trixie).

this repo started as **nexTest**, a test build repo for nexOS. it ended up becoming the actual working distro tree, so this is now the main nexOS repo.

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
sudo lb clean --all
sudo lb config
sudo lb build
```

package caches can be kept between clean builds so large package downloads do not need to be repeated every time.

---

built because apparently making an operating system sounded like a reasonable project.
