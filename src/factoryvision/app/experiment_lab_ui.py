"""Synthetic geometry, CPU batches and bounded Windows controls. No model execution."""

import json
from html import escape
from io import BytesIO

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import experiment_review_ui, language, training_ui
from factoryvision.app.localized import st
from factoryvision.domain import experiment_lab as shapes
from factoryvision.domain import scratch_study
from factoryvision.domain.training_sources import fingerprint
from factoryvision.inference import experiment_lab as lab
from factoryvision.inference import study_controls
from factoryvision.inference import training_benchmark as benchmark

PREFIX = panel.PREFIX + "lab_"
BOOK = PREFIX + "versions"
STRATEGY = PREFIX + "strategy"
CAP = PREFIX + "budget"
PAUSE = PREFIX + "pause"
FAILED = PREFIX + "failed"
MODE = PREFIX + "mode"
CPU = "CPU batch rehearsal"
RECORD = PREFIX + "cpu_result"
GUARDS = "Windows stop checks"
GUARD_RESULT = PREFIX + "guard_result"
CHECKS = {
    "control": ("256 MiB limit", "80 MiB allocated"),
    "memory": ("64 MiB limit", "80 MiB denied"),
    "deadline": ("350 ms deadline", "Stopped on time limit"),
    "cancel": ("Automatic cancellation", "Cancelled"),
    "recovery": ("Fresh process", "Finished normally"),
}
STOPS = {
    "windows_required": "This exercise requires Windows.",
    "busy": "Another stop check was running when you tried. Retry after it finishes.",
    "cleanup_unconfirmed": (
        "Process cleanup could not be confirmed. Stop and ask the station administrator to "
        "check the application before restarting."
    ),
    "unexpected_result": "The expected control outcome could not be confirmed.",
    "incomplete_measurement": "The measurement was incomplete or outside the rehearsal limits.",
}
NAMES = {
    lab.ALL: "Compare all three",
    "standard": "Standard shapes",
    "slender": "Elongated shapes",
    "expanded": "Extended range",
}


def _decimal(ppm):
    value = f"{ppm / shapes.UNIT:.3f}"
    return value.replace(".", ",") if language.greek() else value


def _comparison(runs):
    cards = []
    for run in runs:
        result = run["validation"]
        overall = result["overall"]
        name = escape(language.label(NAMES[run["recipe"]["strategy"]]))
        width = 100 * overall["matches"] / overall["views"]
        breakdown = "".join(
            f"<dd>{escape(language.label(label))} <b>{item['matches']} / {item['views']}</b></dd>"
            for label, item in (
                ("Scratches", result["scratch"]),
                ("Compact marks", result["compact"]),
            )
        )
        cards.append(
            f"<div><dt>{name}</dt>"
            f"<dd><strong>{overall['matches']} / {overall['views']}</strong></dd>"
            f'<dd aria-hidden="true" class="fv-lab-track"><span style="width:{width:.2f}%">'
            f"</span></dd>{breakdown}"
            f"<dd>{escape(language.label('Mean IoU'))} "
            f"<b>{_decimal(overall['mean_ppm'])}</b></dd>"
            f"<dd>{escape(language.label('Shapes used'))} <b>{len(run['steps'])}</b></dd></div>"
        )
    st.html(language.Literal('<dl class="fv-lab-results">' + "".join(cards) + "</dl>"))


def _alignment(run, key):
    rows = [r for r in shapes.examples() if r["role"] == "validation"]
    idx = st.selectbox(
        "Validation example",
        range(len(rows)),
        format_func=lambda i: language.message(
            "{} · {} × {} px", i + 1, rows[i]["width"], rows[i]["height"]
        ),
        key=key + "example",
    )
    row = rows[idx]
    w, h = row["width"], row["height"]
    score, _, (sw, sh) = max(
        (shapes.overlap(w, h, step["shape"]), -i, step["shape"])
        for i, step in enumerate(run["steps"])
    )
    span = max(w, h, sw, sh)

    # Use one scale for both axes. Numbers below describe the same comparison in text.
    def box(a, b):
        return f'<span style="width:{90 * a / span:.3f}%;height:{90 * b / span:.3f}%"></span>'

    st.html(
        language.Literal(
            '<div class="fv-lab-overlay" aria-hidden="true">' + box(w, h) + box(sw, sh) + "</div>"
        )
    )
    st.caption(
        language.message(
            "Solid outline · {} × {} px example. Dashed outline · {} × {} px shape. IoU {}.",
            w,
            h,
            sw,
            sh,
            _decimal(score),
        )
    )


