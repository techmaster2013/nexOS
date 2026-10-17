import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export default class NexShellExtension extends Extension {
    enable() {
        this._signals = [];
        this._appButtons = new Map();
        this._emEnabled = false;

        this._settings = this.getSettings(
            'org.gnome.shell.extensions.nexshell'
        );

        this._appSystem = Shell.AppSystem.get_default();
        this._windowTracker = Shell.WindowTracker.get_default();

        this._favoritesSettings = new Gio.Settings({
            schema_id: 'org.gnome.shell',
        });

        this._shelf = new St.BoxLayout({
            name: 'nex-shelf',
            reactive: true,
            track_hover: true,
            x_align: Clutter.ActorAlign.FILL,
            y_align: Clutter.ActorAlign.END,
        });

        this._launcher = new St.Button({
            style_class: 'nex-launcher',
            can_focus: true,
            child: new St.Icon({
                icon_name: 'view-app-grid-symbolic',
                icon_size: 24,
            }),
        });

        this._connect(this._launcher, 'clicked', () => {
            Main.overview.toggle();
        });

        this._shelf.add_child(this._launcher);

        this._separator = new St.Widget({
            style_class: 'nex-shelf-separator',
        });

        this._shelf.add_child(this._separator);

        this._apps = new St.BoxLayout({
            style_class: 'nex-apps',
            y_align: Clutter.ActorAlign.CENTER,
        });

        this._shelf.add_child(this._apps);

        this._spacer = new St.Widget({
            x_expand: true,
        });

        this._shelf.add_child(this._spacer);

        this._shelf.add_child(this._createSystemArea());

        this._emLabel = new St.Label({
            text: 'nexEM',
            style_class: 'nex-em-label',
            y_align: Clutter.ActorAlign.CENTER,
            visible: false,
        });

        this._shelf.add_child(this._emLabel);

        Main.layoutManager.addChrome(this._shelf, {
            affectsStruts: true,
            trackFullscreen: true,
        });

        // Keep GNOME's panel alive because Quick Settings and other
        // system menus belong to it. We only hide it visually.
        this._originalPanelOpacity = Main.panel.opacity;
        Main.panel.opacity = 0;

        this._connect(
            Main.layoutManager,
            'monitors-changed',
            () => this._positionShelf()
        );

        this._connect(
            this._favoritesSettings,
            'changed::favorite-apps',
            () => this._refreshApps()
        );

        this._connect(
            this._appSystem,
            'app-state-changed',
            () => this._refreshApps()
        );

        this._connect(
            global.display,
            'notify::focus-window',
            () => this._updateIndicators()
        );

        this._applyShelfSettings();
        this._refreshApps();
        this._updateClock();

        this._clockTimer = GLib.timeout_add_seconds(
            GLib.PRIORITY_DEFAULT,
            1,
            () => {
                this._updateClock();
                return GLib.SOURCE_CONTINUE;
            }
        );

        Main.wm.addKeybinding(
            'nex-em',
            new Gio.Settings({
                schema_id: 'org.gnome.shell.extensions.nexshell',
            }),
            0,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW,
            () => this._toggleEditMode()
        );
    }

    _connect(object, signal, callback) {
        const id = object.connect(signal, callback);
        this._signals.push([object, id]);
        return id;
    }

    _createSystemArea() {
        this._systemArea = new St.Button({
            style_class: 'nex-system-area',
            can_focus: true,
        });

        const box = new St.BoxLayout({
            style_class: 'nex-system-box',
            y_align: Clutter.ActorAlign.CENTER,
        });

        this._networkIcon = new St.Icon({
            icon_name: 'network-wireless-signal-excellent-symbolic',
            icon_size: 16,
        });

        this._volumeIcon = new St.Icon({
            icon_name: 'audio-volume-high-symbolic',
            icon_size: 16,
        });

        this._batteryIcon = new St.Icon({
            icon_name: 'battery-good-symbolic',
            icon_size: 16,
        });

        this._clock = new St.Label({
            style_class: 'nex-clock',
            y_align: Clutter.ActorAlign.CENTER,
        });

        box.add_child(this._networkIcon);
        box.add_child(this._volumeIcon);
        box.add_child(this._batteryIcon);
        box.add_child(this._clock);

        this._systemArea.set_child(box);

        this._connect(this._systemArea, 'clicked', () => {
            const quickSettings = Main.panel.statusArea.quickSettings;

            if (quickSettings?.menu)
                quickSettings.menu.toggle();
        });

        return this._systemArea;
    }

    _positionShelf() {
        if (!this._shelf)
            return;

        const monitor = Main.layoutManager.primaryMonitor;

        if (!monitor)
            return;

        const margin = this._settings.get_int('shelf-margin');
        const height = this._settings.get_int('shelf-height');
        const widthPercent = this._settings.get_int('shelf-width');

        const availableWidth = monitor.width - margin * 2;
        const width = Math.round(availableWidth * widthPercent / 100);
        const x = monitor.x + Math.round((monitor.width - width) / 2);

        this._shelf.set_position(
            x,
            monitor.y + monitor.height - height - margin
        );

        this._shelf.set_size(width, height);

        if (this._emToolbar)
            this._positionEditToolbar();
    }

    _getShelfApps() {
        const apps = [];
        const seen = new Set();

        for (const id of this._favoritesSettings.get_strv('favorite-apps')) {
            const app = this._appSystem.lookup_app(id);

            if (!app || seen.has(app.get_id()))
                continue;

            seen.add(app.get_id());
            apps.push(app);
        }

        for (const app of this._appSystem.get_running()) {
            if (!app || seen.has(app.get_id()))
                continue;

            seen.add(app.get_id());
            apps.push(app);
        }

        return apps;
    }

    _refreshApps() {
        if (!this._apps)
            return;

        this._apps.destroy_all_children();
        this._appButtons.clear();

        for (const app of this._getShelfApps()) {
            const box = new St.BoxLayout({
                vertical: true,
                style_class: 'nex-app-content',
                x_align: Clutter.ActorAlign.CENTER,
            });

            const icon = app.create_icon_texture(28);

            const indicator = new St.Widget({
                style_class: 'nex-app-indicator',
            });

            box.add_child(icon);
            box.add_child(indicator);

            const button = new St.Button({
                style_class: 'nex-app-button',
                can_focus: true,
                child: box,
            });

            button.accessible_name = app.get_name();

            button.connect('clicked', () => {
                this._activateApp(app);
            });

            this._apps.add_child(button);

            this._appButtons.set(app.get_id(), {
                app,
                button,
                indicator,
            });
        }

        this._updateIndicators();
    }

    _activateApp(app) {
        if (app.get_state() === Shell.AppState.RUNNING) {
            const windows = app.get_windows()
                .filter(window => !window.skip_taskbar);

            if (windows.length > 0) {
                const focused = global.display.focus_window;
                let target = windows[0];

                if (focused && windows.includes(focused) && windows.length > 1) {
                    const index = windows.indexOf(focused);
                    target = windows[(index + 1) % windows.length];
                }

                target.activate(global.get_current_time());
                return;
            }
        }

        app.activate();
    }

    _updateIndicators() {
        if (!this._appButtons)
            return;

        const focusedWindow = global.display.focus_window;

        const focusedApp = focusedWindow
            ? this._windowTracker.get_window_app(focusedWindow)
            : null;

        for (const {app, button, indicator} of this._appButtons.values()) {
            const running = app.get_state() === Shell.AppState.RUNNING;
            const active = focusedApp === app;

            if (running)
                indicator.add_style_class_name('running');
            else
                indicator.remove_style_class_name('running');

            if (active) {
                indicator.add_style_class_name('active');
                button.add_style_class_name('active');
            } else {
                indicator.remove_style_class_name('active');
                button.remove_style_class_name('active');
            }
        }
    }

    _updateClock() {
        if (!this._clock)
            return;

        const now = GLib.DateTime.new_now_local();
        this._clock.text = now.format('%-I:%M %p');
    }

    _toggleEditMode() {
        this._emEnabled = !this._emEnabled;

        if (this._emEnabled) {
            this._shelf.add_style_class_name('nex-em');
            this._emLabel.show();
            this._showEditPanel();
            this._showEditToolbar();
        } else {
            this._shelf.remove_style_class_name('nex-em');
            this._emLabel.hide();
            this._hideEditPanel();
            this._hideEditToolbar();
        }
    }

    _showEditToolbar() {
        if (this._emToolbar)
            return;

        this._emToolbar = new St.BoxLayout({
            style_class: 'nex-em-toolbar',
        });

        const widthDown = new St.Button({
            label: '↔ −',
            style_class: 'nex-em-toolbar-button',
        });

        const widthUp = new St.Button({
            label: '↔ +',
            style_class: 'nex-em-toolbar-button',
        });

        const heightDown = new St.Button({
            label: '↕ −',
            style_class: 'nex-em-toolbar-button',
        });

        const heightUp = new St.Button({
            label: '↕ +',
            style_class: 'nex-em-toolbar-button',
        });

        const floating = new St.Button({
            label: 'Float',
            style_class: 'nex-em-toolbar-button',
        });

        const done = new St.Button({
            label: 'Done',
            style_class: 'nex-em-toolbar-button nex-em-toolbar-done',
        });

        this._connect(widthDown, 'clicked', () => {
            const value = Math.max(
                50,
                this._settings.get_int('shelf-width') - 5
            );

            this._settings.set_int('shelf-width', value);
            this._applyShelfSettings();
            this._positionEditToolbar();
        });

        this._connect(widthUp, 'clicked', () => {
            const value = Math.min(
                100,
                this._settings.get_int('shelf-width') + 5
            );

            this._settings.set_int('shelf-width', value);
            this._applyShelfSettings();
            this._positionEditToolbar();
        });

        this._connect(heightDown, 'clicked', () => {
            const value = Math.max(
                44,
                this._settings.get_int('shelf-height') - 4
            );

            this._settings.set_int('shelf-height', value);
            this._applyShelfSettings();
            this._positionEditToolbar();
        });

        this._connect(heightUp, 'clicked', () => {
            const value = Math.min(
                80,
                this._settings.get_int('shelf-height') + 4
            );

            this._settings.set_int('shelf-height', value);
            this._applyShelfSettings();
            this._positionEditToolbar();
        });

        this._connect(floating, 'clicked', () => {
            const margin = this._settings.get_int('shelf-margin');

            this._settings.set_int(
                'shelf-margin',
                margin === 0 ? 12 : 0
            );

            this._applyShelfSettings();
            this._positionEditToolbar();
        });

        this._connect(done, 'clicked', () => {
            this._toggleEditMode();
        });

        this._emToolbar.add_child(widthDown);
        this._emToolbar.add_child(widthUp);
        this._emToolbar.add_child(heightDown);
        this._emToolbar.add_child(heightUp);
        this._emToolbar.add_child(floating);
        this._emToolbar.add_child(done);

        Main.layoutManager.addChrome(this._emToolbar, {
            affectsStruts: false,
            trackFullscreen: true,
        });

        this._positionEditToolbar();
    }

    _positionEditToolbar() {
        if (!this._emToolbar || !this._shelf)
            return;

        const [x, y] = this._shelf.get_transformed_position();
        const [width] = this._shelf.get_transformed_size();

        const toolbarWidth = 310;
        const toolbarHeight = 44;

        this._emToolbar.set_size(toolbarWidth, toolbarHeight);

        this._emToolbar.set_position(
            Math.round(x + (width - toolbarWidth) / 2),
            Math.round(y - toolbarHeight - 10)
        );
    }

    _hideEditToolbar() {
        if (!this._emToolbar)
            return;

        Main.layoutManager.removeChrome(this._emToolbar);
        this._emToolbar.destroy();
        this._emToolbar = null;
    }

    _showEditPanel() {
        if (this._emPanel)
            return;

        this._emPanel = new St.BoxLayout({
            vertical: true,
            style_class: 'nex-em-panel',
        });

        this._emPanel.add_child(new St.Label({
            text: 'Edit Shelf',
            style_class: 'nex-em-title',
        }));

        const smaller = new St.Button({
            label: '−  Shelf size',
            style_class: 'nex-em-button',
        });

        const larger = new St.Button({
            label: '+  Shelf size',
            style_class: 'nex-em-button',
        });

        const floating = new St.Button({
            label: 'Toggle floating',
            style_class: 'nex-em-button',
        });

        const opacity = new St.Button({
            label: 'Toggle opacity',
            style_class: 'nex-em-button',
        });

        const narrower = new St.Button({
            label: '−  Shelf width',
            style_class: 'nex-em-button',
        });

        const wider = new St.Button({
            label: '+  Shelf width',
            style_class: 'nex-em-button',
        });

        const rounder = new St.Button({
            label: '+  Corner radius',
            style_class: 'nex-em-button',
        });

        const squarer = new St.Button({
            label: '−  Corner radius',
            style_class: 'nex-em-button',
        });

        const done = new St.Button({
            label: 'Done',
            style_class: 'nex-em-button nex-em-done',
        });

        this._connect(smaller, 'clicked', () => {
            const value = Math.max(44, this._settings.get_int('shelf-height') - 4);
            this._settings.set_int('shelf-height', value);
            this._applyShelfSettings();
        });

        this._connect(larger, 'clicked', () => {
            const value = Math.min(80, this._settings.get_int('shelf-height') + 4);
            this._settings.set_int('shelf-height', value);
            this._applyShelfSettings();
        });

        this._connect(floating, 'clicked', () => {
            const current = this._settings.get_int('shelf-margin');
            this._settings.set_int('shelf-margin', current === 0 ? 12 : 0);
            this._applyShelfSettings();
        });

        this._connect(opacity, 'clicked', () => {
            const current = this._settings.get_double('shelf-opacity');
            this._settings.set_double(
                'shelf-opacity',
                current > 0.7 ? 0.55 : 0.88
            );
            this._applyShelfSettings();
        });

        this._connect(narrower, 'clicked', () => {
            const value = Math.max(
                50,
                this._settings.get_int('shelf-width') - 5
            );
            this._settings.set_int('shelf-width', value);
            this._applyShelfSettings();
        });

        this._connect(wider, 'clicked', () => {
            const value = Math.min(
                100,
                this._settings.get_int('shelf-width') + 5
            );
            this._settings.set_int('shelf-width', value);
            this._applyShelfSettings();
        });

        this._connect(rounder, 'clicked', () => {
            const value = Math.min(
                32,
                this._settings.get_int('shelf-radius') + 2
            );
            this._settings.set_int('shelf-radius', value);
            this._applyShelfSettings();
        });

        this._connect(squarer, 'clicked', () => {
            const value = Math.max(
                0,
                this._settings.get_int('shelf-radius') - 2
            );
            this._settings.set_int('shelf-radius', value);
            this._applyShelfSettings();
        });

        this._connect(done, 'clicked', () => {
            this._toggleEditMode();
        });

        this._emPanel.add_child(smaller);
        this._emPanel.add_child(larger);
        this._emPanel.add_child(narrower);
        this._emPanel.add_child(wider);
        this._emPanel.add_child(floating);
        this._emPanel.add_child(opacity);
        this._emPanel.add_child(squarer);
        this._emPanel.add_child(rounder);
        this._emPanel.add_child(done);

        Main.layoutManager.addChrome(this._emPanel, {
            affectsStruts: false,
            trackFullscreen: true,
        });

        const monitor = Main.layoutManager.primaryMonitor;

        this._emPanel.set_position(
            monitor.x + 24,
            monitor.y + monitor.height - 300
        );

        this._emPanel.set_size(190, -1);
    }

    _hideEditPanel() {
        if (!this._emPanel)
            return;

        Main.layoutManager.removeChrome(this._emPanel);
        this._emPanel.destroy();
        this._emPanel = null;
    }

    _applyShelfSettings() {
        const opacity = this._settings.get_double('shelf-opacity');
        const radius = this._settings.get_int('shelf-radius');

        this._shelf.set_opacity(Math.round(opacity * 255));
        this._shelf.set_style(`border-radius: ${radius}px;`);
        this._positionShelf();
    }

    disable() {
        try {
            Main.wm.removeKeybinding('nex-em');
        } catch (error) {
            console.error(`nexShell: ${error}`);
        }

        if (this._clockTimer) {
            GLib.source_remove(this._clockTimer);
            this._clockTimer = null;
        }

        for (const [object, id] of this._signals) {
            try {
                object.disconnect(id);
            } catch {
                // Actor may already be destroyed.
            }
        }

        this._signals = [];

        // Restore the stock GNOME panel if nexShell is disabled.
        if (this._originalPanelOpacity !== undefined)
            Main.panel.opacity = this._originalPanelOpacity;

        this._hideEditPanel();
        this._hideEditToolbar();

        if (this._shelf) {
            Main.layoutManager.removeChrome(this._shelf);
            this._shelf.destroy();
        }

        this._shelf = null;
        this._apps = null;
        this._appButtons = null;
        this._appSystem = null;
        this._windowTracker = null;
        this._favoritesSettings = null;
        this._systemArea = null;
        this._clock = null;
        this._emLabel = null;
        this._settings = null;
    }
}
