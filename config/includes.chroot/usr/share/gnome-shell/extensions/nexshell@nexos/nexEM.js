import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Slider from 'resource:///org/gnome/shell/ui/slider.js';

const SIZES = [['Small', 40], ['Medium', 48], ['Large', 56]];
const LAYOUT_KEYS = ['taskbar-alignment', 'taskbar-height', 'taskbar-floating', 'taskbar-opacity',
    'taskbar-radius', 'show-search', 'show-task-view', 'show-workspaces', 'super-opens-menu', 'wobbly-windows'];

// nexEM, the nexShell edit mode: outlines the taskbar and shows a card above
// it with live layout controls. While it is open, clicking an app on the
// taskbar selects it for moving, pinning or unpinning instead of opening it.
// Toggled with Super+Shift+E or from the nex button's right-click menu.
export class NexEM {
    constructor(extension) {
        this._extension = extension;
        this._settings = extension.settings;
        this._shellSettings = new Gio.Settings({schema_id: 'org.gnome.shell'});
        this._signals = [];
        this._card = null;
    }

    get active() {
        return this._card !== null;
    }

    toggle() {
        if (this.active)
            this.close();
        else
            this.open();
    }

    open() {
        if (this.active)
            return;
        this._extension.menu.close();
        this._extension.taskbar.bar.add_style_class_name('nex-em-active');
        this._card = new St.BoxLayout({vertical: true, style_class: 'nex-em-card', reactive: true});
        this._build();
        Main.layoutManager.addChrome(this._card, {affectsStruts: false, trackFullscreen: true});
        this._connect(this._card, 'notify::height', () => this.reposition());
        this._connect(this._settings, 'changed', () => this._sync());
        this._connect(this._shellSettings, 'changed::favorite-apps', () => this._syncApp());
        this._sync();
        this.reposition();
    }

    close() {
        if (!this.active)
            return;
        for (const [object, id] of this._signals)
            object.disconnect(id);
        this._signals = [];
        Main.layoutManager.removeChrome(this._card);
        this._card.destroy();
        this._card = null;
        this._extension.taskbar.bar.remove_style_class_name('nex-em-active');
        this._extension.taskbar.setSelectedApp(null);
    }

    _connect(object, signal, callback) {
        this._signals.push([object, object.connect(signal, callback)]);
    }

    reposition() {
        if (!this._card)
            return;
        const monitor = Main.layoutManager.primaryMonitor;
        const [width] = this._card.get_preferred_width(-1);
        const [, height] = this._card.get_preferred_height(width);
        this._card.set_position(Math.round(monitor.x + (monitor.width - width) / 2),
            Math.round(monitor.y + monitor.height - this._extension.taskbar.height - height - 12));
    }

    // --- card ---------------------------------------------------------------------

    _build() {
        const title = new St.BoxLayout({style_class: 'nex-em-title-row'});
        const heading = new St.BoxLayout({vertical: true, x_expand: true});
        heading.add_child(new St.Label({text: 'nexEM', style_class: 'nex-em-title'}));
        heading.add_child(new St.Label({text: 'Edit your taskbar. Changes apply right away.',
            style_class: 'nex-em-subtitle'}));
        title.add_child(heading);
        const reset = this._button('Reset', 'nex-em-button', () => {
            for (const key of LAYOUT_KEYS)
                this._settings.reset(key);
        });
        const done = this._button('Done', 'nex-em-button nex-em-done', () => this.close());
        title.add_child(reset);
        title.add_child(done);
        this._card.add_child(title);

        this._controls = {};
        this._row('Position', this._segmented('taskbar-alignment', [['Center', 'center'], ['Left', 'left']]));
        this._row('Style', this._segmented('taskbar-floating', [['Docked', false], ['Floating', true]]));
        this._row('Size', this._segmented('taskbar-height', SIZES));
        this._row('Opacity', this._slider('taskbar-opacity', 0.5, 1.0, value => `${Math.round(value * 100)}%`));
        this._row('Corners', this._slider('taskbar-radius', 0, 24, value => `${Math.round(value)} px`, true));
        const chips = new St.BoxLayout({style_class: 'nex-em-chips'});
        for (const [label, key] of [['Search', 'show-search'], ['Task View', 'show-task-view'],
            ['Workspaces', 'show-workspaces']]) {
            const chip = this._button(label, 'nex-em-chip', () =>
                this._settings.set_boolean(key, !this._settings.get_boolean(key)));
            chip.accessible_name = `Show ${label}`;
            this._controls[key] = chip;
            chips.add_child(chip);
        }
        this._row('Buttons', chips);
        this._row('Super key', this._segmented('super-opens-menu', [['Opens nexMenu', true], ['Opens Overview', false]]));
        this._row('Effects', this._segmented('wobbly-windows', [['Wobbly windows', true], ['Still windows', false]]));

        this._appRow = new St.BoxLayout({style_class: 'nex-em-app-row'});
        this._card.add_child(this._appRow);
    }

