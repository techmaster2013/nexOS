#!/usr/bin/env python3
"""Regenerate derived nexOS branding assets from the canonical logo.

Canonical source: config/includes.chroot/usr/share/nexos/branding/nexos.svg
Outputs (committed, so builds need no image tools):
  icons/hicolor/scalable/apps/nexos.svg and nexstore/io.nexOS.nexStore.svg
  plymouth theme PNGs and the Debian Installer banner (need ImageMagick
  `magick` with an SVG delegate; the banner also needs the Ubuntu font, found
  in a previous build's chroot/ or the host)
Run from anywhere: python3 branding/render-assets.py
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
chroot = root / 'config/includes.chroot/usr/share'
logo = chroot / 'nexos/branding/nexos.svg'
mark = re.search(r'\bd="([^"]+)"', logo.read_text()).group(1)
icons = chroot / 'icons/hicolor/scalable/apps'
icons.mkdir(parents=True, exist_ok=True)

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
MARK = f'<path fill="#ffffff" transform="translate(22 20) scale(0.164)" d="{mark}"/>'
(icons / 'nexos.svg').write_text(TILE.format(top='#2a2540', bottom='#14131d', body=MARK))

BAG = ('<path fill="#ffffff" d="M34 42h60l-5 54a8 8 0 0 1-8 7H47a8 8 0 0 1-8-7z"/>'
       '<path fill="none" stroke="#5b49c4" stroke-width="5" stroke-linecap="round" d="M52 52a12 12 0 0 0 24 0"/>'
       f'<path fill="#5b49c4" transform="translate(51 69) scale(0.05)" d="{mark}"/>')
(root / 'nexstore/io.nexOS.nexStore.svg').write_text(TILE.format(top='#7b68e0', bottom='#4a3aa8', body=BAG))

# Plymouth: white mark and one bar segment as PNG (script themes cannot load SVG).
theme = chroot / 'plymouth/themes/nexos'
magick = shutil.which('magick')
if magick:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'mark.svg'
        src.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" '
                       f'viewBox="0 0 512 512"><path fill="#ffffff" d="{mark}"/></svg>')
        subprocess.run([magick, '-background', 'none', '-density', '72', str(src),
                        '-resize', '160x160', str(theme / 'logo.png')], check=True)
    subprocess.run([magick, '-size', '8x8', 'xc:#ffffff', str(theme / 'dot.png')], check=True)

    # Debian Installer GTK banner: 800x75, shown above every installer page.
    fonts = [root / 'chroot/usr/share/fonts/truetype/ubuntu/Ubuntu-M.ttf',
             Path('/usr/share/fonts/truetype/ubuntu/Ubuntu-M.ttf')]
    font = next((f for f in fonts if f.is_file()), None)
    graphics = root / 'config/includes.installer/usr/share/graphics'
    if font:
        graphics.mkdir(parents=True, exist_ok=True)
        banner = graphics / 'logo_debian.png'
        subprocess.run([magick, '-size', '800x75', 'gradient:#211d33-#14131d', '-rotate', '-90',
                        '-resize', '800x75!',
                        '(', str(theme / 'logo.png'), '-resize', '44x44', ')',
                        '-geometry', '+24+15', '-composite',
                        '-font', str(font), '-fill', '#f2f0fa', '-pointsize', '30',
                        '-annotate', '+82+48', 'nexOS',
                        '-font', str(font), '-fill', '#a9a2c8', '-pointsize', '18',
                        '-annotate', '+178+47', 'Installer',
                        str(banner)], check=True)
        shutil.copyfile(banner, graphics / 'logo_debian_dark.png')
    else:
        print('Ubuntu font not found: installer banner left unchanged')
else:
    print('magick not found: Plymouth PNGs and installer banner left unchanged')
print('branding assets written')
