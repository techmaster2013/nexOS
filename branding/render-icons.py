#!/usr/bin/env python3
"""Generate the nexGlass icon theme (usr/share/icons/nexGlass).

nexGlass covers the apps nexOS ships, folders and common file types; everything
else (symbolic icons, devices, status) is inherited from Adwaita. The look is
glass kept in check: a tinted tile in the nexShell palette (ink #181623,
violet #8b7bff -> blue #5f9bff) that is ~93% opaque, a soft curved sheen on the
top half, a light rim and a faint glow at the bottom edge. Glyphs stay opaque
white so icons read at 16px and on any wallpaper.

Outputs are committed SVGs; the build only runs gtk-update-icon-cache.
Run from anywhere: python3 branding/render-icons.py [--preview PNG]
(--preview renders a contact sheet over the nexOS dark wallpaper; it needs
python3-gi with Rsvg 2.0 and pycairo.)
"""
import math
import re
import shutil
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
share = root / 'config/includes.chroot/usr/share'
theme = share / 'icons/nexGlass'
MARK = re.search(r'\bd="([^"]+)"', (share / 'nexos/branding/nexos.svg').read_text()).group(1)

# Tile gradients (top-left, bottom-right). The cool hues come straight from
# nexShell; the warm ones are pulled toward violet so they sit beside it.
INK = ('#3d3856', '#17151f')
VIOLET = ('#a48dff', '#6650e0')
NEX = ('#a48dff', '#4f94ff')  # the nex button
BLUE = ('#7fb0ff', '#4568e0')
INDIGO = ('#9aa2ff', '#4f4cd2')
SKY = ('#7fd2ff', '#3c86dc')
TEAL = ('#6fd8cf', '#2b88a8')
GREEN = ('#7fdfab', '#2b9277')
AMBER = ('#ffcb7a', '#e0823f')
CORAL = ('#ffa274', '#de4f86')
RED = ('#ff8c8c', '#cf4365')
ROSE = ('#ff96cf', '#a94fc8')
LILAC = ('#cfb2ff', '#8a5fe0')
SLATE = ('#a9adc6', '#565b7a')
GRAPHITE = ('#5e5978', '#27243a')
FOLDER = ('#a596ff', '#5b87f5')
FOLDER_BACK = ('#7b68f0', '#3f5bd0')

W = 'fill="#ffffff"'
FROST = 'fill="#ffffff" fill-opacity="0.24" stroke="#ffffff" stroke-opacity="0.7" stroke-width="2.5"'


def stroke(width=7, opacity=None):
    extra = f' stroke-opacity="{opacity}"' if opacity is not None else ''
    return (f'fill="none" stroke="#ffffff" stroke-width="{width}" '
            f'stroke-linecap="round" stroke-linejoin="round"{extra}')


def rrect(x, y, w, h, r):
    return (f'M{x + r} {y}h{w - 2 * r}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}'
            f'h-{w - 2 * r}a{r} {r} 0 0 1 -{r} -{r}v-{h - 2 * r}a{r} {r} 0 0 1 {r} -{r}z')


def glass(shape, colors, glyph, *, sheen_y, body_opacity=0.93):
    """Wrap glyph markup in a glass surface whose outline is the path `shape`."""
    top, bottom = colors
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="body" x1="0.2" y1="0" x2="0.8" y2="1">
      <stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>
    </linearGradient>
    <linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.34"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0.04"/>
    </linearGradient>
    <linearGradient id="rim" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.6"/>
      <stop offset="0.5" stop-color="#ffffff" stop-opacity="0.08"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0.26"/>
    </linearGradient>
    <radialGradient id="glow" cx="0.5" cy="1" r="0.55">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.2"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="clip"><path d="{shape}"/></clipPath>
    <filter id="shadow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2.5"/></filter>
    <filter id="lift" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="1.6"/></filter>
  </defs>
  <path d="{shape}" transform="translate(0 3)" fill="#0b0a12" fill-opacity="0.45" filter="url(#shadow)"/>
  <path d="{shape}" fill="url(#body)" fill-opacity="{body_opacity}"/>
  <g clip-path="url(#clip)">
    <path d="M0 0H128V{sheen_y}C96 {sheen_y - 10} 40 {sheen_y + 8} 0 {sheen_y - 4}Z" fill="url(#sheen)"/>
    <rect width="128" height="128" fill="url(#glow)"/>
  </g>
  <path d="{shape}" fill="none" stroke="url(#rim)" stroke-width="2"/>
  <g transform="translate(0 1.5)" opacity="0.3" filter="url(#lift)"><g fill="#0b0a12" stroke="#0b0a12">{glyph}</g></g>
  {glyph}