    _row(label, control) {
        const row = new St.BoxLayout({style_class: 'nex-em-row'});
        row.add_child(new St.Label({text: label, style_class: 'nex-em-label', y_align: Clutter.ActorAlign.CENTER}));
        if (control.has_style_class_name('nex-em-slider-box'))
            control.x_expand = true;
        else
            control.x_align = Clutter.ActorAlign.START;
        row.add_child(control);
        this._card.add_child(row);
        return row;
    }

    _button(label, styleClass, callback) {
        const button = new St.Button({label, style_class: styleClass, can_focus: true,
            y_align: Clutter.ActorAlign.CENTER});
        button.connect('clicked', callback);
        return button;
    }

    _segmented(key, options) {
        const box = new St.BoxLayout({style_class: 'nex-em-segmented'});
        const buttons = options.map(([label, value]) => {
            const button = this._button(label, 'nex-em-segment', () => {
                if (typeof value === 'boolean')
                    this._settings.set_boolean(key, value);
                else if (typeof value === 'number')
                    this._settings.set_int(key, value);
                else
                    this._settings.set_string(key, value);
            });
            box.add_child(button);
            return [button, value];
        });
        this._controls[key] = buttons;
        return box;
    }

    _slider(key, min, max, format, integer = false) {
        const box = new St.BoxLayout({style_class: 'nex-em-slider-box'});
        const slider = new Slider.Slider(0);
        slider.x_expand = true;
        slider.accessible_name = key;
        const value = new St.Label({style_class: 'nex-em-value', y_align: Clutter.ActorAlign.CENTER});
        slider.connect('notify::value', () => {
            if (this._syncing)
                return;
            const number = min + slider.value * (max - min);
            if (integer)
                this._settings.set_int(key, Math.round(number));
            else
                this._settings.set_double(key, Math.round(number * 100) / 100);
        });
        box.add_child(slider);
        box.add_child(value);
        this._controls[key] = {slider, value, min, max, format, integer};
        return box;
    }

    // --- state --------------------------------------------------------------------------

    _sync() {
        if (!this._card)
            return;
        this._syncing = true;
        for (const [key, control] of Object.entries(this._controls)) {
            const type = this._settings.settings_schema.get_key(key).get_value_type().dup_string();
            const current = type === 'b' ? this._settings.get_boolean(key)
                : type === 'i' ? this._settings.get_int(key)
                    : type === 'd' ? this._settings.get_double(key) : this._settings.get_string(key);
            if (Array.isArray(control)) {
                for (const [button, value] of control)
                    this._setChecked(button, value === current);
            } else if (control.slider) {
                control.slider.value = (current - control.min) / (control.max - control.min);
                control.value.text = control.format(current);
            } else {
                this._setChecked(control, current);
            }
        }
        const floating = this._settings.get_boolean('taskbar-floating');
        this._controls['taskbar-radius'].slider.reactive = floating;
        this._controls['taskbar-radius'].slider.opacity = floating ? 255 : 110;
        this._syncing = false;
        this._syncApp();
    }

    _setChecked(button, checked) {
        if (checked)
            button.add_style_pseudo_class('checked');
        else
            button.remove_style_pseudo_class('checked');
    }

    selectApp(app) {
        const taskbar = this._extension.taskbar;
        taskbar.setSelectedApp(taskbar.selectedApp === app ? null : app);
        this._syncApp();
    }

    _syncApp() {
        if (!this._appRow)
            return;
        this._appRow.destroy_all_children();
        const app = this._extension.taskbar.selectedApp;
        if (!app) {
            this._appRow.add_child(new St.Label({style_class: 'nex-em-hint',
                text: 'Click an app on the taskbar to move, pin or unpin it.'}));
            return;
        }
        const id = app.get_id();
        const pinned = this._shellSettings.get_strv('favorite-apps');
        const index = pinned.indexOf(id);
        const name = new St.Label({text: app.get_name(), style_class: 'nex-em-app-name', x_expand: true,
            y_align: Clutter.ActorAlign.CENTER});
        name.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        this._appRow.add_child(app.create_icon_texture(24));
        this._appRow.add_child(name);
        const move = offset => {
            const list = pinned.filter(other => other !== id);
            list.splice(Math.max(0, Math.min(list.length, index + offset)), 0, id);
            this._shellSettings.set_strv('favorite-apps', list);
        };
        if (index >= 0) {
            const left = this._button('‹ Move left', 'nex-em-button', () => move(-1));
            const right = this._button('Move right ›', 'nex-em-button', () => move(1));
            left.reactive = index > 0;
            right.reactive = index < pinned.length - 1;
            this._appRow.add_child(left);
            this._appRow.add_child(right);
            this._appRow.add_child(this._button('Unpin', 'nex-em-button', () =>
                this._shellSettings.set_strv('favorite-apps', pinned.filter(other => other !== id))));
        } else {
            this._appRow.add_child(this._button('Pin to taskbar', 'nex-em-button', () =>
                this._shellSettings.set_strv('favorite-apps', [...pinned, id])));
        }
    }

    destroy() {
        this.close();
    }
}
