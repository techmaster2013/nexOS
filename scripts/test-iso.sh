#!/bin/sh
# Boot a nexOS ISO in QEMU/KVM for testing.
#
#   scripts/test-iso.sh [options] [ISO]
#     --bios          legacy BIOS instead of UEFI (OVMF)
#     --disk FILE     attach FILE as the install target (created, 32 GiB qcow2,
#                     if missing); boot from it with --boot-disk after installing
#     --boot-disk     boot the disk instead of the ISO
#     --headless      no window; serial console on stdio (add console=ttyS0 to
#                     the kernel line in the boot menu to see the login prompt)
#     --memory MiB    default 4096
#     --size WxH      initial display size (default 1600x900; resizing the
#                     window still changes the guest resolution)
#     --qmp SOCKET    also listen for QMP on a UNIX socket, so scripts can take
#                     screenshots and send input while the window stays usable
# ISO defaults to live-image-amd64.hybrid.iso in the repository root.
set -eu

repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
iso=$repo/live-image-amd64.hybrid.iso
firmware=uefi disk= boot=iso display="-display gtk" memory=4096 qmp= size=1600x900
while [ $# -gt 0 ]; do
    case $1 in
        --bios) firmware=bios ;;
        --disk) disk=$2; shift ;;
        --boot-disk) boot=disk ;;
        --headless) display="-display none -serial stdio" ;;
        --memory) memory=$2; shift ;;
        --qmp) qmp=$2; shift ;;
        --size) size=$2; shift ;;
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        -*) echo "unknown option: $1" >&2; exit 2 ;;
        *) iso=$1 ;;
    esac
    shift
done

set -- -enable-kvm -machine q35 -cpu host -smp 4 -m "$memory" \
    -device "virtio-vga,xres=${size%x*},yres=${size#*x}" -device qemu-xhci -device usb-tablet \
    -nic user,model=virtio-net-pci $display
[ -z "$qmp" ] || set -- "$@" -qmp "unix:$qmp,server=on,wait=off"

if [ "$firmware" = uefi ]; then
    code=
    for candidate in /usr/share/edk2/ovmf/OVMF_CODE.fd /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd; do
        [ -f "$candidate" ] && { code=$candidate; break; }
    done
    [ -n "$code" ] || { echo "OVMF not found; install edk2-ovmf (Fedora) or ovmf (Debian), or use --bios" >&2; exit 1; }
    vars_template=$(dirname "$code")/$(basename "$code" | sed 's/CODE/VARS/')
    # UEFI variables persist per disk so an installed system keeps its boot entry.
    vars=${disk:+$disk.efivars}
    # Without a disk, a fresh copy per run (mktemp's empty file would not boot).
    vars=${vars:-$(mktemp -d)/vars.fd}
    [ -s "$vars" ] || cp "$vars_template" "$vars"
    set -- "$@" -drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$vars"
fi

if [ -n "$disk" ]; then
    [ -f "$disk" ] || qemu-img create -f qcow2 "$disk" 32G
    set -- "$@" -drive "file=$disk,if=virtio,format=qcow2"
fi
if [ "$boot" = iso ]; then
    [ -f "$iso" ] || { echo "ISO not found: $iso (build it with scripts/build.sh)" >&2; exit 1; }
    set -- "$@" -drive "file=$iso,media=cdrom,readonly=on" -boot d
else
    [ -n "$disk" ] || { echo "--boot-disk needs --disk FILE" >&2; exit 2; }
fi

exec qemu-system-x86_64 "$@"
