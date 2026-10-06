#!/bin/sh
set -eu

PREFIX="${PREFIX:-/usr}"
LIBDIR="$PREFIX/lib/nexstore"
BINDIR="$PREFIX/bin"
APPDIR="$PREFIX/share/applications"

install -d "$LIBDIR/ui" "$BINDIR" "$APPDIR"
install -m 0755 nexstore.py "$LIBDIR/nexstore.py"
install -m 0644 ui/index.html "$LIBDIR/ui/index.html"
install -m 0644 ui/style.css "$LIBDIR/ui/style.css"
install -m 0644 ui/app.js "$LIBDIR/ui/app.js"
install -m 0644 io.nexOS.nexStore.desktop "$APPDIR/io.nexOS.nexStore.desktop"

cat > "$BINDIR/nexstore" <<'EOF'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/nexstore/nexstore.py "$@"
EOF
chmod 0755 "$BINDIR/nexstore"

echo "nexStore installed."
