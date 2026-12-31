// No camera, browser permissions or image files. Test the public component callback.
import assert from "node:assert/strict";
import test from "node:test";

import manualRegion from "../src/factoryvision/app/manual_region.mjs";

for (const [greek, roi] of [
    [false, null], [true, null], [false, [5, 15, 85, 90]], [true, [5, 15, 85, 90]],
]) {
    const profile = roi ? "plate" : "standard";
    test(`Manual region keeps numeric coordinates and localizes feedback (${greek ? "el" : "en"}, ${profile})`, () => {
        let captured = null;
        const frame = {
            style: {},
            querySelector: selector => elements[selector],
            getBoundingClientRect: () => ({left: 10, top: 20, width: 200, height: 100}),
            setPointerCapture(id) { captured = id; },
            hasPointerCapture(id) { return id === captured; },
            releasePointerCapture() { captured = null; },
        };
        const img = {naturalWidth: 200};
        const output = {};
        const area = {style: {}};
        const elements = {".frame": frame, ".box": {style: {}}, ".roi": area, img, output};
        const changes = [];
        const close = manualRegion({
            parentElement: {querySelector: selector => elements[selector]},
            data: {greek, roi, width: 200, height: 100, preview: "", box: [10, 10, 20, 20]},
            setTriggerValue: (key, value) => changes.push([key, value]),
        });
        assert.match(img.alt, greek ? /^Εικόνα/ : /^Manual/);
        const expectedArea = roi ? {left: "5%", top: "15%", width: "80%", height: "75%"} : {};
        assert.equal(area.hidden, !roi);
        assert.deepEqual(area.style, expectedArea);
        assert.match(output.textContent, greek ? /^Αριστερά 10%/ : /^Left 10%/);
        const point = (clientX, clientY) => ({
            clientX, clientY, pointerId: 7, isPrimary: true, button: 0, preventDefault() {},
        });
        const original = output.textContent;
        frame.onpointerdown(point(30, 30));
        frame.onpointermove(point(100, 60));
        assert.equal(output.ariaLive, "off");
        assert.notEqual(output.textContent, original);
        frame.onlostpointercapture({pointerId: 8});
        assert.equal(output.ariaLive, "off");
        frame.onpointercancel({pointerId: 7});
        frame.onpointerup(point(100, 60));
        assert.equal(output.textContent, original);
        assert.equal(output.ariaLive, "polite");
        assert.deepEqual(changes, []);
        frame.onpointerdown(point(130, 90));
        frame.onpointerup(point(50, 40));
        assert.deepEqual(changes, [["region", [20, 20, 60, 70]]]);
        // Moving the retained crop must not move the reference measurement area.
        assert.deepEqual(area.style, expectedArea);
        assert.match(output.textContent, greek ? /Πλάτος 40%/ : /Width 40%/);
        frame.onpointerdown(point(10, 20));
        frame.onpointerup(point(210, 120));
        assert.equal(changes.length, 1);
        assert.match(output.textContent, greek ? /^Αμετάβλητη επιλογή/ : /^Selection unchanged/);
        close();
        assert.equal(frame.onpointerdown, null);
        assert.equal(frame.onpointercancel, null);
        assert.equal(frame.onlostpointercapture, null);
    });
}
