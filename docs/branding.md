# nexOS branding

Direction: a dark, restrained desktop with a purple accent and nexOS's own
logo and wallpapers, Zorin-like in workflow but recognisably nexOS. Use
translucency only where it helps (the shelf surface), keep text and icons
opaque, and avoid decorative gradients and animation.

## Look

The boot path follows nexHTML's boot and lock screens: a radial
`#222735 -> #080a0f` surface with faint purple/blue/pink glows (from the nexHTML
wallpaper), a bold, tightly spaced white "nexOS" wordmark, a 180x4 loader bar
fading white -> `#8fb8ff` -> `#b98cff` that pulses like nexHTML's
`@keyframes load`, glass cards (`#161922` at ~79% with a `#ffffff20` border) and
the `#91b9ff` accent for selection.

## Assets and where they are used

| Asset | Source | Used by |
| --- | --- | --- |
| Logo mark | `config/includes.chroot/usr/share/nexos/branding/nexos.svg` (canonical) | everything below is derived from it |
| `nexos` icon | `config/includes.chroot/usr/share/icons/hicolor/scalable/apps/nexos.svg` | Settings > About (`LOGO=nexos`), nexOS Welcome |
| nexStore icon | `nexstore/io.nexOS.nexStore.svg` | nexStore launcher |
| Plymouth | `config/includes.chroot/usr/share/plymouth/themes/nexos/` | boot, shutdown, disk unlock |
| GRUB theme | `config/includes.chroot/boot/grub/themes/nexos/` | installed systems; also staged as the ISO's `live-theme` |
| ISO menus | `config/bootloaders/grub-pc/` (UEFI), `config/bootloaders/syslinux_common/` (BIOS) | live/install boot menu |
| Installer banner | `config/includes.installer/usr/share/graphics/logo_debian*.png` | Debian Installer (GTK) |
| desktop-base theme | `config/includes.chroot/usr/share/desktop-base/nexos-{theme,logos}/`, `usr/share/icons/nexos/` | replaces Debian's artwork via alternatives (see below) |
| Wallpapers | `config/includes.chroot/usr/share/backgrounds/nexos/` | desktop (`default`/`dark`), lock screen, Settings picker |
| ASCII logo | `config/includes.chroot/usr/share/nexos/fastfetch/nexASCII.txt` | `fastfetch` |

Regenerate the derived images after changing the logo or the look:

```sh
python3 branding/render-assets.py
```

It needs python3-gi with Rsvg and pycairo, ImageMagick (`magick`) and the
Ubuntu font (from a previous build's `chroot/` or the host). GRUB fonts are
generated during the build (`0700-nexos-grub-theme`,
`0700-nexos-boot-menu.hook.binary`).

## Debian branding: what nexOS replaces and what stays

Replaced, using Debian's own override mechanisms so package upgrades keep it:

- os-release, `/etc/issue`, motd (`0100-nexos-branding`, dpkg diversions).
- desktop-base (required by GNOME Settings, so it cannot be removed): the
  `desktop-theme` and `vendor-logos` alternatives point at nexOS artwork at
  priority 100 over Debian's 50, covering the GRUB background, login logo
  (GDM reads `vendor-logos/logo-text-version-64.png`), emblems and theme
  wallpapers; Debian's wallpaper entries are diverted out of Settings
  (`0150-nexos-desktop-base`).
- GRUB menu entries read "nexOS GNU/Linux" (`GRUB_DISTRIBUTOR`), with the
  nexOS theme; the ISO menus say "Try or install nexOS" / "Install nexOS".
- Plymouth, installer banner, ISO label, `.disk/info`, and the LVM volume
  group the guided installer creates (`nexos-vg`).
- Firefox ESR's "Debian packages" search engine is removed by policy.

Secure Boot note: Debian's signed GRUB refuses to load fonts from disk while
Secure Boot is enabled ("prohibited by secure boot policy"), so on those
machines the GRUB theme draws its text in GRUB's built-in Unifont; images,
layout and colours are unchanged. Without Secure Boot the Ubuntu fonts load.

Still visibly Debian, on purpose or because changing it needs forks:

- Debian Installer's dialog text ("Debian installer main menu", mirror
  questions): it is Debian's installer and the strings live in its translations.
- The kernel version string (`uname -v` says Debian), package names, apt
  sources and `/etc/debian_version`: these describe where the software comes
  from, and tools rely on them.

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
