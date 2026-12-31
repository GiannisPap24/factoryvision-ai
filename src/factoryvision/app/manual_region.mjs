// The Python side supplies a metadata-free RGB preview. Only integer percentages go back.
export default function manualRegion({parentElement, data, setTriggerValue}) {
    const frame = parentElement.querySelector(".frame");
    const image = frame.querySelector("img");
    const box = frame.querySelector(".box");
    const roi = frame.querySelector(".roi");
    roi.hidden = !data.roi;
    box.style.boxShadow = data.roi ? "inset 0 0 0 1px #111827" : "";
    if (data.roi) {
        const [x,y,right,bottom] = data.roi;
        Object.assign(roi.style, {left:x+"%", top:y+"%", width:(right-x)+"%", height:(bottom-y)+"%"});
    }
    const status = parentElement.querySelector("output");
    image.alt = data.greek
        ? "Εικόνα χειροκίνητου ελέγχου. Επίλεξε περιοχή με τα παρακάτω ρυθμιστικά."
        : "Manual inspection frame. Select a region with the controls below.";
    const preview = "data:image/png;base64," + data.preview;
    if (image.src !== preview) image.src = preview;
    frame.style.width = data.width + "px";
    frame.style.aspectRatio = data.width + " / " + data.height;
    const paint = ([x, y, right, bottom]) => {
        Object.assign(box.style, {left:x+"%", top:y+"%", width:(right-x)+"%", height:(bottom-y)+"%"});
        status.textContent = data.greek
            ? `Αριστερά ${x}% · Πάνω ${y}% · Πλάτος ${right-x}% · Ύψος ${bottom-y}%`
            : "Left " + x + "% · Top " + y + "% · Width " +
            (right-x) + "% · Height " + (bottom-y) + "%";
    };
    paint(data.box);
    const point = event => {
        const rect = frame.getBoundingClientRect();
        const percent = value => Math.round(Math.min(1, Math.max(0, value))*100);
        return [percent((event.clientX - rect.left)/rect.width),
                percent((event.clientY - rect.top)/rect.height)];
    };
    let start = null;
    let pointer = null;
    const selection = event => {
        const [u,v] = point(event), [x,y] = start;
        return [Math.min(u,x), Math.min(v,y), Math.max(u,x), Math.max(v,y)];
    };
    frame.onpointerdown = event => {
        if (start || !event.isPrimary || event.button !== 0 || !image.naturalWidth) return;
        event.preventDefault();
        frame.setPointerCapture(event.pointerId);
        pointer = event.pointerId;
        start = point(event);
        // Keep the visual readout live without announcing every intermediate pixel.
        status.ariaLive = "off";
    };
    frame.onpointermove = event => {
        if (start && pointer === event.pointerId && frame.hasPointerCapture(pointer)) {
            paint(selection(event));
        }
    };
    frame.onpointerup = event => {
        if (!start || pointer !== event.pointerId || !frame.hasPointerCapture(pointer)) return;
        const chosen = selection(event);
        start = null;
        pointer = null;
        status.ariaLive = "polite";
        frame.releasePointerCapture(event.pointerId);
        const [x,y,r,b] = chosen;
        if (r-x < 1 || r-x > 75 || b-y < 1 || b-y > 75) {
            paint(data.box);
            status.textContent = data.greek
                ? "Αμετάβλητη επιλογή. Σχεδίασε περιοχή 1–75% σε κάθε άξονα."
                : "Selection unchanged. Draw a region spanning 1–75% on each axis.";
            return;
        }
        paint(chosen);
        setTriggerValue("region", chosen);
    };
    // Pinch zoom cancels the tentative drag. Ignore secondary pointers.
    frame.onpointercancel = frame.onlostpointercapture = event => {
        if (!start || pointer !== event.pointerId) return;
        start = null;
        pointer = null;
        status.ariaLive = "polite";
        paint(data.box);
    };
    return () => {
        frame.onpointerdown = frame.onpointermove = frame.onpointerup = null;
        frame.onpointercancel = frame.onlostpointercapture = null;
        status.ariaLive = "polite";
    };
}
