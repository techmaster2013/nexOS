# nexStore

nexStore is the nexOS app store: one storefront for desktop apps, games and nex
web apps. It shows Home (a featured banner and collections such as "Moving from
Windows"), Games, Apps by category, Web apps, search across everything, app
pages with screenshots, and a Library with installed apps and updates.

| Source | What | How it installs |
| --- | --- | --- |
| **Flathub** | most desktop apps and games (Chrome, Discord, Spotify, Steam, VS Code, Bottles...) | `flatpak install --system flathub ID`, the installation GNOME Software also uses. nexOS's Flatpak polkit rule lets administrators (group `sudo`) do this without a password. |
| **Debian** | system tools that belong in the OS (Timeshift, GParted, Tweaks, Synaptic, GNOME apps) | PackageKit: `pkcon install NAME`; GNOME Shell asks for the administrator password. |
| **nex web apps** | small HTML apps from the nexHTML catalog | downloaded into the user's home, run in their own window, work offline (below) |

GNOME Software stays for system and firmware updates; the Library links to it.

## Catalogs

**`catalog.json`** (shipped with nexOS, schema `nexstore-catalog-v1`) is the
curated list of Flathub and Debian apps:

- `categories`: `id`, `name`, `emoji`; `web` is the nex web app category.
- `featured`: app keys for the Home banner, e.g. `flatpak:com.spotify.Client`.
- `collections`: Home rows, either `apps` (a list of keys) or a `category`.
- `apps`: `source` (`flatpak` or `deb`), `ref` (Flatpak id or package name),
  `name`, `summary`, `category`, `emoji` (fallback icon) and, for `deb`, an
  optional `flathub` id whose icon and screenshots represent the package.

Icons, descriptions, screenshots, developer and license come from Flathub's API
(`https://flathub.org/api/v2/appstream/ID`), cached for a week in
`~/.cache/nexstore/flathub/`. Without the network the store still lists every
app with its emoji and summary. Adding an app is one line in `catalog.json`;
`tests/test_sources.py` checks that every entry, featured key and collection is
valid.

**The nexHTML catalog** lives in
[`techmaster2013/nexHTML`](https://github.com/techmaster2013/nexHTML) under
`store/`, shared with the nexHTML web OS:

- `store/catalog.json`: schema `nexpkg-catalog-v1`; each entry has `id`,
  `name`, `version`, `description`, `icon` (an emoji) and `package` (URL).
- `store/packages/<id>.nexpkg`: JSON with `"format": "nexpkg"`, `version`
  (format version, 1), `id`, `name`, `versionName`, `description`, `author`,
  `icon`, `entry` (URL of the HTML app) and `permissions`.
- `store/apps/<id>.html`: the apps.

Override it for testing with `NEXSTORE_CATALOG_URL` (HTTPS, or `file://`).

### Known nexHTML catalog issues (in nexHTML, not fixed here)

- Every `package` URL points at `techmaster2013/nexOS/main/store/packages/`,
  and every `.nexpkg` `entry` at `techmaster2013.github.io/nexOS/store/apps/`.
  Neither exists. nexStore falls back to `packages/<id>.nexpkg` and
  `apps/<id>.html` next to the catalog, so installs work, but the URLs should
  be corrected in nexHTML.
- `nexAlpine` describes "the real Alpine Linux VM in nexTerm", which exists
  only in the nexHTML web OS. On nexOS it is an information page.

## How it works

- `nexstore.py`: the GTK 3 window hosting the local UI in `ui/` (WebKitGTK
  4.1), merging the sources into one state; also `nexstore --app ID`, the
  runner for installed web apps.
- `nexstore_sources.py`: the curated catalog, Flathub metadata, and the
  Flatpak/Debian commands (`flatpak list/install/update/uninstall`,
  `dpkg-query`, `pkcon`). No GTK, unit-tested.
- `nexstore_core.py`: the nexHTML catalog and web app install/update/uninstall
  and launchers. No GTK, unit-tested.
- The page and Python talk through a WebKit script message handler; all
  network, file and package work runs in worker threads, so the window never
  freezes. Install progress (`NN%` from flatpak, `Percentage:` from pkcon) is
  shown on the button; progress updates patch the buttons in place.
- Catalog and Flathub text is inserted with `textContent` only; Flathub
  descriptions are reduced to paragraphs and list items, and only `https://`
  icons, screenshots and homepages are used. Links open in the default
  browser.
- Flatpak updates are found with `flatpak remote-ls --updates` after the store
  opens; the Library shows them with **Update all**.

Web apps, as before:

- Installing downloads the `.nexpkg` and the HTML app into
  `~/.local/share/nexstore/apps/<id>/` (`manifest.json`, `app.html`), writes
  `~/.local/share/applications/nexapp-<id>.desktop` and an icon tile from the
  emoji. Updates stage the new copy and swap it in, so a failed update keeps
  the old app. The last good catalog is cached for offline use.
- Each app gets its own WebKit storage (`~/.local/share/nexstore/webdata/<id>/`),
  removed on uninstall. `permissions` are stored but not enforced; current apps
  request none.

## Develop and test

```sh
python3 nexstore/nexstore.py                      # run from the source tree
NEXSTORE_DEBUG=1 python3 nexstore/nexstore.py     # page errors on stdout
python3 -m unittest discover -s nexstore/tests    # no network/GTK needed
sudo nexstore/install.sh                          # install to /usr
```

Runtime dependencies (in the nexOS package list): `python3`, `python3-gi`,
`gir1.2-gtk-3.0`, `gir1.2-webkit2-4.1`, `fonts-noto-color-emoji`, `flatpak`,
`packagekit-tools` (via GNOME Software's PackageKit backend). `auto/build`
stages nexStore into the image with `PREFIX=config/includes.chroot/usr`; do
not edit the staged copies.
