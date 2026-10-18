# Build 6: Trixie backports kernel for the IdeaBook

The Lenovo IdeaPad 5 2-in-1 14AGP11 physically booted Build 6, but kernel
6.12.113+deb13-amd64 failed to initialize AMD Krackan2 [1002:1902], leaving
800x600 output without amdgpu bound. Fedora on the same hardware runs
7.2.10-200.fc44.x86_64 with amdgpu and 1920x1200. This motivates a newer Debian
kernel/firmware; it does not prove the GPU fault's exact cause or its resolution.

## Selection and installed-system updates

`auto/config` enables live-build's `--backports true`, which generates signed
Trixie backports sources for both chroot package installation and final binary
sources. All four components remain enabled, including non-free-firmware.
The Debian Installer distribution remains Trixie: its separate installer runtime
is unchanged; live-installer copies the live root's newer kernel to the target.
The default live desktop boot uses the live root's kernel.

`--linux-packages "linux-image linux-headers"` with the amd64 flavour schedules
`linux-image-amd64` and `linux-headers-amd64`. These are deliberately not duplicated
in the desktop list. `config/archives/nexos-kernel.pref` applies in BOTH build and
final-system APT configuration (no `.chroot` suffix), giving kernel image/module/
binary/header/base/support packages, firmware packages and Broadcom STA priority
990 from trixie-backports. This also includes the newer `linux-base` dependency.
The rest of the desktop keeps normal Trixie priorities; this is not a wholesale
upgrade to backports, testing or unstable.

The unversioned amd64 metapackages remain installed, so ordinary `apt update`
and `apt upgrade` continue tracking new backported kernels and matching headers
on installed nexOS. A remastered ISO gets the newest candidates at build time.
As checked against the signed Debian indexes on 2026-10-17:

- `linux-image-amd64` / `linux-headers-amd64`: `7.2.6-1~bpo13+1`
- boot kernel release: `7.2.6+deb13-amd64`
- `firmware-amd-graphics`: `20260810-1~bpo13+1`
- `broadcom-sta-dkms`: `6.30.223.271-30~bpo13+1`

These are observations, not hardcoded version pins. The firmware family moves
together because its metapackages use exact-version dependencies. Broadcom wl
keeps matching headers and uses Debian's newer STA patches for the newer kernel.

## Broadcom compatibility bridge

Actual installation testing found that backports' Broadcom STA `-30~bpo13+1`
fails on Linux 7.2's removal of `strncpy`. Debian accepted the fix as
[`47-linux72.patch` in broadcom-sta -32](https://sources.debian.org/src/broadcom-sta/6.30.223.271-32/debian/patches/47-linux72.patch/),
but that revision is not yet in Trixie backports. We retain the backports
package and carry that exact patch, with only its `amd64/` source-path prefix
removed to match Debian's installed DKMS tree. No testing/unstable repository
or custom kernel is introduced.

`config/includes.chroot_before_packages/` stages the patch, executable helper
and `/etc/dkms/broadcom-sta-6.30.223.271.conf` BEFORE APT runs the driver's
postinst. DKMS's supported `PRE_BUILD` hook patches its disposable build copy;
it does not edit Debian's canonical source files. Forward/reverse dry runs
apply the fix once or recognize a future Debian package already containing it.
An unexpected source layout fails loudly. The helper remains on the installed
system for subsequent DKMS builds. Remove this bridge when backports ships the
fixed revision and older source trees no longer need it. Only the wl module is
compiled by normal DKMS; the kernel is Debian's signed packaged binary.

## Boot image checks

`0500-nexos-kernel.hook.chroot` refuses a non-backports kernel, missing matching
headers, multiple `/boot/vmlinuz-*` files, a boot image that does not match the
image metapackage, missing amdgpu/wl modules or missing backported AMD firmware.
It handles Debian's newer split image/binary/module packages. It regenerates
the initramfs with early amdgpu and checks that the driver and AMD firmware are
inside it. The existing nexOS Plymouth theme is preserved. A manifest is saved
as `/usr/share/nexos/build-kernel.txt` in the live/installed system.

Live-build copies the root's `/boot/vmlinuz-*` and initramfs into `/live` and
regenerates GRUB/ISOLINUX menus. A clean build plus the single-image check prevents
6.12 from remaining as an accidental live default. After `lb build` completes,
`auto/build` runs `scripts/check-live-kernel.sh`, comparing every generated live
kernel/initramfs reference in both GRUB and ISOLINUX to the verified chroot
files, including unversioned aliases. Do not reuse the previous
`binary/`, chroot, squashfs or bootstrap cache. The old completed ISO may be kept
separately as a known comparison; it is not the rebuilt image.

## Validation performed before rebuilding

In an isolated Trixie container, actual `lb config` dispatch and live-build's
source-list generation produced backports entries for both chroot and final
installed sources. APT preferred the backported image, headers, linux-base,
firmware and STA packages while GNOME stayed at 48.7 from Trixie. Full-list APT
simulation selected no 6.12 image; a disabled-backports configuration was rejected.

The kernel subset was actually installed: 7.2.6 image/headers, AMD firmware and
Broadcom STA. With the compatibility bridge, DKMS built and installed wl for
`7.2.6+deb13-amd64`; the kernel hook passed, and rebuilt initramfs contents
included amdgpu and its firmware. Rootless container extended-attribute copy
warnings did not prevent generation or these content checks. The patch helper
was tested twice to ensure it skips an already-applied patch. Boot-menu checker
fixtures rejected both a stale unversioned alias and an extra 6.12 image.
Existing GNOME syntax/schema/default checks still passed.

These tests did not run the new kernel, create a new ISO, boot a VM or verify
the GPU on physical hardware. The next full build must run the final image/menu
checks, and the IdeaBook must pass the physical checks below.

## Clean rebuild on Fedora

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

Before flashing, inspect `binary/live/` and the generated
`binary/boot/grub/grub.cfg` / `binary/isolinux/live.cfg`. There must be one live
kernel matching the manifest and no live 6.12 entry. The separate Debian
Installer `/install/*/vmlinuz` is not the desktop kernel. Wait for live-build's
successful completion before using `live-image-amd64.hybrid.iso`.

## Physical verification still required

On the IdeaBook, boot the new live image and check:

```sh
uname -r
cat /usr/share/nexos/build-kernel.txt
lspci -nnk -s 04:00.0
sudo journalctl -b -k --no-pager | grep -Ei 'amdgpu|firmware|Fatal error during GPU init'
```

Confirm native **1920x1200** in Displays, `Kernel driver in use: amdgpu`, no
`Fatal error during GPU init`, and that `uname -r` matches the new kernel.
Recheck Plymouth, nexGNOME/nexShell, suspend and wireless. Install to a test disk,
reboot without the ISO, repeat these checks and inspect `apt-cache policy
linux-image-amd64 linux-headers-amd64 firmware-amd-graphics` to verify installed
backports tracking. Do not claim the GPU issue is fixed until these physical
checks pass. Newer Mesa might need separate investigation if kernel/firmware
initialization succeeds but GNOME rendering remains broken; it is not changed
by this kernel work.
