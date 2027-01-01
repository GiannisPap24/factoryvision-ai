// Streamlit owns capture. This module only adjusts an existing, guarded track.
const PREVIEW = '[data-testid="stCameraInputWebcamComponent"]';
const SHUTTER = '[data-testid="stCameraInputButton"]';
const SESSION = Symbol.for("factoryvision.camera.sessions");
const ACTIVE_PANEL = Symbol.for("factoryvision.camera.panel");
const MODES = ["manual", "continuous", "single-shot", "none"];
const GROUPS = [["exposureMode", "exposureTime"], ["focusMode", "focusDistance"]];
const SIZES = [[640, 480], [1280, 720], [1920, 1080]];
const TIMEOUT = 5000;
const DISPLAY_INTERVAL = 1000;

function read(track, method) {
    try {
        const result = track[method]();
        return result && typeof result === "object" && !Array.isArray(result) ? result : null;
    } catch { return null; }
}

function numeric(key, value) {
    if (!Number.isFinite(value) || value < 0 || value > 1e9) return false;
    if (key === "width" || key === "height") return Number.isInteger(value) && value > 0;
    return key !== "frameRate" || value > 0;
}

function range(key, value) {
    if (!numeric(key, value?.min) || !numeric(key, value?.max) || value.max < value.min) return;
    if (value.step !== undefined && (!numeric(key, value.step) || value.step <= 0)) return;
    return {min: value.min, max: value.max, step: value.step};
}

function within(limits, value) {
    if (!limits || !Number.isFinite(value) || value < limits.min || value > limits.max) return false;
    if (!limits.step) return true;
    const steps = (value - limits.min) / limits.step;
    return Number.isSafeInteger(Math.round(steps)) && Math.abs(steps - Math.round(steps)) < 1e-6;
}

// Keep device identity and unknown strings out of the display and comparisons.
const NUMERIC = ["width", "height", "frameRate", "exposureTime", "focusDistance"];

function settings(track) {
    const current = read(track, "getSettings") ?? {};
    const actual = {};
    for (const key of NUMERIC) {
        if (numeric(key, current[key])) actual[key] = current[key];
    }
    for (const [mode] of GROUPS) {
        if (MODES.includes(current[mode])) actual[mode] = current[mode];
    }
    return actual;
}

export function describe(track, actual = settings(track)) {
    const caps = read(track, "getCapabilities") ?? {};
    const limits = {};
    for (const key of NUMERIC) limits[key] = range(key, caps[key]);
    for (const [mode] of GROUPS) {
        const list = caps[mode];
        if (Array.isArray(list) && list.length && list.every(m => MODES.includes(m))) {
            limits[mode] = MODES.filter(m => list.includes(m));
        }
    }
    return {actual, limits};
}

function baseline(actual) {
    const initial = {};
    if (actual.width && actual.height) Object.assign(initial, {width: actual.width, height: actual.height});
    for (const [mode, amount] of GROUPS) {
        if (actual[mode]) initial[mode] = actual[mode];
        if (actual[mode] === "manual" && amount in actual) initial[amount] = actual[amount];
    }
    return initial;
}

export function sessionFor(track) {
    return {
        track, initial: baseline(describe(track).actual), original: read(track, "getConstraints"),
        state: "idle", changes: {}, expected: {}, locked: false, pending: false,
    };
}

