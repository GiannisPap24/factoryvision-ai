"""Case-level human investigation and on-demand, descriptive Pareto views."""

from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from html import escape

from factoryvision.app import language, presentation
from factoryvision.app.localized import st
from factoryvision.inference import cause_analysis as analysis
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store, visual_store
from factoryvision.inference import root_cause as cause


def _token(*values):
    return sha256(repr(values).encode()).hexdigest()


def _attribution(revision):
    author = (
        language.message("{} ({})", revision.actor, language.label(revision.role))
        if revision.actor
        else language.label("Local owner")
    )
    return language.message(
        "{} · {} · {}",
        language.label(revision.finding.basis),
        author,
        visual_store.utc(revision.stamp),
    )


def _history(revisions):
    with st.expander(f"Cause history · {len(revisions)}", type="compact"):
        st.caption("Latest first. Only the current assessment contributes to the charts.")
        for index, rev in reversed(list(enumerate(revisions, 1))):
            finding = rev.finding
            st.markdown(f"**{index} · {finding.defect} · {finding.label}**")
            st.caption(_attribution(rev))


def _attempt(kind):
    st.session_state["cause_attempt_" + kind] = True


def pending(kind):
    if st.session_state.pop("cause_attempt_" + kind, False):
        return st.empty()
    return None


def stale(notice):
    if notice is not None:
        notice.warning("Assessment not saved. Check the current case and try again.")


def _editor(root, entry, kind, version, steps, key):
    suffix = " · " + kind
    st.caption(
        f"{kind} case {entry.key[:12]} · Changing case or workspace clears this draft. "
        "Save one change at a time. Saving a case clears other drafts, including repair uploads."
    )
    defects = entry.defect_options
    if len(defects) == 1:
        defect = defects[0]
        st.markdown(f"**Reported defect · {defect}**")
    else:
        st.caption("Identify the defect from your review. A model flag alone is insufficient.")
        defect = st.selectbox("Observed defect" + suffix, defects, index=None, key=key + "defect")
        if not defect:
            return
    key += _token(defect)
    status = st.selectbox("Cause status" + suffix, steps, index=None, key=key + "status")
    if not status:
        return
    key += _token(status)
    value = None
    if status != cause.UNKNOWN:
        value = st.selectbox(
            "Cause category" + suffix, cause.CAUSES, index=None, key=key + "category"
        )
        if not value:
            return
    basis_label = "Reason unresolved" if status == cause.UNKNOWN else "Evidence reviewed"
    basis = st.selectbox(
        basis_label + suffix, cause.BASIS[status], index=None, key=key + _token(value) + "basis"
    )
    if not basis:
        return
    finding = cause.Finding(defect, status, value, basis)
    if entry.causes and finding == entry.causes[-1].finding:
        st.info("This assessment is already current.")
        return
    key += _token(finding)
    if status == cause.CONFIRMED:
        notice = "I reviewed the evidence and confirm this cause for this defect."
    elif status == cause.SUSPECTED:
        notice = "I am recording a hypothesis that still needs verification."
    else:
        notice = "I reviewed this defect and its cause remains unknown."
    st.write(f"{defect} · {finding.label} · {basis}")
    st.caption(
        "Saved with the case until expiry or deletion. Earlier assessments stay in history. "
        "The first save upgrades this store beyond older versions."
    )
    if not access.actor():
        st.caption("Owner workspace · Unencrypted local storage.")
    ok = st.checkbox(notice + suffix, key=key + "ok")
    if st.button(
        "Save assessment" + suffix,
        key=key + "save",
        disabled=not ok,
        on_click=_attempt,
        args=(kind,),
        type="primary",
    ):
        store = manual_store if kind == "Manual" else visual_store
        store.investigate(root, entry.key, version, finding, acknowledged=ok)
        jump = "manual_jump" if kind == "Manual" else "fv_follow_selection"
        st.session_state[jump] = entry.key
        st.session_state["cause_receipt"] = entry.key
        st.rerun()


def _focus_result():
    # Static destination only. Neither case IDs nor user-entered codes enter this script.
    st.html(
        """<script>
        requestAnimationFrame(() => requestAnimationFrame(() => {
            const target = document.querySelector('.st-key-fv-cause-target');
            if (target) {
                target.setAttribute('tabindex','-1');
                target.focus({preventScroll:true});
                target.scrollIntoView({block:'center', behavior:'instant'});
            }
        }));
        </script>""",
        unsafe_allow_javascript=True,
    )


