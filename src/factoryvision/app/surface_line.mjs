// The only pixels supplied here are those of the selected, bounded RGB crop.
export default function surfaceLine({parentElement, data, setTriggerValue}) {
    const frame = parentElement.querySelector(".line-frame");
    const image = frame.querySelector("img");
    const svg = frame.querySelector("svg");
    const paths = svg.querySelectorAll("polyline");
    const output = parentElement.querySelector("output");
    const {width, height, points, greek, editable, limit} = data;
    const source = "data:image/png;base64," + data.preview;
    if (image.src !== source) image.src = source;
    frame.style.width = Math.min(720, 480 * width / height) + "px";
    frame.style.aspectRatio = width + " / " + height;
    frame.setAttribute("role", editable ? "button" : "img");
    frame.setAttribute("aria-label", editable
        ? (greek ? "Σχεδίαση γραμμής. Βέλη για κίνηση, Enter για σημείο."
                 : "Draw a line. Arrow keys move, Enter adds a point.")
        : (greek ? "Αποθηκευμένη γραμμή στο απόσπασμα" : "Saved line on the crop"));
    frame.tabIndex = editable ? 0 : -1;
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    const draw = line => {
        const coords = line.map(([x, y]) => `${x + 0.5},${y + 0.5}`).join(" ");
        for (const path of paths) path.setAttribute("points", coords);
        for (const [which, point] of [["start", line[0]], ["end", line.at(-1)]]) {
            const dot = frame.querySelector("." + which);
            dot.hidden = !point;
            if (point) {
                dot.style.left = (point[0] + 0.5) * 100 / width + "%";
                dot.style.top = (point[1] + 0.5) * 100 / height + "%";
            }
        }
    };
    draw(points);
    output.textContent = "";
    if (!editable) return;
    const cursor = frame.querySelector(".cursor");
    const clamp = (x, y) => [Math.min(width - 1, Math.max(0, Math.floor(x))),
                             Math.min(height - 1, Math.max(0, Math.floor(y)))];
    let position = points.at(-1) || clamp(width / 2, height / 2);
    const locate = event => {
        const r = frame.getBoundingClientRect();
        return clamp((event.clientX - r.left) * width / r.width,
                     (event.clientY - r.top) * height / r.height);
    };
    const aim = point => {
        position = point;
        const [x, y] = point;
        cursor.hidden = false;
        cursor.style.left = (x + 0.5) * 100 / width + "%";
        cursor.style.top = (y + 0.5) * 100 / height + "%";
        output.textContent = `X ${x} · Y ${y}`;
    };
    let start = null, pointer = null, sent = false;
    const append = extra => {
        if (sent) return;
        const next = [...points, ...extra];
        if (next.length > limit || new Set(next.map(p => p.join(","))).size !== next.length) {
            draw(points);
            output.textContent = greek ? "Διάλεξε νέο σημείο ή αναίρεσε το τελευταίο."
                                       : "Choose a new point or undo the last one.";
            return;
        }
        draw(next);
        sent = true;
        setTriggerValue("edit", {revision: data.revision, extra});
    };
    frame.onpointerdown = event => {
        if (!event.isPrimary || event.button !== 0 || start || sent) return;
        frame.setPointerCapture(event.pointerId);
        pointer = event.pointerId;
        start = locate(event);
        aim(start);
    };
    frame.onpointermove = event => {
        if (event.pointerId !== pointer || !start) return;
        aim(locate(event));
        draw(points.length ? [...points, position] : [start, position]);
    };
    frame.onpointerup = event => {
        if (event.pointerId !== pointer || !start || !frame.hasPointerCapture(pointer)) return;
        const first = start;
        start = pointer = null;
        frame.releasePointerCapture(event.pointerId);
        const point = locate(event);
        const segment = !points.length && (first[0] !== point[0] || first[1] !== point[1]);
        append(segment ? [first, point] : [point]);
    };
    frame.onpointercancel = frame.onlostpointercapture = event => {
        if (event.pointerId !== pointer) return;
        start = pointer = null;
        draw(points);
        cursor.hidden = true;
    };
    frame.onfocus = () => aim(position);
    frame.onblur = () => { cursor.hidden = true; };
    if (frame.matches(":focus")) aim(position);
    frame.onkeydown = event => {
        if (start || sent || event.altKey || event.ctrlKey || event.metaKey) return;
        const move = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
        if (Object.hasOwn(move, event.key)) {
            event.preventDefault();
            const [dx, dy] = move[event.key];
            aim(clamp(position[0] + dx, position[1] + dy));
        } else if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            if (!event.repeat) append([position]);
        }
    };
    return () => {
        frame.onpointerdown = frame.onpointermove = frame.onpointerup = null;
        frame.onpointercancel = frame.onlostpointercapture = frame.onkeydown = null;
        frame.onfocus = frame.onblur = null;
        cursor.hidden = true;
    };
}
