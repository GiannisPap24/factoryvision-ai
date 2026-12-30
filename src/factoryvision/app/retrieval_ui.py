"""Compare only saved, individually selected evidence or isolated generated maps."""

from collections import Counter
from hashlib import sha256

import numpy as np
from PIL import Image

from factoryvision import retrieval_demo
from factoryvision.app.localized import st
from factoryvision.inference import visual_case as case
from factoryvision.inference import visual_retrieval as retrieval
from factoryvision.inference import visual_store as store


def _exclusions(rows, scope):
    if not rows:
        return
    with st.expander(f"Excluded cases · {len(rows)}", type="compact"):
        for reason, count in sorted(Counter(reason for _, reason in rows).items()):
            st.caption(f"{reason} · {count}")
        st.selectbox(
            "Check an excluded case",
            [f"{k[:12]} · {r}" for k, r in rows],
            key=scope + "excluded",
            index=None,
        )


def illustration(query, prior, grids, *, key="fv-retrieval-views"):
    # Visualize the very same foreground weights used for the displayed number.
    a, b = [
        np.frombuffer(retrieval.describe(p, grids[p.key]).weights, dtype=np.uint8)
        .reshape(case.SIDE, case.SIDE)
        .astype(float)
        / 255
        for p in (query, prior)
    ]
    shared = np.minimum(a, b)
    teal = np.array([4, 223, 195])
    amber = np.array([255, 171, 40])
    panels = [
        (a[..., None] * teal, "Selected · teal"),
        (b[..., None] * amber, "Earlier · amber"),
        (
            (a - shared)[..., None] * teal
            + (b - shared)[..., None] * amber
            + shared[..., None] * 255,
            "Shared · white",
        ),
    ]
    size = tuple(max(1, round(384 * n / max(query.frame))) for n in query.frame)
    with st.container(key=key, gap="small"):
        for col, (pixels, label) in zip(st.columns(3), panels, strict=True):
            rgb = np.clip(pixels + [10, 23, 35], 0, 255).astype(np.uint8)
            image = Image.fromarray(rgb).resize(size, Image.Resampling.NEAREST)
            col.image(
                image,
                caption=label,
                alt=label + " relative map weights in fixed coordinates",
                width="stretch",
                output_format="PNG",
            )


def _percentage(overlap):
    if 0 < overlap * 1000 < 1:
        return "under 0.1%"
    if 0 < (1 - overlap) * 1000 < 1:
        return "over 99.9%"
    return f"{float(overlap):.1%}"


def _results(query, others, grids, result, scope, entries=None):
    pick = None
    if result.issue:
        st.info(result.issue)
    elif not result.hits:
        st.info("No earlier part has comparable map support.")
    else:
        n = result.alternatives
        count = len(result.hits)
        noun = "part" if count == 1 else "parts"
        st.markdown(f"**{count} earlier {noun} with shared signal**")
        if n:
            st.warning(
                f"No clear winner. {n} alternatives lie within 2 percentage points of "
                "the highest overlap. These are listed by ID."
            )
        options = {}
        for i, hit in enumerate(result.hits, 1):
            rank = "Alternative" if i <= n else f"#{i}"
            options[hit.key] = (
                f"{rank} · {_percentage(hit.overlap)} · "
                f"Part {others[hit.key].part} · {hit.key[:12]}"
            )
        pick = st.selectbox(
            "Compare earlier map",
            list(options),
            format_func=options.get,
            index=None if n else 0,
            key=scope + "match",
        )
        if pick is not None:
            hit = next(h for h in result.hits if h.key == pick)
            st.markdown(
                f"**{_percentage(hit.overlap)} weighted overlap** · Part {others[pick].part}"
            )
            illustration(query, others[pick], grids)
            if entries is not None:
                saved = entries[pick]
                decision = saved.info.decision.replace("_", " ").capitalize()
                observation = saved.info.tag
                if decision != observation:
                    observation += f" · {decision}"
                st.caption(
                    f"Saved {store.utc(saved.saved)} · {observation} · "
                    f"Revision {saved.info.revision}. Observations do not affect rank."
                )
        st.caption(
            "Weighted overlap compares relative intensity at shared positions with "
            "the combined signal. Even a single leader can be unrelated. No validated "
            "cutoff identifies a defect."
        )
    _exclusions(result.excluded, scope)
    return pick


def saved(root, inventory, selected, visible, context):
    scope = "visual-search-" + inventory.token + selected.key + context
    if not st.toggle("Find earlier maps", key=scope + "open"):
        return
    query = retrieval.Profile.from_entry(selected)
    entries = {e.key: e for e in visible if e.key != selected.key}
    _compare(root, inventory, query, entries, scope)