def case_panel(root, entry, token=None):
    if not entry.defect_options:
        return
    kind = "Manual" if token is None else "Visual"
    version = entry.version if token is None else token
    key = "cause_" + _token(kind, entry.key, version)
    opened = st.session_state.pop("cause_focus_" + kind, None) == entry.key
    saved = st.session_state.get("cause_receipt") == entry.key
    if opened or saved:
        with st.container(key="fv-cause-target"):
            st.markdown("**Cause assessment**")
            if saved:
                st.session_state.pop("cause_receipt")
                st.success(f"Assessment saved for {kind.lower()} case {entry.key[:12]}.")
            else:
                st.caption(f"{kind} case {entry.key[:12]} · Opened from root cause analysis")
            _focus_result()
    else:
        st.markdown("**Cause assessment**")
    if entry.causes:
        latest = entry.causes[-1]
        st.write(f"{latest.finding.defect} · {latest.finding.label}")
        st.caption(_attribution(latest))
        _history(entry.causes)
    else:
        st.caption("Not assessed. No cause has been attributed.")
    steps = cause.options(entry.causes, cause.editor_role())
    if not steps:
        if cause.editor_role() == "operator":
            st.caption("A supervisor is required to revise this assessment.")
        return
    if len(entry.causes) >= cause.MAX_REVISIONS:
        st.caption("Cause history full. All assessments remain available.")
        return
    if st.toggle("Investigate cause · " + kind, key=key + "open"):
        with st.container(border=True, gap="small"):
            _editor(root, entry, kind, version, steps, key)


def _coverage(cases):
    counts = Counter(r.status for r in cases)
    cells = "".join(
        f"<div><dt>{status}</dt><dd>{counts[status]}</dd>"
        f"<dd>{counts[status] / len(cases):.1%}</dd></div>"
        for status in (cause.CONFIRMED, cause.SUSPECTED, cause.UNKNOWN, cause.UNASSESSED)
    )
    st.html(f'<dl class="fv-station" aria-label="Current cause status">{cells}</dl>')
    linked = [c.production for c in cases if c.production]
    assessed = len(cases) - counts[cause.UNASSESSED]
    st.caption(
        f"Assessed {assessed}/{len(cases)} · Production codes {len(linked)}/{len(cases)} · "
        f"Distinct linked items {len({item.item for item in linked})}"
    )
    st.caption(
        "Unknown means investigated without attribution. Different views and saved cases "
        "can describe the same item. Counts are per case."
    )


