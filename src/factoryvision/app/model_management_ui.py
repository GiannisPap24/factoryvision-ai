"""Version checks in Model Catalog with a separate, disposable switch exercise."""

from hashlib import sha256
from html import escape
from uuid import uuid4

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import model_management as management
from factoryvision.inference import model_registry as registry

PREFIX = "fv_model_center_"
OPEN = PREFIX + "open"
PLAN = PREFIX + "plan"
RESULT = PREFIX + "result"
TOKEN = PREFIX + "token"
OVERVIEW, COMPARE, PRACTICE = "Version record", "Compare an export", "Rehearse a rollback"


def clear():
    for key in list(st.session_state):
        if key.startswith(PREFIX):
            st.session_state.pop(key)


def _values(entries):
    # All values are package constants, validated registry projections or generated fixtures.
    def safe(value):
        return escape(language.label(value))

    pairs = "".join(f"<div><dt>{safe(k)}</dt><dd>{safe(v)}</dd></div>" for k, v in entries)
    st.html(language.Literal(f'<dl class="fv-model-values">{pairs}</dl>'))


def _record(record):
    source = record.experiment
    availability = "Verified files" if record.catalog.available else "Unavailable"
    _values(
        [
            ("Local artifacts", availability),
            ("Evidence status", source.status),
            ("Dataset", source.dataset),
        ]
    )
    st.caption(
        "File checks cannot confirm runtime compatibility. Only the registered version is "
        "listed for this method. Activation and live rollback are unavailable."
    )
    st.text(language.message("Artifact SHA-256 · {}", source.artifact_sha256))
    st.text(language.message("Evidence ID · {}", source.evidence_id))
    st.text(language.message("Recorded run · {}", source.run_id or language.label("Unavailable")))
    st.text(
        language.message(
            "Data revision · {}", source.dataset_revision or language.label("Unavailable")
        )
    )
    st.text(
        language.message(
            "Partition SHA-256 · {}", source.partition_sha256 or language.label("Unavailable")
        )
    )
    st.write(source.partition_scope)
    st.warning(source.evaluation_protocol)
    with st.expander("Results for this exact registration"):
        if source.metrics:
            for metric in source.metrics:
                label = "AUROC" if metric.name == "auroc" else language.label("Average precision")
                value = language.label(str(metric.value))
                st.text(language.Literal(f"{language.label(metric.scope)} · {label} · {value}"))
            st.caption(
                "Historical figures retain their original scope. No new evaluation or independent "
                "data clearance is recorded here."
            )
        else:
            st.info(source.missing_metrics_reason)
        st.caption("Evidence sources and fingerprints")
        for ref in source.sources:
            st.text(language.Literal(f"{ref.resource} · {ref.sha256}"))


def _comparison(root, records, selected):
    st.caption(
        "Use only an unchanged public 5B registry JSON from Version and recorded provenance. "
        "Never select weights, a dataset manifest or a private report."
    )
    model = selected.experiment.model_id
    upload = st.file_uploader(
        "Registry metadata to compare", type="json", max_upload_size=1, key=PREFIX + "file_" + model
    )
    previous = st.session_state.pop(RESULT, None)
    if upload is None:
        return
    if not 0 < upload.size <= management.MAX_BYTES:
        st.warning("Use a registry export up to 64 KiB.")
        return
    raw = upload.getvalue()
    identity = (model, sha256(raw).digest(), sha256(registry.json_bytes(selected)).digest())
    if st.button("Compare registry records", key=PREFIX + "check_" + model):
        outcome = management.compare_export(root, records, selected, raw)
    elif previous and previous[0] == identity:
        access.recheck(root)
        outcome = previous[1]
    else:
        return
    st.session_state[RESULT] = (identity, outcome)
    if outcome == management.MATCH:
        st.success(outcome)
    else:
        st.warning(outcome)
    if outcome in (management.MATCH, management.CHANGED):
        st.write("Verified files" if selected.catalog.available else "Unavailable")
        st.caption(
            "Only the public record was compared. Check the original file source and local "
            "dependencies before considering a runtime test."
        )


def clear_work():
    for key in (RESULT, PLAN, TOKEN):
        st.session_state.pop(key, None)


def _rehearse(root):
    st.info("Synthetic versions only. These steps never change the catalog or Inspect.")
    case = st.selectbox("Version scenario", management.CASES, key=PREFIX + "case")
    plan = st.session_state.get(PLAN)
    if plan is None or plan.case != case:
        plan = management.exercise(case)
        st.session_state[PLAN] = plan
        st.session_state[TOKEN] = uuid4().hex
    st.button("Reset version exercise", key=PREFIX + "reset", on_click=clear_work)
    if plan.restored:
        st.success("Version 2 and its original evidence are restored for this exercise.")
    elif plan.switched:
        st.success("Practice version 3 selected. Check the previous release before returning.")
    _values(
        [
            ("Current practice version", str(plan.current.generation)),
            (
                "Return to version" if plan.switched else "Proposed version",
                str(plan.target.generation),
            ),
            ("Input format", plan.current.input_format + " → " + plan.target.input_format),
        ]
    )
    with st.expander("Compare generated identities"):
        for title, release in (
            ("Current practice version", plan.current),
            ("Target version", plan.target),
        ):
            st.write(title)
            st.text(language.message("Model · {}", release.model))
            st.text(language.message("Data revision · {}", release.dataset))
            st.text(language.message("Model in evidence · {}", release.evidence_model))
            st.text(language.message("Data in evidence · {}", release.evidence_dataset))
    if plan.restored:
        return
    if plan.blocked:
        st.error(plan.blocked)
        st.caption("The current practice version is unchanged.")
        return
    st.caption("Files, input format, data clearance and evidence match the simulated target.")
    phase = PREFIX + "phase_" + st.session_state[TOKEN] + str(plan.switched)
    confirmed = st.checkbox(
        "I checked the simulated target and its evidence.", key=phase + "confirm"
    )
    if st.button(
        "Restore practice version 2" if plan.switched else "Switch to practice version 3",
        disabled=not confirmed,
        key=phase + "apply",
        type="primary",
    ):
        st.session_state[PLAN] = management.advance(root, plan, confirmed=confirmed)
        st.rerun()


def render(root, records, selected):
    with st.container(border=True, key="fv-model-center", gap="small"):
        st.subheader("Model Management Center")
        if access.can("operations"):
            task = st.radio(
                "Model task", (OVERVIEW, COMPARE, PRACTICE), horizontal=True, key=PREFIX + "task"
            )
        else:
            task = OVERVIEW
            st.caption("Comparison and rollback practice require a supervisor or local owner.")
        if task != PRACTICE:
            st.session_state.pop(PLAN, None)
            st.session_state.pop(TOKEN, None)
        if task != COMPARE:
            st.session_state.pop(RESULT, None)
        try:
            if task == PRACTICE:
                _rehearse(root)
            elif task == COMPARE:
                _comparison(root, records, selected)
            else:
                _record(selected)
        except registry.RegistryInvalid:
            clear_work()
            st.error("Version check failed. Reopen the catalog and check the package.")
