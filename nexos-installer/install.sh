#!/bin/sh
# Install nexOS Installer under PREFIX (default /usr). It only belongs in the
# live image; nexos-install-backend removes these files from installed systems.
set -eu

src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PREFIX="${PREFIX:-/usr}"

install -d "$PREFIX/lib/nexos-installer" "$PREFIX/bin" "$PREFIX/share/applications" \
    "$PREFIX/share/icons/hicolor/scalable/apps"
install -m 0755 "$src/nexos-installer.py" "$PREFIX/lib/nexos-installer/nexos-installer.py"
install -m 0755 "$src/nexos-install-backend" "$PREFIX/lib/nexos-installer/nexos-install-backend"
install -m 0644 "$src/io.nexOS.Installer.desktop" "$PREFIX/share/applications/io.nexOS.Installer.desktop"
install -m 0644 "$src/io.nexOS.Installer.svg" "$PREFIX/share/icons/hicolor/scalable/apps/io.nexOS.Installer.svg"
cat > "$PREFIX/bin/nexos-installer" <<'LAUNCHER'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/nexos-installer/nexos-installer.py "$@"
LAUNCHER
chmod 0755 "$PREFIX/bin/nexos-installer"
echo "nexOS Installer installed to $PREFIX."
