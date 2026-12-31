"""On-demand descriptive metal maps. Keep case data out of session caches."""

from datetime import UTC, datetime
from hashlib import sha256
from html import escape

from factoryvision.app import language, measurement_ui, presentation
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store, root_cause
from factoryvision.inference import surface_analytics as stats
from factoryvision.inference import surface_warnings as alerts

_PREFIX = "fv_surface_stats_"


def _key(*parts):
    return _PREFIX + sha256(repr(parts).encode()).hexdigest()


def _label(text):
    return escape(language.label(text))


def _choose(label, options, labels, key):
    # Keep translated labels and opaque lot IDs independent of the stored choice.
    selected = st.selectbox(
        label, list(range(len(options))), format_func=labels.__getitem__, key=key
    )
    return options[selected]


def _setup_label(scope):
    s = scope.setup
    identity = (
        language.message(
            "{} · Line {} · Station {} · View {}",
            scope.product,
            scope.line,
            scope.station,
            scope.view,
        )
        if scope.linked
        else language.label("Without production codes")
    )
    return language.message(
        "{} · {} · {} × {} · X {}–{}% · Y {}–{}%",
        identity,
        language.label(s.source),
        s.width,
        s.height,
        *s.roi[::2],
        *s.roi[1::2],
    )


def _stable(label, options, labels, key):
    # Dynamic lists retain a valid identity across refreshes and reorderings.
    ids = {_key(v): v for v in options}
    names = dict(zip(ids, labels, strict=True))
    prior = st.session_state.get(key, next(iter(ids)))
    if prior not in ids:
        st.session_state[key] = None
    selected = st.selectbox(
        label, list(ids), format_func=names.__getitem__, key=key, index=0 if prior in ids else None
    )
    if selected is None:
        st.warning("The previous selection is unavailable. Select again to continue.")
        return None
    return ids[selected]


def _settings(s):
    def show(value):
        return "—" if value is None else language.label(str(value))

    return language.message(
        "Light angle {} · Brightness limits {} / {} · Minimum edge contrast {} · Bright "
        "area limit {}",
        "—" if s.angle is None else f"{s.angle}°",
        show(s.min_light),
        show(s.max_light),
        show(s.min_edge),
        "—" if s.max_bright is None else show(s.max_bright) + "%",
    )


def _setup(sample):
    groups = tuple(sample.groups)
    labels = [language.Literal(f"{_setup_label(s)} · {_settings(s.setup)}") for s in groups]
    scope = _stable("Surface setup", groups, labels, _key("setup"))
    if scope is None:
        return None, ()
    st.text(_setup_label(scope))
    st.caption(_settings(scope.setup))
    if not scope.linked:
        st.info(
            "Missing production codes. Counts refer to inspections. The same part may appear "
            "more than once. Lot comparison is unavailable."
        )
        return scope, ()
    lots = sorted({r.lot for r in sample.groups[scope]})
    if len(lots) == 1 and _key(scope, "mode") not in st.session_state:
        return scope, tuple(lots)
    mode = st.radio(
        "Lot selection",
        ["All lots", "One lot", "Two lots"],
        horizontal=True,
        key=_key(scope, "mode"),
    )
    if mode == "All lots":
        return scope, ()
    left, right = st.columns(2)
    with left:
        first = _stable(
            "Surface lot", lots, list(map(language.Literal, lots)), _key(scope, "first")
        )
    if first is None:
        return None, ()
    if mode == "One lot":
        return scope, (first,)
    with right:
        others = [lot for lot in lots if lot != first]
        if not others:
            st.warning("A second lot is no longer available. Choose one lot or all lots.")
            return None, ()
        other = _stable(
            "Compare with lot",
            others,
            list(map(language.Literal, others)),
            _key(scope, first, "other"),
        )
    return (scope, (first, other)) if other is not None else (None, ())


