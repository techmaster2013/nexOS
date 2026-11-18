#!/bin/sh
# Static checks for the nexOS tree; run before committing or building.
#   scripts/check.sh [GSETTINGS_SCHEMA_DIR]
# The schema directory defaults to the last build's chroot (the real Trixie
# GNOME 48 schemas) when readable, otherwise the host's. Never edits anything
# and never touches the host desktop settings.
set -eu
repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo"
failures=0
ok() { printf '  ok  %s\n' "$*"; }
bad() { printf 'FAIL  %s\n' "$*" >&2; failures=$((failures + 1)); }
have() { command -v "$1" >/dev/null 2>&1; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM

# --- shell scripts: syntax and executable bits -------------------------------
scripts="auto/build auto/clean auto/config scripts/*.sh nexstore/install.sh nexos-welcome/install.sh
    nexos-installer/install.sh
    config/hooks/live/[0-9]*-nexos-*.hook.chroot config/hooks/live/[0-9]*-nexos-*.hook.binary
    config/includes.chroot/etc/initramfs-tools/hooks/*
    config/includes.chroot/usr/lib/nexos/nexos-apt-sources
    config/includes.chroot/usr/lib/live/config/0031-nexos-live-password
    config/includes.chroot_before_packages/usr/src/broadcom-sta-*/nexos-linux72-compat"
for script in $scripts; do
    [ -f "$script" ] || continue
    sh -n "$script" || bad "shell syntax: $script"
    [ -x "$script" ] || bad "not executable: $script"
    # Git, not the working tree, decides what a fresh clone gets.
    mode=$(git ls-files -s -- "$script" | cut -c1-6)
    [ -z "$mode" ] || [ "$mode" = 100755 ] || bad "git mode $mode (want 100755): $script"
done
ok "shell syntax and executable modes"

# --- JSON / XML ---------------------------------------------------------------
for json in $(git ls-files '*.json' '*.jsonc'); do
    python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$json" 2>/dev/null || bad "invalid JSON: $json"
done
for xml in $(git ls-files '*.xml' '*.svg'); do
    [ ! -L "$xml" ] || continue  # symlinks are checked below
    python3 -c 'import sys, xml.dom.minidom as m; m.parse(sys.argv[1])' "$xml" 2>/dev/null || bad "invalid XML: $xml"
done
ok "JSON and XML parse"

# --- desktop entries ------------------------------------------------------------
if have desktop-file-validate; then
    for entry in $(git ls-files '*.desktop'); do
        desktop-file-validate --no-hints "$entry" >"$tmp/dfv" 2>&1 || { cat "$tmp/dfv" >&2; bad "desktop entry: $entry"; }
    done
    ok "desktop entries validate"
else
    echo "skip  desktop-file-validate not installed"
fi

# --- Python ------------------------------------------------------------------------
for py in nexstore/nexstore.py nexstore/nexstore_core.py nexstore/nexstore_sources.py nexos-welcome/nexos-welcome.py \
          nexos-installer/nexos-installer.py nexos-installer/nexos-install-backend \
          branding/render-assets.py branding/render-icons.py scripts/check-dconf-defaults.py; do
    python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$py" || bad "python syntax: $py"
done
python3 -m unittest discover -s nexstore/tests >"$tmp/unit" 2>&1 || { cat "$tmp/unit" >&2; bad "nexStore unit tests"; }
ok "Python syntax and nexStore unit tests"

# --- referenced files exist --------------------------------------------------------
inc=config/includes.chroot
for uri in $(sed -n "s|.*'file://\(/[^']*\)'.*|\1|p" $inc/etc/dconf/db/local.d/*); do
    [ -f "$inc$uri" ] || bad "dconf references missing $uri"
done
for path in $(sed -n 's|.*<filename\(-dark\)\{0,1\}>\(.*\)</filename.*|\2|p' $inc/usr/share/gnome-background-properties/*.xml); do
    [ -f "$inc$path" ] || bad "wallpaper list references missing $path"
done
logo=$(sed -n 's|.*"source": "\(/[^"]*\)".*|\1|p' $inc/etc/xdg/fastfetch/config.jsonc)
[ -f "$inc$logo" ] || bad "fastfetch logo missing: $logo"
for image in $(sed -n 's|.*Image("\([^"]*\)").*|\1|p' $inc/usr/share/plymouth/themes/nexos/nexos.script); do
    [ -f "$inc/usr/share/plymouth/themes/nexos/$image" ] || bad "Plymouth image missing: $image"
done
for icon in nexos; do
    [ -f "$inc/usr/share/icons/hicolor/scalable/apps/$icon.svg" ] || bad "icon missing: $icon"
done
[ -f nexstore/io.nexOS.nexStore.svg ] || bad "nexStore icon missing"
icon_theme=$(sed -n "s/^icon-theme='\(.*\)'$/\1/p" $inc/etc/dconf/db/local.d/*)
case $icon_theme in
    Adwaita) ;;
    *) [ -f "$inc/usr/share/icons/$icon_theme/index.theme" ] || bad "dconf icon theme missing: $icon_theme" ;;
esac
# Absolute symlinks shipped in the image must point at files the image ships.
for link in $(find "$inc" -type l); do
    target=$(readlink "$link")
    case $target in /*) [ -e "$inc$target" ] || bad "dangling image symlink $link -> $target" ;; esac
done
# GRUB's PNG loader reads only 8-bit RGB (colour type 2) and RGBA (6).
for png in "$inc"/boot/grub/themes/nexos/*.png; do
    type=$(python3 -c 'import sys; d=open(sys.argv[1],"rb").read(26); print(d[24], d[25])' "$png")
    case $type in "8 2"|"8 6") ;; *) bad "GRUB cannot load $png (bit depth/colour type $type)" ;; esac
done
for file in theme.txt background.png wordmark.png menu_c.png select_c.png; do
    [ -f "$inc/boot/grub/themes/nexos/$file" ] || bad "GRUB theme file missing: $file"
done
ok "referenced files exist"

# --- stale names in shipped files (docs may describe history) -----------------------
if git grep -nIiE 'nextest|nexcloud|nexite' -- . ':!*.md' ':!scripts/check.sh' >"$tmp/names"; then
    cat "$tmp/names" >&2; bad "stale project names"
else
    ok "no stale project names"
fi

# --- GNOME: extension and dconf defaults against target schemas ----------------------
extension=$inc/usr/share/gnome-shell/extensions/nexshell@nexos
host_schemas=false
if [ -n "${1:-}" ]; then
    schemas=$1
elif [ -r chroot/usr/share/glib-2.0/schemas/org.gnome.shell.gschema.xml ]; then
    schemas=chroot/usr/share/glib-2.0/schemas
else
    schemas=/usr/share/glib-2.0/schemas
    host_schemas=true
    echo "note  using host schemas; pass Trixie's schema directory for an exact check"
fi
mkdir "$tmp/schemas"
cp "$schemas"/*.xml "$tmp/schemas/"
# The host distribution's vendor overrides say nothing about nexOS.
if [ "$host_schemas" = false ]; then
    for override in "$schemas"/*.gschema.override; do
        [ ! -f "$override" ] || cp "$override" "$tmp/schemas/"
    done
fi
cp "$extension"/schemas/*.xml "$tmp/schemas/"
glib-compile-schemas --strict "$tmp/schemas" 2>"$tmp/gcs" || { cat "$tmp/gcs" >&2; bad "GSettings schemas"; }
if have gjs; then
    for module in "$extension"/*.js; do
        gjs -c 'const [ok, data] = imports.gi.GLib.file_get_contents(ARGV[0]); Reflect.parse(new TextDecoder().decode(data), {target: "module"});' \
            "$module" || bad "nexShell JavaScript syntax: $module"
    done
fi
if have dbus-run-session && have dconf; then
    dbus-run-session -- python3 scripts/check-dconf-defaults.py "$tmp/schemas" || bad "dconf defaults"
fi
ok "GNOME extension and defaults ($schemas)"

git diff --check || bad "whitespace errors"

if [ "$failures" -gt 0 ]; then
    echo "$failures check(s) failed." >&2
    exit 1
fi
echo "All nexOS checks passed."
