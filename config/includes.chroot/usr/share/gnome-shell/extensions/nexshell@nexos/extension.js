import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {NexEM} from './nexEM.js';
import {NexMenu} from './nexMenu.js';
import {Taskbar} from './taskbar.js';
import {Wobbly} from './wobbly.js';

// nexShell replaces GNOME's top bar and dash with one bottom taskbar (nex
// button, search, Task View, apps, tray, clock), nexMenu, nexEM and wobbly
// windows. GNOME's own indicators, Quick Settings, calendar and notifications
// are reused, not reimplemented, and everything is handed back in disable().
export default class NexShellExtension extends Extension {
    enable() {
        this._signals = [];
        this._settings = this.getSettings();
        this.taskbar = new Taskbar(this);
        this.menu = new NexMenu(this);
        this.em = new NexEM(this);
        this.wobbly = new Wobbly(this._settings);

        Main.wm.addKeybinding('nex-em', this._settings, 0,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW, () => this.em.toggle());
        this._connect(this._settings, 'changed::super-opens-menu', () => this._updateOverlayKey());
        this._updateOverlayKey();

        // The overview keeps its workspaces and search; the taskbar is its dock.
        this._dash = Main.overview.dash;
        this._dash.hide();
        this._dash.set_height(0);
        this._connect(Main.overview, 'showing', () => this.menu.close());

        // Notifications appear top-right, away from the clock and tray.
        this._bannerAlignment = Main.messageTray.bannerAlignment;
        Main.messageTray.bannerAlignment = Clutter.ActorAlign.END;

        // GNOME opens the overview at login; nexOS starts on the desktop.
        if (Main.layoutManager._startingUp)
            this._connect(Main.layoutManager, 'startup-complete', () => Main.overview.hide());
    }

    get settings() {
        return this._settings;
    }

    _connect(object, signal, callback) {
        this._signals.push([object, object.connect(signal, callback)]);
    }

    // Super opens nexMenu by blocking the overview's overlay-key handler, the
    // same signal GNOME uses; turning the setting off unblocks it again.
    _updateOverlayKey() {
        this._restoreOverlayKey();
        if (!this._settings.get_boolean('super-opens-menu'))
            return;
        this._overviewOverlayId = GObject.signal_handler_find(global.display, {signalId: 'overlay-key'});
        if (this._overviewOverlayId)
            GObject.signal_handler_block(global.display, this._overviewOverlayId);
        this._overlayId = global.display.connect('overlay-key', () => {
            if (Main.overview.visible)
                Main.overview.hide();
            this.menu.toggle();
        });
    }

    _restoreOverlayKey() {
        if (this._overlayId)
            global.display.disconnect(this._overlayId);
        if (this._overviewOverlayId)
            GObject.signal_handler_unblock(global.display, this._overviewOverlayId);
        this._overlayId = this._overviewOverlayId = 0;
    }

    disable() {
        Main.wm.removeKeybinding('nex-em');
        this._restoreOverlayKey();
        for (const [object, id] of this._signals ?? [])
            object.disconnect(id);
        this._signals = [];
        this.wobbly?.destroy();
        this.em?.destroy();
        this.menu?.destroy();
        this.taskbar?.destroy();
        if (this._dash) {
            this._dash.set_height(-1);
            this._dash.show();
        }
        if (this._bannerAlignment !== undefined)
            Main.messageTray.bannerAlignment = this._bannerAlignment;
        this.wobbly = this.em = this.menu = this.taskbar = this._dash = this._settings = null;
    }
}