def _filters(token):
    left, right = st.columns(2)
    with left:
        kinds = (None, *root_cause.DEFECTS)
        defect = _choose(
            "Finding type",
            kinds,
            [language.label(v or "All types") for v in kinds],
            _key(token, "defect"),
        )
    with right:
        levels = (None, *stats.LEVELS)
        level = _choose(
            "Provisional severity",
            levels,
            [language.label(v or "All levels") for v in levels],
            _key(token, "level"),
        )
    matched = st.checkbox("Only locations matched by a supervisor", key=_key(token, "matched"))
    st.caption(
        "Type and provisional severity come from the original line. A location match confirms "
        "neither. Unreviewed locations are included unless filtered."
    )
    return stats.Filters(defect, level, matched)


def _grid(result):
    headings = "".join(f'<th scope="col">{c}</th>' for c in stats.COLUMNS)
    rows = []
    for y in range(5):
        cells = []
        for x in range(5):
            n = result.counts[y * 5 + x]
            intensity = 0 if not n else min(4, 1 + 4 * n // result.mapped)
            cells.append(f'<td class="fv-heat-{intensity}">{n}</td>')
        rows.append(f'<tr><th scope="row">{y + 1}</th>{"".join(cells)}</tr>')
    st.html(
        language.Literal(
            f'<table class="fv-metal-grid"><caption>{_label("Spatial heatmap")}</caption>'
            f"<thead><tr><td></td>{headings}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
        )
    )
    if result.repeated:
        st.write(
            language.message(
                "Repeated zones · {}",
                ", ".join(f"{c} ({result.counts[stats.CELLS.index(c)]})" for c in result.repeated),
            )
        )
    else:
        st.caption("No zone occurs in two mapped inspections.")


def _bars(title, headers, rows):
    head = "".join(f'<th scope="col">{_label(h)}</th>' for h in headers)
    body = []
    for label, value, total in rows:
        ratio = value / total
        width = (
            f'<span aria-hidden="true" style="width:{100 * ratio:.2f}%"></span>' if value else ""
        )
        body.append(
            f'<tr><th scope="row">{escape(label)}{width}</th>'
            f"<td>{value}/{total}</td><td>{_label(f'{ratio:.1%}')}</td></tr>"
        )
    st.html(
        language.Literal(
            f'<table class="fv-causes fv-surface-bars"><caption>{_label(title)}</caption>'
            f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
        )
    )


def _panel(result, linked):
    if result.lot is not None:
        st.text(language.message("Production lot · {}", result.lot))
    elif linked:
        st.markdown("**All lots**")
    measurement_ui.metric_row(
        ("Mapped items" if linked else "Mapped inspections", str(result.mapped)),
        ("Matching inspections", str(result.matching)),
        ("Findings", str(len(result.matches))),
    )
    st.caption(
        language.message(
            "Excluded inspections · Repeats {} · Unresolved {} · Without a line {}",
            result.repeats,
            result.unresolved,
            result.unmarked,
        )
    )
    if result.ambiguous:
        st.caption(
            language.message(
                "Items excluded because first save times are tied · {}", result.ambiguous
            )
        )
    if not result.mapped:
        st.info("No assessable first inspections with a retained line in this selection.")
        return
    st.caption(
        language.message(
            "Excluded locations that differ or cannot be verified {} · Included without "
            "location review {}",
            result.disputed,
            result.unreviewed,
        )
    )
    if result.counts:
        _grid(result)
    if not result.matches:
        st.info("No findings match these filters. The mapped baseline stays unchanged.")
    else:
        for attr, name in (("defect", "Finding type"), ("level", "Provisional severity")):
            _bars(
                name,
                (name, "Findings", "Share"),
                [
                    (language.label(label), n, len(result.matches))
                    for label, n in result.breakdown(attr)
                ],
            )


def _timeline(results):
    periods = [{week.start: week for week in group.weeks} for group in results]
    dates = sorted(set().union(*periods))
    if not dates:
        return
    headers = [
        escape(result.lot) if result.lot else _label("Matching inspections") for result in results
    ]
    head = "".join(f'<th scope="col">{h}</th>' for h in headers)
    rows = []
    for day in dates:
        row = [f'<tr><th scope="row">{day.isoformat()}</th>']
        for calendar in periods:
            week = calendar.get(day)
            if week is None:
                row.append(f"<td>{_label('No data')}</td>")
                continue
            ratio = week.matching / week.mapped
            pct = _label(f"{ratio:.1%}")
            row.append(
                f"<td><strong>{week.matching}/{week.mapped}</strong> · {pct}"
                f'<span aria-hidden="true" style="width:{100 * ratio:.2f}%"></span>'
                f"<small>{_label('Findings')} {week.findings}</small></td>"
            )
        rows.append("".join(row) + "</tr>")
    st.html(
        language.Literal(
            f'<table class="fv-causes fv-surface-bars fv-surface-week">'
            f"<caption>{_label('Weekly trend')}</caption>"
            f'<thead><tr><th scope="col">{_label("Week of (UTC)")}</th>{head}</tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table>"
        )
    )


def _warning_label(signal):
    reasons = []
    if signal.rising:
        reasons.append(language.label("Increase"))
    elif signal.cluster:
        reasons.append(language.label("Concentration"))
    if signal.peers:
        reasons.append(language.label("Across lots"))
    return language.Literal(
        f"{signal.cell} · {language.label(signal.defect)} · {signal.lot} · "
        f"{signal.recent.items}/{alerts.WINDOW} · {' + '.join(reasons)}"
    )


def _warning_table(signal, matched_only):
    head = "".join(
        f'<th scope="col">{_label(name)}</th>'
        for name in ("Evidence", "Latest five", "Previous five")
    )
    pending = "Pending only · excluded" if matched_only else "Pending only"
    body = []
    for attr, title in (
        ("items", "With pattern"),
        ("reviewed", "Location matched"),
        ("pending", pending),
    ):
        cells = []
        for period in (signal.recent, signal.previous):
            if period is None:
                cells.append(f"<td>{_label('No data')}</td>")
                continue
            count = getattr(period, attr)
            width = 100 * count // alerts.WINDOW
            cells.append(
                f"<td><strong>{count}/{alerts.WINDOW}</strong>"
                f'<span aria-hidden="true" style="width:{width}%"></span></td>'
                if attr == "items"
                else f"<td>{count}</td>"
            )
        body.append(f'<tr><th scope="row">{_label(title)}</th>{"".join(cells)}</tr>')
    st.html(
        language.Literal(
            '<table class="fv-causes fv-surface-bars fv-surface-week">'
            f"<caption>{_label('Evidence for this warning')}</caption>"
            f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
        )
    )
    if matched_only:
        st.caption(
            "Pending items stay outside the count. An increase must hold even if all "
            "earlier pending locations match."
        )
    else:
        st.caption(
            "Pattern counts include pending locations. Check them before drawing conclusions."
        )
    if signal.previous is None:
        st.caption("No complete, unambiguous previous group. Increase could not be checked.")
    if signal.increase and not signal.rising:
        st.info("Earlier pending reviews could explain the difference. Increase withheld.")
    if signal.peers:
        st.text(language.message("Also found in lots · {}", ", ".join(signal.peers)))
    with st.expander("Items behind the comparison", type="compact"):
        st.caption("UTC save time · Case prefix · Matching findings")
        for label, period in (("Latest five", signal.recent), ("Previous five", signal.previous)):
            if period is not None:
                st.write(language.label(label))
                lines = []
                for row in period.rows:
                    items = [str(m.number) for r, m in period.lines if r.key == row.key]
                    lines.append(f"{_saved(row)} · {row.key[:12]} · {', '.join(items) or '—'}")
                st.text("\n".join(lines))


def _saved(row):
    seconds, micros = divmod(row.saved, 1_000_000)
    return f"{datetime.fromtimestamp(seconds, UTC):%Y-%m-%d %H:%M:%S}.{micros:06d}"


def _warnings(review, token, filters):
    st.markdown("**Early warnings**")
    assessed = sum(c.windows >= 1 for c in review.coverage)
    compared = sum(c.windows == 2 for c in review.coverage)
    st.caption(
        language.message(
            "Lots checked {} of {} · Lots with a previous group {} · Current filters apply",
            assessed,
            len(review.coverage),
            compared,
        )
    )
    with st.expander("Warning rules and lot coverage", type="compact"):
        st.write(
            "Use the latest five mapped items per lot, ordered by save time before filtering. "
            "Each rule counts an item once per finding type and zone."
        )
        st.write(
            "Concentration starts at 3 of 5. Increase also requires at least two more items "
            "than in the previous five, even allowing for earlier pending locations."
        )
        st.write("Across lots requires at least 2 of 5 in each of two or more selected lots.")
        st.write(
            "Pending only counts items with an unreviewed location and no matching review "
            "for this pattern. The supervisor filter excludes them from the pattern count."
        )
        st.caption(
            "Exploratory rules for human review. They do not predict failures or decide acceptance."
        )
        st.text(
            language.Literal(
                "\n".join(
                    language.message(
                        "Lot {} · Mapped {} · Complete groups of five {}",
                        c.lot,
                        c.mapped,
                        c.windows,
                    )
                    for c in review.coverage
                )
            )
        )
    if any(c.tied for c in review.coverage):
        st.info("Equal save times at a group boundary prevent that comparison.")
    if not assessed:
        st.info("Insufficient evidence. At least five ordered mapped items in one lot are needed.")
        return
    if not review.warnings:
        st.caption("No warning rule met in the groups checked under these filters.")
        return
    st.warning(
        language.message(
            "Lot warnings · {}. Check the original traces and part alignment.",
            len(review.warnings),
        )
    )
    key = _key(token, filters, "warning")
    signal = _choose(
        "Warning to inspect", review.warnings, [_warning_label(w) for w in review.warnings], key
    )
    st.text(_warning_label(signal))
    _warning_table(signal, filters.matches_only)
    detail = _key(key, signal.lot, signal.cell, signal.defect)
    period = signal.recent
    if signal.previous and signal.previous.lines:
        group = st.radio(
            "Evidence group", ["Latest five", "Previous five"], horizontal=True, key=detail
        )
        if group == "Previous five":
            period = signal.previous
    _source(period.lines, detail, warning=True)


def _open(key, version, number):
    if not presentation.navigation_locked():
        st.session_state.update(
            fv_reports_area="Daily work",
            fv_reports_focus="manual",
            manual_open=True,
            manual_jump=key,
            fv_surface_target=(key, version, number),
        )


def _details(results, token, filters):
    matches = [pair for group in results for pair in group.matches]
    if not matches:
        return
    st.markdown("**Trace a finding to its case**")
    key = _key(token, filters)
    mapped = all(group.counts for group in results)
    if mapped:
        cells = [None, *sorted({m.cell for _, m in matches})]
        zone = _choose(
            "Inspect a zone", cells, [language.label("All zones"), *cells[1:]], _key(key, "zone")
        )
        if zone:
            col = stats.COLUMNS.index(zone[0]) * 20
            row = (int(zone[1]) - 1) * 20
            matches = [p for p in matches if p[1].cell == zone]
            st.caption(
                language.message(
                    "Zone {} · X {}–{}% · Y {}–{}% · {} findings",
                    zone,
                    col,
                    col + 20,
                    row,
                    row + 20,
                    len(matches),
                )
            )
    _source(matches, _key(key, mapped))


def _source(matches, key, *, warning=False):
    choices = sorted(matches, key=lambda p: (-p[0].saved, p[0].key, p[1].number))
    labels = [
        language.message("{} · Finding {} · {} UTC", r.key[:12], m.number, _saved(r))
        if warning
        else language.message(
            "{} · {} · {} · Finding {} · {}",
            r.day.isoformat(),
            r.lot or "—",
            r.key[:12],
            m.number,
            language.label(m.defect),
        )
        for r, m in choices
    ]
    row, mark = _choose(
        "Warning finding" if warning else "Source finding",
        choices,
        labels,
        _key(key, "source", tuple((r.key, m.number) for r, m in choices)),
    )
    if warning:
        st.caption(language.Literal(f"{_saved(row)} UTC"))
    st.text(
        language.message(
            "Finding {} · {} · {} · {}",
            mark.number,
            language.label(mark.defect),
            language.label(mark.level),
            language.label(mark.verdict or "No location review"),
        )
    )
    st.button(
        "Open warning finding" if warning else "Open source finding",
        on_click=_open,
        args=(row.key, row.version, mark.number),
        key=_key(key, row.version, mark.number, "open"),
        disabled=presentation.navigation_locked(),
    )


def _analysis(sample):
    st.caption(
        language.message(
            "Retained plate inspections {} · Past the 30-day image window {} · Setups {}",
            sample.retained,
            sample.expired,
            len(sample.groups),
        )
    )
    if not sample.groups:
        st.info(
            "No recent plate inspections. Save a manual metal inspection with a line in Inspect."
        )
        return
    scope, lots = _setup(sample)
    if scope is None:
        return
    token, rows = stats.selection(sample, scope, lots)
    filters = _filters("selection")
    aligned = None
    with st.expander("Counting and coverage", type="compact"):
        st.write(
            "The earliest retained inspection per product, lot and serial in this setup takes "
            "priority, even if its image expired. A repeat cannot replace a missing line."
        )
        st.write(
            "The baseline includes assessable first inspections with a live line before "
            "filters. Locations that differ or cannot be verified do not contribute findings."
        )
        st.write(
            "A line contributes once at its halfway point within the inspection area. A mapped "
            "inspection counts once per zone, even when several lines share it."
        )
        st.write(
            "Weeks start on Monday in UTC using the save date. Only weeks with a mapped "
            "baseline appear. The first and last weeks may be partial."
        )
    if sum(r.mapped for r in rows) > 1:
        st.caption(
            "Compare only like views. Matching settings cannot exclude a shifted, rotated or "
            "mirrored part."
        )
        if st.checkbox(
            "I verified the same part layout, orientation and framing across these mapped "
            "inspections.",
            key=_key(token, "alignment"),
        ):
            aligned = token
        else:
            st.caption(
                "Verify alignment to combine locations. Counts and weekly trends remain available."
            )
    results = stats.analyze(sample, scope, filters, lots, aligned_selection=aligned)
    if not scope.linked:
        st.caption("Early warnings need production codes to distinguish items and lots.")
    elif aligned is None:
        st.caption("Early warnings need at least five mapped items per lot and verified alignment.")
    else:
        review = alerts.evaluate(sample, scope, filters, lots, aligned_selection=aligned)
        if review is not None:
            _warnings(review, token, filters)
    if any(r.mapped and r.counts for r in results):
        st.caption(
            "A–E run left to right and 1–5 top to bottom. Each number counts mapped "
            "inspections in that zone. Colour shows their share of the mapped baseline."
        )
        st.caption(
            "Colour bands · Zero · Below 25% · 25 to under 50% · 50 to under 75% · 75% and above."
        )
    if len(results) == 2:
        for column, group in zip(st.columns(2), results, strict=True):
            with column:
                _panel(group, scope.linked)
    else:
        _panel(results[0], scope.linked)
    _timeline(results)
    st.caption(
        "Weekly share counts mapped inspections with a matching finding. A repeated zone means "
        "at least two mapped inspections. These observations cannot establish production "
        "defect rates or causes."
    )
    _details(results, token, filters)


def reports(root):
    if not access.can("operations"):
        return
    with st.container(border=True, key="fv-card-surface-stats", gap="small"):
        st.subheader("Metal surface analytics")
        st.caption(
            "Explore human traces by zone, lot and week. Only the last 30 days of line data "
            "are available."
        )
        if not st.toggle("Open surface analytics", key=_PREFIX + "open"):
            return
        st.button("Refresh surface analytics", key=_PREFIX + "refresh")
        try:
            sample = stats.read(root)
        except manual_store.ManualError:
            st.warning("Surface analytics unavailable. Check manual case storage and refresh.")
            return
        _analysis(sample)
