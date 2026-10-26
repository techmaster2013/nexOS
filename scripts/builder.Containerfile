# Debian Trixie environment with live-build, used by scripts/build.sh.
FROM docker.io/library/debian:trixie
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      live-build debootstrap ca-certificates apt-utils gnupg \
      xorriso squashfs-tools isolinux syslinux-common \
      grub-pc-bin grub-efi-amd64-bin mtools dosfstools cpio \
      dctrl-tools wget git xz-utils zstd \
 && rm -rf /var/lib/apt/lists/*
