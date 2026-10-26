#!/bin/sh
# Build the nexOS live/install ISO.
#
#   scripts/build.sh                 clean rebuild, keeping the package cache
#   scripts/build.sh --purge-cache   also delete cache/ (slow: re-downloads
#                                    everything; only for a corrupt/stale cache)
#
# On a Debian Trixie host with live-build, run it as root to build natively.
# Anywhere else (e.g. Fedora) it builds inside a privileged Debian Trixie
# container using `sudo podman` (or podman directly when already root).
# Output: live-image-amd64.hybrid.iso and build.log in the repository root.
set -eu

repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
purge=false
for arg in "$@"; do
    case $arg in
        --purge-cache) purge=true ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

# Runs inside the build environment (container or native root), from repo root.
# Each step returns explicitly: set -e does not apply inside the && || list
# that captures the status below.
inner_build() {
    if [ "$purge" = true ]; then
        echo "nexOS build: purging cache/ as requested (--purge-cache)."
        lb clean --purge || return
    else
        # Removes chroot/, binary/ and stage files; cache/ is kept.
        lb clean --all || return
    fi
    # Regenerate live-build's derived configuration from auto/config.
    rm -f config/binary config/bootstrap config/chroot config/common config/source || return
    lb config || return
    lb build || return
}

if [ "$(id -u)" -eq 0 ] && command -v lb >/dev/null 2>&1; then
    cd "$repo_dir"
    # Keep a log next to the ISO without losing lb's exit status.
    status_file=$(mktemp)
    { (inner_build) && rc=0 || rc=$?; echo "$rc" > "$status_file"; } 2>&1 | tee build.log
    status=$(cat "$status_file"); rm -f "$status_file"
    exit "${status:-1}"
fi

if [ "$(id -u)" -eq 0 ]; then podman="podman"; else podman="sudo podman"; fi
image=localhost/nexos-builder:trixie
# Rebuild the builder image when its definition changes.
want=$(sha256sum "$repo_dir/scripts/builder.Containerfile" | cut -c1-16)
have=$($podman image inspect --format '{{ index .Labels "nexos.containerfile" }}' "$image" 2>/dev/null || true)
if [ "$want" != "$have" ]; then
    $podman build --label "nexos.containerfile=$want" -t "$image" \
        -f "$repo_dir/scripts/builder.Containerfile" "$repo_dir/scripts"
fi

set +e
$podman run --rm --privileged --security-opt label=disable \
    -v "$repo_dir:/work" -w /work -e "PURGE=$purge" "$image" \
    sh -c 'purge=$PURGE; exec sh scripts/build.sh $([ "$purge" = true ] && echo --purge-cache)'
status=$?
set -e

# The container runs as root. Hand back generated, user-editable files: staged
# includes, live-build's generated config and the outputs. chroot/, binary/ and
# cache/ stay root-owned because they hold a root filesystem.
owner="$(id -u):$(id -g)"
$podman run --rm --security-opt label=disable -v "$repo_dir:/work" -w /work "$image" \
    sh -c "chown -R $owner config; for f in build.log live-image-amd64.*; do [ ! -e \"\$f\" ] || chown $owner \"\$f\"; done"

if [ "$status" -eq 0 ]; then
    echo "nexOS build finished: $repo_dir/live-image-amd64.hybrid.iso"
else
    echo "nexOS build FAILED (exit $status); see $repo_dir/build.log" >&2
fi
exit "$status"
