#!/bin/sh
# After lb build: verify the generated live boot entries use the verified image.
set -eu
fail() { printf '%s\n' "nexOS live kernel verification failed: $*" >&2; exit 1; }
manifest=chroot/usr/share/nexos/build-kernel.txt
[ -s "$manifest" ] || fail 'missing kernel manifest.'
release=$(sed -n 's/^Kernel release: //p' "$manifest")
[ -n "$release" ] || fail 'missing kernel release.'
set -- binary/live/vmlinuz-*
[ "$#" -eq 1 ] && [ "$1" = "binary/live/vmlinuz-$release" ] || fail 'unexpected/multiple live kernels.'
cmp "chroot/boot/vmlinuz-$release" "$1" || fail 'live image differs from verified chroot image.'
for menu in binary/boot/grub/grub.cfg binary/isolinux/live.cfg; do
    [ -s "$menu" ] || fail "missing boot menu $menu."
    paths=$(awk '$1 == "linux" && $2 ~ /^\/live\// { print $2 }' "$menu")
    [ -n "$paths" ] || fail "no live kernel entries in $menu."
    for path in $paths; do
        cmp "binary/live/vmlinuz-$release" "binary$path" || fail "wrong live kernel in $menu: $path"
    done
    paths=$(awk '$1 == "initrd" && $2 ~ /^\/live\// { print $2 }' "$menu")
    [ -n "$paths" ] || fail "no live initramfs entries in $menu."
    for path in $paths; do
        cmp "chroot/boot/initrd.img-$release" "binary$path" || fail "wrong live initramfs in $menu: $path"
    done
done
printf '%s\n' "nexOS live boot menus and image verified: $release"
