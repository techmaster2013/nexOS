# nexStore

nexStore installs and runs nex web apps: small, self-contained HTML apps that
open in their own window and keep working offline once installed. It is not a
system package manager. Debian packages and Flatpaks are handled by GNOME
Software.

## Catalog and package format

The catalog lives in [`techmaster2013/nexHTML`](https://github.com/techmaster2013/nexHTML)
under `store/`, shared with the nexHTML web OS:

- `store/catalog.json`: schema `nexpkg-catalog-v1`; each entry has `id`,
  `name`, `version`, `description`, `icon` (an emoji) and `package` (URL).
- `store/packages/<id>.nexpkg`: JSON with `"format": "nexpkg"`, `version`
  (format version, 1), `id`, `name`, `versionName`, `description`, `author`,
  `icon`, `entry` (URL of the HTML app) and `permissions`.
- `store/apps/<id>.html`: the apps.

nexStore reads these formats unchanged. Override the catalog for testing with
`NEXSTORE_CATALOG_URL` (HTTPS, or `file://` for a local catalog).

### Known catalog issues (in nexHTML, not fixed here)

- Every `package` URL points at `techmaster2013/nexOS/main/store/packages/`,
  and every `.nexpkg` `entry` at `techmaster2013.github.io/nexOS/store/apps/`.
  Neither exists (the nexOS repository is private and has no `store/`).
  nexStore falls back to `packages/<id>.nexpkg` and `apps/<id>.html` next to
  the catalog, so installs work, but the URLs should be corrected in nexHTML.
- `nexAlpine` describes "the real Alpine Linux VM in nexTerm", which exists
  only in the nexHTML web OS. On nexOS it is an information page; consider
  removing it from the shared catalog or adding a platform field.

## How it works

- `nexstore.py`: GTK 3 window hosting the local UI in `ui/` (WebKitGTK 4.1),
  plus `nexstore --app ID`, the runner for installed apps.
- `nexstore_core.py`: catalog validation, downloads, install/update/
  uninstall and launchers. No GTK, so it is unit-tested.
- The page and Python talk through a WebKit script message handler; all
  network and file work runs in worker threads, so the window never freezes.

Behaviour:

- Malformed catalog entries are skipped and counted; an invalid catalog shows
  an error with **Try again**. The last good catalog is cached, so the store
  still lists apps offline (with an "Offline" banner).
- Only HTTPS downloads are accepted (10 s timeout, size limits).
- Installing downloads the `.nexpkg` and the HTML app into
  `~/.local/share/nexstore/apps/<id>/` (`manifest.json`, `app.html`), writes
  `~/.local/share/applications/nexapp-<id>.desktop` and an icon tile from the
  emoji. Updates stage the new copy and swap it in, so a failed update keeps
  the old app.
- An update is offered when the catalog version is newer than the installed
  one, or when an app was installed by nexStore 1 (manifest only, no offline
  copy). Apps removed from the catalog keep working and are labelled.
- Each app gets its own WebKit storage (`~/.local/share/nexstore/webdata/<id>/`),
  removed on uninstall. Links to other sites open in the default browser.
- `permissions` in packages are stored but not enforced; current apps request
  none. Enforcing them needs a design before any app asks for capabilities.

## Develop and test

```sh
python3 nexstore/nexstore.py                      # run from the source tree
python3 -m unittest discover -s nexstore/tests    # core tests, no network/GTK
sudo nexstore/install.sh                          # install to /usr
```

Runtime dependencies (in the nexOS package list): `python3`, `python3-gi`,
`gir1.2-gtk-3.0`, `gir1.2-webkit2-4.1`, `fonts-noto-color-emoji`.
`auto/build` stages nexStore into the image with
`PREFIX=config/includes.chroot/usr`; do not edit the staged copies.