// A numeric control is offered only if the previous manual value can be restored.
export function choices(session, {actual, limits}) {
    const {initial, original, track} = session;
    const options = [];
    if (!original || typeof track.applyConstraints !== "function" ||
        (original.advanced !== undefined && !Array.isArray(original.advanced))) return options;
    function fits(width, height) {
        return within(limits.width, width) && within(limits.height, height);
    }
    if (fits(initial.width, initial.height) && fits(actual.width, actual.height)) {
        for (const [width, height] of SIZES) {
            if (fits(width, height) && (width !== actual.width || height !== actual.height)) {
                options.push({id: width + "x" + height, patch: {width, height}});
            }
        }
    }
    for (const [mode, amount] of GROUPS) {
        const supported = limits[mode] ?? [];
        if (![initial[mode], actual[mode]].every(m =>
            ["manual", "continuous"].includes(m) && supported.includes(m))) continue;
        if (initial[mode] === "manual" && !within(limits[amount], initial[amount])) continue;
        for (const m of ["manual", "continuous"]) {
            if (!supported.includes(m)) continue;
            const value = m === "manual" && limits[amount] ? amount : null;
            if (m === actual[mode] && !value) continue;
            options.push({id: mode + "-" + m, patch: {[mode]: m}, value});
        }
    }
    return options;
}

function compose(original, changes) {
    const constraints = {...original};
    const image = {};
    const replaced = new Set(Object.keys(changes));
    for (const [mode, amount] of GROUPS) if (mode in changes) replaced.add(amount);
    for (const key of replaced) delete constraints[key];
    for (const [key, value] of Object.entries(changes)) {
        if (key === "width" || key === "height") constraints[key] = {exact: value};
        else image[key] = value;
    }
    // Preserve native constraints unrelated to the selected controls.
    const advanced = [];
    if (Object.keys(image).length) advanced.push(image);
    for (const item of original.advanced ?? []) {
        const keep = Object.fromEntries(Object.entries(item).filter(([key]) => !replaced.has(key)));
        if (Object.keys(keep).length) advanced.push(keep);
    }
    if (advanced.length) constraints.advanced = advanced;
    else delete constraints.advanced;
    return constraints;
}

export function matches(expected, actual, video) {
    return Object.entries(expected).every(([key, value]) => actual[key] === value)
        && (!expected.width || (video.videoWidth === expected.width && video.videoHeight === expected.height));
}

function target(initial, changes) {
    const expected = {...initial};
    for (const [mode, amount] of GROUPS) if (mode in changes) delete expected[amount];
    return Object.assign(expected, changes);
}

export function begin(session, id, number, now) {
    if (session.pending || session.state === "timeout") return false;
    const {track, initial, changes} = session;
    const restoring = id === "restore";
    let next;
    if (restoring) {
        if (!Object.keys(changes).length && !session.locked) return false;
    } else {
        if (session.locked) return false;
        const info = describe(track);
        const choice = choices(session, info).find(item => item.id === id);
        if (!choice || (choice.value && !within(info.limits[choice.value], number))) return false;
        next = {...changes, ...choice.patch};
        for (const [mode, amount] of GROUPS) if (mode in choice.patch) delete next[amount];
        if (choice.value) next[choice.value] = number;
        session.changes = next;
    }
    Object.assign(session, {
        restoring, expected: restoring ? initial : target(initial, next),
        state: "applying", locked: true, pending: true, started: now, consecutive: 0,
    });
    function settle(state) {
        if (session.state !== "applying") return;
        session.state = state;
        session.pending = state === "checking";
    }
    try {
        // Restore the original policy, including any ideal or absent fields.
        // Forcing observed dimensions as exact would silently pin the preview.
        const result = track.applyConstraints(restoring ? session.original : compose(session.original, next));
        result.then(() => settle("checking"), () => settle("rejected"));
    } catch { settle("rejected"); }
    return true;
}

// A resolved promise can mean the driver silently skipped an advanced constraint.
// Require two subsequent frame callbacks with matching settings and dimensions.
export function check(session, video, actual, now, frame = false) {
    if (session.pending && now - session.started >= TIMEOUT) {
        session.state = session.state === "applying" ? "timeout" : "mismatch";
        session.pending = false;
    }
    if (session.state === "idle") return;
    const same = matches(session.expected, actual, video);
    if (session.state === "checking" && frame) {
        session.consecutive = same ? session.consecutive + 1 : 0;
        if (session.consecutive >= 2) {
            session.pending = session.locked = false;
            session.state = session.restoring ? "restored" : "verified";
            if (session.restoring) session.changes = {};
        }
    } else if (["verified", "restored"].includes(session.state) && !same) {
        session.state = "drift";
        session.locked = true;
    }
}

