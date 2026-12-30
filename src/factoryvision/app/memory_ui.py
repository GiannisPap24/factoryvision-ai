"""Read-only, deliberately separate routes for run history and Human Review exports."""

import hashlib
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

from factoryvision.app.localized import st
from factoryvision.inference import defect_memory as memory
from factoryvision.inference import inspection_history as history
from factoryvision.inference import review

_CATEGORIES = {"cashew": "Cashew", "metalparts": "MetalParts"}


@dataclass(frozen=True)
class Lookup:
    root: Path
    before: str
    exclude_id: str | None = None


def _key(value):
    return hashlib.sha256(repr(value).encode()).hexdigest()


def _labels(rows):
    short = {x.identity: x.identity.removeprefix("fvi1-")[:8] for x in rows}
    counts = Counter(short.values())
    return {
        identity: identity if counts[prefix] > 1 else prefix for identity, prefix in short.items()
    }


def _input(item):
    return f"{item.image} · {item.model} · {item.score}"


def _stamp(item):
    return item.time[:19].replace("T", " ") + " UTC"


def _flag(item):
    if item.flag is None:
        return "Unavailable"
    return "Above" if item.flag else "At or below"


def _details(query, hit, *, live):
    other = hit.reading
    st.caption(
        f"{_CATEGORIES[query.category]} · {query.model} · Frozen threshold "
        + ("unavailable" if query.threshold is None else str(query.threshold))
    )
    for column, title, item in zip(
        st.columns(2), ("Reference", "Earlier result"), (query, other), strict=True
    ):
        with column:
            st.markdown(f"**{title}** · {item.image}")
            st.write(f"Score {item.score}")
            st.caption(f"Research flag · {_flag(item)}")
            if item.workflow and live and item is query:
                st.caption(f"Result ready · {_stamp(item)}")
            elif item.workflow:
                st.caption(f"{item.workflow} · Saved {_stamp(item)}")
            else:
                event = "Review opened" if live and item is query else "Reviewed"
                st.caption(f"{event} {_stamp(item)}")
                st.text(f"{item.decision.value} · Revision {item.revision}")
    if hit.ties > 1:
        st.caption(
            f"{hit.ties} equally close inputs under this ID. Showing the lowest input number."
        )
    with st.expander("Check comparison sources", type="compact"):
        st.text(f"Reference · {query.identity} · {query.time}")
        st.text(f"Earlier · {other.identity} · {other.time}")
        st.text(f"Model SHA-256 · {query.artifact}")
        st.caption(
            "Equal gaps use the most recent timestamp, then ID. Each ID contributes its "
            "closest eligible input. Larger batches have more chances for a close score."
        )


def _ranked(query, rows, key, *, live=False):
    st.caption(
        "Same category, model, artifact and threshold. A close score cannot identify "
        "a similar image, a defect or an independent part."
    )
    follow = query.workflow is None and st.toggle(
        "Follow-up decisions only",
        key=key + "-follow",
        help="Keep earlier results marked NEEDS_FURTHER_REVIEW before choosing each closest input.",
    )
    result = memory.nearest(query, rows, follow_up=follow)
    hits = result.matches
    st.caption(
        f"Earlier matches {len(hits)} · Excluded readings {sum(result.excluded.values())}"
        + "".join(f" · {k} {v}" for k, v in result.excluded.items())
    )
    if not hits:
        st.info("No earlier compatible result in this selection.")
        return
    labels = _labels((*rows, query))

    def label(i):
        hit = hits[i]
        item = hit.reading
        return (
            f"{i + 1} · Gap {float(hit.gap):.6g} · {labels[item.identity]} · "
            f"{item.image} · {_stamp(item)}"
        )

    index = st.selectbox(
        "Earlier result by absolute score gap",
        range(len(hits)),
        format_func=label,
        key=key + _key((query, hits)),
    )
    hit = hits[index]
    st.markdown(f"**Absolute gap {float(hit.gap):.6g}** · {index + 1} of {len(hits)}")
    if query.flag != hit.reading.flag:
        st.warning("These scores fall on different sides of the frozen research threshold.")
    _details(query, hit, live=live)


def saved(root, page, run):
    with st.expander("Defect Memory · Saved inspections"):
        st.caption(
            "Find earlier scores for one result in Run details. Uses every filtered page "
            "across the selected workflows. Saved runs have no images or reviewer decisions."
        )
        if page.count < 2:
            st.info("Select at least two saved runs with the history filters.")
            return
        if page.count > history.EXPORT_LIMIT:
            st.info(f"Narrow the history filters to {history.EXPORT_LIMIT} runs or fewer.")
            return
        key = "memory-saved-" + _key((page.snapshot, page.filters, run.run_id))
        if not st.toggle("Find earlier saved scores", key=key):
            return
        rows = memory.saved(history.view_selection(root, page))
        choices = [item for item in rows if item.identity == run.run_id]
        selected = st.selectbox(
            "Reference input and method",
            range(len(choices)),
            format_func=lambda i: _input(choices[i]),
            key=key + "-input",
        )
        _ranked(choices[selected], rows, key)