def _table(title, headings, rows):
    head = "".join(f'<th scope="col">{escape(language.label(h))}</th>' for h in headings)
    # Rows may contain station codes identical to translatable labels.
    st.html(
        language.Literal(
            f'<table class="fv-causes" aria-label="{escape(language.label(title))}">'
            f"<thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )
    )


def _pareto(ranks, measure):
    rows = []
    total = ranks[-1].cumulative
    for rank in ranks:
        width = 100 * rank.count / ranks[0].count
        percent = language.label(f"{rank.cumulative / total:.1%}")
        rows.append(
            f'<tr><th scope="row">{escape(language.label(rank.label))}'
            f'<span aria-hidden="true" style="width:{width:.2f}%"></span></th>'
            f"<td>{rank.count}</td><td>{percent}</td></tr>"
        )
    _table("Pareto · " + measure, (measure, "Cases", "Running %"), rows)


def _groups(cases, measure, label, dimension, key):
    groups = analysis.associations(cases, measure, label, dimension)
    matched = sum(g.matches for g in groups)
    total = sum(analysis.category(c, measure) == label for c in cases)
    st.caption(
        f"{label} · {matched}/{total} matching cases have production codes. "
        f"{total - matched} omitted from grouping."
    )
    if not matched:
        st.info("No matching cases have production codes for this breakdown.")
    if not groups:
        return
    offset = 0
    if len(groups) > 10:
        offset = 10 * (
            st.number_input(
                "Group page",
                1,
                (len(groups) + 9) // 10,
                step=1,
                key=key + "page" + str(len(groups)),
            )
            - 1
        )
    first = "Product / lot" if dimension == "Production lot" else dimension
    rows = [
        f'<tr><th scope="row">{escape(g.label)}</th><td>{g.matches} / {g.total}</td>'
        f"<td>{g.covered} / {g.total}</td></tr>"
        for g in groups[offset : offset + 10]
    ]
    coverage = "Typed" if measure == analysis.DEFECTS else "Assessed"
    _table("Production associations", (first, "Match", coverage), rows)
    st.caption(
        (
            "Typed counts cases with a reported defect type. "
            if measure == analysis.DEFECTS
            else "Assessed counts all investigations, including unknown causes. "
        )
        + "Each denominator includes all eligible cases in that group and scope. "
        "Counts cannot establish a production defect rate or identify a cause."
    )


def _jump_locked():
    return (
        st.session_state.get("fv_reports_area") == "Statistics" and presentation.navigation_locked()
    )


def _jump(row):
    if _jump_locked():
        return
    if st.session_state.get("fv_reports_area") == "Statistics":
        st.session_state["fv_reports_area"] = "Daily work"
    if row.source == "Manual":
        st.session_state.update(manual_open=True, manual_jump=row.key)
    else:
        st.session_state.update(
            fv_visual_open=True,
            fv_library_filters=False,
            fv_work_queue="All cases",
            fv_follow_selection=row.key,
        )
    st.session_state["cause_jump_" + row.source] = (row.key, row.version)
    st.session_state["fv_reports_focus"] = row.source.lower()


def jump_valid(kind, entries):
    expected = st.session_state.pop("cause_jump_" + kind, None)
    if expected and not any((e.key, e.version) == expected for e in entries):
        with st.container(key="fv-cause-target"):
            st.warning("The case changed or expired. Refresh root cause analysis and select again.")
            _focus_result()
        return False
    if expected:
        st.session_state["cause_focus_" + kind] = expected[0]
    return True


def _case_label(row):
    trace = row.production
    code = f"{trace.product} / {trace.lot} / {trace.serial}" if trace else "No production codes"
    return f"{row.source} · {row.key[:12]} · {code}"


def _analysis(root):
    left, right = st.columns(2)
    source = left.selectbox("Case source", ("All", "Manual", "Visual"), key="cause_source")
    sample = analysis.read(root, source)
    if not sample.cases:
        st.info(f"No eligible cases among {sample.retained} retained. Save a defect case first.")
        return
    defects = sorted({c.defect for c in sample.cases if c.defect})
    defect = right.selectbox("Defect filter", ["All types", *defects], key="cause_filter_" + source)
    cases = [c for c in sample.cases if defect == "All types" or c.defect == defect]
    st.caption(
        f"Read {datetime.now(UTC):%Y-%m-%d %H:%M:%S UTC} · {sample.retained} retained · "
        f"{len(sample.cases)} eligible · {len(cases)} in scope"
    )
    _coverage(cases)
    with st.expander("How cases are counted", type="compact"):
        st.write(
            "The latest assessment takes precedence. Manual cases need a reported defect. "
            "Visual cases tagged observed normal or suspected false alarm are excluded. "
            "Visual cases and conflicting defect types need an explicit type before ranking. "
            "Missing codes exclude only the production breakdown. Filters use the original capture."
        )
    st.markdown("**Pareto analysis**")
    measure = st.radio("Rank by", analysis.MEASURES, horizontal=True, key="cause_measure")
    ranks = analysis.pareto(cases, measure)
    key = "cause_analysis_" + _token(source, defect, measure)
    matches = cases
    if not ranks:
        st.info("No cases qualify for this ranking. Open a case to investigate.")
    else:
        st.caption(
            f"{ranks[-1].cumulative}/{len(cases)} cases contribute. Running percentage uses "
            "only contributing cases. Equal counts are ordered alphabetically."
        )
        _pareto(ranks, measure)
        st.markdown("**Production associations**")
        first, second = st.columns(2)
        label = first.selectbox(
            "Investigate a category", [r.label for r in ranks], key=key + "label"
        )
        dimension = second.selectbox("Group by", analysis.DIMENSIONS, key="cause_dimension")
        matches = [r for r in cases if analysis.category(r, measure) == label]
        _groups(cases, measure, label, dimension, key + _token(label, dimension, len(cases)))
    with st.expander("Review individual cases", type="compact"):
        show_all = st.checkbox("Include all cases in scope", key=key + "all")
        rows = cases if show_all else matches
        choices = {(r.source, r.key): r for r in rows}
        identity = st.selectbox(
            "Case to open",
            list(choices),
            format_func=lambda value: _case_label(choices[value]),
            key=key + _token(tuple(choices)),
        )
        row = choices[identity]
        st.text(f"{_case_label(row)} · {row.status}")
        st.button(
            "Open selected case",
            on_click=_jump,
            args=(row,),
            key=key + row.version,
            disabled=_jump_locked(),
        )


def reports(root):
    if not access.can("operations"):
        return
    with st.container(border=True, key="fv-card-causes", gap="small"):
        st.subheader("Root cause analysis")
        st.caption("Review human findings from retained manual and visual cases.")
        if not st.toggle("Open root cause analysis", key="cause_open"):
            return
        st.button("Refresh analysis", key="cause_refresh")
        try:
            _analysis(root)
        except (manual_store.ManualError, visual_store.StorageError):
            st.warning("Analysis unavailable. Check the selected case stores before retrying.")
