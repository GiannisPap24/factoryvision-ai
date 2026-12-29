// The Python side supplies a metadata-free RGB preview. Only integer percentages go back.
export default function manualRegion({parentElement, data, setTriggerValue}) {
    const frame = parentElement.querySelector(".frame");
    const image = frame.querySelector("img");
    const box = frame.querySelector(".box");
    const status = parentElement.querySelector("output");
    const preview = "data:image/png;base64," + data.preview;
    if (image.src !== preview) image.src = preview;
    frame.style.width = data.width + "px";
    frame.style.aspectRatio = data.width + " / " + data.height;
    const paint = ([x, y, right, bottom]) => {
        Object.assign(box.style, {left:x+"%", top:y+"%", width:(right-x)+"%", height:(bottom-y)+"%"});
        status.textContent = "Left " + x + "% · Top " + y + "% · Width " +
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
    const selection = event => {
        const [u,v] = point(event), [x,y] = start;
        return [Math.min(u,x), Math.min(v,y), Math.max(u,x), Math.max(v,y)];
    };
    frame.onpointerdown = event => {
        if (!event.isPrimary || event.button !== 0 || !image.naturalWidth) return;
        event.preventDefault();
        frame.setPointerCapture(event.pointerId);
        start = point(event);
    };
    frame.onpointermove = event => {
        if (start && frame.hasPointerCapture(event.pointerId)) paint(selection(event));
    };
    frame.onpointerup = event => {
        if (!start || !frame.hasPointerCapture(event.pointerId)) return;
        const chosen = selection(event);
        start = null;
        frame.releasePointerCapture(event.pointerId);
        const [x,y,r,b] = chosen;
        if (r-x < 1 || r-x > 75 || b-y < 1 || b-y > 75) {
            paint(data.box);
            status.textContent = "Selection unchanged. Draw a region spanning 1–75% on each axis.";
            return;
        }
        paint(chosen);
        setTriggerValue("region", chosen);
    };
    frame.onlostpointercapture = () => {
        if (start) paint(data.box);
        start = null;
    };
    return () => {
        frame.onpointerdown = frame.onpointermove = frame.onpointerup = null;
        frame.onlostpointercapture = null;
    };
}