def _disable(key):
    st.session_state[key] = False


def _files(key, current=None):
    st.caption(
        "Choose your own permitted Human Review JSON exports. Files include notes. "
        "The local app compares scores and decisions in memory. It does not show notes, "
        "add to history or edit reviews."
    )
    label = "Use my review files" if current is None else "Compare with review files"
    if not st.toggle(label, key=key):
        return
    st.caption(
        "Use one export per inspection. Up to 10 files, 1 MiB each, 4 MiB total. "
        "Demo and inspection-history files are excluded."
    )
    files = st.file_uploader(
        "Human Review JSON files",
        type=["json"],
        accept_multiple_files=True,
        max_upload_size=1,
        key=key + "-files",
    )
    if not files:
        return
    st.button("Clear review files", on_click=_disable, args=(key,), key=key + "-clear")
    try:
        memory.check_sizes([f.size for f in files])
        rows = memory.read_reviews([f.getvalue() for f in files])
    except memory.DuplicateReview:
        st.error("No results loaded. Keep just one export for each inspection ID.")
        return
    except memory.MemoryInvalid:
        st.error(
            "No results loaded. Check file limits, unique inspection IDs, registered models "
            "and the original Human Review JSON format."
        )
        return
    st.caption(
        "Local observations only. File authenticity and reviewer identity are unverified. "
        "Times refer to reviews, so inspection order is unknown. Pending results are excluded."
    )
    scope = key + _key(rows)
    if current is None:
        choices = sorted(
            (x for x in rows if x.decision != review.Decision.NOT_REVIEWED),
            key=lambda item: item.time,
            reverse=True,
        )
        if not choices:
            st.info("No saved decisions in these files.")
            return
        labels = _labels(rows)

        def label(i):
            item = choices[i]
            return f"{labels[item.identity]} · {item.image} · {item.model} · {_stamp(item)}"

        selected = st.selectbox(
            "Reference review", range(len(choices)), format_func=label, key=scope + "-reference"
        )
        current = choices[selected]
        st.caption(
            f"{_CATEGORIES[current.category]} · {current.model} · {current.image} · "
            f"Score {current.score} · Reviewed {_stamp(current)}"
        )
        if len(files) == 1:
            st.info("Add a second reviewed inspection to compare scores.")
            return
        _ranked(current, rows, scope)
    else:
        _ranked(current, rows, scope, live=True)


def reports():
    with st.container(border=True, key="fv-card-memory", gap="small"):
        st.subheader("Defect Memory")
        st.caption(
            "Compare scores from earlier human reviews. For runs without review files, "
            "open local history above and choose Defect Memory · Saved inspections."
        )
        _files("memory-reports-" + st.session_state.get("active_category", ""))


def _recent(reference, lookup, key):
    if lookup is None or st.session_state.get("fv_history_mode") not in ("read", "save"):
        return
    if not st.toggle("Search earlier local runs", key=key + "-recent"):
        return
    try:
        runs, limited = history.recent_before(
            lookup.root, category=reference.category, before=lookup.before
        )
    except history.HistoryError:
        st.warning("Local history unavailable. Check storage in Reports. Your review is unchanged.")
        return
    if limited:
        st.warning(
            f"Only the latest {history.EXPORT_LIMIT} earlier runs in this category were searched. "
            "Use the history filters in Reports to explore older saved runs."
        )
    if not runs:
        st.info("No earlier saved runs for this category.")
        return
    st.caption(
        "Earlier saved scores across all workflows in this category. "
        "Local history has no reviewer decisions."
    )
    query = replace(
        reference,
        identity="Current result",
        time=lookup.before,
        workflow="Current",
        decision=None,
        revision=0,
    )
    rows = memory.saved(r for r in runs if r.run_id != lookup.exclude_id)
    _ranked(query, rows, key + "-local", live=True)


def during_review(record, opened, prefix, lookup):
    with st.expander("Defect Memory · Earlier reviews"):
        st.caption(
            "Save edits first. Search earlier scores or compare with human decisions "
            "saved before this review opened."
        )
        reference = memory.observation(record, opened=opened)
        _recent(reference, lookup, prefix)
        if lookup is not None and st.session_state.get("fv_history_mode") in ("read", "save"):
            st.divider()
        else:
            st.caption("To search local runs, open history in Reports before your next inspection.")
        _files(prefix + "memory", reference)
