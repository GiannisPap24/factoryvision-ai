"""Fixed-size, session-only operator counters. No per-image records or disk writes."""

from dataclasses import dataclass, replace
from datetime import date

from factoryvision.app.localized import st


@dataclass(frozen=True)
class Activity:
    day: date
    inputs: int = 0
    results: int = 0
    inference_ms: float = 0.0
    review_saves: int = 0
    demo_runs: int = 0


def today():
    day = date.today()
    current = st.session_state.get("fv_activity")
    if current is None or current.day != day:
        current = Activity(day)
        st.session_state["fv_activity"] = current
    return current


def record_inspection(results, *, batch=False):
    """Count one input per comparison, one per inspected batch row, once on publication."""
    times = [result.inference_ms for result in results]
    if times:
        current = today()
        st.session_state["fv_activity"] = replace(
            current,
            inputs=current.inputs + (len(times) if batch else 1),
            results=current.results + len(times),
            inference_ms=current.inference_ms + sum(times),
        )


def record_demo():
    current = today()
    st.session_state["fv_activity"] = replace(current, demo_runs=current.demo_runs + 1)


def record_review():
    current = today()
    st.session_state["fv_activity"] = replace(current, review_saves=current.review_saves + 1)


def reset():
    st.session_state.pop("fv_activity", None)


def render():
    current = today()
    average = f"{current.inference_ms / current.results:,.1f} ms" if current.results else "—"
    cells = (
        ("Inputs scored", current.inputs),
        ("Mean inference", average),
        ("Review saves", current.review_saves),
        ("Demo runs", current.demo_runs),
    )
    items = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in cells)
    st.html(
        '<section class="fv-activity" aria-label="Session activity">'
        f"<p>Today · {current.day.isoformat()} · This session · Both categories</p>"
        f"<dl>{items}</dl></section>"
    )
    with st.expander("How session counters work", type="compact"):
        st.write(
            "Each successful Inspect or Compare run counts one input. Each inspected batch "
            "row counts once. The mean is per model result, excluding loading and preprocessing. "
            "Repeated runs and saved review revisions count again. Demo runs are separate. "
            "Previews, failed runs and synthetic review practice do not count as inspections."
        )
        st.caption(
            "Only totals stay in memory across workspaces. They reset with the local date, "
            "a new session or an explicit reset. No images or notes are stored in these counters."
        )
        st.button("Reset counters", on_click=reset)
