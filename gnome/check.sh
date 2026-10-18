#!/bin/sh
# Optional first argument: extracted Debian GNOME 48 /usr/share/glib-2.0/schemas.
set -eu
repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
schemas=${1:-/usr/share/glib-2.0/schemas}
cp "$schemas"/*.xml "$tmp/"
for override in "$schemas"/*.gschema.override; do
    [ ! -f "$override" ] || cp "$override" "$tmp/"
done
extension=$repo/config/includes.chroot/usr/share/gnome-shell/extensions/nexshell@nexos
cp "$extension"/schemas/*.xml "$tmp/"
glib-compile-schemas --strict "$tmp"
gjs -c 'const [ok, data] = imports.gi.GLib.file_get_contents(ARGV[0]); Reflect.parse(new TextDecoder().decode(data), {target: "module"}); print("Extension JavaScript syntax OK");' "$extension/extension.js"
dbus-run-session -- python3 "$repo/gnome/check-defaults.py" "$tmp"
for script in "$repo"/auto/* "$repo"/config/hooks/live/*.hook.chroot; do
    # Generated live-build hook links target Debian paths absent on Fedora.
    [ -f "$script" ] || continue
    sh -n "$script"
done
python3 -m json.tool "$extension/metadata.json" >/dev/null
git -C "$repo" diff --check
printf '%s\n' 'Shell syntax, metadata JSON and whitespace checks OK'