def _details(data):
    runs = data["runs"]
    key = PREFIX + data["report_sha256"]
    st.markdown("**Validation matches**")
    st.caption(
        "A match covers at least half the combined area of two centred boxes (IoU ≥ 0.50). "
        "These counts measure geometry only."
    )
    _comparison(runs)
    options = {r["recipe"]["strategy"]: r for r in runs}
    if len(options) > 1:
        selected = st.selectbox(
            "Inspect a strategy", options.keys(), format_func=NAMES.__getitem__, key=key + "run"
        )
    else:
        selected = data["selection"]
    run = options[selected]
    with st.expander("Shape search and validation examples"):
        st.caption(
            "Each step adds the shape with the greatest improvement in mean development IoU. "
            "Validation starts after the last step."
        )
        st.table(
            [
                {
                    "Step": i,
                    "Shape (px)": language.Literal(f"{s['shape'][0]} × {s['shape'][1]}"),
                    "Mean IoU": language.Literal(_decimal(s["development_mean_ppm"])),
                    "Matches": language.Literal(
                        f"{s['development_matches']} / {data['development_views']}"
                    ),
                }
                for i, s in enumerate(run["steps"], 1)
            ]
        )
        st.caption(
            "Stopped when no remaining shape improved the development score."
            if run["stop"] == "plateau"
            else "Reached the selected shape limit."
        )
        _alignment(run, key)
        st.caption("Strategy version · SHA-256")
        st.text(language.Literal(run["version_sha256"]))


def _restore(selection, budget):
    _discard()
    st.session_state[STRATEGY] = selection
    st.session_state[CAP] = budget


def _discard():
    st.session_state.pop(PAUSE, None)


def _clear():
    _discard()
    st.session_state.pop(BOOK, None)


def _advance():
    try:
        state = st.session_state
        state[PAUSE] = lab.advance(state[STRATEGY], state[CAP], state.get(PAUSE))
    except (ValueError, OSError, MemoryError):
        _discard()
        st.session_state[FAILED] = True


def _progress(checkpoint, budget):
    st.progress(
        checkpoint["round"] / budget,
        text=language.message(
            "Development step {} of {} · validation pending", checkpoint["round"], budget
        ),
    )
    for strategy, steps in checkpoint["traces"].items():
        last = steps[-1]
        st.caption(
            language.message(
                "{} · shapes used {} · mean IoU {} · {} of 96 matches",
                language.label(NAMES[strategy]),
                len(steps),
                _decimal(last["development_mean_ppm"]),
                last["development_matches"],
            )
        )
    if checkpoint["ready"]:
        st.info("Shape search complete. Run the experiment to check the validation views.")
    st.button("Discard progress", key=PREFIX + "discard", on_click=_discard)


def _history(book, active):
    if not book:
        return
    with st.expander(language.message("Session versions · {}", len(book))):
        st.caption(
            "Reopen a version to rebuild and check it. Changing task or signing out clears "
            "this list. Save the JSON and its digest separately to verify it later."
        )
        for (strategy, budget), digest in reversed(book.items()):
            st.button(
                language.message(
                    "{} · limit {} · {}", language.label(NAMES[strategy]), budget, digest[:10]
                ),
                key=PREFIX + "open_" + digest,
                on_click=_restore,
                args=(strategy, budget),
                disabled=(strategy, budget) == active,
            )
        st.button(
            "Clear session versions",
            key=PREFIX + "clear",
            on_click=_clear,
        )