</svg>
'''


TILE = rrect(11, 9, 106, 106, 28)


def tile(colors, glyph):
    return glass(TILE, colors, glyph, sheen_y=54)


def mark(cx, cy, scale, fill='#ffffff'):
    # The mark spans roughly x 20..494, y 66..463 in its 512 box.
    tx, ty = cx - 257 * scale, cy - 264.5 * scale
    return (f'<path transform="translate({tx:.2f} {ty:.2f}) scale({scale})" fill="{fill}" '
            f'stroke="{fill}" stroke-width="10" stroke-linejoin="round" d="{MARK}"/>')


def gear(cx, cy, outer, inner, hole, teeth=8):
    points = []
    step = 2 * math.pi / teeth
    for i in range(teeth):
        a = i * step
        for da, r in ((-0.30, inner), (-0.17, outer), (0.17, outer), (0.30, inner)):
            points.append((cx + r * math.cos(a + da * step * 1.6), cy + r * math.sin(a + da * step * 1.6)))
    ring = 'M' + 'L'.join(f'{x:.2f} {y:.2f}' for x, y in points) + 'Z'
    return (f'<path fill-rule="evenodd" {W} d="{ring}M{cx + hole} {cy}a{hole} {hole} 0 1 0 -{2 * hole} 0'
            f'a{hole} {hole} 0 1 0 {2 * hole} 0Z"/>')


def keyboard(x, y, w, h, key_fill):
    keys = []
    for row, count in enumerate((7, 6)):
        pitch = (w - 12) / 7
        offset = x + 6 + (pitch / 2 if count == 6 else 0)
        for i in range(count):
            keys.append(f'<rect x="{offset + i * pitch + 1:.1f}" y="{y + 7 + row * 10}" width="{pitch - 2:.1f}" '
                        f'height="7" rx="2" fill="{key_fill}"/>')
    keys.append(f'<rect x="{x + 20}" y="{y + 27}" width="{w - 40}" height="7" rx="2" fill="{key_fill}"/>')
    return f'<path {W} d="{rrect(x, y, w, h, 7)}"/>' + ''.join(keys)


# --- apps -----------------------------------------------------------------------------

GLOBE = (f'<circle cx="64" cy="62" r="27" {stroke(6)}/><ellipse cx="64" cy="62" rx="11" ry="27" {stroke(5)}/>'
         f'<path {stroke(5)} d="M37 62H91"/><path {stroke(4, 0.75)} d="M41 49H87M41 75H87"/>')
FOLDER_GLYPH = (f'<path {FROST} d="M38 46a5 5 0 0 1 5-5h12l6 6h24a5 5 0 0 1 5 5v28H38z"/>'
                f'<path {W} d="M35 56h58v22a7 7 0 0 1-7 7H42a7 7 0 0 1-7-7z"/>')
MOUNTAIN = '<path fill="#ffffff" d="M43 81 58 63l9 10 8-8 11 16z"/><circle cx="77" cy="51" r="5" fill="#ffffff"/>'
PAGE = 'M45 35h26l15 15v37a6 6 0 0 1-6 6H45a6 6 0 0 1-6-6V41a6 6 0 0 1 6-6z'
CALC_KEYS = ''.join(f'<path {FROST} d="{rrect(x, y, 23, 23, 6)}"/>' for x, y in ((38, 36), (67, 36), (38, 65)))

APPS = {
    'nexos': tile(INK, mark(64, 62, 0.125)),
    'start-here': tile(NEX, mark(64, 62, 0.125)),
    'io.nexOS.nexStore': tile(VIOLET,
        f'<path {stroke(6)} d="M52 46v-4a12 12 0 0 1 24 0v4"/>'
        f'<path {W} d="M37 46h54l-4.6 37.5a8 8 0 0 1-8 7H49.6a8 8 0 0 1-8-7z"/>' + mark(64, 69, 0.05, '#6650e0')),
    'firefox-esr': tile(CORAL, GLOBE),
    'org.gnome.Nautilus': tile(BLUE, FOLDER_GLYPH),
    'org.gnome.Terminal': tile(INK,
        f'<path {stroke(7)} d="M41 47l15 14-15 14"/>'
        '<path fill="none" stroke="#a48dff" stroke-width="7" stroke-linecap="round" d="M63 77h24"/>'),
    'org.gnome.TextEditor': tile(SKY,
        f'<path {stroke(6)} d="M40 41h48M40 53h48M40 65h48M40 81h22"/><path {stroke(5)} d="M72 74v15"/>'),
    'org.gnome.Loupe': tile(TEAL, f'<path {FROST} d="{rrect(36, 38, 56, 48, 8)}"/>' + MOUNTAIN),
    'org.gnome.Papers': tile(RED,
        f'<path {W} d="{PAGE}"/><path fill="#ffffff" fill-opacity="0.55" d="M71 35v10a5 5 0 0 0 5 5h10z"/>'
        '<path fill="none" stroke="#cf4365" stroke-width="4.5" stroke-linecap="round" d="M48 62h29M48 71h29M48 80h18"/>'),
    'org.gnome.Showtime': tile(ROSE,
        f'<circle cx="64" cy="62" r="28" {FROST}/>'
        f'<path {W} stroke="#ffffff" stroke-width="5" stroke-linejoin="round" d="M57 49 80 62 57 75z"/>'),
    'org.gnome.FileRoller': tile(AMBER,
        f'<path {W} fill-opacity="0.7" d="{rrect(31, 38, 66, 13, 4)}"/>'
        f'<path {W} d="M36 55h56v24a7 7 0 0 1-7 7H43a7 7 0 0 1-7-7z"/>'
        '<path fill="none" stroke="#e0823f" stroke-width="5" stroke-dasharray="4 3" d="M64 55v24"/>'),
    'org.gnome.Calculator': tile(GRAPHITE, CALC_KEYS +
        f'<path {stroke(4.5)} d="M49.5 41.5v12M43.5 47.5h12M72.5 47.5h12M45 71l9 9M54 71l-9 9"/>'
        '<defs><linearGradient id="eq" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#a48dff"/><stop offset="1" stop-color="#5f9bff"/></linearGradient></defs>'
        f'<path fill="url(#eq)" d="{rrect(67, 65, 23, 23, 6)}"/><path {stroke(4.5)} d="M72.5 73h12M72.5 80h12"/>'),
    'org.gnome.DiskUtility': tile(SLATE,
        '<circle cx="64" cy="62" r="27" fill="#ffffff"/>'
        '<circle cx="64" cy="62" r="17" fill="none" stroke="#565b7a" stroke-opacity="0.3" stroke-width="2"/>'
        '<circle cx="64" cy="62" r="6.5" fill="#565b7a"/>'
        '<path fill="none" stroke="#565b7a" stroke-width="5" stroke-linecap="round" d="M71 70 82 81"/>'),
    'org.gnome.SystemMonitor': tile(GREEN,
        f'<path {FROST} d="{rrect(34, 38, 60, 48, 8)}"/>'
        f'<path {stroke(6)} d="M39 64h11l6-14 10 27 7-19 5 6h11"/>'),
    'org.gnome.Software': tile(INDIGO,
        ''.join(f'<path {W} d="{rrect(x, y, 23, 23, 6)}"/>' for x, y in ((38, 36), (67, 36), (38, 65))) +
        f'<path {FROST} d="{rrect(67, 65, 23, 23, 6)}"/><path {stroke(4.5)} d="M78.5 70v12M73.5 77.5l5 5 5-5"/>'),
    'org.gnome.Settings': tile(SLATE, gear(64, 62, 29, 22, 9)),
    'org.gnome.Yelp': tile(LILAC,
        f'<circle cx="64" cy="62" r="28" {FROST}/>'
        f'<path {stroke(7)} d="M54 54a10 10 0 1 1 14.5 9c-3.2 1.6-4.5 3.5-4.5 6.5v1.5"/>'
        '<circle cx="64" cy="82" r="4.5" fill="#ffffff"/>'),
    'preferences-system-network': tile(SKY,
        f'<path {stroke(5, 0.7)} d="M64 43 44 79H84Z"/>' +
        ''.join(f'<circle cx="{x}" cy="{y}" r="9" fill="#ffffff"/>' for x, y in ((64, 43), (44, 79), (84, 79)))),
    'org.freedesktop.MalcontentControl': tile(GREEN,
        f'<path {W} d="M64 35l25 9v17c0 15.5-10.5 27-25 32-14.5-5-25-16.5-25-32V44z"/>'
        '<path fill="none" stroke="#2b9277" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" d="M53 63l8 8 14-15"/>'),
    'ibus-setup': tile(SLATE, keyboard(31, 43, 66, 40, '#565b7a')),
    'input-keyboard': tile(SLATE, keyboard(31, 43, 66, 40, '#565b7a')),
}

# --- places ----------------------------------------------------------------------------
# A violet back plate with a tab, and a lighter glass front that lets it show through.

FOLDER_FRONT = rrect(9, 40, 110, 76, 12)
FOLDER_BACK_PATH = 'M21 18h24a8 8 0 0 1 6 2.8l6 6.2h50a10 10 0 0 1 10 10v53H11V28a10 10 0 0 1 10-10z'


def folder(emblem=''):
    top, bottom = FOLDER_BACK
    back = (f'<defs><linearGradient id="back" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
            f'<stop offset="1" stop-color="{bottom}"/></linearGradient></defs>'
            f'<path fill="url(#back)" d="{FOLDER_BACK_PATH}"/>'
            '<path fill="#ffffff" fill-opacity="0.5" d="M20 31h88v9H20z"/>')
    svg = glass(FOLDER_FRONT, FOLDER, emblem and f'<g transform="translate(0 16)">{emblem}</g>',
                sheen_y=72, body_opacity=0.9)
    # The back plate sits under the front's shadow.
    return svg.replace('  <path d="' + FOLDER_FRONT + '" transform', '  ' + back + '\n  <path d="' + FOLDER_FRONT + '" transform', 1)


def small(glyph, scale=0.72):
    """Shrink a 128-tile glyph (centred at 64,62) for a folder front."""
    return f'<g transform="translate(64 62) scale({scale}) translate(-64 -62)">{glyph}</g>'


DOC_LINES = f'<path {stroke(7)} d="M44 48h40M44 62h40M44 76h24"/>'
ARROW_DOWN = f'<path {stroke(8)} d="M64 40v40M47 64l17 17 17-17"/>'
NOTE = (f'<path {stroke(6)} d="M58 78V43l24-6v34"/>'
        '<circle cx="51" cy="79" r="8" fill="#ffffff"/><circle cx="75" cy="72" r="8" fill="#ffffff"/>')
PLAY = '<path fill="#ffffff" stroke="#ffffff" stroke-width="5" stroke-linejoin="round" d="M55 45 82 62 55 79z"/>'
HOUSE = f'<path {W} d="M64 37 89 59h-7v22a4 4 0 0 1-4 4H70V70H58v15H50a4 4 0 0 1-4-4V59h-7z"/>'
MONITOR = (f'<path {stroke(6)} d="{rrect(39, 41, 50, 33, 5)}"/><path {stroke(6)} d="M54 84h20M64 75v9"/>')
SHARE = (f'<path {stroke(5)} d="M48 62 79 46M48 62l31 16"/>' +
         ''.join(f'<circle cx="{x}" cy="{y}" r="8" fill="#ffffff"/>' for x, y in ((48, 62), (79, 46), (79, 78))))
TEMPLATE = f'<path {stroke(5)} stroke-dasharray="7 6" d="{rrect(42, 38, 44, 50, 6)}"/>'
BOOKMARK = f'<path {W} d="M48 38h32v48L64 74 48 86z"/>'
CLOUD = f'<path {W} d="M50 82a14 14 0 0 1-1.5-27.9A18 18 0 0 1 83 52a15 15 0 0 1-2 30z"/>'

PLACES = {
    'folder': folder(),
    'inode-directory': folder(),
    'folder-drag-accept': folder(small(ARROW_DOWN)),
    'folder-documents': folder(small(DOC_LINES)),
    'folder-download': folder(small(ARROW_DOWN)),
    'folder-music': folder(small(NOTE)),
    'folder-pictures': folder(small(MOUNTAIN, 0.8)),
    'folder-videos': folder(small(PLAY)),
    'folder-templates': folder(small(TEMPLATE)),
    'folder-publicshare': folder(small(SHARE)),
    'folder-remote': folder(small(CLOUD)),
    'user-home': folder(small(HOUSE)),
    'user-desktop': folder(small(MONITOR)),
    'user-bookmarks': folder(small(BOOKMARK)),
}

# Trash: a frosted bin with a lid; "full" shows paper above the rim.
BIN = 'M30 36h68l-6.5 70a9 9 0 0 1-9 8H45.5a9 9 0 0 1-9-8z'
LID = rrect(24, 22, 80, 12, 6)
RIBS = f'<path {stroke(4, 0.55)} d="M50 48l2 52M64 48v52M78 48l-2 52"/>'
# Paper seen through the frosted bin, behind the ribs.
PAPER = ('<path fill="#ffffff" fill-opacity="0.85" d="M42 104c-4-10 2-22 14-22 8-6 20-4 24 4 10 0 14 10 10 18z"/>'
         '<path fill="#ffffff" fill-opacity="0.6" d="M44 80l10-18 18 6-4 16z"/>')


def trash(full):
    svg = glass(BIN, SLATE, (PAPER if full else '') + RIBS, sheen_y=64, body_opacity=0.88)
    lid = f'<path fill="#e9e8f2" d="{LID}"/><path fill="#ffffff" d="{rrect(54, 15, 20, 9, 4)}"/>'
    return svg.replace('</svg>', f'  {lid}\n</svg>')


PLACES['user-trash'] = trash(False)
PLACES['user-trash-full'] = trash(True)

# --- mimetypes ----------------------------------------------------------------------
# A glass page with a folded corner, tinted by kind of file.

SHEET = 'M34 10h44l28 28v68a10 10 0 0 1-10 10H34a10 10 0 0 1-10-10V20a10 10 0 0 1 10-10z'
FOLD = '<path fill="#ffffff" fill-opacity="0.55" d="M78 10v20a8 8 0 0 0 8 8h20z"/>'


def sheet(colors, glyph=''):
    body = FOLD + (f'<g transform="translate(64 76) scale(0.8) translate(-64 -62)">{glyph}</g>' if glyph else '')
    return glass(SHEET, colors, body, sheen_y=52)


def grid(color):
    return (f'<path {W} d="{rrect(40, 40, 48, 44, 6)}"/>'
            f'<path fill="none" stroke="{color}" stroke-width="3.5" d="M40 55h48M40 69h48M56 40v44M72 40v44"/>')


CODE = f'<path {stroke(7)} d="M52 46 38 62l14 16M76 46l14 16-14 16"/>'
GEAR_SMALL = gear(64, 62, 26, 19, 8)
FONT_A = f'<path {stroke(8)} d="M42 86 64 38l22 48M50 70h28"/>'
SLIDES = (f'<path {W} d="{rrect(36, 40, 56, 38, 6)}"/>'
          '<path fill="none" stroke="#de4f86" stroke-width="5" stroke-linecap="round" d="M48 70V60M60 70V52M72 70V57M84 70V48"/>'
          f'<path {stroke(5)} d="M64 78v8M54 88h20"/>')
BOX = (f'<path {W} fill-opacity="0.7" d="{rrect(33, 40, 62, 12, 4)}"/>'
       f'<path {W} d="M38 55h52v22a7 7 0 0 1-7 7H45a7 7 0 0 1-7-7z"/>'
       '<path fill="none" stroke="#e0823f" stroke-width="5" stroke-dasharray="4 3" d="M64 55v22"/>')

MIMETYPES = {
    'text-x-generic': sheet(SLATE, DOC_LINES),
    'text-x-preview': sheet(SLATE, DOC_LINES),
    'text-x-script': sheet(INK, f'<path {stroke(7)} d="M41 47l15 14-15 14"/>'
                       '<path fill="none" stroke="#a48dff" stroke-width="7" stroke-linecap="round" d="M63 77h24"/>'),
    'text-html': sheet(SKY, CODE),
    'application-x-generic': sheet(SLATE),
    'application-x-executable': sheet(GRAPHITE, GEAR_SMALL),
    'application-x-sharedlib': sheet(GRAPHITE, GEAR_SMALL),
    'application-pdf': sheet(RED, DOC_LINES),
    'image-x-generic': sheet(TEAL, MOUNTAIN),
    'audio-x-generic': sheet(ROSE, NOTE),
    'video-x-generic': sheet(CORAL, PLAY),
    'package-x-generic': sheet(AMBER, BOX),
    'font-x-generic': sheet(LILAC, FONT_A),
    'x-office-document': sheet(BLUE, DOC_LINES),
    'x-office-spreadsheet': sheet(GREEN, grid('#2b9277')),
    'x-office-presentation': sheet(CORAL, SLIDES),
}

INDEX = '''[Icon Theme]
Name=nexGlass
Comment=nexOS icons: frosted glass tiles in the nexOS palette
Inherits=Adwaita,AdwaitaLegacy,hicolor
Example=folder

