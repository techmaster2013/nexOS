# nexStore

nexStore is the HTML app store for nexOS.

It uses the same app catalog as nexHTML and keeps apps intentionally lightweight: each app is an HTML page opened inside a native Linux WebKit window.

Current catalog source:

- `techmaster2013/nexHTML/store/catalog.json`
- package metadata: `techmaster2013/nexHTML/store/packages/*.nexpkg`
- HTML apps: `techmaster2013/nexHTML/store/apps/*.html`

## runtime

nexStore itself is a small GTK/WebKit wrapper with an HTML/CSS/JS store interface.

Installed app metadata is stored under:

```text
~/.local/share/nexstore/apps/<app-id>/manifest.json
```

The package metadata points nexStore at the matching HTML app. nexStore then opens that app in its own native window.

## dependencies

Debian/nexOS packages:

```text
python3
python3-gi
gir1.2-gtk-3.0
gir1.2-webkit2-4.1
```

## test locally

From the `nexstore` directory:

```bash
python3 nexstore.py
```

## install into a system image

From the `nexstore` directory:

```bash
sudo ./install.sh
```

Then launch:

```bash
nexstore
```

The desktop launcher is installed as `io.nexOS.nexStore.desktop`.

## ZorinBook reconciliation

Installed HTML apps now have per-user desktop launchers, persistent installed
state, and an uninstall action. `nexstore --app ID` opens an installed app.
`auto/build` stages the canonical nexStore sources into the live includes; do not
edit those generated copies.