export function cadence(times) {
    if (times.length < 3) return null;
    const gaps = times.slice(1).map((t, i) => t - times[i]);
    if (gaps.some(gap => !Number.isFinite(gap) || gap <= 0)) return null;
    return {fps: 1000 * gaps.length / (times.at(-1) - times[0]), gap: Math.max(...gaps)};
}

// No browser media calls in rehearsal. The same constraint and verification
// logic runs against fabricated settings, including a silent driver refusal.
export function simulatedTrack(scenario) {
    const actual = {width: 1280, height: 720, frameRate: 30};
    const limited = scenario === "limited";
    if (!limited) Object.assign(actual, {
        exposureMode: "continuous", exposureTime: 120, focusMode: "continuous", focusDistance: 0.5,
    });
    const start = {...actual};
    return {
        get videoWidth() { return actual.width; },
        get videoHeight() { return actual.height; },
        getSettings: () => ({...actual}),
        getConstraints: () => ({height: {ideal: 720}}),
        getCapabilities: () => limited ? {} : {
            width: {min: 640, max: 1920}, height: {min: 480, max: 1080},
            frameRate: {min: 15, max: 60},
            exposureMode: ["manual", "continuous"], exposureTime: {min: 10, max: 600, step: 10},
            focusMode: ["manual", "continuous"], focusDistance: {min: 0, max: 2, step: 0.1},
        },
        async applyConstraints({width, height, advanced = []}) {
            if (!width && !advanced.length) {
                Object.assign(actual, start);
                return;
            }
            if (scenario === "reject") throw new Error();
            if (scenario === "ignore") return;
            if (width?.exact) Object.assign(actual, {width: width.exact, height: height.exact});
            Object.assign(actual, ...advanced);
        },
    };
}

function put(node, value) {
    if (node.textContent !== value) node.textContent = value;
}

function el(parent, tag, text, className) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    parent.append(node);
    return node;
}

function select(parent, title, values) {
    const label = el(parent, "label", title);
    const field = el(label, "select");
    for (const [id, text] of values) el(field, "option", text).value = id;
    return field;
}

function button(parent, text) {
    const node = el(parent, "button", text);
    node.type = "button";
    return node;
}

