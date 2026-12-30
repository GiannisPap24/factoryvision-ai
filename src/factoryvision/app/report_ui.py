"""Session-local presentation of validated scalar reports and in-memory exports."""

from dataclasses import dataclass, field

from factoryvision.app import presentation
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference.batch import BatchReport
from factoryvision.inference.reporting import (
    LIMITATIONS,
    TIMING_SCOPE,
    ReportInvalid,
    ResearchReport,
    create_report,
    csv_bytes,
    json_bytes,
)


@dataclass(frozen=True)
class Exports:
    source: BatchReport = field(repr=False)
    report: ResearchReport
    csv: bytes = field(repr=False)
    json: bytes = field(repr=False)


def render(source: BatchReport) -> bool:
    try:
        bundle = st.session_state.get("batch_exports")
        if not isinstance(bundle, Exports) or bundle.source is not source:
            report = create_report(source)
            csv, json = (
                (csv_bytes(report), json_bytes(report)) if access.can("export") else (b"", b"")
            )
            bundle = Exports(source, report, csv, json)
            st.session_state["batch_exports"] = bundle
        report = bundle.report
        report.validate()
    except ReportInvalid:
        st.session_state.pop("batch_exports", None)
        st.error("Report validation failed. Downloads are unavailable; clear the batch and retry.")
        return False
    st.subheader("Quality Control Research Report")
    st.caption("Research inspection summary · Schema v1 · No industrial PASS/FAIL decision")
    if report.execution_status == "completed":
        st.success("Batch complete. Inspection does not establish product quality.")
    elif report.execution_status == "stopped":
        st.error("Batch stopped. Failed and skipped images have no anomaly decision.")
    else:
        st.warning("Batch complete with issues. Review rejected and failed images below.")
    with st.container(key="fv-report-summary", gap="small"):
        st.write(f"Category: {report.model.category} · Model: {report.model.name}")
        st.caption("Report: " + report.report_id)
        count = report.summary
        for column, label, value in zip(
            st.columns(4),
            ("Inspected", "Rejected", "Failed", "Skipped"),
            (
                count.inspected,
                count.rejected,
                count.failed,
                count.skipped,
            ),
            strict=True,
        ):
            column.metric(label, value, border=True)
        st.caption(
            f"Selected: {count.selected} · Accepted inputs: {count.accepted} · "
            f"Rejected: {count.rejected} · Failed: {count.failed}. "
            "Accepted means upload validation passed, not product quality."
        )
        values = [r.inference_ms for r in report.rows if r.status == "inspected"]
        if values:
            import statistics

            st.caption(
                "Model inference per successful image: "
                f"median {statistics.median(values):.2f} ms · "
                f"min {min(values):.2f} ms · max {max(values):.2f} ms"
            )
        else:
            st.caption("Model inference timing: unavailable; no successful images.")
        st.caption(f"Batch processing: {report.batch_duration_ms / 1000:.3f} s")
        st.caption(TIMING_SCOPE)
        st.write(report.model.scientific_status)
    with st.expander("Model provenance and score semantics"):
        st.write(report.model.score_label)
        st.write("Artifact version: SHA-256 of the registered frozen artifact")
        st.code(report.model.registered_artifact_sha256, language=None)
        st.caption(
            "Artifact identity observed in successful results."
            if values
            else "Registered identity only; no successful inference verified an artifact."
        )
        st.caption("Installed catalog SHA-256: " + report.model.catalog_sha256)
        st.write(
            "No validated binary threshold."
            if report.model.frozen_threshold is None
            else f"Frozen research threshold: {report.model.frozen_threshold:.17g} "
            "(score > threshold)"
        )
    if not access.can("export"):
        st.caption("Only supervisors can export inspection reports.")
    else:
        with st.container(border=True, key="fv-report-exports", gap="xsmall"):
            st.subheader("Export research results")
            left, right = st.columns(2)
            filename = "factoryvision-" + report.report_id
            left.download_button(
                "Download research CSV",
                access.download(bundle.csv),
                file_name=filename + ".csv",
                mime="text/csv; charset=utf-8",
                key="csv-" + report.report_id,
                on_click="ignore",
            )
            right.download_button(
                "Download research JSON",
                access.download(bundle.json),
                file_name=filename + ".json",
                mime="application/json",
                key="json-" + report.report_id,
                on_click="ignore",
            )
            st.caption(
                "Downloads contain safe image IDs, scalar results and research provenance only. "
                "No filenames, images or EXIF. Exporting does not rerun inference. "
                "The app writes no report files automatically; your browser saves only on request."
            )
    st.subheader("Image outcomes")
    st.caption(
        "Inspected: prediction available. Rejected: input invalid. "
        "Failed: inspection error. Skipped: not executed after a stop."
    )
    presentation.table(
        [
            {
                "Image": row.image_id,
                "Status": row.status,
                "Score": "null" if row.score is None else format(row.score, ".17g"),
                "Frozen threshold": "null"
                if row.threshold is None
                else format(row.threshold, ".17g"),
                "Research anomaly flag": row.research_anomaly_flag,
                "Interpretation": row.interpretation,
                "Model inference ms": "null"
                if row.inference_ms is None
                else format(row.inference_ms, ".17g"),
                "Error category": row.error_code,
            }
            for row in report.rows
        ],
        "report-results",
    )
    st.caption(
        "Table scalars use round-trip precision; CSV/JSON retain the same values. "
        "null means unavailable, never zero."
    )
    with st.expander("Scientific limitations", expanded=False):
        for limitation in LIMITATIONS:
            st.write(limitation)
    return True