def _download(root, name, digest, payload, *, blocked=None):
    deliver = panel.evidence_download(root, payload)

    def checked():
        if blocked and blocked():
            return b""
        return deliver()

    st.caption("Report digest · SHA-256")
    st.text(language.Literal(digest))
    st.download_button(
        "Download experiment (JSON)",
        checked if blocked else deliver,
        file_name=f"FactoryVision-lab-{name}-{digest[:10]}.json",
        key=PREFIX + "download_" + digest,
        mime="application/json",
        on_click="ignore",
    )


def _batches(root):
    st.caption(
        "Dataset V1 · Three passes over eight generated images. Each pass uses a new order. "
        "Check that batches of 2, 4 and 8 reproduce the same inputs on CPU. "
        "No validation images or models enter the batches."
    )
    source = st.selectbox(
        "Label format",
        training_ui.PROFILES.keys(),
        format_func=training_ui.PROFILES.__getitem__,
        key=PREFIX + "profile",
    )
    record = st.session_state.get(RECORD, {})
    if record.get("source_profile") != source:
        st.session_state.pop(RECORD, None)
    try:
        if st.button("Rehearse three epochs", key=PREFIX + "epochs", type="primary"):
            st.session_state.pop(RECORD, None)
            st.session_state[RECORD] = benchmark.rehearse_epochs(source)
        if RECORD not in st.session_state:
            return
        report = st.session_state[RECORD]
        digest = fingerprint({k: v for k, v in report.items() if k != "report_sha256"})
        current = benchmark.plan(source)["recipe"]["manifest_sha256"]
        if digest != report.get("report_sha256") or current != report.get("manifest_sha256"):
            raise ValueError("Stale rehearsal.")
    except (ValueError, OSError, MemoryError):
        st.session_state.pop(RECORD, None)
        st.warning("Batch verification stopped. Check the CPU environment and generated manifest.")
        return
    st.success("All nine passes matched the reference inputs for their epoch.")
    size = st.radio("Images per batch", benchmark.SIZES, horizontal=True, key=PREFIX + "size")
    rows = []
    for epoch in report["epochs"]:
        batch = next(item for item in epoch["batches"] if item["size"] == size)
        groups = " / ".join(" ".join(map(str, chunk)) for chunk in batch["chunks"])
        rows.append({"Epoch": epoch["epoch"], "Generated IDs": language.Literal(groups)})
    st.table(rows)
    st.caption(
        "Each slash separates batches. The JSON includes every size and the ordered tensor "
        "digest for each epoch. No weights were updated."
    )
    _download(
        root, "batches-" + source, digest, json.dumps(report, indent=2, sort_keys=True).encode()
    )


def _controls(root):
    draft = scratch_study.plan()
    recipe = study_controls.plan()["recipe_sha256"]
    st.caption(
        "Five short checks with synthetic processes. Windows will test two memory limits, "
        "a timeout, automatic cancellation after 250 ms and a fresh start. "
        "No dataset, model or GPU is used."
    )
    with st.expander("Proposed study limits"):
        proposal = draft["protocol"]["proposal"]
        st.write(
            language.message(
                "Draft only · {} development frames · up to {} updates · {} seconds · {} GiB.",
                draft["protocol"]["inputs"]["development_frames"],
                proposal["max_updates"],
                proposal["max_seconds"],
                proposal["max_private_bytes"] // 2**30,
            )
        )
        st.caption(
            "These smaller checks cannot verify the study budget. Source records, label review, "
            "group separation and separate approval are still required."
        )
        st.caption("Study protocol · SHA-256")
        st.text(language.Literal(draft["protocol_sha256"]))
        st.caption("Check recipe · SHA-256")
        st.text(language.Literal(recipe))
    if study_controls.cleanup_unconfirmed():
        st.session_state.pop(GUARD_RESULT, None)
        st.warning(STOPS["cleanup_unconfirmed"])
        return
    try:
        if st.button("Run Windows stop checks", key=PREFIX + "guards", type="primary"):
            st.session_state.pop(GUARD_RESULT, None)
            result = study_controls.run(recipe)
            if result["status"] == "STOPPED":
                st.session_state[GUARD_RESULT] = (None, result)
            else:
                st.session_state[GUARD_RESULT] = (result["report_sha256"], result)
        if GUARD_RESULT not in st.session_state:
            return
        digest, result = st.session_state[GUARD_RESULT]
        if digest is None:
            st.warning(STOPS[result["reason"]])
            if result["step"]:
                st.caption(
                    language.message("Stopped at {}", language.label(CHECKS[result["step"]][0]))
                )
            return
        payload = json.dumps(result, indent=2, sort_keys=True).encode()
        study_controls.verify(BytesIO(payload), digest)
    except (ValueError, KeyError, TypeError, OSError, MemoryError):
        st.session_state.pop(GUARD_RESULT, None)
        st.warning("Stop check unavailable. No verified report to download.")
        return
    st.success("5 of 5 checks passed. All five processes exited and their handles closed.")
    st.table(
        [
            {
                "Check": CHECKS[row["name"]][0],
                "Result": CHECKS[row["name"]][1],
                "Time (ms)": round(row["elapsed_us"] / 1000),
            }
            for row in result["observations"]
        ]
    )
    st.caption(
        "Elapsed times include cleanup. The report records peak process commit. "
        "Training remains unavailable."
    )
    _download(root, "windows-controls", digest, payload, blocked=study_controls.cleanup_unconfirmed)