function panel(host, greek, simulation, onRequest) {
    const t = (en, gr) => greek ? gr : en;
    const unknown = t("Not reported", "Δεν αναφέρεται");
    const number = new Intl.NumberFormat(greek ? "el" : "en", {maximumFractionDigits: 9, useGrouping: false});
    const fmt = n => n === undefined ? unknown : number.format(n);
    const names = {
        continuous: t("Continuous auto", "Συνεχής αυτόματη"),
        manual: t("Manual", "Χειροκίνητη"),
        "single-shot": t("Single-shot auto", "Αυτόματη ανά λήψη"),
        none: t("No control", "Χωρίς ρύθμιση"),
        exposureMode: t("Exposure", "Έκθεση"), focusMode: t("Focus", "Εστίαση"),
        exposureTime: t("Exposure time", "Χρόνος έκθεσης"),
        focusDistance: t("Focus distance", "Απόσταση εστίασης"),
    };
    const resolution = t("Resolution", "Ανάλυση");
    const states = {
        idle: t("Choose a setting to change.", "Επίλεξε ρύθμιση για αλλαγή."),
        applying: t("Applying settings…", "Εφαρμογή ρυθμίσεων…"),
        checking: t("Waiting for matching frames…", "Αναμονή επιβεβαίωσης σε νέα καρέ…"),
        verified: t("Request matches the preview.", "Η προεπισκόπηση συμφωνεί με το αίτημα."),
        restored: t("Initial settings confirmed.", "Επιβεβαιώθηκαν οι αρχικές ρυθμίσεις."),
        rejected: t("Request rejected. Restore or stop the camera.", "Το αίτημα απορρίφθηκε. Κάνε επαναφορά ή σταμάτησε την κάμερα."),
        mismatch: t("Could not confirm settings. Restore or stop the camera.", "Οι ρυθμίσεις δεν επιβεβαιώθηκαν. Κάνε επαναφορά ή σταμάτησε την κάμερα."),
        drift: t("Settings changed unexpectedly. Restore or stop the camera.", "Οι ενδείξεις άλλαξαν. Κάνε επαναφορά ή σταμάτησε την κάμερα."),
        timeout: t("Camera did not respond. Stop and restart it.", "Η κάμερα δεν αποκρίνεται. Σταμάτησέ την και κάνε επανεκκίνηση."),
        readonly: t("Read only. No supported change can be verified.", "Μόνο προβολή. Δεν υπάρχει αλλαγή που μπορεί να επιβεβαιωθεί."),
        denied: t("Access denied. Choose another scenario.", "Άρνηση πρόσβασης. Επίλεξε άλλο σενάριο."),
        lost: t("Signal lost. Choose another scenario.", "Απώλεια σήματος. Επίλεξε άλλο σενάριο."),
        paused: t("Preview interrupted. Choose another scenario.", "Διακοπή προεπισκόπησης. Επίλεξε άλλο σενάριο."),
    };
    const container = el(host, simulation ? "div" : "details");
    if (!simulation) el(container, "summary", t("Camera Control Center", "Κέντρο ελέγχου κάμερας"));
    const body = el(container, "div", "", "fv-cc-body");
    const scene = simulation ? select(body, t("Simulated preview", "Προσομοιωμένη προεπισκόπηση"), [
        ["ready", t("Adjustable camera", "Ρυθμιζόμενη κάμερα")],
        ["limited", t("Missing capabilities", "Ελλιπείς πληροφορίες δυνατοτήτων")],
        ["reject", t("Driver rejects changes", "Απόρριψη αλλαγών")],
        ["ignore", t("Driver ignores changes", "Παράβλεψη αλλαγών")],
        ["denied", t("Permission denied", "Άρνηση πρόσβασης")],
        ["paused", t("Frozen preview", "Παγωμένη προεπισκόπηση")],
        ["lost", t("Disconnected camera", "Αποσυνδεδεμένη κάμερα")],
    ]) : null;
    const tools = el(body, "div", "", "fv-cc-tools");
    const tiles = el(tools, "dl");
    function card(name) {
        const card = el(tiles, "div");
        el(card, "dt", name);
        const dd = el(card, "dd");
        return {value: el(dd, "strong"), detail: el(dd, "span")};
    }
    const size = card(resolution), exposure = card(names.exposureMode), focus = card(names.focusMode);
    const timing = card(t("Preview timing", "Ρυθμός προεπισκόπησης"));
    const group = el(tools, "div", "", "fv-cc-row");
    const setting = select(group, t("Change setting", "Αλλαγή ρύθμισης"), []);
    const label = el(group, "label");
    const name = el(label, "span");
    const input = el(label, "input");
    input.type = "number";
    input.required = true;
    const actions = el(group, "div", "", "fv-cc-actions");
    const apply = button(actions, t("Apply change", "Εφαρμογή αλλαγής"));
    const restore = button(actions, t("Restore initial settings", "Επαναφορά αρχικών ρυθμίσεων"));
    const requested = el(tools, "div", "", "fv-cc-request");
    const support = el(tools, "details");
    el(support, "summary", t("Capabilities and limits", "Δυνατότητες και όρια"));
    const ranges = el(support, "div");
    el(support, "div", t("Numbers use browser units. Ranges do not guarantee a combination. Timing tracks the last 30 displayed frames, without checking image content.",
        "Οι τιμές έχουν τις μονάδες του περιηγητή. Οι συνδυασμοί εντός ορίων δεν είναι εγγυημένοι. Ο ρυθμός αφορά τα τελευταία 30 καρέ, χωρίς έλεγχο του περιεχομένου."));
    if (!simulation) el(tools, "div", t("Restore before leaving the preview or taking a photo if you need the original settings. Recheck framing and lighting after each change.",
        "Αν χρειάζεσαι τις αρχικές ρυθμίσεις, κάνε επαναφορά πριν τη λήψη ή την έξοδο. Έλεγξε ξανά το κάδρο και το φως μετά από κάθε αλλαγή."));
    const status = el(host, "div", "", "fv-cc-status");
    status.tabIndex = -1;
    status.setAttribute("role", "status");
    status.setAttribute("aria-atomic", "true");
    let list = [], info, signature;
    const dimensions = obj => obj.width && obj.height ? obj.width + " × " + obj.height : unknown;
    const bounds = limit => limit ? fmt(limit.min) + "–" + fmt(limit.max)
        + (limit.step ? t(" · step ", " · βήμα ") + fmt(limit.step) : "") : unknown;
    function phrase(obj) {
        const parts = [];
        if (obj.width) parts.push(dimensions(obj));
        for (const [mode, amount] of GROUPS) {
            if (obj[mode]) parts.push(names[mode] + " · " + names[obj[mode]]
                + (amount in obj ? " (" + fmt(obj[amount]) + ")" : ""));
        }
        return parts.join(" / ");
    }
    function edit() {
        apply.disabled = setting.disabled || !setting.value;
        const key = list.find(choice => choice.id === setting.value)?.value;
        label.hidden = !key;
        if (!key) return;
        const limit = info.limits[key];
        put(name, names[key] + " (" + bounds(limit) + ")");
        input.min = limit.min;
        input.max = limit.max;
        input.step = limit.step ?? "any";
        input.value = within(limit, info.actual[key]) ? info.actual[key] : "";
    }
    setting.onchange = edit;
    apply.onclick = () => {
        if (!label.hidden && !input.reportValidity()) return;
        onRequest(setting.value, input.valueAsNumber);
    };
    restore.onclick = () => {
        setting.value = "";
        edit();
        onRequest("restore");
    };

    function reset(reason) {
        host.hidden = !simulation;
        tools.hidden = true;
        signature = info = null;
        list = [];
        setting.replaceChildren();
        setting.value = "";
        input.value = "";
        for (const card of [size, exposure, focus, timing]) {
            put(card.value, "");
            put(card.detail, "");
        }
        put(ranges, "");
        put(requested, "");
        status.dataset.tone = "warn";
        put(status, reason ? states[reason] : "");
    }
    function render(session, current, rate, video = session.track) {
        const focused = document.activeElement;
        host.hidden = tools.hidden = false;
        info = current;
        const {actual, limits} = info;
        put(size.value, dimensions(actual));
        const reported = actual.frameRate ? fmt(actual.frameRate) + " fps" : unknown;
        const observed = dimensions({width: video.videoWidth, height: video.videoHeight});
        put(size.detail, observed !== unknown && observed !== dimensions(actual)
            ? t("Preview · ", "Προεπισκόπηση · ") + observed : reported);
        for (const [tile, [mode, amount]] of [[exposure, GROUPS[0]], [focus, GROUPS[1]]]) {
            put(tile.value, names[actual[mode]] ?? unknown);
            put(tile.detail, names[amount] + " · " + fmt(actual[amount]));
        }
        put(timing.value, rate ? fmt(Math.round(rate.fps * 10) / 10) + " fps" : t("Measuring…", "Μέτρηση…"));
        put(timing.detail, rate ? t("Longest gap · ", "Μέγιστο διάστημα · ") + fmt(Math.round(rate.gap)) + " ms" : "");
        const options = choices(session, info);
        const next = JSON.stringify([limits, options]);
        if (signature !== next) {
            signature = next;
            list = options;
            const availability = key => list.some(item => key in item.patch) ? "" : t(" · read only", " · μόνο προβολή");
            const lines = [resolution + " · " + bounds(limits.width) + " × " + bounds(limits.height) + availability("width"),
                t("Frame rate", "Ρυθμός καρέ") + " · " + bounds(limits.frameRate)];
            for (const [mode, amount] of GROUPS) {
                lines.push(names[mode] + " · " + (limits[mode]?.map(m => names[m]).join(", ") ?? unknown) + availability(mode),
                    names[amount] + " · " + bounds(limits[amount]));
            }
            put(ranges, lines.join("\n"));
            const previous = setting.value;
            setting.replaceChildren();
            el(setting, "option", t("Select a change", "Επίλεξε αλλαγή")).value = "";
            for (const item of list) el(setting, "option", phrase(item.patch)).value = item.id;
            setting.value = list.some(item => item.id === previous) ? previous : "";
            setting.parentElement.hidden = !list.length;
            edit();
        }
        group.hidden = !list.length && !session.locked && !Object.keys(session.changes).length;
        // A disabled button loses keyboard focus. Keep it on the local status
        // while waiting and return to a usable control only if still there.
        setting.disabled = input.disabled = session.locked || !list.length;
        apply.disabled = setting.disabled || !setting.value;
        restore.disabled = session.pending || session.state === "timeout" ||
            (!Object.keys(session.changes).length && !session.locked);
        const request = session.restoring ? session.initial : session.changes;
        put(requested, Object.keys(request).length ? t("Requested · ", "Αίτημα · ") + phrase(request) : "");
        const state = session.state === "idle" && !list.length ? "readonly" : session.state;
        status.hidden = !simulation && state === "idle";
        status.dataset.tone = session.locked || state === "readonly" ? "warn" : state === "idle" ? "idle" : "ok";
        let message = states[state];
        if (simulation && session.locked && !session.pending) {
            message = (state === "rejected" ? t("Request rejected.", "Το αίτημα απορρίφθηκε.")
                : t("Settings unconfirmed.", "Οι ρυθμίσεις δεν επιβεβαιώθηκαν."))
                + t(" Restore or change scenario.", " Κάνε επαναφορά ή άλλαξε σενάριο.");
        }
        put(status, message + (session.locked && !simulation ? t(" Capture paused.", " Λήψη σε παύση.") : ""));
        if ([apply, restore].includes(focused) && focused.disabled) status.focus({preventScroll: true});
        if (!session.pending && document.activeElement === status) {
            if (!setting.disabled) setting.focus();
            else if (!restore.disabled) restore.focus();
        }
    }
    return {scene, reset, render};
}

