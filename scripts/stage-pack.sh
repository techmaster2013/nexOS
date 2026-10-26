#!/bin/sh
# Stage Pack at the pinned commit (patches/pack/pack.conf) plus nexOS patches
# into PREFIX (default /usr): PREFIX/lib/pack/pack/ and PREFIX/bin/pack.
# Called by auto/build with PREFIX=config/includes.chroot/usr.
set -eu
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$repo_dir/patches/pack/pack.conf"
PREFIX="${PREFIX:-/usr}"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
git -c advice.detachedHead=false clone --quiet "$PACK_REPO" "$work/pack"
git -C "$work/pack" checkout --quiet "$PACK_COMMIT"
for patch in "$repo_dir"/patches/pack/*.patch; do
    [ -f "$patch" ] || continue
    git -C "$work/pack" apply --whitespace=nowarn "$patch"
done

rm -rf "$PREFIX/lib/pack"
install -d "$PREFIX/lib/pack/pack" "$PREFIX/bin" "$PREFIX/share/doc/pack"
install -m 0644 "$work"/pack/pack/*.py "$PREFIX/lib/pack/pack/"
install -m 0644 "$work/pack/LICENSE" "$PREFIX/share/doc/pack/copyright"
install -m 0644 "$work/pack/README.md" "$PREFIX/share/doc/pack/README.md"
printf '%s\n' "$PACK_COMMIT" > "$PREFIX/share/doc/pack/nexos-source-commit"
# A per-user `pack update` installs to ~/.local/bin, which precedes /usr/bin.
cat > "$PREFIX/bin/pack" <<'LAUNCHER'
#!/usr/bin/python3
import sys
sys.path.insert(0, "/usr/lib/pack")
from pack.cli import main
sys.exit(main())
LAUNCHER
chmod 0755 "$PREFIX/bin/pack"
echo "Pack ${PACK_COMMIT%"${PACK_COMMIT#????????????}"} staged to $PREFIX."
