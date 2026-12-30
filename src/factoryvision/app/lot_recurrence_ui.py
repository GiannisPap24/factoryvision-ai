"""Two-lot comparison of explicitly registered views in the existing Reports workspace."""

from collections import Counter
from hashlib import sha256
from html import escape

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import lot_recurrence as lot
from factoryvision.inference import visual_store

_STATE = "fv_lot_marks"


def clear():
    st.session_state.pop(_STATE, None)


def _token(*values):
    return "lots_" + sha256(repr(values).encode()).hexdigest()


def _label(s):
    return language.message(
        "{} · {} / {} · {} · Setup {} · {} · {} / {} · {} × {} · Map {} × {} · {}",
        s.product,
        s.line,
        s.station,
        s.view,
        s.setup,
        language.label(s.source),
        s.category,
        s.model,
        *s.frame,
        *s.size,
        s.artifact[:12],
    )


def _register(rows, marks, scope):
    choices = {r.key: r for r in rows if r.reason == lot.PENDING}
    if not choices:
        st.info("No independent candidates. Check part numbers and production codes.")
        return
    st.markdown("**Register reference points**")
    st.caption(
        "Use the fixture record or original setup sheet. Mark the same two opposite "
        "corners for each part, measured from the left and top of the original frame. "
        "Skip rotated, mirrored or uncertain views. Do not use the defect box or the map peak."
    )
    key = st.selectbox(
        "View to register",
        list(choices),
        format_func=lambda k: language.message(
            "{} / {} · Part {} · {}", choices[k].lot, choices[k].serial, choices[k].part, k[:12]
        ),
        key=scope + "case",
    )
    row = choices[key]
    st.text(language.message("{} / {} · Part {} · {}", row.lot, row.serial, row.part, key[:12]))
    if key in marks:
        x, y, r, b = marks[key]
        st.caption(f"Registered · X {x}–{r}% · Y {y}–{b}%")
        if st.button("Remove registration", key=scope + key + "remove"):
            del marks[key]
            st.rerun()
        return
    left, right = st.columns(2)
    x = left.slider("Part left and right (%)", 0, 100, (0, 100), key=scope + key + "x")
    y = right.slider("Part top and bottom (%)", 0, 100, (0, 100), key=scope + key + "y")
    if min(x[1] - x[0], y[1] - y[0]) < 15:
        st.warning("Use landmarks at least 15% apart on each axis.")
        return
    box = x[0], y[0], x[1], y[1]
    ok = st.checkbox(
        "I verified these landmarks and the upright orientation for this view.",
        key=_token(scope, key, box),
    )
    if st.button("Register view", key=scope + key + "add", disabled=not ok):
        marks[key] = box
        st.rerun()


def _details(rows, marks):
    with st.expander("View coverage and exclusions", type="compact"):
        start = 0
        if len(rows) > 10:
            start = 10 * (
                st.number_input(
                    "Coverage page",
                    1,
                    (len(rows) + 9) // 10,
                    step=1,
                    key=_token("coverage", len(rows)),
                )
                - 1
            )
        st.table(
            [
                {
                    "Lot / serial": r.lot + " / " + r.serial,
                    "Part": str(r.part),
                    "Case": r.key[:12],
                    "Status": "Registered"
                    if r.key in marks and r.reason == lot.PENDING
                    else r.reason,
                }
                for r in rows[start : start + 10]
            ]
        )


def _coverage(rows, marks=None):
    for name in dict.fromkeys(r.lot for r in rows):
        views = [r for r in rows if r.lot == name]
        status = Counter("Registered" if marks and r.key in marks else r.reason for r in views)
        st.text(
            language.message(
                "{} · {} views · {} item codes", name, len(views), len({r.serial for r in views})
            )
        )
        st.caption(" · ".join(f"{key} {value}" for key, value in sorted(status.items())))