def render(root):
    st.markdown("**5K.2 · Experiment Lab**")
    mode = st.radio(
        "Experiment type",
        ("Shape search", experiment_review_ui.MODE, CPU, GUARDS),
        horizontal=True,
        key=MODE,
    )
    if mode != GUARDS:
        st.session_state.pop(GUARD_RESULT, None)
    if mode != CPU:
        st.session_state.pop(RECORD, None)
    if mode == experiment_review_ui.MODE:
        _discard()
        experiment_review_ui.render(root, st.session_state.setdefault(BOOK, {}), _clear)
        return
    if mode == GUARDS:
        _discard()
        _controls(root)
        return
    if mode == CPU:
        _discard()
        _batches(root)
        return
    st.caption(
        "Synthetic boxes only. Compare shapes for long scratches and compact marks. "
        "No images, model weights or station records are used."
    )
    left, right = st.columns(2)
    with left:
        selection = st.selectbox(
            "Shape strategy",
            lab.CHOICES,
            format_func=NAMES.__getitem__,
            key=STRATEGY,
            on_change=_discard,
        )
    with right:
        st.session_state.setdefault(CAP, shapes.BUDGETS[-1])
        budget = st.selectbox("Maximum shapes", shapes.BUDGETS, key=CAP, on_change=_discard)
    st.caption(
        "60 generated pairs · 96 development views · 24 validation views. "
        "Both orientations of each example stay together."
    )
    book = st.session_state.setdefault(BOOK, {})
    active = (selection, budget)
    previous = book.get(active)
    checkpoint = st.session_state.get(PAUSE)
    with st.container(horizontal=True):
        start = st.button("Run synthetic experiment", key=PREFIX + "run", type="primary")
        if not previous and not start:
            st.button(
                "Advance one step",
                key=PREFIX + "step",
                on_click=_advance,
                disabled=bool(checkpoint and checkpoint["ready"]),
            )
    if st.session_state.pop(FAILED, False):
        st.warning("Progress could not be verified. Start a new search.")
    if not start and checkpoint:
        _progress(checkpoint, budget)
    elif not start and not previous:
        st.caption("Advance one step to inspect development. Changing settings discards progress.")
    if start or previous:
        _discard()
        try:
            data = lab.run(selection, budget, checkpoint=checkpoint)
            digest = data["report_sha256"]
            payload = json.dumps(data, indent=2, sort_keys=True).encode()
            lab.verify(BytesIO(payload), previous or digest)
        except (ValueError, OSError, MemoryError):
            book.pop(active, None)
            st.warning("Experiment unavailable. Recheck the generated inputs before repeating.")
        else:
            book[active] = digest
            if previous and start:
                st.success("Version reproduced. All recorded values match.")
            _details(data)
            _download(root, f"{selection}-{budget}", digest, payload)
    _history(book, active)
