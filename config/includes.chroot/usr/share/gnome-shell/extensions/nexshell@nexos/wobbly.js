import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';

// Wobbly windows: while a window is dragged, a 4x4 net of springs lets the
// parts far from the pointer lag behind and jiggle; on release they settle.
// The net is the control grid of a bicubic Bézier patch, so the window bends
// smoothly instead of folding along tile edges.

const NET = 4;
const TILES = 20;
const STIFFNESS = 200; // 1/s²: how hard the window springs back
const DAMPING = 7; // 1/s: lower wobbles longer
const PULL = 1.6; // how much far corners trail the movement
const MAX_OFFSET = 160; // px
const REST = 0.15; // px: below this everywhere the window is flat again
const EFFECT_NAME = 'nex-wobbly';

function bernstein(t) {
    const s = 1 - t;
    return [s * s * s, 3 * t * s * s, 3 * t * t * s, t * t * t];
}

const WobblyEffect = GObject.registerClass(
class NexWobblyEffect extends Clutter.DeformEffect {
    _init() {
        super._init();
        this.set_n_tiles(TILES, TILES);
        this._offsets = new Float64Array(NET * NET * 2);
        this._velocities = new Float64Array(NET * NET * 2);
        this._weights = new Float64Array(NET * NET);
        this.setGrab(0.5, 0.5);
    }

    // Points near the pointer follow it exactly; farther ones trail more.
    setGrab(u, v) {
        for (let j = 0; j < NET; j++) {
            for (let i = 0; i < NET; i++) {
                const distance = Math.hypot(i / (NET - 1) - u, j / (NET - 1) - v);
                this._weights[j * NET + i] = Math.min(1, distance / 1.1) * PULL;
            }
        }
    }

    // dx/dy: how far the window moved since the last frame; dt in seconds.
    step(dx, dy, dt) {
        let energy = 0;
        for (let p = 0; p < NET * NET; p++) {
            const w = this._weights[p];
            for (let axis = 0; axis < 2; axis++) {
                const k = p * 2 + axis;
                this._offsets[k] -= (axis ? dy : dx) * w;
                // Semi-implicit Euler keeps the spring stable at low frame rates.
                this._velocities[k] += (-STIFFNESS * this._offsets[k] - DAMPING * this._velocities[k]) * dt;
                this._offsets[k] += this._velocities[k] * dt;
                this._offsets[k] = Math.max(-MAX_OFFSET, Math.min(MAX_OFFSET, this._offsets[k]));
                energy = Math.max(energy, Math.abs(this._offsets[k]), Math.abs(this._velocities[k]) * 0.05);
            }
        }
        this.invalidate();
        return energy;
    }

    vfunc_deform_vertex(width, height, vertex) {
        const bu = bernstein(Math.min(1, Math.max(0, vertex.x / width)));
        const bv = bernstein(Math.min(1, Math.max(0, vertex.y / height)));
        let x = 0, y = 0;
        for (let j = 0; j < NET; j++) {
            for (let i = 0; i < NET; i++) {
                const b = bu[i] * bv[j];
                const k = (j * NET + i) * 2;
                x += b * this._offsets[k];
                y += b * this._offsets[k + 1];
            }
        }
        vertex.x += x;
        vertex.y += y;
    }
});

export class Wobbly {
    constructor(settings) {
        this._settings = settings;
        this._interface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._states = new Map();
        this._signals = [
            [global.display, global.display.connect('grab-op-begin', (_display, window, op) => this._begin(window, op))],
            [global.display, global.display.connect('grab-op-end', (_display, window) => this._end(window))],
        ];
    }

    // The user's "reduce animation" choice, not St's effective value: GNOME also
    // turns animations off for software rendering (VMs), where wobbling still works.
    _enabled() {
        return this._settings.get_boolean('wobbly-windows') && this._interface.get_boolean('enable-animations');
    }

    _begin(window, op) {
        if (!window || !this._enabled() || (op !== Meta.GrabOp.MOVING && op !== Meta.GrabOp.KEYBOARD_MOVING &&
            op !== Meta.GrabOp.MOVING_UNCONSTRAINED))
            return;
        const actor = window.get_compositor_private();
        if (!actor)
            return;
        const [px, py] = global.get_pointer();
        const u = Math.min(1, Math.max(0, (px - actor.x) / Math.max(1, actor.width)));
        const v = Math.min(1, Math.max(0, (py - actor.y) / Math.max(1, actor.height)));
        let state = this._states.get(actor);
        if (!state) {
            const effect = new WobblyEffect();
            actor.add_effect_with_name(EFFECT_NAME, effect);
            const timeline = new Clutter.Timeline({actor, duration: 1000, repeat_count: -1});
            state = {actor, effect, timeline, x: actor.x, y: actor.y, time: GLib.get_monotonic_time()};
            state.frameId = timeline.connect('new-frame', () => this._tick(state));
            state.destroyId = actor.connect('destroy', () => this._stop(state, false));
            this._states.set(actor, state);
            timeline.start();
        }
        state.effect.setGrab(u, v);
        state.dragging = true;
    }

    _end(window) {
        const state = this._states.get(window?.get_compositor_private());
        if (state)
            state.dragging = false;
    }

    _tick(state) {
        const now = GLib.get_monotonic_time();
        const dt = Math.min(0.05, Math.max(0.001, (now - state.time) / 1e6));
        state.time = now;
        const {actor} = state;
        const dx = actor.x - state.x, dy = actor.y - state.y;
        state.x = actor.x;
        state.y = actor.y;
        // A jump (maximize, workspace switch) is not a drag: don't fling the window.
        const jump = Math.hypot(dx, dy) > Math.max(actor.width, actor.height) / 2;
        const energy = state.effect.step(jump ? 0 : dx, jump ? 0 : dy, dt);
        if (!state.dragging && energy < REST)
            this._stop(state, true);
    }

    _stop(state, removeEffect) {
        if (!this._states.has(state.actor))
            return;
        this._states.delete(state.actor);
        state.timeline.disconnect(state.frameId);
        state.timeline.stop();
        state.actor.disconnect(state.destroyId);
        if (removeEffect)
            state.actor.remove_effect(state.effect);
    }

    destroy() {
        for (const [object, id] of this._signals)
            object.disconnect(id);
        for (const state of [...this._states.values()])
            this._stop(state, true);
    }
}
