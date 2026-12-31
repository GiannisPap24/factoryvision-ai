import assert from "node:assert/strict";
import test from "node:test";

import mount, {
    begin, cadence, check, choices, describe, sessionFor, simulatedTrack,
} from "../src/factoryvision/app/camera_center.mjs";

const options = s => choices(s, describe(s.track));
const frame = (s, now = 100, video = s.track) => check(s, video, describe(s.track).actual, now, true);

async function apply(s, id, n) {
    assert.equal(begin(s, id, n, 0), true);
    assert.ok(s.pending && s.locked);
    frame(s);
    assert.equal(begin(s, "restore", null, 10), false);
    await Promise.resolve();
    assert.equal(s.state, "checking");
    frame(s);
    assert.ok(s.locked);
    frame(s);
    assert.equal(s.state, id === "restore" ? "restored" : "verified");
    assert.ok(!s.pending && !s.locked);
}

test("no write on attach, ranges and presets are enforced against current capabilities", () => {
    const track = simulatedTrack("ready");
    let writes = 0;
    track.applyConstraints = () => { writes++; };
    const s = sessionFor(track);
    assert.ok(options(s).find(opt => opt.id === "1920x1080"));
    assert.ok(!options(s).find(opt => opt.id === "1280x720"));
    for (const bad of [NaN, Infinity, -10, 0, 15, 610, "10", null]) {
        assert.equal(begin(s, "exposureMode-manual", bad, 0), false);
    }
    for (const key of ["restore", "1x1", "unknown", "constructor", "focusMode-none"]) {
        assert.equal(begin(s, key, 100, 0), false);
    }
    track.getCapabilities = () => ({});
    assert.equal(begin(s, "1920x1080", null, 0), false);
    assert.equal(writes, 0);
});

test("unknown strings, broken metadata, fixed or missing controls are read-only", () => {
    const limited = simulatedTrack("limited");
    assert.deepEqual(options(sessionFor(limited)), []);
    const track = simulatedTrack("ready");
    track.getCapabilities = () => ({
        focusMode: ["manual", "phantom", "continuous"], exposureMode: ["continuous"],
        exposureTime: {min: 0, max: 500, step: -1}, width: {min: 1, max: Infinity},
    });
    assert.deepEqual(options(sessionFor(track)), []);
    track.getSettings = () => ({width: -2, focusMode: "phantom", label: "private", height: NaN});
    assert.deepEqual(describe(track).actual, {});
    assert.doesNotMatch(JSON.stringify(describe(track)), /private|phantom/);
    for (const fn of ["applyConstraints", "getConstraints", "getSettings", "getCapabilities"]) {
        const broken = simulatedTrack("ready");
        broken[fn] = fn === "applyConstraints" ? undefined : () => { throw Error("private"); };
        assert.deepEqual(options(sessionFor(broken)), []);
    }
});

test("apply is cumulative, mode switches release manual values, restore keeps original policy", async () => {
    const track = simulatedTrack("ready");
    const initial = track.getSettings();
    const policy = {height: {ideal: 720}, facingMode: "user", advanced: [{zoom: 2, width: 1280}]};
    track.getConstraints = () => structuredClone(policy);
    const writes = [], update = track.applyConstraints;
    track.applyConstraints = c => {
        writes.push(c);
        return update({...c, advanced: c.advanced.filter(item => !item.zoom)});
    };
    const s = sessionFor(track);
    await apply(s, "640x480");
    await apply(s, "focusMode-manual", 0.3);
    await apply(s, "exposureMode-manual", 200);
    assert.deepEqual(writes.at(-1), {
        width: {exact: 640}, height: {exact: 480}, facingMode: "user",
        advanced: [{focusMode: "manual", focusDistance: 0.3, exposureMode: "manual", exposureTime: 200}, {zoom: 2}],
    });
    await apply(s, "exposureMode-continuous");
    assert.ok(!("exposureTime" in writes.at(-1).advanced[0]));
    await apply(s, "restore");
    assert.deepEqual(writes.at(-1), policy);
    assert.deepEqual(track.getSettings(), initial);
    assert.equal(begin(s, "restore", null, 0), false);
    await track.applyConstraints({advanced: [{focusMode: "manual"}]});
    frame(s);
    assert.equal(s.state, "drift");
    assert.ok(s.locked);
    await apply(s, "restore");
});

