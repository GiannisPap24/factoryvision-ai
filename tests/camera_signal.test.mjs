import assert from "node:assert/strict";
import { getEventListeners } from "node:events";
import test from "node:test";
import cameraSignal from "../src/factoryvision/app/camera_signal.mjs";

// Exercise the observer without requesting media or creating any frames.
function fixture(t, { supported = true, connected = true, greek = false, permissions } = {}) {
    let check, click, pending = null, clock = 0;
    const doc = new EventTarget();
    const status = { dataset: {} };
    t.mock.getter(globalThis, "navigator", () => ({ permissions }));
    globalThis.document = doc;
    globalThis.MutationObserver = class {
        observe() {}
        disconnect() {}
    };
    t.after(() => {
        delete globalThis.document;
        delete globalThis.MutationObserver;
    });
    t.mock.method(globalThis, "setInterval", fn => { check = fn; return 1; });
    t.mock.method(globalThis, "clearInterval", () => { check = null; });
    t.mock.method(performance, "now", () => clock);

    const track = Object.assign(new EventTarget(), { readyState: "live", enabled: true });
    const stream = Object.assign(new EventTarget(), {
        active: true, getVideoTracks: () => [track],
    });
    const video = Object.assign(new EventTarget(), {
        srcObject: connected ? stream : null, readyState: 4, videoWidth: 640, videoHeight: 480,
        requestVideoFrameCallback: supported ? fn => { pending = fn; return 0; } : undefined,
        cancelVideoFrameCallback: () => { pending = null; },
    });
    let live = false;
    const take = { closest: () => preview };
    const preview = {
        querySelector: () => video,
        contains: el => el === take,
        hasAttribute: () => live,
        toggleAttribute: (_, enabled) => { live = enabled; },
        removeAttribute: () => { live = false; },
    };
    const root = {
        querySelector: () => preview,
        addEventListener(type, fn, capture) {
            assert.equal(type, "click");
            assert.equal(capture, true);
            click = fn;
        },
        removeEventListener() { click = null; },
    };
    const fields = new Map(["exposure", "manual", "focus"].map(key =>
        [`[data-mode="${key}"]`, { textContent: "" }]));
    const modes = { hidden: true, querySelector: selector => fields.get(selector) };
    const parentElement = {
        closest: () => root,
        querySelector: selector => selector === ".fv-camera-modes" ? modes : status,
    };
    const dispose = cameraSignal({ parentElement, data: { greek } });
    return {
        video, stream, track, doc, dispose, status, root,
        rerender: next => cameraSignal({parentElement, data: {greek: next}}),
        labels: () => [...fields.values()].map(field => field.textContent),
        frame() { pending(clock); },
        advance(ms) { clock += ms; },
        poll() { check(); },
        clickBlocked(button = take) {
            let prevented = false, stopped = false;
            click({
                target: { closest: () => button },
                preventDefault() { prevented = true; },
                stopImmediatePropagation() { stopped = true; },
            });
            assert.equal(stopped, prevented);
            return stopped;
        },
        expect(state) {
            assert.equal(status.dataset.signal, state);
            assert.equal(live, state === "live");
            assert.equal(modes.hidden, !live);
            if (!live) assert.deepEqual(this.labels(), ["", "", ""]);
        },
        assertReleased() {
            assert.equal(live, false);
            assert.equal(modes.hidden, true);
            assert.deepEqual(this.labels(), ["", "", ""]);
            assert.deepEqual([check, click, pending], [null, null, null]);
        },
    };
}

test("overlapping language renders leave one signal observer and require a new frame", t => {
    const f = fixture(t);
    f.frame();
    f.expect("live");
    const release = f.rerender(true);
    assert.equal(getEventListeners(f.track, "mute").length, 1);
    f.dispose(); // Delayed cleanup for the old language.
    assert.ok(f.clickBlocked());
    f.frame();
    f.expect("live");
    assert.equal(f.status.textContent, "Ζωντανή προεπισκόπηση");
    release();
    f.assertReleased();
});

test("Greek labels preserve live, loss and shutter behavior", t => {
    const f = fixture(t, { greek: true });
    f.track.getSettings = () => ({ exposureMode: "continuous" });
    f.track.getCapabilities = () => ({ exposureMode: ["manual"] });
    f.frame();
    f.expect("live");
    assert.equal(f.status.textContent, "Ζωντανή προεπισκόπηση");
    assert.deepEqual(f.labels(), ["Συνεχής αυτόματη", "Διαθέσιμη", "Δεν αναφέρεται"]);
    f.track.readyState = "ended";
    f.poll();
    f.expect("lost");
    assert.match(f.status.textContent, /Απώλεια/);
    assert.ok(f.clickBlocked());
    f.dispose();
});

