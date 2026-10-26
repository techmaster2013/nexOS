import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

export default class NexShellExtension extends Extension {
    enable() {
        this._signals = [];
        this._buttons = new Map();
        this._settings = this.getSettings();
        this._shellSettings = new Gio.Settings({schema_id: 'org.gnome.shell'});
        this._appSystem = Shell.AppSystem.get_default();
        this._tracker = Shell.WindowTracker.get_default();
        // Leave date, notifications, accessibility and real Quick Settings intact.
        Main.panel.add_style_class_name('nex-panel');
        this._shelf = new St.BoxLayout({name: 'nex-shelf', reactive: true});
        this._launcher = new St.Button({
            style_class: 'nex-launcher', can_focus: true, accessible_name: 'nexOS applications',
            child: new St.Icon({icon_name: 'view-app-grid-symbolic', icon_size: 24}),
        });
        this._shelf.add_child(this._launcher);
        this._shelf.add_child(new St.Widget({style_class: 'nex-shelf-separator'}));
        this._apps = new St.BoxLayout({style_class: 'nex-apps', y_align: Clutter.ActorAlign.CENTER});
        this._scroll = new St.ScrollView({x_expand: true, y_align: Clutter.ActorAlign.CENTER,
            style_class: 'nex-shelf-scroll'});
        // EXTERNAL scrolls overflowing apps without drawing a scrollbar under the icons.
        this._scroll.set_policy(St.PolicyType.EXTERNAL, St.PolicyType.NEVER);
        this._scroll.set_child(this._apps);
        this._shelf.add_child(this._scroll);
        const overview = new St.Button({
            style_class: 'nex-app-button', can_focus: true, accessible_name: 'Workspaces and search',
            child: new St.Icon({icon_name: 'focus-windows-symbolic', icon_size: 22}),
        });
        overview.connect('clicked', () => Main.overview.toggle());
        this._shelf.add_child(overview);
        Main.layoutManager.addChrome(this._shelf, {affectsStruts: true, trackFullscreen: true});
        this._createMenu();
        this._connect(this._launcher, 'clicked', () => this._menu.toggle());
        this._connect(Main.layoutManager, 'monitors-changed', () => {
            this._menu.close();
            this._positionShelf();
        });
        this._connect(this._settings, 'changed', () => this._positionShelf());
        this._connect(this._shellSettings, 'changed::favorite-apps', () => this._refreshApps());
        this._connect(this._appSystem, 'app-state-changed', () => this._refreshApps());
        this._connect(this._appSystem, 'installed-changed', () => this._refreshApps());
        this._connect(global.display, 'notify::focus-window', () => this._updateIndicators());
        this._connect(Main.overview, 'showing', () => {
            this._menu.close();
            this._shelf.hide();
        });
        this._connect(Main.overview, 'hidden', () => this._shelf.show());
        Main.wm.addKeybinding('nex-em', this._settings, 0,
            Shell.ActionMode.NORMAL, () => {
                this._menu.open();
                this._shelfOptions.setSubmenuShown(true);
            });
        this._positionShelf();
        this._refreshApps();
        // GNOME opens the overview at login; nexOS starts on the desktop with the shelf.
        if (Main.layoutManager._startingUp)
            this._connect(Main.layoutManager, 'startup-complete', () => Main.overview.hide());
        else if (Main.overview.visible)
            this._shelf.hide();
    }

    _connect(object, signal, callback) {
        this._signals.push([object, object.connect(signal, callback)]);
    }