test("no promise or partial readback unlocks capture, including incorrect video dimensions", async () => {
    const s = sessionFor(simulatedTrack("ready"));
    begin(s, "1920x1080", null, 0);
    await Promise.resolve();
    frame(s);
    frame(s, 100, {videoWidth: 1280, videoHeight: 720});
    frame(s);
    assert.equal(s.state, "checking");
    frame(s);
    assert.equal(s.state, "verified");
    await s.track.applyConstraints({advanced: [{exposureMode: "manual"}]});
    frame(s);
    assert.equal(s.state, "drift");
    assert.ok(s.locked);
    await apply(s, "restore");
});

for (const [scenario, state] of [["reject", "rejected"], ["ignore", "mismatch"]]) {
    test(scenario + " blocks until explicit verified recovery", async () => {
        const s = sessionFor(simulatedTrack(scenario));
        begin(s, "exposureMode-manual", 150, 0);
        await Promise.resolve();
        frame(s);
        frame(s, 5000);
        assert.equal(s.state, state);
        assert.ok(s.locked);
        assert.equal(begin(s, "640x480", null, 6000), false);
        await apply(s, "restore");
    });
}

test("failed restoration does not claim success when original settings did not return", async () => {
    const s = sessionFor(simulatedTrack("ready"));
    await apply(s, "focusMode-manual", 0);
    s.track.applyConstraints = async () => {};
    begin(s, "restore", null, 0);
    await Promise.resolve();
    frame(s, 5100);
    assert.equal(s.state, "mismatch");
    assert.ok(s.locked);
});

test("late completion does not unlock or start another request", async () => {
    const s = sessionFor(simulatedTrack("ready"));
    const pending = Promise.withResolvers();
    s.track.applyConstraints = () => pending.promise;
    begin(s, "640x480", null, 0);
    frame(s, 5100);
    pending.resolve();
    await Promise.resolve();
    frame(s, 6000);
    assert.equal(s.state, "timeout");
    assert.equal(begin(s, "restore", null, 6100), false);
    assert.ok(s.locked);
});

test("cadence uses presented intervals only", () => {
    for (const invalid of [[], [10, 15], [2, 2, 5], [10, 30, 20], [3, NaN, 6]]) {
        assert.equal(cadence(invalid), null);
    }
    assert.deepEqual(cadence([0, 30, 65, 120]), {fps: 25, gap: 55});
});

// Mount the real controller against the same minimal boundary as the signal
// observer tests. No camera device, image data, browser permission or timers.
function fixture(t) {
    class Node {
        children = [];
        dataset = {};
        textContent = "";
        constructor(tag) { this.tag = tag; }
        append(node) { node.parentElement = this; this.children.push(node); }
        replaceChildren() { this.children = []; }
        setAttribute() {}
        find(tag) { return this.all().find(n => n.tag === tag || n.textContent === tag); }
        all() { return [this, ...this.children.flatMap(n => n.all())]; }
    }
    const host = new Node("host");
    let poll, click, pending;
    const stream = {active: true, getVideoTracks: () => [stream.current]};
    function connect() {
        stream.current = Object.assign(simulatedTrack("ready"), {enabled: true, readyState: "live"});
    }
    connect();
    const video = {
        videoWidth: 1280, videoHeight: 720, readyState: 4, srcObject: stream,
        requestVideoFrameCallback(fn) { pending = fn; return 0; },
        cancelVideoFrameCallback() { pending = null; },
    };
    const attrs = new Set(["data-fv-live"]);
    const preview = {
        querySelector: () => video,
        hasAttribute: key => attrs.has(key),
        toggleAttribute: (key, enabled) => enabled ? attrs.add(key) : attrs.delete(key),
    };
    const root = {
        querySelector: () => preview,
        addEventListener(type, fn, capture) { assert.ok(capture); click = fn; },
        removeEventListener() { click = null; },
    };
    const parentElement = {querySelector: () => host, closest: () => root};
    globalThis.document = {createElement: tag => new Node(tag)};
    globalThis.MutationObserver = class { observe() {} disconnect() {} };
    t.after(() => {
        delete globalThis.document;
        delete globalThis.MutationObserver;
    });
    t.mock.method(globalThis, "setInterval", fn => { poll = fn; return 1; });
    t.mock.method(globalThis, "clearInterval", () => { poll = null; });
    let clock = 200;
    t.mock.method(performance, "now", () => clock);
    const open = () => mount({parentElement, data: {simulation: false}});
    const dispose = open();
    return {
        host, video, attrs, stream, connect, open, dispose,
        frame: () => pending(clock),
        advance(ms) { clock += ms; },
        poll: () => poll(),
        closed: () => !click && !poll && pending == null,
        blocked() {
            let blocked = false;
            click({
                target: {closest: () => ({closest: () => preview})},
                preventDefault() { blocked = true; }, stopImmediatePropagation() {},
            });
            return blocked;
        },
        request() {
            const field = host.find("select");
            field.value = "640x480";
            field.onchange();
            host.find("Apply change").onclick();
        },
    };
}

