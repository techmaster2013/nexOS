#!/bin/sh
# Install nexOS Welcome under PREFIX (default /usr); the autostart entry goes
# to SYSCONFDIR/xdg/autostart (default /etc, or ../etc next to a staged PREFIX).
set -eu

src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PREFIX="${PREFIX:-/usr}"
if [ "$PREFIX" = /usr ]; then default_sysconf=/etc; else default_sysconf="$PREFIX/../etc"; fi
SYSCONFDIR="${SYSCONFDIR:-$default_sysconf}"

install -d "$PREFIX/lib/nexos-welcome" "$PREFIX/bin" "$PREFIX/share/applications" "$SYSCONFDIR/xdg/autostart"
install -m 0755 "$src/nexos-welcome.py" "$PREFIX/lib/nexos-welcome/nexos-welcome.py"
install -m 0644 "$src/io.nexOS.Welcome.desktop" "$PREFIX/share/applications/io.nexOS.Welcome.desktop"
install -m 0644 "$src/io.nexOS.Welcome-autostart.desktop" "$SYSCONFDIR/xdg/autostart/io.nexOS.Welcome.desktop"
cat > "$PREFIX/bin/nexos-welcome" <<'LAUNCHER'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/nexos-welcome/nexos-welcome.py "$@"
LAUNCHER
chmod 0755 "$PREFIX/bin/nexos-welcome"
echo "nexOS Welcome installed to $PREFIX."
