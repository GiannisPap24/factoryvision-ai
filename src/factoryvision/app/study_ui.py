"""A disposable evaluation of the retrieval software on generated marks only."""

from factoryvision import retrieval_study
from factoryvision.app import presentation, retrieval_ui
from factoryvision.app.localized import st
from factoryvision.inference import retrieval_evaluation as study
from factoryvision.inference import visual_retrieval as vr


def _rate(m):
    return f"{100 * m.count / m.total:.1f}%" if m.total else "Unavailable"


def render():
    with st.expander("Retrieval evaluation · Generated study"):
        st.caption(
            "Eight gallery parts and 18 separate queries. The generator assigns shape "
            "classes before ranking. No saved cases, model calls or real labels."
        )
        if not st.toggle("Run synthetic evaluation", key="demo_memory_study"):
            return
        gallery, queries, labels = retrieval_study.partitions()
        report = study.evaluate(gallery, queries, labels)
        st.markdown("**Synthetic software check · Real retrieval quality unevaluated**")
        st.caption(
            f"{study.PROTOCOL} · {study.DESCRIPTOR} · "
            "14 queries have a class in the gallery. Four have no class match. "
            "Weak and unregistered queries stay in the counts."
        )
        presentation.table(
            [
                {"Measure": m.name, "Count": f"{m.count} / {m.total}", "Rate": _rate(m)}
                for m in report.measures
            ],
            "retrieval-study",
        )
        st.caption(
            "Clear first requires a single leader of the right class. Hit within three uses "
            "display order. Coverage counts any result. Ambiguity counts close leaders. "
            "A false return means an example was shown for an absent class."
        )
        st.info(
            "Try Q06 for a misleading leader or Q15 for a shape missing from the gallery. "
            "These rates describe this fixed exercise only."
        )
        rows = {r.query: r for r in report.outcomes}
        selected = st.selectbox(
            "Inspect a generated query",
            list(rows),
            index=None,
            format_func=lambda k: f"{k} · {rows[k].reason}",
            key="demo_memory_study_item",
        )
        if selected is not None:
            row = rows[selected]
            status = "Represented class" if row.represented else "Absent class"
            st.markdown(f"**{row.reason}** · {labels[selected]} · {status}")
            st.caption(
                f"Examples returned {row.returned} · "
                f"First relevant position {row.first_relevant or 'unavailable'}"
            )
            if row.returned:
                _example(gallery, queries, labels, selected)


def _example(gallery, queries, labels, selected):
    q = next(i for i in queries if i.profile.key == selected)
    profiles = {i.profile.key: i.profile for i in gallery}
    grids = {i.profile.key: i.grid for i in (*gallery, q)}
    result = vr.search(
        q.profile,
        profiles.values(),
        grids,
        verified={i.profile.key for i in gallery if i.registered},
    )
    options = {h.key: f"{h.key} · {labels[h.key]} · {float(h.overlap):.1%}" for h in result.hits}
    pick = st.selectbox(
        "Gallery example",
        list(options),
        format_func=options.get,
        index=None if result.alternatives else 0,
        key="demo_memory_study_example_" + selected,
    )
    if pick:
        retrieval_ui.illustration(q.profile, profiles[pick], grids, key="fv-study-views")
