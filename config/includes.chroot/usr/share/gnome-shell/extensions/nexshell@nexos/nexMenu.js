import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as AppFavorites from 'resource:///org/gnome/shell/ui/appFavorites.js';
import * as BoxPointer from 'resource:///org/gnome/shell/ui/boxpointer.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as DateUtils from 'resource:///org/gnome/shell/misc/dateUtils.js';
import * as SystemActions from 'resource:///org/gnome/shell/misc/systemActions.js';
import * as Util from 'resource:///org/gnome/shell/misc/util.js';

const COLUMNS = 6;
const PINNED_ROWS = 3;
const RECENT_LIMIT = 6;
const MENU_WIDTH = 640;
// GNOME Settings panels are hidden launchers; nexMenu search still finds them.
const SETTINGS_PANEL = /^gnome-.+-panel\.desktop$/;

// nexMenu: the nex button's menu. Search on top, pinned apps and recent files
// (or all apps, or search results) in the middle, account and power at the
// bottom. Built inside a regular PopupMenu so GNOME handles grabs, Escape,
// outside clicks and keyboard focus.
export class NexMenu {
    constructor(extension) {
        this._extension = extension;
        this._settings = extension.settings;
        this._appSystem = Shell.AppSystem.get_default();
        this._actions = SystemActions.getDefault();
        this._signals = [];
        this._results = [];

        const anchor = extension.taskbar.menuAnchor;
        this._menu = new PopupMenu.PopupMenu(anchor, 0.5, St.Side.BOTTOM);
        this._menu.actor.add_style_class_name('nex-menu');
        Main.uiGroup.add_child(this._menu.actor);
        this._menu.actor.hide();
        this._manager = new PopupMenu.PopupMenuManager(anchor);
        this._manager.addMenu(this._menu);

        const item = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false,
            style_class: 'nex-menu-item'});
        this._body = new St.BoxLayout({vertical: true, style_class: 'nex-menu-body', x_expand: true});
        item.add_child(this._body);
        this._menu.addMenuItem(item);

        this._search = new St.Entry({
            style_class: 'nex-menu-search', can_focus: true, x_expand: true,
            hint_text: 'Search apps, settings and files',
            primary_icon: new St.Icon({icon_name: 'system-search-symbolic', style_class: 'nex-menu-search-icon'}),
        });
        this._body.add_child(this._search);
        this._actionBar = new St.BoxLayout({style_class: 'nex-menu-action-bar', visible: false});
        this._body.add_child(this._actionBar);

        this._pages = new St.BoxLayout({vertical: true, style_class: 'nex-menu-pages', x_expand: true});
        this._home = this._createHome();
        this._allApps = this._createAllApps();
        this._searchPage = this._createSearchPage();
        for (const page of [this._home, this._allApps, this._searchPage])
            this._pages.add_child(page);
        this._body.add_child(this._pages);
        this._body.add_child(this._createFooter());

        this._connect(this._search.clutter_text, 'text-changed', () => this._onSearchChanged());
        this._connect(this._search.clutter_text, 'activate', () => {
            if (this._results[0]) {
                this._results[0]();
                this.close();
            }
        });
        this._connect(this._search.clutter_text, 'key-press-event', (_actor, event) => {
            const key = event.get_key_symbol();
            if (key !== Clutter.KEY_Down && key !== Clutter.KEY_Tab)
                return Clutter.EVENT_PROPAGATE;
            this._pages.navigate_focus(null, St.DirectionType.TAB_FORWARD, false);
            return Clutter.EVENT_STOP;
        });
        this._connect(this._menu, 'open-state-changed', (_menu, open) => {
            if (open)
                this._search.grab_key_focus();
            else
                this._hideActionBar();
        });
        this._connect(this._settings, 'changed::menu-pinned', () => this._populatePinned());
    }

    _connect(object, signal, callback) {
        this._signals.push([object, object.connect(signal, callback)]);
    }

    get isOpen() {
        return this._menu.isOpen;
    }

    toggle() {
        if (this._menu.isOpen)
            this.close();
        else
            this.open();
    }

    open({search = false} = {}) {
        if (this._menu.isOpen) {
            if (search)
                this._search.grab_key_focus();
            return;
        }
        const monitor = Main.layoutManager.primaryMonitor;
        const left = this._settings.get_string('taskbar-alignment') === 'left';
        this._menu._arrowAlignment = left ? 0 : 0.5;
        const width = Math.min(MENU_WIDTH, monitor.width - 24);
        const pagesHeight = Math.max(220, Math.min(460, monitor.height - this._extension.taskbar.height - 210));
        this._body.set_style(`width: ${width}px;`);
        this._pages.set_style(`height: ${pagesHeight}px;`);
        this._search.set_text('');
        this._showPage(this._home);
        this._populatePinned();
        this._populateRecent();
        this._showPower(false);
        this._menu.open(BoxPointer.PopupAnimation.FULL);
        this._search.grab_key_focus();
    }

    close() {
        this._menu.close(BoxPointer.PopupAnimation.FULL);
    }

    _launch(callback) {
        return () => {
            callback();
            this.close();
        };
    }

    _showPage(page) {
        for (const child of this._pages.get_children())
            child.visible = child === page;
        this._hideActionBar();
    }

    _header(title, buttonLabel, callback) {
        const row = new St.BoxLayout({style_class: 'nex-menu-header'});
        row.add_child(new St.Label({text: title, style_class: 'nex-menu-heading', x_expand: true,
            y_align: Clutter.ActorAlign.CENTER}));
        if (buttonLabel) {
            const button = new St.Button({label: buttonLabel, style_class: 'nex-menu-pill', can_focus: true});
            button.connect('clicked', callback);
            row.add_child(button);
        }
        return row;
    }

    _scroll(child, styleClass) {
        const scroll = new St.ScrollView({style_class: `nex-menu-scroll ${styleClass ?? ''}`,
            overlay_scrollbars: true, x_expand: true, y_expand: true});
        scroll.set_policy(St.PolicyType.NEVER, St.PolicyType.AUTOMATIC);
        scroll.set_child(child);
        return scroll;
    }

    _secondaryClick(button, callback) {
        button.button_mask = St.ButtonMask.ONE | St.ButtonMask.THREE;
        button.connect('clicked', (_button, mouse) => {
            if (mouse === Clutter.BUTTON_SECONDARY)
                callback();
        });
    }

    // --- home: pinned + recent ------------------------------------------------------

    _createHome() {
        const page = new St.BoxLayout({vertical: true, x_expand: true, y_expand: true});
        page.add_child(this._header('Pinned', 'All apps  ›', () => {
            this._populateAllApps();
            this._showPage(this._allApps);
        }));
        this._pinnedGrid = new St.BoxLayout({vertical: true, style_class: 'nex-pinned-grid'});
        this._pinnedScroll = this._scroll(this._pinnedGrid, 'nex-pinned-scroll');
        this._pinnedScroll.y_expand = false;
        page.add_child(this._pinnedScroll);
        page.add_child(this._header('Recent'));
        this._recentGrid = new St.BoxLayout({vertical: true, style_class: 'nex-recent-grid', y_expand: true});
        page.add_child(this._recentGrid);
        return page;
    }

    _pinnedApps() {
        return this._settings.get_strv('menu-pinned').map(id => this._appSystem.lookup_app(id)).filter(Boolean);
    }

    _populatePinned() {
        this._pinnedGrid.destroy_all_children();
        const apps = this._pinnedApps();
        let row = null;
        apps.forEach((app, index) => {
            if (index % COLUMNS === 0) {
                row = new St.BoxLayout({style_class: 'nex-pinned-row'});
                this._pinnedGrid.add_child(row);
            }
            row.add_child(this._tile(app));
        });
        if (!apps.length) {
            this._pinnedGrid.add_child(new St.Label({style_class: 'nex-menu-empty',
                text: 'Right-click an app in All apps to pin it here.'}));
        }
        // Three rows show; more pinned apps scroll.
        const rows = Math.min(PINNED_ROWS, Math.max(1, Math.ceil(apps.length / COLUMNS)));
        this._pinnedScroll.set_style(`height: ${rows * 86}px;`);
    }

    _tile(app) {
        const box = new St.BoxLayout({vertical: true, style_class: 'nex-tile-box', x_expand: true});
        box.add_child(app.create_icon_texture(32));
        const label = new St.Label({text: app.get_name(), style_class: 'nex-tile-label',
            x_align: Clutter.ActorAlign.CENTER});
        label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        box.add_child(label);
        const button = new St.Button({style_class: 'nex-tile', can_focus: true, child: box,
            accessible_name: app.get_name()});
        button.connect('clicked', (_button, mouse) => {
            if (mouse !== Clutter.BUTTON_SECONDARY)
                this._launch(() => app.activate())();
        });
        this._secondaryClick(button, () => this._showAppActions(app));
        return button;
    }

    _populateRecent() {
        this._recentGrid.destroy_all_children();
        const file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_data_dir(), 'recently-used.xbel']));
        file.load_contents_async(null, (source, result) => {
            let entries = [];
            try {
                const [, bytes] = source.load_contents_finish(result);
                entries = this._parseRecent(new TextDecoder().decode(bytes));
            } catch {
                // No history yet.
            }
            if (!this._recentGrid)
                return;
            this._recentGrid.destroy_all_children();
            if (!entries.length) {
                this._recentGrid.add_child(new St.Label({style_class: 'nex-menu-empty',
                    text: 'Files you open will show up here.'}));
                return;
            }
            let row = null;
            entries.forEach((entry, index) => {
                if (index % 2 === 0) {
                    row = new St.BoxLayout({style_class: 'nex-recent-row'});
                    this._recentGrid.add_child(row);
                }
                row.add_child(this._recentItem(entry));
            });
        });
    }

    _parseRecent(xml) {
        const entries = [];
        for (const match of xml.matchAll(/<bookmark\b([^>]*)>/g)) {
            const href = /\bhref="([^"]+)"/.exec(match[1])?.[1];
            const modified = /\bmodified="([^"]+)"/.exec(match[1])?.[1];
            if (!href?.startsWith('file://') || !modified)
                continue;
            const uri = href.replace(/&amp;/g, '&');
            entries.push({uri, modified});
        }
        entries.sort((a, b) => b.modified.localeCompare(a.modified));
        const seen = new Set();
        return entries.filter(entry => {
            if (seen.has(entry.uri) || seen.size >= RECENT_LIMIT)
                return false;
            const file = Gio.File.new_for_uri(entry.uri);
            if (!file.query_exists(null))
                return false;
            seen.add(entry.uri);
            entry.file = file;
            return true;
        });
    }

    _recentItem({uri, modified, file}) {
        const name = file.get_basename();
        const [type] = Gio.content_type_guess(name, null);
        const box = new St.BoxLayout({style_class: 'nex-recent-box'});
        box.add_child(new St.Icon({gicon: Gio.content_type_get_icon(type), icon_size: 28,
            y_align: Clutter.ActorAlign.CENTER}));
        const text = new St.BoxLayout({vertical: true, x_expand: true, y_align: Clutter.ActorAlign.CENTER});
        const title = new St.Label({text: name, style_class: 'nex-recent-name'});
        title.clutter_text.ellipsize = Pango.EllipsizeMode.MIDDLE;
        text.add_child(title);
        const date = GLib.DateTime.new_from_iso8601(modified, null);
        text.add_child(new St.Label({text: date ? DateUtils.formatTimeSpan(date.to_local()) : '',
            style_class: 'nex-recent-time'}));
        box.add_child(text);
        const button = new St.Button({style_class: 'nex-recent', can_focus: true, child: box, x_expand: true,
            accessible_name: name});
        // St.Button centres a child that does not expand.
        box.x_expand = true;
        button.connect('clicked', this._launch(() => {
            try {
                Gio.AppInfo.launch_default_for_uri(uri, global.create_app_launch_context(0, -1));
            } catch (error) {
                Main.notifyError(`Couldn't open ${name}`, error.message);
            }
        }));
        return button;
    }

    // --- all apps -------------------------------------------------------------------

    _createAllApps() {
        const page = new St.BoxLayout({vertical: true, x_expand: true, y_expand: true});
        page.add_child(this._header('All apps', '‹  Back', () => this._showPage(this._home)));
        this._allList = new St.BoxLayout({vertical: true, style_class: 'nex-app-list'});
        page.add_child(this._scroll(this._allList));
        return page;
    }

    _visibleApps() {
        return this._appSystem.get_installed()
            .filter(info => info.should_show())
            .map(info => this._appSystem.lookup_app(info.get_id()))
            .filter(Boolean)
            .sort((a, b) => a.get_name().localeCompare(b.get_name()));
    }

    _populateAllApps() {
        this._allList.destroy_all_children();
        let letter = null;
        for (const app of this._visibleApps()) {
            const initial = app.get_name().charAt(0).toLocaleUpperCase();
            const group = /\p{L}/u.test(initial) ? initial : '#';
            if (group !== letter) {
                letter = group;
                this._allList.add_child(new St.Label({text: group, style_class: 'nex-app-letter'}));
            }
            this._allList.add_child(this._appRow(app));
        }
    }

    _appRow(app, subtitle) {
        const box = new St.BoxLayout({style_class: 'nex-row-box'});
        box.add_child(app.create_icon_texture(24));
        const text = new St.BoxLayout({vertical: true, y_align: Clutter.ActorAlign.CENTER, x_expand: true});
        text.add_child(new St.Label({text: app.get_name(), style_class: 'nex-row-title'}));
        if (subtitle)
            text.add_child(new St.Label({text: subtitle, style_class: 'nex-row-subtitle'}));
        box.add_child(text);
        const button = new St.Button({style_class: 'nex-row', can_focus: true, child: box, x_expand: true,
            x_align: Clutter.ActorAlign.FILL, accessible_name: app.get_name()});
        // St.Button centres a child that does not expand.
        box.x_expand = true;
        button.connect('clicked', (_button, mouse) => {
            if (mouse !== Clutter.BUTTON_SECONDARY)
                this._launch(() => app.activate())();
        });
        this._secondaryClick(button, () => this._showAppActions(app));
        return button;
    }

    // Right-click actions appear in a bar under the search field rather than a
    // nested popup, which would fight nexMenu's own grab.
    _showAppActions(app) {
        this._actionBar.destroy_all_children();
        const label = new St.Label({text: app.get_name(), style_class: 'nex-action-title', x_expand: true,
            y_align: Clutter.ActorAlign.CENTER});
        label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        this._actionBar.add_child(label);
        const id = app.get_id();
        const pinned = this._settings.get_strv('menu-pinned');
        const favorites = AppFavorites.getAppFavorites();
        const actions = [];
        if (pinned.includes(id)) {
            actions.push(['Unpin from nexMenu', () => this._setPinned(pinned.filter(other => other !== id))]);
            if (pinned.indexOf(id) > 0)
                actions.push(['Move to front', () => this._setPinned([id, ...pinned.filter(other => other !== id)])]);
        } else {
            actions.push(['Pin to nexMenu', () => this._setPinned([...pinned, id])]);
        }
        if (favorites.isFavorite(id))
            actions.push(['Unpin from taskbar', () => favorites.removeFavorite(id)]);
        else
            actions.push(['Pin to taskbar', () => favorites.addFavorite(id)]);
        if (app.can_open_new_window())
            actions.push(['New window', this._launch(() => app.open_new_window(-1))]);
        for (const [text, callback] of actions) {
            const button = new St.Button({label: text, style_class: 'nex-menu-pill', can_focus: true});
            button.connect('clicked', () => {
                callback();
                this._hideActionBar();
            });
            this._actionBar.add_child(button);
        }
        const close = new St.Button({style_class: 'nex-menu-icon-button', can_focus: true,
            accessible_name: 'Close', child: new St.Icon({icon_name: 'window-close-symbolic', icon_size: 14})});
        close.connect('clicked', () => this._hideActionBar());
        this._actionBar.add_child(close);
        this._actionBar.show();
    }

    _hideActionBar() {
        this._actionBar.hide();
        this._actionBar.destroy_all_children();
    }

    _setPinned(ids) {
        this._settings.set_strv('menu-pinned', ids);
    }

    // --- search ---------------------------------------------------------------------

    _createSearchPage() {
        const page = new St.BoxLayout({vertical: true, x_expand: true, y_expand: true});
        this._searchList = new St.BoxLayout({vertical: true, style_class: 'nex-app-list'});
        page.add_child(this._scroll(this._searchList));
        return page;
    }

    _onSearchChanged() {
        const query = this._search.get_text().trim();
        this._results = [];
        if (!query) {
            this._showPage(this._home);
            return;
        }
        this._showPage(this._searchPage);
        this._searchList.destroy_all_children();
        const needle = query.toLocaleLowerCase();
        const matches = [];
        for (const info of this._appSystem.get_installed()) {
            const id = info.get_id();
            const panel = SETTINGS_PANEL.test(id);
            if (!info.should_show() && !panel)
                continue;
            const name = info.get_name().toLocaleLowerCase();
            const extra = [info.get_generic_name?.(), info.get_description(), ...info.get_keywords?.() ?? [],
                info.get_executable()].filter(Boolean).join(' ').toLocaleLowerCase();
            let score;
            if (name.startsWith(needle))
                score = 0;
            else if (name.split(/\s+/).some(word => word.startsWith(needle)))
                score = 1;
            else if (name.includes(needle))
                score = 2;
            else if (extra.includes(needle))
                score = 3;
            else
                continue;
            const app = this._appSystem.lookup_app(id);
            if (app)
                matches.push({app, score: score + (panel ? 0.5 : 0), panel});
        }
        matches.sort((a, b) => a.score - b.score || a.app.get_name().localeCompare(b.app.get_name()));
        if (matches.length)
            this._searchList.add_child(new St.Label({text: 'Best match', style_class: 'nex-app-letter'}));
        for (const {app, panel} of matches.slice(0, 12)) {
            this._searchList.add_child(this._appRow(app, panel ? 'Settings' : 'App'));
            this._results.push(() => app.activate());
        }
        const everything = new St.Button({style_class: 'nex-row nex-search-everything', can_focus: true,
            x_expand: true, x_align: Clutter.ActorAlign.FILL, label: `Search files, settings and more for “${query}”`});
        everything.child.set({x_expand: true, x_align: Clutter.ActorAlign.START});
        const searchEverything = () => {
            Main.overview.show();
            Main.overview.searchEntry?.set_text(query);
        };
        everything.connect('clicked', this._launch(searchEverything));
        this._searchList.add_child(everything);
        if (!matches.length)
            this._results.push(searchEverything);
    }

    // --- footer: account and power ------------------------------------------------------

    _createFooter() {
        const footer = new St.BoxLayout({style_class: 'nex-menu-footer'});
        this._footerMain = new St.BoxLayout({x_expand: true});
        const user = new St.BoxLayout({style_class: 'nex-user-box'});
        const avatarPath = `/var/lib/AccountsService/icons/${GLib.get_user_name()}`;
        const avatar = GLib.file_test(avatarPath, GLib.FileTest.EXISTS)
            ? new St.Icon({gicon: new Gio.FileIcon({file: Gio.File.new_for_path(avatarPath)}), icon_size: 28})
            : new St.Icon({icon_name: 'avatar-default-symbolic', icon_size: 20, style_class: 'nex-avatar-fallback'});
        user.add_child(avatar);
        const realName = GLib.get_real_name();
        user.add_child(new St.Label({text: realName && realName !== 'Unknown' ? realName : GLib.get_user_name(),
            y_align: Clutter.ActorAlign.CENTER}));
        const userButton = new St.Button({style_class: 'nex-menu-footer-button', can_focus: true, child: user,
            accessible_name: 'Account settings'});
        userButton.connect('clicked', this._launch(() => Util.spawn(['gnome-control-center', 'system', 'users'])));
        this._footerMain.add_child(userButton);
        this._footerMain.add_child(new St.Widget({x_expand: true}));
        for (const [icon, label, appId] of [
            ['folder-symbolic', 'Files', 'org.gnome.Nautilus.desktop'],
            ['preferences-system-symbolic', 'Settings', 'org.gnome.Settings.desktop'],
        ]) {
            const button = this._footerIcon(icon, label);
            button.connect('clicked', this._launch(() => this._appSystem.lookup_app(appId)?.activate()));
            this._footerMain.add_child(button);
        }
        const power = this._footerIcon('system-shutdown-symbolic', 'Power');
        power.connect('clicked', () => this._showPower(true));
        this._footerMain.add_child(power);
        footer.add_child(this._footerMain);

        this._powerRow = new St.BoxLayout({style_class: 'nex-power-row', x_expand: true, visible: false});
        for (const [icon, label, property, activate] of [
            ['system-lock-screen-symbolic', 'Lock', 'can_lock_screen', () => this._actions.activateLockScreen()],
            ['system-log-out-symbolic', 'Sign out', 'can_logout', () => this._actions.activateLogout()],
            ['weather-clear-night-symbolic', 'Sleep', 'can_suspend', () => this._actions.activateSuspend()],
            ['system-reboot-symbolic', 'Restart', 'can_restart', () => this._actions.activateRestart()],
            ['system-shutdown-symbolic', 'Shut down', 'can_power_off', () => this._actions.activatePowerOff()],
        ]) {
            const box = new St.BoxLayout({vertical: true, style_class: 'nex-power-box'});
            box.add_child(new St.Icon({icon_name: icon, icon_size: 18, x_align: Clutter.ActorAlign.CENTER}));
            box.add_child(new St.Label({text: label, x_align: Clutter.ActorAlign.CENTER}));
            const button = new St.Button({style_class: 'nex-power-button', can_focus: true, child: box,
                accessible_name: label, x_expand: true});
            this._actions.bind_property(property.replace(/_/g, '-'), button, 'visible',
                GObject.BindingFlags.SYNC_CREATE);
            button.connect('clicked', this._launch(activate));
            this._powerRow.add_child(button);
        }
        const back = this._footerIcon('go-previous-symbolic', 'Back');
        back.connect('clicked', () => this._showPower(false));
        this._powerRow.add_child(back);
        footer.add_child(this._powerRow);
        return footer;
    }

    _footerIcon(icon, label) {
        return new St.Button({style_class: 'nex-menu-icon-button', can_focus: true, accessible_name: label,
            y_align: Clutter.ActorAlign.CENTER, child: new St.Icon({icon_name: icon, icon_size: 16})});
    }

    _showPower(show) {
        this._powerRow.visible = show;
        this._footerMain.visible = !show;
        if (show)
            this._powerRow.navigate_focus(null, St.DirectionType.TAB_FORWARD, false);
    }

    destroy() {
        for (const [object, id] of this._signals)
            object.disconnect(id);
        this._signals = [];
        this._menu.destroy();
        this._recentGrid = this._pinnedGrid = this._allList = this._searchList = null;
    }
}
