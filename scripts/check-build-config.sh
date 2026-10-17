#!/bin/sh
# Run after lb config and before lb build; read generated config, never edit it.
set -eu
config_dir=${1:-config}
fail() {
    printf '%s\n' "nexOS build configuration: $*" >&2
    printf '%s\n' 'Run lb clean --all, remove config/{bootstrap,chroot,binary,common,source}, then lb config.' >&2
    exit 1
}
for helper in auto/config auto/build auto/clean; do
    [ -x "$helper" ] || fail "$helper must be executable (restore Git executable modes)."
done
for file in common bootstrap chroot binary; do
    [ -f "$config_dir/$file" ] || fail "missing $config_dir/$file; run lb config."
    . "$(realpath "$config_dir/$file")"
done
[ "${LB_MODE:-}" = debian ] || fail 'expected Debian mode.'
[ "${LB_DISTRIBUTION:-}" = trixie ] || fail 'bootstrap suite must be trixie.'
[ "${LB_DISTRIBUTION_CHROOT:-}" = trixie ] || fail 'chroot suite must be trixie.'
[ "${LB_DISTRIBUTION_BINARY:-}" = trixie ] || fail 'binary suite must be trixie.'
[ "${LB_DEBIAN_INSTALLER_DISTRIBUTION:-}" = trixie ] || fail 'installer suite must be trixie.'
for component in main contrib non-free non-free-firmware; do
    case " ${LB_ARCHIVE_AREAS:-} " in
        *" $component "*) ;;
        *) fail "missing archive component $component." ;;
    esac
done
[ "${LB_SECURITY:-}" = true ] || fail 'security updates must remain enabled.'
[ "${LB_FIRMWARE_CHROOT:-}" = true ] || fail 'chroot firmware staging must remain enabled.'
[ "${LB_FIRMWARE_BINARY:-}" = true ] || fail 'installer firmware staging must remain enabled.'
printf '%s\n' 'nexOS repositories OK: trixie; main contrib non-free non-free-firmware; security and firmware enabled.'
