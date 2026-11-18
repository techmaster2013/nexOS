#!/bin/sh
# Install nexStore under PREFIX (default /usr). auto/build stages it into the
# live image with PREFIX=config/includes.chroot/usr. Run from any directory.
set -eu

src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PREFIX="${PREFIX:-/usr}"
LIBDIR="$PREFIX/lib/nexstore"

install -d "$LIBDIR/ui" "$PREFIX/bin" "$PREFIX/share/applications" \
    "$PREFIX/share/icons/hicolor/scalable/apps"
install -m 0755 "$src/nexstore.py" "$LIBDIR/nexstore.py"
install -m 0644 "$src/nexstore_core.py" "$LIBDIR/nexstore_core.py"
install -m 0644 "$src/nexstore_sources.py" "$LIBDIR/nexstore_sources.py"
install -m 0644 "$src/catalog.json" "$LIBDIR/catalog.json"
for file in index.html style.css app.js; do
    install -m 0644 "$src/ui/$file" "$LIBDIR/ui/$file"
done
install -m 0644 "$src/io.nexOS.nexStore.desktop" "$PREFIX/share/applications/io.nexOS.nexStore.desktop"
install -m 0644 "$src/io.nexOS.nexStore.svg" "$PREFIX/share/icons/hicolor/scalable/apps/io.nexOS.nexStore.svg"

# The launcher always targets the final /usr location, even when staging.
cat > "$PREFIX/bin/nexstore" <<'LAUNCHER'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/nexstore/nexstore.py "$@"
LAUNCHER
chmod 0755 "$PREFIX/bin/nexstore"

echo "nexStore installed to $PREFIX."
