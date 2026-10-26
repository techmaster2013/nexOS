# nexOS branding

Direction: a dark, restrained desktop with a purple accent and nexOS's own
logo and wallpapers, Zorin-like in workflow but recognisably nexOS. Use
translucency only where it helps (the shelf surface), keep text and icons
opaque, and avoid decorative gradients and animation.

## Assets and where they are used

| Asset | Source | Used by |
| --- | --- | --- |
| Logo mark | `config/includes.chroot/usr/share/nexos/branding/nexos.svg` (canonical) | everything below is derived from it |
| `nexos` icon | `config/includes.chroot/usr/share/icons/hicolor/scalable/apps/nexos.svg` | Settings > About (`LOGO=nexos` in os-release), nexOS Welcome |
| nexStore icon | `nexstore/io.nexOS.nexStore.svg` | nexStore launcher |
| Plymouth | `config/includes.chroot/usr/share/plymouth/themes/nexos/` | boot, shutdown, disk unlock |
| Installer banner | `config/includes.installer/usr/share/graphics/logo_debian*.png` | Debian Installer (GTK) |
| Wallpapers | `config/includes.chroot/usr/share/backgrounds/nexos/` | desktop (`default`/`dark`), lock screen, Settings picker |
| ASCII logo | `config/includes.chroot/usr/share/nexos/fastfetch/nexASCII.txt` | `fastfetch` |

Regenerate the derived icons, Plymouth PNGs and installer banner after
changing the logo:

```sh
python3 branding/render-assets.py
```

It needs ImageMagick (`magick`) and, for the banner, the Ubuntu font (found
in a previous build's `chroot/` or on the host).

## Naming

| Name | Meaning |
| --- | --- |
| nexOS | this desktop Linux distribution |
| nexGNOME / nexShell | the GNOME session label / the shell extension |
| nexStore | nexOS app store for nex web apps |
| nexBrowse | planned nexOS browser (a Linux port of Velune); Firefox ESR until then |
| nexConnect | planned device connectivity |
| nexPhone OS / PiPhone | phone OS / its prototype hardware |
| nexite | separate social/chat project, not the browser |
| Venture | search |
| myVenura | account/cloud concept (not implemented) |

`nexCloud` is deprecated. `Venure` has no defined meaning; do not use it.
User-visible text should say nexOS; Debian is named where it is factual
(base system, package sources, `/etc/debian_version`, GRUB's EFI directory).
