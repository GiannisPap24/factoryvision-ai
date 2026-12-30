"""One disposable, synthetic retrieval exercise in Demo."""

from factoryvision import pattern_demo as demo
from factoryvision.app import presentation
from factoryvision.app.localized import st

_FLAGS = "demo_memory_flags"


def _toggle_flag(view):
    marked = set(st.session_state.get(_FLAGS, ()))
    marked.symmetric_difference_update((view,))
    st.session_state[_FLAGS] = tuple(sorted(marked))


def _pair(query, hit):
    item = hit.example
    with st.container(key="fv-memory-views", gap="small"):
        for column, image, caption, alt in zip(
            st.columns(3),
            demo.diagram(query, hit),
            ("Q1 · Query", item.view + " · Reference", "Overlay after comparison"),
            (
                query.pattern + " in teal",
                item.pattern + " in amber before shifting",
                f"{hit.shared} shared pixels in white out of {hit.union} marked pixels",
            ),
            strict=True,
        ):
            column.image(image, caption=caption, alt=alt, width="stretch", output_format="PNG")
    st.caption(
        f"Teal · Q1 only {hit.union - item.mask.count(1)} px. "
        f"Amber · {item.view} only {hit.union - query.mask.count(1)} px. "
        f"White · shared {hit.shared} px."
    )
    st.markdown(
        f"**{float(hit.overlap):.1%} overlap** · {hit.shared} shared / {hit.union} marked pixels"
    )
    st.caption(
        f"Before shifting {float(hit.initial_overlap):.1%} · Example shift X {hit.dx:+d} px, "
        f"Y {hit.dy:+d} px. Positive X points right and positive Y points down."
    )
    if max(abs(hit.dx), abs(hit.dy)) == demo.RADIUS:
        st.warning("The shift reached the search limit. A better position may lie outside it.")


def _trace(result):
    with st.expander("Example origins and exclusions", type="compact"):
        st.caption(
            "Generated masks · 96 × 64 px. Q1 is item Q on plate-v1. "
            "One eligible view per item. IDs come from the generator."
        )
        entries = [(m.example, "Eligible") for m in result.matches]
        entries.extend(result.exclusions)
        presentation.table(
            [
                {"View": e.view, "Item": e.item, "Setup": e.setup, "Status": reason}
                for e, reason in entries
            ],
            "memory-trace",
        )
        st.caption(
            "Overlap counts shared mark pixels divided by all pixels marked in either view. "
            "Shifting tries every whole-pixel translation up to 6 px on each axis. "
            "Equal overlaps favour the shortest shift. Equal ranks use view ID. "
            "Names and follow-up flags do not enter the calculation."
        )


def render():
    with st.expander("Defect Memory · Synthetic examples"):
        st.caption(
            "Compare generated marks with a fixed set of examples. Overlap describes shape "
            "and position only. No inspection images, saved history or model calls."
        )
        pattern = st.radio(
            "Query pattern", demo.PATTERNS, horizontal=True, index=None, key="demo_memory_pattern"
        )
        if pattern is None:
            return
        if pattern == "No mark":
            st.info("There are no marked pixels in the query. No examples were ranked.")
            return
        left, right = st.columns(2, vertical_alignment="center")
        offset = left.slider("Query offset X (px)", -8, 8, 0, key="demo_memory_offset")
        align = right.toggle("Allow small shifts", value=True, key="demo_memory_align")
        result = demo.search(pattern, offset=offset, align=align)
        flagged = st.session_state.get(_FLAGS, ())
        with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
            only = st.toggle("Flagged only", key="demo_memory_only")
            st.caption(
                f"{len(result.matches)} eligible · {len(result.exclusions)} excluded · "
                f"Flagged {', '.join(flagged) if flagged else 'none'}"
            )
        choices = {
            f"{m.example.view} · {m.example.pattern} · {float(m.overlap):.1%}": m
            for m in result.matches
            if not only or m.example.view in flagged
        }
        if choices:
            # Let the options define the widget identity so re-ranking resets the selection.
            selected = st.selectbox("Compare a ranked example", list(choices))
            hit = choices[selected]
            view = hit.example.view
            rank = result.matches.index(hit) + 1
            st.caption(
                f"Rank {rank} of {len(result.matches)} before filtering · "
                f"{view} on {hit.example.setup}"
            )
            if rank == 1 and hit.example.pattern != pattern:
                st.warning(
                    "The highest overlap belongs to a different generated shape. "
                    "Inspect the overlay before drawing a conclusion."
                )
            _pair(result.query, hit)
            action = f"Remove flag from {view}" if view in flagged else f"Flag {view} for follow-up"
            st.button(action, on_click=_toggle_flag, args=(view,), icon=":material/flag:")
        else:
            st.info("No flagged examples. Switch off Flagged only to see all four examples.")
        st.caption(
            "Flags clear when you regenerate, clear the demo or change workspace or category. "
            "They never enter Human Review or exports."
        )
        _trace(result)
