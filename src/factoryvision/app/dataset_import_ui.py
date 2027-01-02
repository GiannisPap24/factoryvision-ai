"""5K.1.2. Compare a whole generated batch before changing session metadata."""

from hashlib import sha256
from html import escape

from factoryvision.app import (
    dataset_allocation_ui,
    dataset_analytics_ui,
    dataset_balancing_ui,
    dataset_labels_ui,
    dataset_leakage_ui,
    language,
)
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app.localized import st
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_import as bulk
from factoryvision.inference import inspection_access as access

_PREFIX = panel.PREFIX + "bulk_"
_INPUT = _PREFIX + "input"
_LEDGER = _PREFIX + "ledger"
_DONE = _PREFIX + "done"
_FILES = _PREFIX + "files"
_EXPECTED = _PREFIX + "count"
MANUAL = "Select generated files"


def _reset():
    for key in list(st.session_state):
        if key.startswith(_PREFIX):
            st.session_state.pop(key, None)
    st.session_state[_INPUT] = bulk.FIRST


def _next():
    st.session_state.pop(_DONE, None)
    st.session_state.pop(_INPUT, None)


def _files(root, previous):
    st.caption(
        "Extract the example ZIP locally. Select only its unchanged JPG or PNG files. "
        "Names are visible in the picker. Unknown files are rejected before decoding."
    )
    st.download_button(
        "Download 12 generated images (ZIP)",
        panel.evidence_download(root, bulk.example_zip()),
        file_name="FactoryVision-generated-examples.zip",
        mime="application/zip",
        on_click="ignore",
        key=_PREFIX + "download",
    )
    expected = st.number_input(
        "Expected file count",
        1,
        ds.MAX_ITEMS,
        value=None,
        step=1,
        key=_EXPECTED,
        placeholder="1–12",
        help="Count the files before selection. Changing this number clears the picker.",
    )
    if expected is None:
        return ()
    chosen = st.file_uploader(
        "Generated images",
        type=["png", "jpg", "jpeg"],
        accept_multiple_files=True,
        max_upload_size=8,
        key=f"{_FILES}_{expected}",
    )
    if not chosen:
        return ()
    ds._check(len(chosen) <= ds.MAX_ITEMS, bulk.COUNT)
    # Streamlit can discard an unsupported or oversized sibling before Python sees it.
    if len(chosen) != expected:
        st.error(
            language.message(
                "Expected {} files · Received {}. Check the selection. No rows were added.",
                expected,
                len(chosen),
            )
        )
        return ()
    bulk.check_budget([upload.size for upload in chosen], len(previous))
    return tuple(upload.getvalue() for upload in chosen)


def _collection(entries):
    return language.message(
        "Files {} · Sources {} · Distinct parents {}",
        len(entries),
        len({e.sample.source for e in entries}),
        len({e.sample.parent for e in entries}),
    )


def _rows(rows):
    # No filenames, file content, error details or user fields enter the HTML.
    lines = []
    for number, row in enumerate(rows, 1):
        info = language.label("Unidentified file")
        if row.entry:
            sample = row.entry.sample
            info = language.message(
                "{} · Source {} · Parent {} · View {}",
                sample.code,
                sample.source,
                sample.parent,
                sample.view,
            )
        status = "ready" if row.reason in (bulk.READY, "Imported for practice") else "blocked"
        index = language.message("Row {}", number)
        lines.append(
            f'<li class="{status}"><strong>{escape(index)}</strong>'
            f"<span>{escape(info)}</span><strong>{escape(language.label(row.reason))}</strong></li>"
        )
    st.html(language.Literal('<ol class="fv-import-rows">' + "".join(lines) + "</ol>"))


def _preview(payloads, rows, key):
    options = {
        index: language.message("Row {} · {}", index + 1, row.entry.sample.code)
        for index, row in enumerate(rows)
        if row.entry
    }
    if not options:
        return
    with st.expander("Preview a recognized image"):
        selected = st.selectbox(
            "Preview row",
            options.keys(),
            format_func=options.__getitem__,
            key=_PREFIX + "preview_" + key,
        )
        entry = rows[selected].entry
        with st.container(width=320):
            st.image(
                payloads[selected],
                caption=language.Literal(
                    f"{entry.sample.code} · {entry.width} × {entry.height} px"
                ),
                alt="Generated practice image with a diagonal line",
                width="stretch",
            )


def render(root):
    st.markdown("**Bulk Dataset Import**")
    st.caption(
        "Practice with generated files only. Source and parent IDs come from the built-in "
        "examples. No study, proposal or model is changed."
    )
    previous = st.session_state.get(_LEDGER, ())
    st.markdown(language.message("**In this session** · {}", _collection(previous)))
    completed = st.session_state.get(_DONE)
    if completed:
        st.success(
            language.message("Practice import complete · Files added together {}.", completed)
        )
        _rows([bulk.Row("Imported for practice", entry) for entry in previous])
        samples = tuple(entry.sample for entry in previous)
        if st.toggle("Review imported labels", key=_PREFIX + "inspect_labels"):
            dataset_labels_ui.render(root, samples, prefix=_PREFIX + "labels_")
        if st.toggle("Check imported views for leakage", key=_PREFIX + "inspect_links"):
            dataset_leakage_ui.render(root, samples, prefix=_PREFIX + "links_")
        if st.toggle("Check imported plate counts", key=_PREFIX + "inspect_counts"):
            dataset_balancing_ui.review_import(root, samples, prefix=_PREFIX + "balance_")
        if st.toggle("Check split eligibility", key=_PREFIX + "inspect_roles"):
            dataset_allocation_ui.review_import(samples)
        if st.toggle("Show import analytics", key=_PREFIX + "inspect_analytics"):
            dataset_analytics_ui.render(root, samples=samples, prefix=_PREFIX + "analytics_")
        st.button("Check another batch", on_click=_next, key=_PREFIX + "next")
    else:
        _selection(root, previous)
    st.button("Reset import practice", on_click=_reset, key=_PREFIX + "reset")


def _selection(root, previous):
    case = st.selectbox(
        "Batch input",
        (*bulk.EXAMPLES, MANUAL),
        index=1 if previous else 0,
        key=_INPUT,
    )
    st.caption(
        "Up to 12 images · 8 MiB each · 32 MiB total before and after normalization · "
        "64–4096 px per side · 2.5 MP maximum."
    )
    try:
        payloads = _files(root, previous) if case == MANUAL else bulk.example(case)
        if not payloads:
            return
        report = bulk.preview(payloads, previous)
    except ds.Rejected as exc:
        st.error(str(exc))
        return
    if report.ready:
        st.success(
            language.message("Batch ready · {}", _collection([r.entry for r in report.rows]))
        )
    else:
        st.error(report.limit or bulk.BLOCKED)
    _rows(report.rows)
    # A previous click must never confirm a changed selection, order or history.
    key = sha256(
        bytes(item.sample.number for item in previous)
        + b":"
        + b"".join(
            sha256(data).digest() if row.entry else bytes(32)
            for data, row in zip(payloads, report.rows, strict=True)
        )
    ).hexdigest()
    _preview(payloads, report.rows, key)
    st.caption(
        "Import adds all rows together. Only practice metadata remains after import. "
        "Resetting or leaving this task clears it."
    )
    if st.button(
        "Import into practice session",
        type="primary",
        disabled=not report.ready,
        key=_PREFIX + "add_" + key,
    ):
        updated = bulk.import_session(payloads, previous)
        access.require(root, "export")
        st.session_state[_LEDGER] = updated
        st.session_state[_DONE] = len(payloads)
        st.rerun()