def _matrix(group):
    total = group.usable
    rows = []
    for y, name in enumerate(("Top", "Middle", "Bottom")):
        cells = []
        for x in range(3):
            n = group.counts[3 * y + x]
            cells.append(
                f"<td><strong>{n} / {total}</strong><br>{n / total:.1%}"
                f'<span aria-hidden="true" style="width:{n / total:.2%}"></span></td>'
            )
        rows.append(f'<tr><th scope="row">{name}</th>{"".join(cells)}</tr>')
    description = language.message("Registered peaks for {}", group.lot)
    st.html(
        f'<table class="fv-lot-map" aria-label="{escape(description)}">'
        '<thead><tr><th scope="col">Region</th><th scope="col">Left</th>'
        '<th scope="col">Centre</th><th scope="col">Right</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _result(groups):
    combined = tuple(r for group in groups for r in group.rows)
    st.markdown("**Counted and excluded views**")
    _coverage(combined)
    _details(combined, {})
    if min(g.usable for g in groups) < 2:
        st.info("Each lot needs at least two independent items with unambiguous registered peaks.")
        return
    st.caption(
        "Each grid uses only counted items. A compact map peak is a relative response. "
        "It cannot establish a defect, cause or production defect rate."
    )
    for column, group in zip(st.columns(2), groups, strict=True):
        with column:
            st.text(
                language.message(
                    "{} · {}/{} item codes counted", group.lot, group.usable, group.items
                )
            )
            _matrix(group)
    shared = [lot.CELLS[i] for i in range(9) if all(g.counts[i] >= 2 for g in groups)]
    st.write(
        "At least two counted items in each lot · " + (", ".join(shared) or "No shared region")
    )
    with st.expander("Trace counted items", type="compact"):
        choices = {r.key: r for r in combined if r.reason == lot.COUNTED}
        key = st.selectbox(
            "Counted view",
            list(choices),
            format_func=lambda k: language.message(
                "{} / {} · {}",
                choices[k].lot,
                choices[k].serial,
                language.label(lot.CELLS[choices[k].cell]),
            ),
        )
        r = choices[key]
        st.text(
            language.message(
                "{} / {} · {} · Case {}", r.lot, r.serial, language.label(lot.CELLS[r.cell]), r.key
            )
        )
        st.caption("Use product search to review the retained case.")


def _analysis(root):
    view = lot.inventory(root)
    setups = lot.options(view.entries)
    missing = sum(e.production is None for e in view.entries)
    st.caption(f"{len(view.entries)} retained visual cases · {missing} without production codes")
    if not setups:
        clear()
        st.info("Two production lots need a common product, setup, model, view and geometry.")
        return
    selected = st.selectbox("Comparable capture setup", list(setups), format_func=_label)
    st.text(_label(selected))
    available = setups[selected]
    left, right = st.columns(2)
    first = left.selectbox("First production lot", available)
    second = right.selectbox("Second production lot", [v for v in available if v != first])
    lots = first, second
    rows = lot.plan(view.entries, selected, lots)
    scope = _token(view.token, selected, lots)
    if _STATE not in st.session_state or st.session_state[_STATE][0] != scope:
        st.session_state[_STATE] = (scope, {})
    _, marks = st.session_state[_STATE]
    st.caption(
        f"{len(rows)} views in the selected product and lots · "
        f"{len(view.entries) - missing - len(rows)} linked views outside this selection"
    )
    _coverage(rows, marks)
    st.caption(
        "The earliest compatible view per item is the only candidate. "
        "Conflicting item and part numbers exclude the affected groups. "
        "Registration lasts until you close the analysis or the selection changes."
    )
    st.write(f"{len(marks)} of {sum(r.reason == lot.PENDING for r in rows)} candidates registered")
    if st.button("Clear registrations", key=scope + "clear", disabled=not marks):
        clear()
        st.rerun()
    _register(rows, marks, scope)
    enough = all(sum(r.key in marks for r in rows if r.lot == name) >= 2 for name in lots)
    confirmed = st.checkbox(
        "I verified independent physical items and comparable capture conditions in both lots.",
        key=_token(scope, marks),
        disabled=not enough,
    )
    if not enough:
        st.caption("Register at least two different items per lot to compare.")
    if confirmed and enough:
        groups = lot.compare(root, view.token, selected, lots, marks, independent=True)
        _result(groups)
    else:
        _details(rows, marks)


def reports(root):
    if not access.can("operations"):
        clear()
        return
    with st.container(border=True, key="fv-card-lots", gap="small"):
        st.subheader("Recurrence by production lot")
        st.caption("Compare registered peaks in retained 64 × 64 visual maps. No new inspection.")
        if not st.toggle("Compare production lots", key="fv_lot_open"):
            clear()
            return
        try:
            _analysis(root)
        except (visual_store.StorageError, ValueError):
            clear()
            st.warning(
                "Comparison unavailable. Refresh and verify retained cases and registration."
            )
