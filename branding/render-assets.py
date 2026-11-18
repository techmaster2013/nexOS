#!/usr/bin/env python3
"""Regenerate derived nexOS branding assets.

Sources: the logo mark (config/includes.chroot/usr/share/nexos/branding/nexos.svg)
and the nexHTML look: boot surface radial-gradient(#222735 -> #080a0f), faint
purple/blue/pink glows, a tight white "nexOS" wordmark, a white -> #8fb8ff ->
#b98cff loader bar, glass cards (#161922c9, #ffffff20 border) and the #91b9ff
accent.

Outputs are committed so builds need no image tools:
  icons (nexos, nexStore), Plymouth images, installed GRUB theme images,
  ISO boot menu splash images, Debian Installer banner, and the nexOS
  desktop-base theme/vendor logos that replace Debian's.
Needs python3-gi with Rsvg 2.0 + pycairo, ImageMagick (`magick`) and the
Ubuntu font (a previous build's chroot/ or the host) for the wordmark.
Run from anywhere: python3 branding/render-assets.py
"""
import base64
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import cairo
import gi

gi.require_version('Rsvg', '2.0')
from gi.repository import Rsvg  # noqa: E402

root = Path(__file__).resolve().parents[1]
share = root / 'config/includes.chroot/usr/share'
logo = share / 'nexos/branding/nexos.svg'
MARK = re.search(r'\bd="([^"]+)"', logo.read_text()).group(1)
magick = shutil.which('magick') or shutil.which('convert')

ACCENT = '#91b9ff'
MUTED = '#aeb2bd'


def font(name):
    for base in (root / 'chroot/usr/share/fonts/truetype/ubuntu', Path('/usr/share/fonts/truetype/ubuntu')):
        if (base / name).is_file():
            return base / name
    raise SystemExit(f'Ubuntu font {name} not found (build once, or install fonts-ubuntu)')


def render_svg(svg, path, width, height):
    """Render SVG text to a PNG of exactly width x height."""
    handle = Rsvg.Handle.new_from_data(svg.encode())
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    ctx = cairo.Context(surface)
    viewport = Rsvg.Rectangle()
    viewport.x, viewport.y, viewport.width, viewport.height = 0, 0, width, height
    handle.render_document(ctx, viewport)
    path.parent.mkdir(parents=True, exist_ok=True)
    surface.write_to_png(str(path))


def png_data_uri(path):
    return 'data:image/png;base64,' + base64.b64encode(path.read_bytes()).decode()


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


# --- icons ----------------------------------------------------------------------

TILE = '''<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>
    </linearGradient>
  </defs>
  <rect x="8" y="8" width="112" height="112" rx="26" fill="url(#bg)"/>
  <rect x="8.5" y="8.5" width="111" height="111" rx="25.5" fill="none" stroke="#ffffff" stroke-opacity="0.12"/>
  {body}
</svg>
'''
# The 512-unit mark sits in a 128 tile with ~20 units of padding.
TILE_MARK = f'<path fill="#ffffff" transform="translate(22 20) scale(0.164)" d="{MARK}"/>'
NEXOS_ICON = TILE.format(top='#2a2540', bottom='#14131d', body=TILE_MARK)
(share / 'icons/hicolor/scalable/apps').mkdir(parents=True, exist_ok=True)
(share / 'icons/hicolor/scalable/apps/nexos.svg').write_text(NEXOS_ICON)

BAG = ('<path fill="#ffffff" d="M34 42h60l-5 54a8 8 0 0 1-8 7H47a8 8 0 0 1-8-7z"/>'
       '<path fill="none" stroke="#5b49c4" stroke-width="5" stroke-linecap="round" d="M52 52a12 12 0 0 0 24 0"/>'
       f'<path fill="#5b49c4" transform="translate(51 69) scale(0.05)" d="{MARK}"/>')
(root / 'nexstore/io.nexOS.nexStore.svg').write_text(TILE.format(top='#7b68e0', bottom='#4a3aa8', body=BAG))


def mark_svg(fill='#ffffff'):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">'
            f'<path fill="{fill}" d="{MARK}"/></svg>')


# --- nexHTML boot surface -----------------------------------------------------------

