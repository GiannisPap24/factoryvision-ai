// Streamlit 1.66.1 owns the device and JPEG upload. This observer is read-only.
const PREVIEW = '[data-testid="stCameraInputWebcamComponent"]';
const SHUTTER = '[data-testid="stCameraInputButton"]';
const MAX_FRAME_AGE_MS = 2000;
const ACTIVE_OBSERVER = Symbol.for("factoryvision.camera.observer");
const modeNames = new Map([
    ["continuous", "Continuous auto"],
    ["single-shot", "Single-shot auto"],
    ["manual", "Manual"],
    ["none", "No control"],
]);
const UNKNOWN = "Not reported";

// Keep only known labels. A capability is separate from the current setting.
const greekModes = new Map([
    ["Continuous auto", "Συνεχής αυτόματη"],
    ["Single-shot auto", "Αυτόματη ανά λήψη"],
    ["Manual", "Χειροκίνητη"],
    ["No control", "Χωρίς ρύθμιση"],
    ["Not reported", "Δεν αναφέρεται"],
    ["Available", "Διαθέσιμη"],
    ["Not listed", "Δεν περιλαμβάνεται"],
]);

function showModes(panel, track, greek = false) {
    let exposure = UNKNOWN, focus = UNKNOWN, manual = UNKNOWN;
    if (track) {
        try {
            const settings = track.getSettings();
            exposure = modeNames.get(settings.exposureMode) ?? UNKNOWN;
            focus = modeNames.get(settings.focusMode) ?? UNKNOWN;
        } catch { /* Optional on some tracks. */ }
        try {
            const modes = track.getCapabilities().exposureMode;
            if (Array.isArray(modes) && modes.length && modes.every(mode => modeNames.has(mode))) {
                manual = modes.includes("manual") ? "Available" : "Not listed";
            }
        } catch { /* Missing capabilities say nothing about the active mode. */ }
    }
    for (const [key, label] of [["exposure", exposure], ["manual", manual], ["focus", focus]]) {
        const field = panel.querySelector(`[data-mode="${key}"]`);
        const text = track ? (greek ? greekModes.get(label) : label) : "";
        if (field.textContent !== text) field.textContent = text;
    }
    panel.hidden = !track;
}

const englishMessages = {
    waiting: "Waiting for camera access. Check site permissions or select Upload.",
    denied: "Camera access denied\nSelect Upload to use a file. To retry, select Stop camera, "
        + "allow camera access in site settings, then select Restart camera.",
    starting: "Waiting for a fresh frame. Keep the preview in view.",
    live: "Live preview",
    paused: "Preview interrupted. Capture paused until a fresh frame arrives.",
    lost: "Camera signal lost. Stop the camera, reconnect it and select Restart camera.",
    unsupported: "Frame monitoring unavailable. Select Upload or use a supported browser.",
    still: "",
};

const greekMessages = {
    waiting: "Αναμονή άδειας κάμερας. Έλεγξε τις άδειες ή επίλεξε Μεταφόρτωση.",
    denied: "Άρνηση πρόσβασης στην κάμερα\nΕπίλεξε Μεταφόρτωση για αρχείο. Για νέα προσπάθεια, "
        + "πάτησε Διακοπή κάμερας, επίτρεψε τη χρήση στις ρυθμίσεις του ιστοτόπου "
        + "και πάτησε Επανεκκίνηση κάμερας.",
    starting: "Αναμονή νέου καρέ. Διατήρησε ορατή την προεπισκόπηση.",
    live: "Ζωντανή προεπισκόπηση",
    paused: "Διακοπή προεπισκόπησης. Παύση λήψης μέχρι να φτάσει νέο καρέ.",
    lost: "Απώλεια σήματος κάμερας. Σταμάτησε την κάμερα, σύνδεσέ την ξανά και επίλεξε Επανεκκίνηση κάμερας.",
    unsupported: "Αδυναμία παρακολούθησης. Επίλεξε Μεταφόρτωση ή συμβατό πρόγραμμα περιήγησης.",
    still: "",
};