function cameraPermission(state) {
    return Object.assign(new EventTarget(), {
        state,
        change(next) {
            this.state = next;
            this.dispatchEvent(new Event("change"));
        },
    });
}

test("current modes and available controls stay separate and update only on live frames", t => {
    const f = fixture(t);
    let active = "continuous";
    const settings = t.mock.fn(() => ({
        exposureMode: active, focusMode: "none", deviceId: "private", groupId: "private",
    }));
    f.track.getSettings = settings;
    f.track.getCapabilities = () => ({ exposureMode: ["manual", "continuous"] });
    f.poll();
    assert.equal(settings.mock.callCount(), 0);
    f.frame();
    f.expect("live");
    assert.deepEqual(f.labels(), ["Continuous auto", "Available", "No control"]);
    active = "manual";
    f.advance(999);
    f.poll();
    assert.equal(settings.mock.callCount(), 1);
    f.advance(1);
    f.poll();
    assert.deepEqual(f.labels(), ["Manual", "Available", "No control"]);
    assert.equal(f.clickBlocked(), false);
    f.advance(1001);
    f.poll();
    f.expect("paused");
    assert.equal(settings.mock.callCount(), 2);
    f.frame();
    assert.equal(settings.mock.callCount(), 3);
    f.root.querySelector = () => null;
    f.poll();
    f.expect("still");
    f.dispose();
});

test("missing and malformed metadata cannot supply labels or break the shutter", t => {
    const f = fixture(t);
    const unknown = ["Not reported", "Not reported", "Not reported"];
    f.frame();
    assert.deepEqual(f.labels(), unknown);
    f.track.getSettings = () => ({ exposureMode: "__proto__", focusMode: "<camera>" });
    f.track.getCapabilities = () => ({ exposureMode: ["private"] });
    f.advance(1000);
    f.poll();
    assert.deepEqual(f.labels(), unknown);
    f.track.getSettings = () => { throw Error("unavailable"); };
    f.track.getCapabilities = () => ({ exposureMode: ["continuous"] });
    f.advance(1000);
    f.frame();
    f.poll();
    assert.deepEqual(f.labels(), ["Not reported", "Not listed", "Not reported"]);
    f.track.getSettings = () => ({ exposureMode: "single-shot", focusMode: "manual" });
    f.track.getCapabilities = () => { throw Error("unavailable"); };
    f.advance(1000);
    f.poll();
    assert.deepEqual(f.labels(), ["Single-shot auto", "Not reported", "Manual"]);
    assert.equal(f.clickBlocked(), false);
    f.dispose();
    f.assertReleased();
});

test("replacement tracks never inherit modes, even inside the polling interval", t => {
    const f = fixture(t);
    f.track.getSettings = () => ({ exposureMode: "manual", focusMode: "continuous" });
    f.frame();
    assert.deepEqual(f.labels(), ["Manual", "Not reported", "Continuous auto"]);
    const next = Object.assign(new EventTarget(), {
        readyState: "live", enabled: true, getCapabilities: () => ({ exposureMode: [] }),
    });
    f.stream.getVideoTracks = () => [next];
    f.poll();
    f.expect("starting");
    f.frame();
    assert.deepEqual(f.labels(), ["Not reported", "Not reported", "Not reported"]);
    f.dispose();
    f.assertReleased();
});

test("a pending prompt becomes denied and explains both recovery paths", async t => {
    const permission = cameraPermission("prompt");
    const query = t.mock.fn(async () => permission);
    const f = fixture(t, { connected: false, permissions: { query } });
    await Promise.resolve();
    f.advance(60000);
    f.poll();
    f.expect("waiting");
    permission.change("denied");
    f.expect("denied");
    assert.match(f.status.textContent, /^Camera access denied\n.*Upload.*Stop camera.*site settings.*Restart camera/);
    assert.ok(f.clickBlocked());
    permission.change("prompt");
    f.expect("waiting");
    assert.doesNotMatch(f.status.textContent, /denied/i);
    assert.deepEqual(query.mock.calls.map(call => call.arguments), [[{ name: "camera" }]]);
    f.dispose();
    assert.equal(getEventListeners(permission, "change").length, 0);
});

