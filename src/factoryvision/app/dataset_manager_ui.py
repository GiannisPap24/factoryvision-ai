"""Shared inspection of verified 5K metadata, new rows and isolated practice."""

from hashlib import sha256
from uuid import uuid4

from factoryvision.app import dataset_practice as practice
from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_manager as manager
from factoryvision.inference import inspection_access as access

PREFIX = "fv_dataset_"
TASK = PREFIX + "task"
(
    BUILD,
    REVIEW,
    PRACTISE,
    ALUMINIUM,
    TRAINING,
    LAB,
    SOURCES,
    BULK,
    LABELS,
    LEAKAGE,
    RESOLUTION,
    BALANCE,
    ALLOCATION,
    ANALYTICS,
    VERSIONING,
    ELIGIBILITY,
) = TASKS = (
    "Build a proposal",
    "Review a version",
    "Practise with examples",
    "Aluminium Evidence Register",
    "AI Training Foundation",
    "AI Training Engine & Experiment Lab",
    "Dataset Source Registry",
    "Bulk Dataset Import",
    "Label Harmonization",
    "Duplicate and Leakage Detection",
    "Image Quality and Resolution Management",
    "Dataset Balancing",
    "Development, Calibration & Independent Evaluation",
    "Dataset Analytics Dashboard",
    "Dataset Versioning & Reproducibility",
    "Scientific Eligibility Report",
)
STEPS = TASKS[TASKS.index(SOURCES) :]


def task_name(task):
    if task not in STEPS:
        return language.label(task)
    return language.Literal(f"{STEPS.index(task) + 1:02d} · {language.label(task)}")


def task_context(task):
    if task not in STEPS:
        return
    if task in (SOURCES, ELIGIBILITY):
        scope = "Public records only"
    elif task == VERSIONING:
        scope = "Offline version checks"
    else:
        scope = "Practice only"
    st.caption(
        language.message(
            "Step {} of {} · {} · {}",
            STEPS.index(task) + 1,
            len(STEPS),
            language.label(task),
            language.label(scope),
        )
    )


def evidence_download(root, data):
    """Revalidate the supervisor or close the owner path on station enrolment."""
    deliver = access.download(data)
    if callable(deliver):
        return deliver
    return lambda: b"" if access.protected(root) else data


def _summary(rows):
    totals = manager.counts(rows)
    st.markdown("**Split overview**")
    # Only fixed catalogue labels and counts from validated rows enter this fragment.
    panels = []
    for split in ds.SPLITS:
        stats = manager.counts([r for r in rows if r.split == split])
        panels.append(
            f"<div><dt>{split}</dt><dd><strong>{stats.images}</strong> <span>Images</span></dd>"
            f"<dd>Physical items · {stats.items}</dd><dd>Capture groups · {stats.captures}</dd>"
            f"<dd>Marked regions · {stats.marked}</dd></div>"
        )
    st.html('<dl class="fv-dataset-splits">' + "".join(panels) + "</dl>")
    st.caption(
        language.message(
            "{} images · {} physical items · {} capture groups · {} with two agreeing "
            "reviews · {} previously used in development",
            totals.images,
            totals.items,
            totals.captures,
            totals.agreed,
            totals.exposed,
        )
    )
    if totals.images > totals.items:
        st.caption(
            "Several views can belong to one physical item. Count each item once across sources."
        )


