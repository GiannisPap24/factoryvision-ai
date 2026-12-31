"""Opt-in local download for a single manual metal case."""

from functools import partial

from factoryvision.app import language, surface_report
from factoryvision.app.localized import st
from factoryvision.inference import manual_store


def render(root, case):
    with st.expander("Quality report and inspection record", type="compact"):
        st.text(language.message("Report reference · {}", surface_report.reference(case)))
        if not case.has_crop:
            st.caption("The evidence window has closed. A new report cannot be issued.")
            return
        st.caption(
            "Two A4 pages in the current language. The unsigned draft contains observations, "
            "measurements and times. It excludes images, names and production codes."
        )
        if case.second is None:
            st.warning("No second observation is recorded. This draft cannot release a part.")
        else:
            st.caption("A second observation does not authorize product release.")
        greek = language.greek()
        locale = "el" if greek else "en"
        scope = case.version + "_" + locale
        if st.checkbox(
            "I may export this draft and will protect copies outside automatic retention.",
            key="manual_report_consent_" + scope,
        ):
            st.download_button(
                "Download draft PDF",
                data=manual_store.surface_download(
                    root, case.key, case.version, partial(surface_report.render, greek=greek)
                ),
                file_name=f"FactoryVision-metal-draft-{locale}.pdf",
                mime="application/pdf",
                on_click="ignore",
                key="manual_report_pdf_" + scope,
            )
            st.caption(
                "Check both pages and the reference. If the file is empty, refresh the case "
                "and check your access."
            )