test("a pre-existing block is reported without a video track and never hides Clear photo", async t => {
    const permission = cameraPermission("denied");
    const f = fixture(t, { connected: false, permissions: { query: async () => permission } });
    await Promise.resolve();
    f.expect("denied");
    f.root.querySelector = () => null;
    f.poll();
    f.expect("still");
    assert.equal(f.status.textContent, "");
    assert.equal(f.clickBlocked({ closest: () => null }), false);
    f.dispose();
});

test("revoking access blocks capture immediately and a new grant needs a fresh frame", async t => {
    const permission = cameraPermission("granted");
    const f = fixture(t, { permissions: { query: async () => permission } });
    await Promise.resolve();
    f.frame();
    f.expect("live");
    permission.change("denied");
    f.expect("denied");
    f.frame();
    assert.ok(f.clickBlocked());
    permission.change("granted");
    f.expect("starting");
    f.frame();
    f.expect("live");
    f.dispose();
});

test("an unsupported camera permission query never implies denial or prevents live preview", async t => {
    const permissions = { query: async () => { throw new TypeError("Unsupported descriptor"); } };
    const f = fixture(t, { connected: false, permissions });
    await Promise.resolve();
    f.expect("waiting");
    f.video.srcObject = f.stream;
    f.poll();
    f.frame();
    f.expect("live");
    f.dispose();
});

test("a query resolving after switching to Upload leaves no listener or stale status", async t => {
    const permission = cameraPermission("denied");
    const query = Promise.withResolvers();
    const f = fixture(t, { connected: false, permissions: { query: () => query.promise } });
    f.dispose();
    query.resolve(permission);
    await query.promise;
    assert.equal(getEventListeners(permission, "change").length, 0);
    f.expect("waiting");
    f.assertReleased();
});

test("a fresh frame is required, even for clicks between timer checks", t => {
    const f = fixture(t);
    f.expect("starting");
    assert.ok(f.clickBlocked());
    f.frame();
    f.expect("live");
    assert.equal(f.clickBlocked(), false);
    f.advance(2001);
    assert.ok(f.clickBlocked());
    f.expect("paused");
    f.frame();
    f.expect("live");
    f.dispose();
    f.assertReleased();
});

test("a stalled preview is hidden without a click and resumes on fresh frames", t => {
    const f = fixture(t);
    f.frame();
    f.advance(2500);
    f.poll();
    f.expect("paused");
    f.frame();
    f.expect("live");
    f.dispose();
});

for (const [name, lose] of [
    ["ended", f => f.track.dispatchEvent(new Event("ended"))],
    ["inactive", f => f.stream.dispatchEvent(new Event("inactive"))],
    ["unplug before event", f => { f.stream.getVideoTracks = () => []; }],
    ["detached source", f => { f.video.srcObject = null; }],
    ["ended before event", f => { f.track.readyState = "ended"; }],
]) {
    test(name + " blocks the shutter but leaves Clear photo usable", t => {
        const f = fixture(t);
        f.frame();
        f.expect("live");
        lose(f);
        assert.ok(f.clickBlocked());
        f.expect("lost");
        assert.equal(f.clickBlocked({ closest: () => null }), false);
        f.dispose();
        f.assertReleased();
    });
}

test("mute, pause and visibility changes each require a new frame", t => {
    const f = fixture(t);
    for (const [target, prop, event] of [
        [f.track, "muted", "mute"],
        [f.video, "paused", "pause"],
        [f.doc, "hidden", "visibilitychange"],
    ]) {
        f.frame();
        f.expect("live");
        target[prop] = true;
        target.dispatchEvent(new Event(event));
        f.expect("paused");
        target[prop] = false;
        assert.ok(f.clickBlocked());
    }
    f.dispose();
});

test("camera without frame timing cannot enable capture", t => {
    const f = fixture(t, { supported: false });
    f.expect("unsupported");
    assert.ok(f.clickBlocked());
    f.dispose();
});

test("track replacement cannot reuse the previous frame time", t => {
    const f = fixture(t);
    f.frame();
    f.expect("live");
    const next = Object.assign(new EventTarget(), { readyState: "live", enabled: true });
    f.stream.getVideoTracks = () => [next];
    assert.ok(f.clickBlocked());
    f.expect("starting");
    f.frame();
    f.track.dispatchEvent(new Event("ended"));
    f.expect("live");
    f.dispose();
    next.dispatchEvent(new Event("ended"));
    f.assertReleased();
});
