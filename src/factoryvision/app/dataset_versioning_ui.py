"""Practice offline replay, record provenance or recover an approved 5K version."""

from html import escape

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import dataset_versioning_example as example
from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_versioning as service

PREFIX = panel.PREFIX + "versioning_"
PRACTICE, REPLAY, RECORD = MODES = (
    "Try an example",
    "Reproduce a version",
    "Record new provenance",
)


def _timeline(versions):
    lines = []
    for version in versions:
        name = language.message("Version {}", version.number)
        additions = language.message("Added {} · Total {}", version.added, version.total)
        dates = language.message("Created {} · Delete by {} UTC", version.created, version.deadline)
        lines.append(
            f'<li class="together"><strong>{escape(name)}</strong><span>{escape(dates)}</span>'
            f"<strong>{escape(additions)}</strong></li>"
        )
    st.html(
        language.Literal('<ol class="fv-import-rows fv-link-groups">' + "".join(lines) + "</ol>")
    )


def _practice():
    st.caption(
        "Six generated views, two versions. Change one detail to see when recovery stops. "
        "No study files or receipts are issued."
    )
    case = st.selectbox("Replay scenario", example.CASES, key=PREFIX + "case")
    st.markdown("**Reference records**")
    st.html(
        '<dl class="fv-source-readings"><div><dt>Source</dt><dd>10 / 20</dd></div>'
        "<div><dt>Release code</dt><dd>1 / 2</dd></div>"
        "<div><dt>Transform code</dt><dd>4 / 4</dd></div>"
        "<div><dt>Mapping code</dt><dd>7 / 8</dd></div></dl>"
    )
    changes = {
        example.RELEASE: "Source 20 · Release changed from 2 to 3.",
        example.TRANSFORM: "Source 20 · Transform changed from 4 to 5.",
        example.MAPPING: "Source 20 · Mapping changed from 8 to 9.",
    }
    if case in changes:
        st.caption(changes[case])
    versions = example.rehearse(case)
    st.success("Example reproduced · All six records match byte for byte.")
    _timeline(versions)


def _download(root, result, replay):
    if replay:
        st.success(
            language.message(
                "Version {} reproduced byte for byte · Records {}",
                result.revision,
                result.count,
            )
        )
        st.caption(
            "The recovered file contains thumbnails. Keep it "
            "private and respect the earliest deadline."
        )
        st.caption("Manifest SHA-256")
        st.text(ds._digest(result.manifest))
    else:
        st.info(
            "New provenance receipt. Keep its SHA-256 separately "
            "with the custodian before checking a copy."
        )
    st.caption("Provenance SHA-256")
    st.text(result.receipt)
    st.caption(language.message("Delete all files and copies by {} UTC.", result.deadline))
    name = f"v{result.revision}-{result.receipt[:12]}.json"
    st.download_button(
        "Download provenance record (JSON)",
        service.delivery(root, result),
        file_name="provenance-" + name,
        mime="application/json",
        key=PREFIX + "receipt_" + result.receipt,
        on_click="ignore",
    )
    if replay:
        st.download_button(
            "Download reproduced manifest (JSON)",
            service.delivery(root, result, manifest=True),
            file_name="recovered-" + name,
            mime="application/json",
            key=PREFIX + "manifest_" + result.receipt,
            on_click="ignore",
        )


def _private(root, replay):
    if replay:
        st.caption(
            "Start with the latest approved history. Use the "
            "separate provenance receipt for the version you need."
        )
    else:
        st.warning(
            "Only record a newly approved version. Never replace "
            "a missing receipt or create one to resolve a mismatch."
        )
    bundle = panel.review_inputs(root, PREFIX + ("recover_" if replay else "new_"))
    if bundle is None:
        return
    key, raw, options, history = bundle
    if len({v.rights for v in history.versions}) != 1:
        st.warning(service.RIGHTS_ERROR)
        return
    target = len(history.versions)
    if target > 6:
        with st.expander("Full version history"):
            _timeline(history.versions)
    else:
        _timeline(history.versions)
    if replay:
        target = st.selectbox(
            "Version to reproduce", range(1, target + 1), index=target - 1, key=key + "version"
        )
    key += f"_{target}_"
    previous = None
    if target > 1:
        previous = st.text_input("Parent provenance SHA-256", max_chars=128, key=key + "previous")
    expected = None
    if replay:
        expected = st.text_input("Target provenance SHA-256", max_chars=128, key=key + "expected")
    rights = st.number_input(
        "Current rights code",
        1,
        999999999,
        value=None,
        step=1,
        placeholder="Numeric code",
        key=key + "rights",
    )
    sources = sorted({row.source for row in history.rows[: history.versions[target - 1].total]})
    st.write(language.message("Required sources · {}", ", ".join(map(str, sources))))
    st.caption(
        "Enter one line per source. Use four numeric record codes "
        "separated by single spaces. Example for source 10 · 10 1 4 7"
    )
    codes = st.text_area(
        "Source, release, transform and label mapping",
        max_chars=service.MAX_CODES,
        key=key + "codes",
    )
    if (target > 1 and not ds._hex(previous)) or (replay and not ds._hex(expected)):
        st.info("Use the full 64 lowercase hexadecimal characters of each provenance receipt.")
        return
    if not codes or rights is None:
        return
    key += ds._digest(ds._serialize([previous, expected, rights, codes]))
    if not st.checkbox(
        "I checked current permission and the original source, transform and mapping records.",
        key=key + "verified",
    ):
        return
    params = dict(**options, previous=previous, rights=rights, codes=codes, confirmed=True)
    if replay:
        result = service.reproduce(root, raw, target=target, expected=expected, **params)
    else:
        if not st.checkbox(
            "The custodian approved the first recording for this exact version.",
            key=key + "approved",
        ):
            return
        result = service.record(root, raw, approved=True, **params)
    _download(root, result, replay)


def render(root):
    mode = st.radio("Version task", MODES, horizontal=True, key=PREFIX + "mode")
    st.caption(
        "A match checks recorded data only. It cannot verify "
        "licences, label quality or independence."
    )
    if mode == PRACTICE:
        _practice()
    else:
        _private(root, mode == REPLAY)
