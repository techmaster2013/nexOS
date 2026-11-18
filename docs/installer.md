# nexOS Installer

`nexos-installer/` is the graphical installer of the live session ("Try or
install nexOS" in the boot menu). It is pinned first on the live taskbar and in
nexMenu, and nexOS Welcome has an "Install nexOS" button. Debian Installer
stays on the ISO as **Advanced install (Debian Installer)** for dual boot,
custom partitions, LVM and RAID.

| File | Role |
| --- | --- |
| `nexos-installer.py` | GTK 4 / libadwaita window: Welcome (requirements), Region (language, time zone), Keyboard (XKB layouts, live test field), Disk (erase + optional encryption), Account, Review, Install (progress, tips, log) |
| `nexos-install-backend` | runs as root and does the work; JSON settings on stdin, JSON-lines progress on stdout |
| `install.sh` | staged into the image by `auto/build` |

The window runs the backend with `sudo -n` (the live user has passwordless
sudo) or `pkexec`. Passwords travel on stdin, never on a command line, and are
left out of the log (`/var/log/nexos-installer.log`, copied to the installed
system with mode 0600).

## What an install does

1. Unmounts and closes anything on the chosen disk. The live medium's own
   drive, read-only disks and disks under 16 GB are refused.
2. GPT: UEFI gets a 512 MiB EFI system partition, BIOS a 1 MiB BIOS boot
   partition; with encryption, a 1 GiB ext4 `/boot`; the rest is ext4 root,
   inside LUKS2 when encrypted (`<partition>_crypt`, unlocked by Plymouth's
   prompt). Disks of 32 GB or more get a swap file of min(RAM, 4 GiB), at
   least 1 GiB.
3. Copies the live root filesystem from `live/filesystem.squashfs` with rsync
   (hard links, ACLs, xattrs kept).
4. Writes fstab, crypttab, hostname, hosts, an empty machine-id, locale
   (`locale-gen`), `/etc/default/keyboard`, time zone, and drops `deb-src`
   lines. Creates the user in `sudo` and the usual desktop groups and locks
   root, like Debian Installer without a root password. Optional GDM
   autologin.
5. Purges `live/filesystem.packages-remove` (live-boot, live-config, ...) and
   deletes the installer and `03-nexos-live` from the target.
6. Installs GRUB from the ISO's package pool (offline; the network is used
   only if the pool is missing, e.g. after `toram`): UEFI gets
   `grub-efi-amd64`, `grub-efi-amd64-signed`, `shim-signed` and
   `efibootmgr`, `grub-install --uefi-secure-boot --force-extra-removable`
   into `EFI/nexos` plus the removable `EFI/BOOT` path; BIOS gets `grub-pc`
   on the disk. Encryption adds `cryptsetup-initramfs` (`cryptsetup` itself
   is in the image).
7. `update-initramfs`, `update-grub`, `nexos-apt-sources`, unmounts.

## Testing

Use a VM disk, never a real one:

```sh
scripts/test-iso.sh --disk ~/nexos-test.qcow2              # install
scripts/test-iso.sh --disk ~/nexos-test.qcow2 --boot-disk  # boot it
```

Check UEFI and `--bios`, with and without encryption. On the installed
system: `cat /etc/fstab /etc/crypttab`, `dpkg -l live-boot` (not installed),
`ls /usr/lib/nexos-installer` (absent), `sudo apt update`, and that the taskbar
no longer pins the installer.