def _records(rows, key):
    with st.expander("Browse records and annotations"):
        first, second = st.columns(2)
        with first:
            split = st.selectbox("Filter by split", ds.SPLITS, index=None, key=key + "split")
            source = st.selectbox(
                "Filter by source", sorted({r.source for r in rows}), index=None, key=key + "source"
            )
        with second:
            defect = st.selectbox(
                "Filter by observation",
                sorted({r.defect for r in rows}),
                index=None,
                key=key + "defect",
            )
            item = st.selectbox(
                "Filter by physical item",
                sorted({r.item for r in rows}),
                index=None,
                key=key + "item",
            )
        matches = [
            i
            for i, r in enumerate(rows, 1)
            if (not split or r.split == split)
            and (not source or r.source == source)
            and (not defect or r.defect == defect)
            and (not item or r.item == item)
        ]
        if not matches:
            st.info("No records match these filters. Clear a filter to see more.")
            return
        st.caption(
            language.message(
                "Showing {} of {} records. Row numbers follow the full history.",
                len(matches),
                len(rows),
            )
        )
        index = st.selectbox(
            "Inspect row", matches, key=key + "record_" + ds._digest(str(matches).encode())
        )
        row = rows[index - 1]
        st.markdown(f"**{row.defect}** · {row.severity}")
        st.write(row.split)
        st.write(
            language.message(
                "Source {} · Item {} · Capture group {} · Review {}",
                row.source,
                row.item,
                row.capture,
                row.review,
            )
        )
        st.write(row.method + " · " + row.exposure)
        st.caption(language.message("Image size · {} × {} px", row.width, row.height))
        if row.region:
            st.caption(
                language.message(
                    "Region in pixels · left {} · top {} · right {} · bottom {}", *row.region
                )
            )
            st.caption("Right and bottom edges are excluded. A rectangle is not a pixel mask.")
        else:
            st.caption("Whole image")
        st.caption(
            "Labels refer to the recorded reviews. Verify the source release and "
            "original evidence separately."
        )


def _conflicts(conflicts, *, synthetic):
    if not conflicts:
        st.success("No conflicts detected in the supplied records.")
        st.caption(
            "An image match can miss changes. No match cannot establish independence. Check "
            "acquisition records, group assignments and prior access separately."
        )
        return
    shown = conflicts[:10]
    st.error(
        language.message(
            "Practice version blocked · Conflicts shown {} of {}"
            if synthetic
            else "Export blocked · Conflicts shown {} of {}",
            len(shown),
            len(conflicts),
        )
    )
    for issue in shown:
        st.text(
            language.message(
                "Rows {} and {} · {}", issue.earlier, issue.later, language.label(issue.reason)
            )
        )


def _group(prior, draft, key, conflicts, *, synthetic):
    with st.expander("Plan a group move"):
        st.caption(
            "Choose a new row. All views linked by item or capture move together, even across "
            "sources. Prior versions stay locked. Moving rows clears the final confirmation."
        )
        start = len(prior) + 1
        # Point to the first editable overlap. Never preselect a destination.
        first = next(
            (
                issue.later
                for issue in conflicts
                if issue.later >= start
                and issue.reason in ("Physical item crosses splits", "Capture group crosses splits")
            ),
            start,
        )
        number = st.selectbox(
            "Starting row", range(start, start + len(draft)), index=first - start, key=key + "start"
        )
        group = manager.group(prior, draft, number)
        st.write(language.message("Linked draft rows · {}", ", ".join(map(str, group.draft))))
        if group.fixed:
            st.write(language.message("Locked rows · {}", ", ".join(map(str, group.fixed))))
        if not group.destinations:
            st.info(
                "No other split is allowed. Check prior versions, development exposure "
                "and review counts."
            )
            return
        target = st.selectbox(
            "Destination split", group.destinations, index=None, key=key + "to_" + str(number)
        )
        if target is None:
            return
        allowed = synthetic or st.checkbox(
            "I checked the rights and allocation plan for every linked row in this destination.",
            key=key + "rights_" + str(number) + target,
        )
        if st.button(
            "Move linked rows", key=key + "apply_" + str(number) + target, disabled=not allowed
        ):
            return manager.move(prior, draft, number, target, permitted=allowed)


def dashboard(prior, draft, epoch, *, synthetic=False):
    key = PREFIX + "panel_" + epoch
    rows = prior + draft
    _summary(rows)
    conflicts = ds.audit(rows)
    _conflicts(conflicts, synthetic=synthetic)
    _records(rows, key)
    moved = _group(prior, draft, key, conflicts, synthetic=synthetic) if draft else None
    return bool(conflicts), moved


