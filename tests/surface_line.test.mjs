// Synthetic component events with an enlarged, non-square crop.
import assert from "node:assert/strict";
import test from "node:test";

import surfaceLine from "../src/factoryvision/app/surface_line.mjs";

function mount(points = [], extra = {}) {
    const edits = [];
    const element = () => ({
        style: {}, setAttribute(k, v) { this[k] = v; },
    });
    let capture;
    const paths = [element(), element()];
    const output = {};
    const svg = {...element(), querySelectorAll: () => paths};
    const children = {svg, img: {}, ".start": element(), ".end": element(), ".cursor": element()};
    const frame = {
        ...element(), matches: () => true,
        querySelector: name => children[name],
        getBoundingClientRect: () => ({left: 80, top: 20, width: 400, height: 200}),
        setPointerCapture(id) { capture = id; },
        hasPointerCapture(id) { return capture === id; },
        releasePointerCapture() { capture = undefined; },
    };
    const close = surfaceLine({
        parentElement: {querySelector: name => name === "output" ? output : frame},
        data: {points, width: 100, height: 50, preview: "", editable: true, greek: false,
               revision: "a", limit: 32, ...extra},
        setTriggerValue: (key, value) => edits.push([key, value]),
    });
    return {frame, children, edits, close, output, paths};
}

const point = (clientX, clientY) => ({clientX, clientY, pointerId: 7, isPrimary: true, button: 0});
const key = (frame, key) => frame.onkeydown({key, preventDefault() {}});

test("Drag gives two ordered crop pixels. Endpoints clamp and the overlay uses pixel centres", () => {
    const {frame, children, edits, close, paths} = mount();
    frame.onpointerdown(point(480, 220));
    frame.onpointermove(point(280, 120));
    assert.deepEqual(edits, []);
    assert.equal(paths[0].points, "99.5,49.5 50.5,25.5");
    frame.onpointerup(point(79, 10));
    assert.deepEqual(edits, [["edit", {revision: "a", extra: [[99,49], [0,0]]}]]);
    assert.equal(children.svg.viewBox, "0 0 100 50");
    assert.equal(paths[1].points, "99.5,49.5 0.5,0.5");
    key(frame, "Enter");
    assert.equal(edits.length, 1);
    close();
    assert.equal(frame.onkeydown, null);
    assert.equal(frame.onpointerdown, null);
});

test("Tap adds one point, cancel and other pointers never commit", () => {
    const {frame, edits, paths} = mount([[10, 4], [20, 7]]);
    frame.onpointerdown({...point(80, 20), isPrimary: false});
    frame.onpointerup(point(80, 20));
    frame.onpointerdown(point(280, 120));
    frame.onpointermove(point(350, 130));
    frame.onpointerup({...point(350, 130), pointerId: 8});
    frame.onpointercancel({pointerId: 7});
    assert.equal(paths[0].points, "10.5,4.5 20.5,7.5");
    assert.deepEqual(edits, []);
    frame.onpointerdown(point(280, 120));
    frame.onpointerup(point(280, 120));
    assert.deepEqual(edits, [["edit", {revision: "a", extra: [[50,25]]}]]);
});

test("Keyboard cursor survives redraw, rejects a duplicate, and moves one pixel", () => {
    const {frame, edits, output, children} = mount([[0, 0]], {greek: true});
    assert.match(frame["aria-label"], /Σχεδίαση/);
    assert.equal(children[".cursor"].hidden, false);
    key(frame, "ArrowLeft");
    key(frame, "Enter");
    assert.match(output.textContent, /Διάλεξε/);
    key(frame, "ArrowRight");
    key(frame, "ArrowDown");
    assert.equal(output.textContent, "X 1 · Y 1");
    key(frame, " ");
    assert.deepEqual(edits, [["edit", {revision: "a", extra: [[1,1]]}]]);
});

test("New marks respect the point bound and a saved overlay cannot send edits", () => {
    const points = Array.from({length: 32}, (_, x) => [x, 0]);
    const {frame, edits} = mount(points);
    key(frame, "ArrowRight");
    key(frame, "Enter");
    assert.deepEqual(edits, []);
    const saved = mount(points, {editable: false});
    assert.equal(saved.frame.role, "img");
    assert.equal(saved.frame.tabIndex, -1);
    assert.equal(saved.frame.onpointerdown, undefined);
    assert.equal(saved.frame.onkeydown, undefined);
    assert.equal(saved.paths[0].points.split(" ").length, 32);
});