def boot_background(width, height, glow=0.55):
    """nexHTML #boot: radial #222735 -> #080a0f at 65% around (50%, 40%), with the
    desktop wallpaper's purple/blue/pink glows at reduced strength."""
    def far(cx, cy):
        return max(((cx - x) ** 2 + (cy - y) ** 2) ** 0.5 for x in (0, width) for y in (0, height))
    cx, cy = width * 0.5, height * 0.4
    blobs = [(0.15, 0.20, '#805cff', 0.33, 0.30), (0.85, 0.15, '#4aa8ff', 0.24, 0.28),
             (0.65, 0.90, '#d65cff', 0.17, 0.35)]
    defs, layers = [], []
    for i, (bx, by, color, alpha, radius) in enumerate(blobs):
        x, y = width * bx, height * by
        defs.append(f'<radialGradient id="g{i}" gradientUnits="userSpaceOnUse" cx="{x}" cy="{y}" r="{far(x, y) * radius}">'
                    f'<stop offset="0" stop-color="{color}" stop-opacity="{alpha * glow}"/>'
                    f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>')
        layers.append(f'<rect width="{width}" height="{height}" fill="url(#g{i})"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
            f'<defs><radialGradient id="base" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{far(cx, cy) * 0.65}">'
            f'<stop offset="0" stop-color="#222735"/><stop offset="1" stop-color="#080a0f"/></radialGradient>'
            + ''.join(defs) + '</defs>'
            f'<rect width="{width}" height="{height}" fill="url(#base)"/>' + ''.join(layers) + '</svg>')


def wordmark(path, pointsize, color='#ffffff'):
    """The nexHTML wordmark: bold, tight letter spacing, trimmed."""
    run(magick, '-background', 'none', '-fill', color, '-font', font('Ubuntu-B.ttf'),
        '-pointsize', pointsize, '-kerning', -pointsize * 0.05, 'label:nexOS', '-trim', '+repage',
        f'PNG32:{path}')  # GRUB's PNG loader only reads 8-bit RGB/RGBA


def loader_bar(path, width=180, height=4):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
           '<defs><linearGradient id="l"><stop offset="0" stop-color="#ffffff"/>'
           '<stop offset="0.5" stop-color="#8fb8ff"/><stop offset="1" stop-color="#b98cff"/></linearGradient></defs>'
           f'<rect width="{width}" height="{height}" rx="{height / 2}" fill="url(#l)"/></svg>')
    render_svg(svg, path, width, height)


def nine_slice(directory, prefix, radius, fill, fill_alpha, stroke, stroke_alpha):
    """GRUB pixmap style: prefix_{nw,n,ne,w,c,e,sw,s,se}.png for a rounded box."""
    size = radius * 2 + 2
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}">'
           f'<rect x="0.5" y="0.5" width="{size - 1}" height="{size - 1}" rx="{radius - 0.5}" '
           f'fill="{fill}" fill-opacity="{fill_alpha}" stroke="{stroke}" stroke-opacity="{stroke_alpha}"/></svg>')
    with tempfile.TemporaryDirectory() as tmp:
        full = Path(tmp) / 'full.png'
        render_svg(svg, full, size, size)
        r = radius
        boxes = {'nw': (0, 0, r, r), 'n': (r, 0, 2, r), 'ne': (r + 2, 0, r, r),
                 'w': (0, r, r, 2), 'c': (r, r, 2, 2), 'e': (r + 2, r, r, 2),
                 'sw': (0, r + 2, r, r), 's': (r, r + 2, 2, r), 'se': (r + 2, r + 2, r, r)}
        for name, (x, y, w, h) in boxes.items():
            run(magick, full, '-crop', f'{w}x{h}+{x}+{y}', '+repage', f'PNG32:{directory / f"{prefix}_{name}.png"}')


# Plymouth
plymouth = share / 'plymouth/themes/nexos'
render_svg(boot_background(1920, 1080), plymouth / 'background.png', 1920, 1080)
wordmark(plymouth / 'wordmark.png', 72)
loader_bar(plymouth / 'loader.png')
for stale in ('dot.png', 'logo.png'):
    (plymouth / stale).unlink(missing_ok=True)
PLYMOUTH_FIELD = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="340" height="46">'
    '<rect x="0.75" y="0.75" width="338.5" height="44.5" rx="12" fill="#161922" fill-opacity="0.85" '
    'stroke="#91b9ff" stroke-opacity="0.55" stroke-width="1.5"/></svg>')
PLYMOUTH_BULLET = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><circle cx="5" cy="5" r="5" fill="#ffffff"/></svg>'
PLYMOUTH_CARET = '<svg xmlns="http://www.w3.org/2000/svg" width="2" height="20"><rect width="2" height="20" fill="#91b9ff"/></svg>'
# Disk-unlock prompt: a glass field that is visible before the first key, round
# bullets and a caret.
render_svg(PLYMOUTH_FIELD, plymouth / 'field.png', 340, 46)
render_svg(PLYMOUTH_BULLET, plymouth / 'bullet.png', 10, 10)
render_svg(PLYMOUTH_CARET, plymouth / 'caret.png', 2, 20)

# Installed GRUB theme (fonts are generated from the image's Ubuntu font at build time)
grub = root / 'config/includes.chroot/boot/grub/themes/nexos'
grub.mkdir(parents=True, exist_ok=True)
render_svg(boot_background(1920, 1080), grub / 'background.png', 1920, 1080)
wordmark(grub / 'wordmark.png', 64)
nine_slice(grub, 'menu', 22, '#161922', 0.79, '#ffffff', 0.125)
nine_slice(grub, 'select', 10, ACCENT, 0.17, ACCENT, 0.40)