function rehearse(host, greek) {
    let session, timer;
    const rate = cadence(Array.from({length: 30}, (_, i) => i * 1000 / 30));
    const ui = panel(host, greek, true, (id, value) => {
        if (!session || !begin(session, id, value, performance.now())) return;
        tick();
    });
    function tick() {
        const info = describe(session.track);
        check(session, session.track, info.actual, performance.now(), true);
        ui.render(session, info, rate);
        if (session.pending) timer = setTimeout(tick, 100);
    }
    function restart() {
        clearTimeout(timer);
        const scenario = ui.scene.value;
        session = null;
        const blocked = ["denied", "lost", "paused"].includes(scenario);
        ui.reset(blocked ? scenario : "");
        if (blocked) return;
        session = sessionFor(simulatedTrack(scenario));
        tick();
    }
    ui.scene.onchange = restart;
    restart();
    return () => clearTimeout(timer);
}

export default function cameraCenter({parentElement, data}) {
    const host = parentElement.querySelector(".fv-camera-center");
    host.replaceChildren();
    const greek = data?.greek === true;
    if (data?.simulation === true) return rehearse(host, greek);
    const root = parentElement.closest(".st-key-fv-live-camera");
    if (!root || data?.simulation !== false) return;
    root[ACTIVE_PANEL]?.();
    // Keep an in-flight lock across language/theme rerenders of this native
    // widget. Weak keys never transfer a request to a replacement track.
    const sessions = root[SESSION] ??= new WeakMap();
    let preview, video, track, session, callback, disposed = false;
    let displayedState, lastDraw;
    const times = [];
    const ui = panel(host, greek, false, (id, value) => {
        const selected = session;
        refresh();
        if (!selected || selected !== session || !fresh()) return;
        if (begin(session, id, value, performance.now())) {
            times.length = 0;
            refresh();
        }
    });
    ui.reset();

    function fresh() {
        return times.length && performance.now() - times.at(-1) <= 2000;
    }
    function unbind() {
        if (session) session.consecutive = 0;
        if (callback != null) video.cancelVideoFrameCallback(callback);
        callback = null;
        displayedState = lastDraw = null;
        times.length = 0;
        session = video = track = preview = null;
        ui.reset();
    }
    function bind(wrapper, source, current) {
        preview = wrapper;
        video = source;
        track = current;
        if (!sessions.has(track)) sessions.set(track, sessionFor(track));
        session = sessions.get(track);
        function frame(now) {
            if (disposed || video !== source || track !== current) return;
            times.push(now);
            if (times.length > 30) times.shift();
            callback = source.requestVideoFrameCallback(frame);
            if (session.pending || times.length === 1) refresh(true);
        }
        callback = video.requestVideoFrameCallback(frame);
    }
    function refresh(frame = false) {
        if (disposed) return;
        const wrapper = root.querySelector(PREVIEW);
        const source = wrapper?.querySelector("video");
        const stream = source?.srcObject;
        const tracks = stream?.getVideoTracks?.() ?? [];
        const current = tracks.length === 1 ? tracks[0] : null;
        const live = wrapper?.hasAttribute("data-fv-live") && stream?.active &&
            current?.readyState === "live" && current.enabled && !current.muted &&
            source.readyState >= 2 && !source.paused && !document.hidden &&
            source.videoWidth && source.videoHeight && source.requestVideoFrameCallback &&
            source.cancelVideoFrameCallback;
        if (session && (!live || wrapper !== preview || video !== source || track !== current)) unbind();
        if (!live) return;
        const sameSession = Boolean(session);
        if (!session) bind(wrapper, source, current);
        const now = performance.now();
        const actual = session.state === "idle" ? undefined : settings(track);
        check(session, video, actual, now, sameSession && frame === true);
        preview.toggleAttribute("data-fv-adjusting", session.locked);
        // Check the shutter on every poll and click. Only refresh routine
        // readings once a second so layout and keyboard focus can settle.
        if (displayedState !== session.state || now - lastDraw >= DISPLAY_INTERVAL) {
            ui.render(session, describe(track, actual), cadence(times), video);
            displayedState = session.state;
            lastDraw = now;
        }
    }
    function beforeCapture(event) {
        const target = event.target.closest(SHUTTER)?.closest(PREVIEW);
        if (!target) return;
        refresh();
        if (target.hasAttribute("data-fv-adjusting")) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    }
    root.addEventListener("click", beforeCapture, true);
    const observer = new MutationObserver(refresh);
    observer.observe(root, {subtree: true, attributes: true, attributeFilter: ["data-fv-live"]});
    const timer = setInterval(refresh, 250);
    refresh();
    function dispose() {
        if (disposed) return;
        disposed = true;
        if (root[ACTIVE_PANEL] === dispose) delete root[ACTIVE_PANEL];
        observer.disconnect();
        clearInterval(timer);
        root.removeEventListener("click", beforeCapture, true);
        unbind();
    }
    root[ACTIVE_PANEL] = dispose;
    return dispose;
}