Directories=scalable/apps,scalable/places,scalable/mimetypes

[scalable/apps]
Context=Applications
Size=128
MinSize=8
MaxSize=512
Type=Scalable

[scalable/places]
Context=Places
Size=128
MinSize=8
MaxSize=512
Type=Scalable

[scalable/mimetypes]
Context=MimeTypes
Size=128
MinSize=8
MaxSize=512
Type=Scalable
'''


def write():
    shutil.rmtree(theme, ignore_errors=True)
    for context, icons in (('apps', APPS), ('places', PLACES), ('mimetypes', MIMETYPES)):
        directory = theme / 'scalable' / context
        directory.mkdir(parents=True)
        for name, svg in icons.items():
            (directory / f'{name}.svg').write_text(svg)
    (theme / 'index.theme').write_text(INDEX)
    print(f'wrote {len(APPS) + len(PLACES) + len(MIMETYPES)} icons to {theme.relative_to(root)}')


def preview(path):
    """Contact sheet of every icon at 64 and 24 px over the dark wallpaper."""
    import cairo
    import gi
    gi.require_version('Rsvg', '2.0')
    from gi.repository import Rsvg

    def draw(ctx, svg, x, y, size):
        viewport = Rsvg.Rectangle()
        viewport.x, viewport.y, viewport.width, viewport.height = x, y, size, size
        Rsvg.Handle.new_from_data(svg.encode()).render_document(ctx, viewport)

    icons = [*APPS.values(), *PLACES.values(), *MIMETYPES.values()]
    columns, cell = 11, 104
    rows = math.ceil(len(icons) / columns)
    width, height = columns * cell + 40, rows * cell + 140
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    ctx = cairo.Context(surface)
    wallpaper = (share / 'backgrounds/nexos/dark.svg').read_text()
    handle = Rsvg.Handle.new_from_data(wallpaper.encode())
    viewport = Rsvg.Rectangle()
    viewport.x, viewport.y, viewport.width, viewport.height = 0, 0, width, height
    handle.render_document(ctx, viewport)
    for i, svg in enumerate(icons):
        draw(ctx, svg, 20 + (i % columns) * cell + 20, 20 + (i // columns) * cell, 64)
    # A taskbar strip at real size, on the nexShell surface colour.
    ctx.set_source_rgba(0x18 / 255, 0x16 / 255, 0x23 / 255, 0.96)
    ctx.rectangle(0, height - 64, width, 64)
    ctx.fill()
    for i, svg in enumerate(list(APPS.values())[:18] + list(PLACES.values())[:4]):
        draw(ctx, svg, 24 + i * 44, height - 46, 28)
    surface.write_to_png(str(path))
    print(f'wrote preview {path}')


if __name__ == '__main__':
    write()
    if len(sys.argv) == 3 and sys.argv[1] == '--preview':
        preview(Path(sys.argv[2]))