test("routine readings settle between polls but clicks still detect drift immediately", async t => {
    const f = fixture(t);
    f.frame();
    const caps = t.mock.method(f.stream.current, "getCapabilities");
    for (let i = 0; i < 3; i++) {
        f.advance(250);
        f.poll();
    }
    assert.equal(caps.mock.callCount(), 0);
    f.advance(250);
    f.poll();
    assert.equal(caps.mock.callCount(), 1);
    f.request();
    assert.ok(f.blocked());
    await Promise.resolve();
    f.video.videoWidth = 640;
    f.video.videoHeight = 480;
    f.frame();
    f.frame();
    assert.equal(f.blocked(), false);
    f.video.videoHeight = 481;
    assert.ok(f.blocked());
    assert.ok(f.host.find("Settings changed unexpectedly. Restore or stop the camera. Capture paused."));
    f.dispose();
});

test("guard, interruption and rerender require two fresh frames on the same live track", async t => {
    const f = fixture(t);
    f.frame();
    assert.ok(!f.blocked());
    f.request();
    assert.ok(f.blocked());
    await Promise.resolve();
    f.video.videoWidth = 640;
    f.video.videoHeight = 480;
    f.frame();
    f.attrs.delete("data-fv-live");
    f.poll();
    assert.ok(f.host.hidden && !f.host.find("640 × 480"));
    f.attrs.add("data-fv-live");
    f.poll();
    f.frame();
    assert.ok(f.blocked());
    f.dispose();
    assert.ok(f.closed());
    const close = f.open();
    f.frame();
    assert.ok(f.blocked());
    f.frame();
    assert.ok(!f.blocked());
    assert.ok(f.host.find("Request matches the preview."));
    f.video.videoWidth = 641;
    assert.ok(f.blocked());
    f.stream.current.readyState = "ended";
    f.poll();
    assert.ok(f.host.hidden);
    close();
    assert.ok(f.closed());
});

test("a late cleanup cannot dismantle the replacement panel or drop an in-flight lock", async t => {
    const f = fixture(t);
    f.frame();
    f.request();
    const release = f.open();
    f.dispose();
    assert.ok(!f.closed());
    assert.ok(f.blocked());
    await Promise.resolve();
    f.video.videoWidth = 640;
    f.video.videoHeight = 480;
    f.frame();
    assert.ok(f.blocked());
    f.frame();
    assert.ok(!f.blocked());
    release();
    assert.ok(f.closed());
});

test("replaced preview never inherits the old pending write or confirmation", async t => {
    const f = fixture(t);
    f.frame();
    const promise = Promise.withResolvers();
    f.stream.current.applyConstraints = () => promise.promise;
    f.request();
    assert.ok(f.blocked());
    f.connect();
    f.poll();
    f.frame();
    promise.resolve();
    await Promise.resolve();
    f.frame();
    f.frame();
    assert.ok(!f.blocked());
    assert.ok(!f.host.find("Request matches the preview."));
    assert.ok(f.host.find("Restore initial settings").disabled);
    assert.deepEqual(f.stream.current.getSettings(), simulatedTrack("ready").getSettings());
    f.dispose();
});
