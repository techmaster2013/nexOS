import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GnomeDesktop from 'gi://GnomeDesktop';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as AppFavorites from 'resource:///org/gnome/shell/ui/appFavorites.js';
import * as BoxPointer from 'resource:///org/gnome/shell/ui/boxpointer.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as DateUtils from 'resource:///org/gnome/shell/misc/dateUtils.js';
import * as Util from 'resource:///org/gnome/shell/misc/util.js';

const TOOLTIP_DELAY_MS = 500;

// The bottom taskbar. Layout (centered mode):
//   [workspaces]      [nex · search · task view · apps]      [tray · clock · ▏]
// Left mode moves the middle group to the left edge and the workspace dots
// next to the tray. GNOME's status indicators and date menu are moved here from
// the (hidden) top bar and returned on destroy().
export class Taskbar {
    constructor(extension) {
        this._extension = extension;
        this._settings = extension.settings;
        this._shellSettings = new Gio.Settings({schema_id: 'org.gnome.shell'});
        this._interfaceSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._appSystem = Shell.AppSystem.get_default();
        this._tracker = Shell.WindowTracker.get_default();
        this._signals = [];
        this._buttons = new Map();
        this._hiddenWindows = [];
        this.selectedApp = null;

        // A full-width, transparent holder reserves the screen edge (struts
        // need an actor touching it); the visible bar floats inside it.
        this.actor = new St.Widget({name: 'nex-taskbar-chrome', layout_manager: new Clutter.BinLayout()});
        this.bar = new St.Widget({
            name: 'nex-taskbar', reactive: true, x_expand: true, y_expand: true,
            layout_manager: new Clutter.BinLayout(),
        });
        this.actor.add_child(this.bar);

        this._left = new St.BoxLayout({style_class: 'nex-taskbar-section', x_expand: true, y_expand: true,
            x_align: Clutter.ActorAlign.START});
        this._center = new St.BoxLayout({style_class: 'nex-taskbar-section nex-taskbar-center',
            x_expand: true, y_expand: true});
        this._right = new St.BoxLayout({style_class: 'nex-taskbar-section', x_expand: true, y_expand: true,
            x_align: Clutter.ActorAlign.END});
        // nexMenu opens from this 1px anchor: the taskbar centre, or the
        // left edge when the icons are left-aligned.
        this.menuAnchor = new St.Widget({width: 1, x_expand: true, y_expand: true});
        for (const child of [this.menuAnchor, this._left, this._center, this._right])
            this.bar.add_child(child);

        this.nexButton = this._iconButton('nex-button', 'nexMenu', this._startIcon(), 26);
        this.nexButton.button_mask = St.ButtonMask.ONE | St.ButtonMask.THREE;
        this.nexButton.connect('clicked', (_button, mouse) => {
            if (mouse === Clutter.BUTTON_SECONDARY)
                this._showNexButtonMenu();
            else
                extension.menu.toggle();
        });
        this._searchButton = this._iconButton('nex-search-button', 'Search', 'system-search-symbolic', 18);
        this._searchButton.connect('clicked', () => extension.menu.open({search: true}));
        this._taskViewButton = this._iconButton('nex-task-view-button', 'Task View',
            'focus-windows-symbolic', 20);
        this._taskViewButton.connect('clicked', () => {
            extension.menu.close();
            Main.overview.toggle();
        });
        this._apps = new St.BoxLayout({style_class: 'nex-apps', y_align: Clutter.ActorAlign.CENTER});
        this._appsScroll = new St.ScrollView({style_class: 'nex-apps-scroll', y_align: Clutter.ActorAlign.CENTER});
        // EXTERNAL scrolls overflowing apps without drawing a scrollbar under the icons.
        this._appsScroll.set_policy(St.PolicyType.EXTERNAL, St.PolicyType.NEVER);
        this._appsScroll.set_child(this._apps);
        for (const child of [this.nexButton, this._searchButton, this._taskViewButton, this._appsScroll])
            this._center.add_child(child);

        this._workspaces = new St.BoxLayout({style_class: 'nex-workspaces', y_align: Clutter.ActorAlign.CENTER});
        this._tray = new St.BoxLayout({style_class: 'nex-tray', y_align: Clutter.ActorAlign.CENTER});
        this._clockSlot = new St.Bin({style_class: 'nex-clock-slot', y_align: Clutter.ActorAlign.CENTER});
        this._desktopButton = new St.Button({style_class: 'nex-show-desktop', can_focus: true, y_expand: true,
            accessible_name: 'Show desktop'});
        this._desktopButton.connect('clicked', () => this._toggleDesktop());
        this._addTooltip(this._desktopButton, 'Show desktop');
        for (const child of [this._tray, this._clockSlot, this._desktopButton])
            this._right.add_child(child);

        this._tooltip = new St.Label({style_class: 'nex-tooltip', visible: false});
        Main.layoutManager.addTopChrome(this._tooltip, {affectsInputRegion: false});
        this._createContextMenu();

        Main.layoutManager.addChrome(this.actor, {affectsStruts: true, trackFullscreen: true});
        this._adoptPanel();

        // Right-clicking empty taskbar space, not a button or indicator.
        const background = [this.bar, this._left, this._center, this._right, this.menuAnchor,
            this._apps, this._appsScroll, this._tray, this._workspaces];
        this.bar.connect('button-release-event', (_actor, event) => {
            if (event.get_button() !== Clutter.BUTTON_SECONDARY ||
                !background.includes(global.stage.get_event_actor(event)))
                return Clutter.EVENT_PROPAGATE;
            this._showTaskbarMenu(event.get_coords()[0]);
            return Clutter.EVENT_STOP;
        });
        this._connect(Main.layoutManager, 'monitors-changed', () => this._layout());
        this._connect(this._settings, 'changed', () => this._layout());
        this._connect(this._shellSettings, 'changed::favorite-apps', () => this.refreshApps());
        this._connect(this._appSystem, 'app-state-changed', () => this.refreshApps());
        this._connect(this._appSystem, 'installed-changed', () => this.refreshApps());
        this._connect(this._tracker, 'notify::focus-app', () => this._updateIndicators());
        this._connect(global.display, 'window-demands-attention', (_display, window) =>
            this._buttonFor(window)?.add_style_class_name('urgent'));
        this._connect(global.workspace_manager, 'notify::n-workspaces', () => this._refreshWorkspaces());
        this._connect(global.workspace_manager, 'active-workspace-changed', () => this._refreshWorkspaces());

        this._wallClock = new GnomeDesktop.WallClock({time_only: true});
        this._connect(this._wallClock, 'notify::clock', () => this._updateClock());
        this._connect(this._interfaceSettings, 'changed::clock-format', () => this._updateClock());

        this._layout();
        this.refreshApps();
        this._refreshWorkspaces();
        this._updateClock();
    }