def review_inputs(root, key):
    st.caption(
        "Use the cumulative JSON and separately held version receipts. Review the records "
        "without displaying images. Keep the file private because it contains "
        "recoverable thumbnails."
    )
    study = st.number_input(
        "Study code",
        1,
        999999999,
        value=None,
        step=1,
        key=key + "study",
        placeholder="Numeric code",
    )
    receipt = st.text_input("Current version receipt", key=key + "head", max_chars=128)
    parent = st.text_input(
        "Parent receipt (leave blank for version 1)", key=key + "parent", max_chars=128
    )
    if not study or not ds._hex(receipt) or (parent and not ds._hex(parent)):
        st.info("Enter the study code and each full 64-character lowercase receipt.")
        return
    # A changed release or study must not inherit permissions or the preceding file.
    # Valid canonical bytes are bound to this exact head and parent at review time.
    key += sha256(f"{study}/{receipt}/{parent}".encode("ascii")).hexdigest()
    authorized = st.checkbox(
        "I have permission to review this study and its labels.", key=key + "auth"
    )
    retain = st.checkbox(
        "Retention is permitted for the entire supplied history.", key=key + "retain"
    )
    if not authorized or not retain:
        return
    upload = st.file_uploader(
        "Proposal for review", type="json", max_upload_size=1, key=key + "file"
    )
    if upload is None:
        return
    options = dict(
        study=study,
        receipt=receipt,
        parent=parent or None,
        authorized=authorized,
        retain=retain,
    )
    raw = upload.getvalue()
    return key, raw, options, manager.review(root, raw, **options)


def review_version(root):
    checked = review_inputs(root, PREFIX + "review_")
    if checked is None:
        return
    key, _, _, data = checked
    st.success(
        language.message(
            "Receipts match · {} versions · earliest deadline {} UTC",
            len(data.versions),
            data.deadline,
        )
    )
    st.caption(
        "Matching receipts do not authenticate the approver or establish rights, label "
        "quality or independence."
    )
    if len({v.rights for v in data.versions}) > 1:
        st.warning(
            "The rights record changed between versions. Check each release with the custodian."
        )
    version = st.selectbox(
        "View through version",
        range(1, len(data.versions) + 1),
        index=len(data.versions) - 1,
        key=key + "revision",
    )
    entry = data.versions[version - 1]
    st.write(
        language.message(
            "Created {} · Rights record {} · {} additions · deadline {} UTC",
            entry.created,
            entry.rights,
            entry.added,
            entry.deadline,
        )
    )
    st.caption(
        "This view includes all rows up to the selected version. The earliest deadline "
        "still applies."
    )
    rows = data.rows[: entry.total]
    _summary(rows)
    _records(rows, key + "_" + str(version))


def rehearse():
    key = PREFIX + "example_"
    st.info("Synthetic exercise only. No uploads, proposal downloads or real study records.")
    case = st.selectbox("Practice scenario", practice.SCENARIOS, key=key + "case")
    state = st.session_state.get(key + "work")
    if not state or state[0] != case:
        st.session_state.pop(key + "work", None)
        example = practice.exercise(case)
        state = (case, example.prior, example.draft, uuid4().hex, None)
        st.session_state[key + "work"] = state
    _, prior, draft, epoch, revision = state
    st.caption(
        "Practice version 1 has two locked rows. Plan four new views for version 2. "
        "Changing scenario resets the exercise."
    )
    if st.button("Reset exercise", key=key + "reset"):
        st.session_state.pop(key + "work", None)
        st.rerun()
    if revision:
        st.success("Practice version 2 recorded for this session.")
        st.text(revision)
        _summary(prior + draft)
        _records(prior + draft, key + epoch)
        return
    blocked, moved = dashboard(prior, draft, epoch, synthetic=True)
    if moved:
        st.session_state[key + "work"] = (case, prior, moved, uuid4().hex, None)
        st.rerun()
    if st.button(
        "Record practice version 2", key=key + "save_" + epoch, disabled=blocked, type="primary"
    ):
        revision = practice.revision(case, draft)
        st.session_state[key + "work"] = (case, prior, draft, epoch, revision)
        st.rerun()
