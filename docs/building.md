# Building and testing nexOS

## Build

```sh
scripts/build.sh
```

- **Debian Trixie host:** run as root with `live-build` installed; it builds
  natively.
- **Anything else (e.g. Fedora):** it builds inside a privileged Debian Trixie
  container (`scripts/builder.Containerfile`) via `sudo podman`. The builder
  image is created on first use and rebuilt when the Containerfile changes.
- **Output:** `live-image-amd64.hybrid.iso` and `build.log` in the repository
  root. A full build takes roughly 30–60 minutes; most of it is package
  downloads and squashfs compression.

Every build starts from `lb clean --all` (fresh `chroot/` and `binary/`) and
regenerates live-build's config from `auto/config`. **`cache/` is kept**, so
packages are not downloaded again. live-build upgrades a reused bootstrap
before installing packages, so cached builds still receive security updates.

`scripts/build.sh --purge-cache` also deletes `cache/`. It is only needed when
the preflight check reports an unusable cache (wrong suite, missing CA
certificates); expect a full re-download.

### What the build verifies

- `scripts/check-build-config.sh` (before building): Trixie for every stage,
  all four archive components, backports, security, firmware, kernel+headers,
  HTTPS-capable bootstrap, and a reusable cache.
- `0400-nexshell` hook: extension schema, dconf defaults, GDM and the session.
- `0500-nexos-kernel` hook: backports kernel/headers/firmware/wl, a single
  boot kernel, `amdgpu` and `wl` modules, and an initramfs containing amdgpu,
  its firmware and the nexOS Plymouth theme but not NVIDIA firmware.
- `0600-nexos-flatpak` hook: Flathub remote.
- `scripts/check-live-kernel.sh` (after building): every GRUB/ISOLINUX live
  entry boots the verified kernel and initramfs.

## Static checks

```sh
scripts/check.sh
```

Runs in a few seconds without root. See the script header for what it covers.

## Testing the ISO

```sh
scripts/test-iso.sh                         # live session, UEFI
scripts/test-iso.sh --bios                  # legacy BIOS boot path
scripts/test-iso.sh --disk ~/nexos-test.qcow2              # install to a VM disk
scripts/test-iso.sh --disk ~/nexos-test.qcow2 --boot-disk  # boot the install
```

A VM checks boot, Plymouth, the live session, the installer and the
installed system. It cannot check GPU drivers, Wi-Fi, touchscreen, suspend or
battery; those need the test laptops (see [kernel.md](kernel.md) and the
hardware checklist in the README).

On an installed system, also check:

```sh
cat /etc/os-release
/usr/lib/nexos/nexos-apt-sources --check   # all Debian suites present
sudo apt update                             # no errors or duplicate warnings
apt-cache policy linux-image-amd64          # candidate from trixie-backports
dpkg -l live-boot live-config 2>/dev/null | grep ^ii   # should print nothing
flatpak remotes                             # flathub
```

## Layout of the build configuration

| Path | Purpose |
| --- | --- |
| `release.conf` | nexOS name and version (single source) |
| `auto/config` | live-build options (suites, components, kernel, installer, ISO metadata) |
| `auto/build` | stages nexStore, nexOS Welcome and release info, then `lb build` |
| `config/package-lists/nexos.list.chroot` | packages for live and installed systems |
| `config/package-lists/live.list.chroot_live` | live-only packages, removed by the installer |
| `config/archives/nexos-kernel.pref` | backports pin for kernel, firmware and wl (also on installed systems) |
| `config/hooks/live/*.hook.chroot` | build-time configuration and verification, in numeric order |
| `config/includes.chroot/` | files copied into the root filesystem |
| `config/includes.chroot_before_packages/` | wl DKMS patch, present before packages install |
| `config/includes.installer/` | Debian Installer preseed and banner |

Generated files (live-build's `config/{binary,bootstrap,chroot,common,source}`,
staged app copies under `config/includes.chroot/usr/`, `chroot/`, `binary/`,
`cache/`, ISO and logs) are ignored by Git; edit their sources instead.

## Verification status (2026-10-26, Build 6, kernel 7.2.9)

Verified in QEMU/KVM with OVMF:

- Image build with all build-time checks; initramfs 115 MiB (was 230 MB).
- Live session: GRUB (UEFI) theme and menu, Plymouth splash, GDM autologin,
  nexShell shelf, nexOS Welcome, nexStore (catalog, install, offline errors).
- Unattended encrypted-LVM install (Debian Installer, shipped preseed):
  installer completes; apt sources completed by `nexos-apt-sources`;
  live-boot/live-config removed; volume group `nexos-vg`; hostname `nexos`.
- Installed system booted with **Secure Boot enforced** (Microsoft/Red Hat
  keys): `EFI/nexos` shim → GRUB, "nexOS GNU/Linux" entries, nexOS theme
  (Unifont text, see docs/branding.md), Plymouth passphrase prompt, GDM with
  the nexOS logo, `apt update` clean, kernel tracking backports, `wl` built by
  DKMS, Flathub configured, `pack` working, no failed units.

Not verified (needs hardware or more time):

- amdgpu at native resolution on the IdeaPad (Radeon 840M), touchscreen,
  suspend; BCM4360 Wi-Fi with `wl` on the MacBook Air.
- ISOLINUX (BIOS) menu rendering and a BIOS install.
- Installing from USB on real firmware (including Apple EFI).