export default function cameraSignal({ parentElement, data }) {
    const greek = data?.greek === true;
    const messages = greek ? greekMessages : englishMessages;
    const status = parentElement.querySelector('[role="status"]');
    const modes = parentElement.querySelector(".fv-camera-modes");
    const headings = greek ? ["Έκθεση", "Χειροκίνητη έκθεση", "Εστίαση"]
        : ["Exposure", "Manual exposure", "Focus"];
    modes.querySelectorAll?.("dt").forEach((el, index) => { el.textContent = headings[index]; });
    modes.setAttribute?.("aria-label", greek ? "Ρυθμίσεις κάμερας από τον περιηγητή"
        : "Browser-reported camera modes");
    const root = parentElement.closest(".st-key-fv-live-camera");
    if (!root) {
        status.textContent = messages.unsupported;
        return;
    }
    // Streamlit can render a new locale before cleaning up the previous
    // component. Two observers must never rewrite the same status node.
    root[ACTIVE_OBSERVER]?.();

    let preview, video, stream, track, listeners, callback, permission;
    let lastFrame = null;
    let lastModeCheck = null;
    let ended = false;
    let disposed = false;

    // A missing track can also mean a pending prompt or an unavailable device.
    // Only the browser can confirm denial. Query once per mounted camera.
    async function watchPermission() {
        let result;
        try {
            result = await navigator.permissions.query({ name: "camera" });
        } catch {
            return; // Some browsers do not support the camera descriptor.
        }
        if (disposed) return;
        permission = result;
        permission.addEventListener("change", refresh);
        refresh();
    }

    function reset() {
        listeners?.abort();
        if (callback != null) video.cancelVideoFrameCallback(callback);
        preview?.removeAttribute("data-fv-live");
        if (!modes.hidden) showModes(modes, null);
        lastModeCheck = null;
        lastFrame = callback = null;
        ended = false;
    }

    function bind(nextPreview, nextVideo, nextStream, nextTrack) {
        reset();
        preview = nextPreview;
        video = nextVideo;
        stream = nextStream;
        track = nextTrack;
        if (!track) return;

        listeners = new AbortController();
        const options = { signal: listeners.signal };
        function lose() {
            ended = true;
            refresh();
        }
        function interrupt() {
            lastFrame = null;
            refresh();
        }
        track.addEventListener("ended", lose, options);
        stream.addEventListener("inactive", lose, options);
        stream.addEventListener("removetrack", lose, options);
        track.addEventListener("mute", interrupt, options);
        video.addEventListener("pause", interrupt, options);
        video.addEventListener("emptied", interrupt, options);
        document.addEventListener("visibilitychange", interrupt, options);

        if (!video.requestVideoFrameCallback || !video.cancelVideoFrameCallback) return;
        function frame(now) {
            if (options.signal.aborted || ended) return;
            callback = video.requestVideoFrameCallback(frame);
            lastFrame = now;
            if (!preview.hasAttribute("data-fv-live")) refresh();
        }
        callback = video.requestVideoFrameCallback(frame);
    }

    function signal() {
        if (!preview) return "still";
        if (permission?.state === "denied") {
            lastFrame = null;
            return "denied";
        }
        if (!track) return "waiting";
        if (ended || !stream.active || track.readyState !== "live") return "lost";
        if (callback == null) return "unsupported";
        if (track.muted || !track.enabled || video.paused || document.hidden ||
            video.readyState < 2 || !video.videoWidth || !video.videoHeight) {
            lastFrame = null;
            return "paused";
        }
        if (lastFrame == null) return "starting";
        return performance.now() - lastFrame > MAX_FRAME_AGE_MS ? "paused" : "live";
    }

    function refresh() {
        if (disposed) return false;
        const nextPreview = root.querySelector(PREVIEW);
        const nextVideo = nextPreview?.querySelector("video");
        const nextStream = nextVideo?.srcObject;
        const nextTrack = nextStream?.getVideoTracks?.()[0];
        // A removed source may disappear from getVideoTracks() before the
        // ended callback. Keep loss latched until the preview is remounted.
        if (nextPreview === preview && track && !nextTrack) {
            ended = true;
        } else if (nextPreview !== preview ||
            (!ended && (nextVideo !== video || nextStream !== stream || nextTrack !== track))) {
            bind(nextPreview, nextVideo, nextStream, nextTrack);
        }
        const state = signal();
        const live = state === "live";
        preview?.toggleAttribute("data-fv-live", live);
        if (status.dataset.signal !== state || status.textContent !== messages[state]) {
            status.dataset.signal = state;
            status.textContent = messages[state];
        }
        if (!live && !modes.hidden) {
            showModes(modes, null);
            lastModeCheck = null;
        } else if (live && (lastModeCheck === null || performance.now() - lastModeCheck >= 1000)) {
            lastModeCheck = performance.now();
            showModes(modes, track, greek);
        }
        return live;
    }

    // Recheck synchronously before React handles mouse, touch or keyboard clicks.
    function beforeCapture(event) {
        const button = event.target.closest(SHUTTER);
        if (!button?.closest(PREVIEW)) return; // Clear photo is a separate action.
        if (!refresh() || !preview.contains(button)) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    }

    root.addEventListener("click", beforeCapture, true);
    const observer = new MutationObserver(refresh);
    observer.observe(root, { childList: true, subtree: true });
    const timer = setInterval(refresh, 250);
    refresh();
    watchPermission();
    function dispose() {
        if (disposed) return;
        disposed = true;
        if (root[ACTIVE_OBSERVER] === dispose) delete root[ACTIVE_OBSERVER];
        permission?.removeEventListener("change", refresh);
        observer.disconnect();
        clearInterval(timer);
        root.removeEventListener("click", beforeCapture, true);
        reset();
    }
    root[ACTIVE_OBSERVER] = dispose;
    return dispose;
}