    _createMenu() {
        this._menu = new PopupMenu.PopupMenu(this._launcher, 0, St.Side.BOTTOM);
        this._menu.actor.add_style_class_name('nex-menu');
        Main.uiGroup.add_child(this._menu.actor);
        this._menu.actor.hide();
        this._menuManager = new PopupMenu.PopupMenuManager(this._launcher);
        this._menuManager.addMenu(this._menu);
        const heading = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false});
        heading.add_child(new St.Label({text: 'nexOS', style_class: 'nex-menu-title'}));
        this._menu.addMenuItem(heading);
        const searchRow = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false});
        this._search = new St.Entry({hint_text: 'Search applications…', can_focus: true, x_expand: true});
        searchRow.add_child(this._search);
        this._menu.addMenuItem(searchRow);
        const tabs = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false});
        for (const [label, favorites] of [['All applications', false], ['Favorites', true]]) {
            const button = new St.Button({label, can_focus: true, style_class: 'nex-menu-tab'});
            button.connect('clicked', () => {
                this._onlyFavorites = favorites;
                this._populateMenu();
            });
            tabs.add_child(button);
        }
        this._menu.addMenuItem(tabs);
        this._results = new PopupMenu.PopupMenuSection();
        this._menuScroll = new St.ScrollView({style_class: 'nex-menu-scroll', overlay_scrollbars: true});
        this._menuScroll.set_policy(St.PolicyType.NEVER, St.PolicyType.AUTOMATIC);
        this._menuScroll.set_child(this._results.actor);
        const resultsRow = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false});
        resultsRow.add_child(this._menuScroll);
        this._menu.addMenuItem(resultsRow);
        this._menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._menu.addAction('Files', () => this._appSystem.lookup_app('org.gnome.Nautilus.desktop')?.activate());
        this._menu.addAction('Settings', () => this._appSystem.lookup_app('org.gnome.Settings.desktop')?.activate());
        this._menu.addAction('Workspaces and search', () => Main.overview.show());
        this._shelfOptions = new PopupMenu.PopupSubMenuMenuItem('Shelf settings');
        this._menu.addMenuItem(this._shelfOptions);
        for (const [label, key, delta] of [
            ['Shorter shelf', 'shelf-height', -4], ['Taller shelf', 'shelf-height', 4],
            ['Narrower shelf', 'shelf-width', -5], ['Wider shelf', 'shelf-width', 5],
        ]) {
            this._shelfOptions.menu.addAction(label, () => {
                const limits = key === 'shelf-height' ? [44, 80] : [50, 100];
                this._settings.set_int(key, Math.max(limits[0], Math.min(limits[1],
                    this._settings.get_int(key) + delta)));
            });
        }
        this._shelfOptions.menu.addAction('Reset shelf', () => {
            for (const key of ['shelf-height', 'shelf-width', 'shelf-margin', 'shelf-radius', 'shelf-opacity'])
                this._settings.reset(key);
        });
        this._connect(this._search.clutter_text, 'text-changed', () => this._populateMenu());
        this._connect(this._search.clutter_text, 'activate', () => {
            if (this._matches[0]) {
                this._matches[0].activate();
                this._menu.close();
            }
        });
        this._connect(this._menu, 'open-state-changed', (_menu, open) => {
            if (open) {
                this._onlyFavorites = false;
                this._search.set_text('');
                this._populateMenu();
                this._search.grab_key_focus();
            }
        });
    }

    _populateMenu() {
        this._results.removeAll();
        const query = this._search.get_text().trim().toLocaleLowerCase();
        const favoriteIds = this._shellSettings.get_strv('favorite-apps');
        this._matches = this._appSystem.get_installed().filter(app => {
            const info = app.get_app_info();
            return info?.should_show() && (!this._onlyFavorites || favoriteIds.includes(app.get_id())) &&
                `${app.get_name()} ${info.get_description() ?? ''} ${info.get_keywords()?.join(' ') ?? ''}`
                    .toLocaleLowerCase().includes(query);
        }).sort((a, b) => a.get_name().localeCompare(b.get_name()));
        for (const app of this._matches) {
            const row = new PopupMenu.PopupBaseMenuItem();
            row.add_child(app.create_icon_texture(24));
            row.add_child(new St.Label({text: app.get_name(), y_align: Clutter.ActorAlign.CENTER}));
            row.connect('activate', () => {
                app.activate();
                this._menu.close();
            });
            this._results.addMenuItem(row);
        }
        if (!this._matches.length)
            this._results.addMenuItem(new PopupMenu.PopupMenuItem('No applications found', {reactive: false}));
        const monitor = Main.layoutManager.primaryMonitor;
        if (monitor) {
            this._menu.actor.style = `max-height: ${Math.max(200, monitor.height - 100)}px;`;
            this._menuScroll.style = `max-height: ${Math.max(80, Math.min(250, monitor.height - 440))}px;`;
        }
    }

    _positionShelf() {
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        const margin = this._settings.get_int('shelf-margin');
        const height = this._settings.get_int('shelf-height');
        const width = Math.max(1, Math.round((monitor.width - margin * 2) *
            this._settings.get_int('shelf-width') / 100));
        this._shelf.set_position(monitor.x + Math.round((monitor.width - width) / 2),
            monitor.y + monitor.height - height - margin);
        this._shelf.set_size(width, height);
        // Transparency belongs to the surface, never to the icons and text.
        this._shelf.set_style(`background-color: rgba(23, 23, 34, ${this._settings.get_double('shelf-opacity')});
            border-radius: ${this._settings.get_int('shelf-radius')}px;`);
    }

    _refreshApps() {
        this._apps.destroy_all_children();
        this._buttons.clear();
        const favorites = this._shellSettings.get_strv('favorite-apps')
            .map(id => this._appSystem.lookup_app(id)).filter(Boolean);
        const apps = [...new Set([...favorites, ...this._appSystem.get_running()])];
        for (const app of apps) {
            const content = new St.BoxLayout({vertical: true, style_class: 'nex-app-content',
                x_align: Clutter.ActorAlign.CENTER});
            content.add_child(app.create_icon_texture(32));
            const indicator = new St.Widget({style_class: 'nex-app-indicator', x_align: Clutter.ActorAlign.CENTER});
            content.add_child(indicator);
            const button = new St.Button({style_class: 'nex-app-button', can_focus: true,
                accessible_name: app.get_name(), child: content});
            button.connect('clicked', () => {
                this._menu.close();
                const windows = app.get_windows().filter(window => !window.skip_taskbar);
                const focused = global.display.focus_window;
                if (windows.length === 1 && windows[0] === focused)
                    windows[0].minimize();
                else if (windows.length) {
                    const index = windows.indexOf(focused);
                    Main.activateWindow(windows[(index + 1) % windows.length]);
                } else {
                    app.activate();
                }
            });
            this._apps.add_child(button);
            this._buttons.set(app, {button, indicator});
        }
        this._updateIndicators();
        if (this._menu.isOpen)
            this._populateMenu();
    }

    _updateIndicators() {
        const focused = global.display.focus_window;
        const active = focused ? this._tracker.get_window_app(focused) : null;
        for (const [app, {button, indicator}] of this._buttons) {
            indicator.opacity = app.get_state() === Shell.AppState.RUNNING ? 255 : 0;
            if (app === active)
                button.add_style_pseudo_class('checked');
            else
                button.remove_style_pseudo_class('checked');
        }
    }

    disable() {
        Main.wm.removeKeybinding('nex-em');
        for (const [object, id] of this._signals ?? [])
            object.disconnect(id);
        this._signals = [];
        this._menu?.destroy();
        if (this._shelf) {
            Main.layoutManager.removeChrome(this._shelf);
            this._shelf.destroy();
        }
        Main.panel.remove_style_class_name('nex-panel');
        this._buttons?.clear();
        this._menu = this._menuManager = this._shelf = this._apps = this._scroll = null;
        this._launcher = this._search = this._results = this._shelfOptions = this._menuScroll = null;
        this._settings = this._shellSettings = this._appSystem = this._tracker = null;
        this._matches = [];
    }
}