# ISO boot menus: ISOLINUX (BIOS, 640x480 incl. wordmark) and GRUB's splash.png
# (live-build only uses it to decide that a theme exists; the theme has its own art).
bootloaders = root / 'config/bootloaders'
with tempfile.TemporaryDirectory() as tmp:
    bg = Path(tmp) / 'bg.png'
    small = Path(tmp) / 'wordmark.png'
    render_svg(boot_background(640, 480), bg, 640, 480)
    wordmark(small, 36)
    run(magick, bg, small, '-gravity', 'north', '-geometry', '+0+70', '-composite',
        bootloaders / 'syslinux_common/splash.png')
render_svg(boot_background(800, 600), bootloaders / 'grub-pc/splash.png', 800, 600)

# Debian Installer GTK banner, 800x75
graphics = root / 'config/includes.installer/usr/share/graphics'
graphics.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    bg, mark_png, word = Path(tmp) / 'bg.png', Path(tmp) / 'mark.png', Path(tmp) / 'word.png'
    render_svg(boot_background(800, 75, glow=0.9), bg, 800, 75)
    render_svg(mark_svg(), mark_png, 40, 40)
    wordmark(word, 30)
    run(magick, bg, mark_png, '-geometry', '+24+17', '-composite', word, '-geometry', '+76+21', '-composite',
        '-font', font('Ubuntu-R.ttf'), '-fill', MUTED, '-pointsize', 17, '-annotate', '+176+45', 'Installer',
        graphics / 'logo_debian.png')
    shutil.copyfile(graphics / 'logo_debian.png', graphics / 'logo_debian_dark.png')

# --- desktop-base replacement: theme, vendor logos and emblems --------------------
# Registered over Debian's with update-alternatives by 0150-nexos-desktop-base.

desktop_base = share / 'desktop-base'
theme = desktop_base / 'nexos-theme'
for part in ('wallpaper', 'lockscreen'):
    images = theme / part / 'contents/images'
    images.mkdir(parents=True, exist_ok=True)
    sizes = ['1280x800', '1280x1024', '1920x1080', '1920x1200', '2520x1080', '1080x2160']
    for size in sizes:
        link = images / f'{size}.svg'
        link.unlink(missing_ok=True)
        link.symlink_to('/usr/share/backgrounds/nexos/dark.svg')
    entries = ''.join(f'      <size width="{s.split("x")[0]}" height="{s.split("x")[1]}">'
                      f'/usr/share/desktop-base/nexos-theme/{part}/contents/images/{s}.svg</size>\n' for s in sizes)
    (theme / part / 'gnome-background.xml').write_text(
        '<background>\n  <static>\n    <duration>8640000.0</duration>\n    <file>\n'
        + entries + '    </file>\n  </static>\n</background>\n')
(theme / 'login').mkdir(exist_ok=True)
for name in ('background.svg', 'background-nologo.svg'):
    link = theme / 'login' / name
    link.unlink(missing_ok=True)
    link.symlink_to('/usr/share/backgrounds/nexos/dark.svg')
(theme / 'grub').mkdir(exist_ok=True)
for name, (w, h) in {'grub-16x9.png': (1920, 1080), 'grub-4x3.png': (1024, 768)}.items():
    render_svg(boot_background(w, h), theme / 'grub' / name, w, h)
(theme / 'grub/grub_background.sh').write_text(
    'WALLPAPER=/usr/share/images/desktop-base/desktop-grub.png\nCOLOR_NORMAL=light-gray/black\nCOLOR_HIGHLIGHT=white/black\n')

logos = desktop_base / 'nexos-logos'
logos.mkdir(parents=True, exist_ok=True)
(logos / 'logo.svg').write_text(NEXOS_ICON)
with tempfile.TemporaryDirectory() as tmp:
    word = Path(tmp) / 'word.png'
    wordmark(word, 120, color='#ffffff')
    text_svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="128" viewBox="0 0 400 128">'
                + NEXOS_ICON.split('>', 1)[1].rsplit('</svg>', 1)[0]
                + f'<image x="140" y="24" width="250" height="80" preserveAspectRatio="xMinYMid meet" href="{png_data_uri(word)}"/></svg>')
for name in ('logo-text.svg', 'logo-text-version.svg'):
    (logos / name).write_text(text_svg)
for size in (64, 128, 256):
    render_svg(NEXOS_ICON, logos / f'logo-{size}.png', size, size)
    for name in ('logo-text', 'logo-text-version'):
        render_svg(text_svg, logos / f'{name}-{size}.png', size * 400 // 128, size)

emblems = share / 'icons/nexos'
symbolic = mark_svg('#bebebe')
white = mark_svg('#ffffff')
for size in (64, 128, 256):
    d = emblems / f'{size}x{size}/emblems'
    d.mkdir(parents=True, exist_ok=True)
    render_svg(NEXOS_ICON, d / 'emblem-nexos.png', size, size)
    render_svg(symbolic, d / 'emblem-nexos-symbolic.png', size, size)
    render_svg(white, d / 'emblem-nexos-white.png', size, size)
d = emblems / 'scalable/emblems'
d.mkdir(parents=True, exist_ok=True)
(d / 'emblem-nexos.svg').write_text(NEXOS_ICON)
(d / 'emblem-nexos-symbolic.svg').write_text(symbolic)
(d / 'emblem-nexos-white.svg').write_text(white)

print('branding assets written')