    _connect(object, signal, callback) {
        this._signals.push([object, object.connect(signal, callback)]);
    }

    _startIcon() {
        const file = Gio.File.new_for_path(`${this._extension.path}/icons/nex-start.svg`);
        return file.query_exists(null) ? new Gio.FileIcon({file}) : 'view-app-grid-symbolic';
    }

    _iconButton(styleClass, label, icon, size) {
        const button = new St.Button({
            style_class: `nex-taskbar-button ${styleClass}`, can_focus: true, accessible_name: label,
            y_align: Clutter.ActorAlign.CENTER,
            child: new St.Icon({icon_size: size, ...typeof icon === 'string' ? {icon_name: icon} : {gicon: icon}}),
        });
        this._addTooltip(button, label);
        return button;
    }

    // --- GNOME's top bar ------------------------------------------------------

    // The top bar is hidden and stops reserving space; its status indicators
    // (Quick Settings, keyboard, accessibility, recording...) and the date
    // menu move into the tray. Indicators GNOME adds later follow them.
    _adoptPanel() {
        this._panelBox = Main.layoutManager.panelBox;
        Main.layoutManager.untrackChrome(this._panelBox);
        this._panelBox.hide();
        this._rightBox = Main.panel._rightBox;
        for (const container of this._rightBox.get_children())
            this._adoptIndicator(container, this._tray);
        this._rightBoxAddedId = this._rightBox.connect('child-added', (_box, container) => {
            // Moving an actor from inside its own child-added emission is unsafe.
            GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
                if (this._tray && container.get_parent() === this._rightBox)
                    this._adoptIndicator(container, this._tray);
                return GLib.SOURCE_REMOVE;
            });
        });

        this._dateMenu = Main.panel.statusArea.dateMenu;
        if (this._dateMenu) {
            this._dateParent = this._dateMenu.container.get_parent();
            this._dateIndex = this._dateParent?.get_children().indexOf(this._dateMenu.container) ?? 0;
            this._adoptIndicator(this._dateMenu.container, this._clockSlot);
            this._dateMenu.add_style_class_name('nex-clock');
            // Two lines like a desktop taskbar clock: time over date.
            this._clockLabel = this._dateMenu._clockDisplay;
            this._clockLabel?.hide();
            this._clockBox = new St.BoxLayout({vertical: true, style_class: 'nex-clock-box',
                y_align: Clutter.ActorAlign.CENTER});
            this._timeLabel = new St.Label({style_class: 'nex-clock-time', x_align: Clutter.ActorAlign.END});
            this._dateLabel = new St.Label({style_class: 'nex-clock-date', x_align: Clutter.ActorAlign.END});
            this._clockBox.add_child(this._timeLabel);
            this._clockBox.add_child(this._dateLabel);
            this._clockLabel?.get_parent()?.insert_child_above(this._clockBox, this._clockLabel);
        }
    }

    _adoptIndicator(container, box) {
        container.get_parent()?.remove_child(container);
        if (box === this._clockSlot)
            box.set_child(container);
        else
            box.add_child(container);
        const boxPointer = container.child?.menu?._boxPointer;
        if (boxPointer) {
            // Open menus upwards from the bottom edge.
            boxPointer._userArrowSide = St.Side.BOTTOM;
            container.child.menu._arrowSide = St.Side.BOTTOM;
        }
    }

    _releaseIndicator(container) {
        const boxPointer = container.child?.menu?._boxPointer;
        if (boxPointer) {
            boxPointer._userArrowSide = St.Side.TOP;
            container.child.menu._arrowSide = St.Side.TOP;
        }
        container.get_parent()?.remove_child(container);
    }

    _releasePanel() {
        if (this._rightBoxAddedId)
            this._rightBox.disconnect(this._rightBoxAddedId);
        for (const container of this._tray.get_children()) {
            this._releaseIndicator(container);
            this._rightBox.add_child(container);
        }
        if (this._dateMenu) {
            this._clockBox?.destroy();
            this._clockLabel?.show();
            this._dateMenu.remove_style_class_name('nex-clock');
            this._releaseIndicator(this._dateMenu.container);
            this._dateParent?.insert_child_at_index(this._dateMenu.container, this._dateIndex);
        }
        this._panelBox.show();
        Main.layoutManager.trackChrome(this._panelBox, {affectsStruts: true, trackFullscreen: true});
    }

    _updateClock() {
        if (!this._timeLabel)
            return;
        const now = GLib.DateTime.new_now_local();
        this._timeLabel.text = DateUtils.formatTime(now, {timeOnly: true});
        this._dateLabel.text = now.format('%x');
        this._dateMenu.accessible_name = `${this._timeLabel.text}, ${now.format('%A %x')}`;
    }

    // --- geometry and appearance -------------------------------------------------

    _layout() {
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        const height = this._settings.get_int('taskbar-height');
        const floating = this._settings.get_boolean('taskbar-floating');
        const margin = floating ? 8 : 0;
        const left = this._settings.get_string('taskbar-alignment') === 'left';
        const opacity = this._settings.get_double('taskbar-opacity');
        const radius = floating ? this._settings.get_int('taskbar-radius') : 0;

        this.actor.set_position(monitor.x, monitor.y + monitor.height - height - margin * 2);
        this.actor.set_size(monitor.width, height + margin * 2);
        this.bar.set_style(`margin: ${margin}px; border-radius: ${radius}px;
            background-color: rgba(24, 22, 35, ${opacity});`);
        if (floating)
            this.bar.add_style_class_name('floating');
        else
            this.bar.remove_style_class_name('floating');

        this._center.x_align = left ? Clutter.ActorAlign.START : Clutter.ActorAlign.CENTER;
        this.menuAnchor.x_align = this._center.x_align;
        this._center.set_style(left ? 'margin-left: 6px;' : null);
        this.menuAnchor.set_style(left ? 'margin-left: 24px;' : null);
        this._workspaces.get_parent()?.remove_child(this._workspaces);
        if (left)
            this._right.insert_child_at_index(this._workspaces, 0);
        else
            this._left.add_child(this._workspaces);

        this._searchButton.visible = this._settings.get_boolean('show-search');
        this._taskViewButton.visible = this._settings.get_boolean('show-task-view');
        this._refreshWorkspaces();

        // Leave room for the tray so overflowing apps scroll instead of overlapping it.
        const [, trayWidth] = this._right.get_preferred_width(-1);
        const reserved = left ? trayWidth + 120 : 2 * Math.max(trayWidth, 120) + 150;
        this._appsScroll.set_style(`max-width: ${Math.max(120, monitor.width - reserved)}px;`);
        this._apps.get_children().forEach(button => this._sizeAppButton(button));
        this._extension.em?.reposition();
    }

    get height() {
        return this.actor.height;
    }

    _sizeAppButton(button) {
        const height = this._settings.get_int('taskbar-height');
        button.set_style(`width: ${height - 4}px; height: ${height - 8}px;`);
    }

    // --- apps ------------------------------------------------------------------

    pinnedIds() {
        return this._shellSettings.get_strv('favorite-apps');
    }

    refreshApps() {
        this._apps.destroy_all_children();
        this._buttons.clear();
        const pinned = this.pinnedIds().map(id => this._appSystem.lookup_app(id)).filter(Boolean);
        const apps = [...new Set([...pinned, ...this._appSystem.get_running()])];
        for (const app of apps)
            this._apps.add_child(this._createAppButton(app));
        this._updateIndicators();
    }

    _createAppButton(app) {
        const size = this._settings.get_int('taskbar-height') >= 52 ? 28 : 24;
        const content = new St.Widget({layout_manager: new Clutter.BinLayout(), x_expand: true, y_expand: true});
        const icon = app.create_icon_texture(size);
        icon.set({x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER, x_expand: true, y_expand: true});
        const indicator = new St.Widget({style_class: 'nex-app-indicator',
            x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.END, x_expand: true, y_expand: true});
        content.add_child(icon);
        content.add_child(indicator);
        const button = new St.Button({style_class: 'nex-app-button', can_focus: true, accessible_name: app.get_name(),
            child: content, button_mask: St.ButtonMask.ONE | St.ButtonMask.TWO | St.ButtonMask.THREE});
        this._sizeAppButton(button);
        button.connect('clicked', (_button, mouse) => {
            this._extension.menu.close();
            if (mouse === Clutter.BUTTON_SECONDARY)
                this._showAppMenu(app, button);
            else if (this._extension.em.active)
                this._extension.em.selectApp(app);
            else if (mouse === Clutter.BUTTON_MIDDLE && app.can_open_new_window())
                app.open_new_window(-1);
            else
                this._activateApp(app);
        });
        this._addTooltip(button, app.get_name());
        this._buttons.set(app, {button, indicator});
        return button;
    }

    _windows(app) {
        return app.get_windows().filter(window => !window.skip_taskbar);
    }

    // Click: open, focus, minimize the focused window, or cycle several windows.
    _activateApp(app) {
        const windows = this._windows(app);
        const focused = global.display.focus_window;
        if (!windows.length) {
            app.activate();
        } else if (windows.length === 1 && windows[0] === focused) {
            focused.minimize();
        } else if (windows.includes(focused)) {
            Main.activateWindow(windows[(windows.indexOf(focused) + 1) % windows.length]);
        } else {
            Main.activateWindow(windows[0]);
        }
    }

    _buttonFor(window) {
        const app = this._tracker.get_window_app(window);
        return app ? this._buttons.get(app)?.button : null;
    }

    _updateIndicators() {
        const focusApp = this._tracker.focus_app;
        for (const [app, {button, indicator}] of this._buttons) {
            indicator.visible = app.get_state() !== Shell.AppState.STOPPED;
            if (app === focusApp) {
                button.add_style_pseudo_class('checked');
                button.remove_style_class_name('urgent');
                indicator.add_style_class_name('focused');
            } else {
                button.remove_style_pseudo_class('checked');
                indicator.remove_style_class_name('focused');
            }
            if (app === this.selectedApp)
                button.add_style_class_name('selected');
            else
                button.remove_style_class_name('selected');
        }
    }

    setSelectedApp(app) {
        this.selectedApp = app;
        this._updateIndicators();
    }

    // --- workspaces and desktop --------------------------------------------------

    _refreshWorkspaces() {
        this._workspaces.destroy_all_children();
        const manager = global.workspace_manager;
        const count = manager.n_workspaces;
        this._workspaces.visible = this._settings.get_boolean('show-workspaces') && count > 1;
        const active = manager.get_active_workspace_index();
        for (let i = 0; i < count; i++) {
            const dot = new St.Button({style_class: 'nex-workspace', can_focus: true,
                accessible_name: `Workspace ${i + 1}`, child: new St.Widget({style_class: 'nex-workspace-dot'})});
            if (i === active)
                dot.add_style_pseudo_class('checked');
            dot.connect('clicked', () => manager.get_workspace_by_index(i)?.activate(global.get_current_time()));
            this._addTooltip(dot, `Workspace ${i + 1}`);
            this._workspaces.add_child(dot);
        }
    }

    // Minimize every window on the workspace; a second click brings them back.
    _toggleDesktop() {
        const workspace = global.workspace_manager.get_active_workspace();
        const shown = workspace.list_windows().filter(window =>
            !window.minimized && !window.skip_taskbar && window.window_type === Meta.WindowType.NORMAL);
        if (shown.length) {
            this._hiddenWindows = shown;
            shown.forEach(window => window.minimize());
            return;
        }
        const restore = this._hiddenWindows.filter(window => window.get_compositor_private());
        this._hiddenWindows = [];
        restore.forEach(window => window.unminimize());
        if (restore[0])
            Main.activateWindow(restore[0]);
    }

    // --- tooltips ----------------------------------------------------------------

    _addTooltip(actor, text) {
        actor.track_hover = true;
        actor.connect('notify::hover', () => {
            if (this._tooltipTimeout) {
                GLib.source_remove(this._tooltipTimeout);
                this._tooltipTimeout = 0;
            }
            if (!actor.hover || this._contextMenu.isOpen || this._extension.menu.isOpen) {
                this._tooltip?.hide();
                return;
            }
            this._tooltipTimeout = GLib.timeout_add(GLib.PRIORITY_DEFAULT, TOOLTIP_DELAY_MS, () => {
                this._tooltipTimeout = 0;
                if (!actor.hover || !this._tooltip)
                    return GLib.SOURCE_REMOVE;
                this._tooltip.text = actor === this._desktopButton || !this._buttonText(actor)
                    ? text : this._buttonText(actor);
                const [x, y] = actor.get_transformed_position();
                const [width] = this._tooltip.get_preferred_width(-1);
                const [, height] = this._tooltip.get_preferred_height(-1);
                const monitor = Main.layoutManager.primaryMonitor;
                const left = Math.round(x + actor.width / 2 - width / 2);
                this._tooltip.set_position(
                    Math.max(monitor.x + 4, Math.min(left, monitor.x + monitor.width - width - 4)),
                    Math.round(y - height - 10));
                this._tooltip.show();
                return GLib.SOURCE_REMOVE;
            });
        });
    }

    // App tooltips name the window when exactly one is open, like a title bar.
    _buttonText(actor) {
        for (const [app, {button}] of this._buttons) {
            if (button === actor) {
                const windows = this._windows(app);
                return windows.length === 1 && windows[0].title ? windows[0].title : app.get_name();
            }
        }
        return null;
    }

    // --- context menus -------------------------------------------------------------

    // One menu, rebuilt each time and opened from a 1px anchor so it can point
    // at an app, the nex button or wherever the taskbar was clicked.
    _createContextMenu() {
        this._anchor = new St.Widget({width: 1, height: 1, opacity: 0});
        Main.uiGroup.add_child(this._anchor);
        this._contextMenu = new PopupMenu.PopupMenu(this._anchor, 0.5, St.Side.BOTTOM);
        this._contextMenu.actor.add_style_class_name('nex-context-menu');
        Main.uiGroup.add_child(this._contextMenu.actor);
        this._contextMenu.actor.hide();
        this._contextManager = new PopupMenu.PopupMenuManager(this._anchor);
        this._contextManager.addMenu(this._contextMenu);
    }

    _openContextMenu(x, build) {
        this._tooltip.hide();
        this._contextMenu.close(BoxPointer.PopupAnimation.NONE);
        this._contextMenu.removeAll();
        build(this._contextMenu);
        const [, barY] = this.bar.get_transformed_position();
        this._anchor.set_position(Math.round(x), Math.round(barY));
        this._contextMenu.open(BoxPointer.PopupAnimation.FULL);
    }

    _centerX(actor) {
        const [x] = actor.get_transformed_position();
        return x + actor.width / 2;
    }

    _heading(menu, text) {
        const item = new PopupMenu.PopupMenuItem(text, {reactive: false, can_focus: false});
        item.add_style_class_name('nex-context-heading');
        menu.addMenuItem(item);
    }

    _showAppMenu(app, button) {
        this._openContextMenu(this._centerX(button), menu => {
            this._heading(menu, app.get_name());
            const favorites = AppFavorites.getAppFavorites();
            const windows = this._windows(app);
            if (app.can_open_new_window())
                menu.addAction('New window', () => app.open_new_window(-1));
            if (favorites.isFavorite(app.get_id()))
                menu.addAction('Unpin from taskbar', () => favorites.removeFavorite(app.get_id()));
            else
                menu.addAction('Pin to taskbar', () => favorites.addFavorite(app.get_id()));
            if (windows.length) {
                menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
                menu.addAction(windows.length > 1 ? 'Close all windows' : 'Close window', () =>
                    windows.forEach(window => window.delete(global.get_current_time())));
            }
        });
    }

    // Right-click on the nex button: nexEM and quick links to system tools.
    _showNexButtonMenu() {
        this._openContextMenu(this._centerX(this.nexButton), menu => {
            const em = menu.addAction('nexEM — edit taskbar', () => this._extension.em.open());
            em.add_style_class_name('nex-context-em');
            menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
            for (const [label, id] of [
                ['Files', 'org.gnome.Nautilus.desktop'], ['Terminal', 'org.gnome.Terminal.desktop'],
                ['System Monitor', 'org.gnome.SystemMonitor.desktop'], ['Disks', 'org.gnome.DiskUtility.desktop'],
                ['nexStore', 'io.nexOS.nexStore.desktop'], ['Software & Updates', 'org.gnome.Software.desktop'],
                ['Settings', 'org.gnome.Settings.desktop'],
            ]) {
                const app = this._appSystem.lookup_app(id);
                if (app)
                    menu.addAction(label, () => app.activate());
            }
            menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
            menu.addAction('Search', () => this._extension.menu.open({search: true}));
            menu.addAction('Run a command…', () => Main.openRunDialog());
            menu.addAction('Show desktop', () => this._toggleDesktop());
        });
    }

    _showTaskbarMenu(x) {
        this._openContextMenu(x, menu => {
            menu.addAction('nexEM — edit taskbar', () => this._extension.em.open());
            const app = this._appSystem.lookup_app('org.gnome.SystemMonitor.desktop');
            if (app)
                menu.addAction('System Monitor', () => app.activate());
            menu.addAction('Taskbar settings', () => this._extension.em.open());
            menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
            menu.addAction('Show desktop', () => this._toggleDesktop());
            menu.addAction('Settings', () => Util.spawn(['gnome-control-center']));
        });
    }

    destroy() {
        for (const [object, id] of this._signals)
            object.disconnect(id);
        this._signals = [];
        if (this._tooltipTimeout)
            GLib.source_remove(this._tooltipTimeout);
        this._releasePanel();
        this._contextMenu.destroy();
        this._anchor.destroy();
        Main.layoutManager.removeChrome(this._tooltip);
        this._tooltip.destroy();
        Main.layoutManager.removeChrome(this.actor);
        this.actor.destroy();
        this._buttons.clear();
        this._wallClock = this._tooltip = this._tray = this._apps = null;
    }
}