def _compare(root, inventory, query, entries, scope, *, live=None):
    others = {k: retrieval.Profile.from_entry(e) for k, e in entries.items()}
    excluded = [(k, reason) for k, p in others.items() if (reason := retrieval.exclusion(query, p))]
    boundary = "Earlier by save time." if live is None else "Saved before this result opened."
    st.caption(
        f"{retrieval.VERSION} · {query.category} · {query.source} · Setup {query.setup} · "
        f"{query.frame[0]} × {query.frame[1]} · {boundary}"
    )
    blocked = dict(excluded)
    eligible = [k for k in others if k not in blocked]
    if live is not None and retrieval.describe(query, live.grid) is None:
        st.info("Current region has insufficient map contrast or support. No cases ranked.")
        return
    if not eligible:
        st.info("No compatible earlier cases. Check the exclusions or try generated maps in Demo.")
        _exclusions(excluded, scope)
        return
    st.caption(
        "Select only different physical parts in the same fixed position. Check a fixture "
        "or independent landmarks. Setup numbers and similar marks cannot verify alignment. "
        "Leave uncertain views out. Only selected grids are compared."
    )
    chosen = st.multiselect(
        "Earlier cases to compare",
        eligible,
        key=scope + "chosen",
        format_func=lambda k: f"Part {others[k].part} · {k[:12]} · {store.utc(others[k].saved)}",
    )
    scope += sha256("".join(sorted(chosen)).encode()).hexdigest()
    if not chosen or not st.checkbox(
        "I verified the same position, orientation and scale for the selected parts.",
        key=scope + "pose",
    ):
        _exclusions(excluded, scope)
        return
    keys = [query.key, *chosen] if live is None else chosen
    grids = store.load_grids(root, inventory.token, keys)
    if live is not None:
        grids[query.key] = live.grid
    result = retrieval.search(query, others.values(), grids, verified=set(chosen))
    pick = _results(query, others, grids, result, scope, entries)
    if live is not None and pick is not None:
        _regions(root, inventory, entries[pick], live, scope + pick)


def _regions(root, inventory, entry, live, key):
    info = entry.info
    st.caption(
        f"Case {entry.key[:12]} · {info.evidence.model_id} · Setup {info.setup} · "
        f"Map expires {store.utc(entry.expires)}"
    )
    if not entry.has_crop:
        st.info("Earlier crop expired. The map and review are still available.")
        return
    if not st.toggle("Show both image regions", key=key + "regions"):
        return
    earlier = store.load(root, inventory.token, entry.key)
    for column, image, caption in zip(
        st.columns(2),
        (live.crop, earlier.thumbnail()),
        ("Current region", "Earlier reviewed region"),
        strict=True,
    ):
        column.image(image, caption=caption, alt=caption, output_format="PNG")
    st.caption("Separate crops may cover different areas. Only the maps contribute to overlap.")


def current(root, bundle, prefix):
    """No save, history lookup, model call or implicit fetch of a stored photograph."""
    with st.expander("Defect Memory · Compare current map"):
        st.caption(
            "Compare this result without saving it. Earlier observations can influence "
            "your judgement. Keep this closed during blinded review."
        )
        key = prefix + "live-"
        if not st.toggle("Compare with visual memory", key=key + "open"):
            return
        try:
            inventory = store.inventory(root)
            if not inventory.entries:
                st.info("No saved visual cases. Save a reviewed case separately for a future run.")
                return
            _query(root, bundle, inventory, key)
        except store.StorageError as exc:
            st.warning(str(exc))
        except (ValueError, TypeError, OSError, AttributeError, IndexError, OverflowError):
            st.warning("Comparison unavailable for this result or region. No case saved.")


def _query(root, bundle, inventory, key):
    e = bundle.records[0].evidence
    source = st.session_state.get("inspect_source", "Upload")
    st.caption(
        f"{e.model_id} · {source} · Reuse the same anonymous part number for repeat "
        "views. Reuse a setup only for unchanged camera position and lighting."
    )
    left, right = st.columns(2)
    part = left.number_input("Current part group", 1, 999999, value=None, step=1, key=key + "part")
    setup = right.number_input(
        "Current setup group", 1, 999999, value=None, step=1, key=key + "setup"
    )
    if not part or not setup:
        st.caption("Enter both group numbers before comparing.")
        return
    x = st.slider("Current horizontal region (%)", 0, 100, (25, 75), key=key + "x")
    y = st.slider("Current vertical region (%)", 0, 100, (25, 75), key=key + "y")
    box = (x[0], y[0], x[1], y[1])
    if not (0 < x[1] - x[0] <= 75 and 0 < y[1] - y[0] <= 75):
        st.info("Choose a region between 1% and 75% on each axis.")
        return
    region = case.project(e, source, bundle.source[0], box)
    query = retrieval.Profile.current(e, bundle.opened, source, part, setup, box, region)
    st.image(
        region.crop,
        caption="Selected area in this result",
        alt="Current comparison region",
        output_format="PNG",
    )
    scope = key + inventory.token + sha256(repr(query).encode() + region.grid).hexdigest()
    entries = {e.key: e for e in inventory.entries}
    _compare(root, inventory, query, entries, scope, live=region)


def demo():
    with st.expander("Visual retrieval · Generated maps"):
        st.caption(
            f"{retrieval.VERSION} · Synthetic fixed fixture. No saved cases or model calls. "
            "The comparison keeps each mark in its original position."
        )
        scenario = st.radio(
            "Retrieval scenario",
            retrieval_demo.SCENARIOS,
            horizontal=True,
            index=None,
            key="demo_memory_retrieval",
        )
        if scenario is None:
            return
        if scenario == "Earlier maps":
            st.caption(
                "A has a fainter ring. B moves it three cells right. C replaces it with a line."
            )
        elif scenario == "Unknown pose":
            st.caption("The fixture position is unknown, even when two marks look alike.")
        elif scenario == "Weak signal":
            st.caption("The selected map contains only one bright cell.")
        query, candidates, grids, result = retrieval_demo.example(scenario)
        _results(
            query,
            {p.key: p for p in candidates},
            grids,
            result,
            "demo_memory_retrieval_" + str(retrieval_demo.SCENARIOS.index(scenario)),
        )
