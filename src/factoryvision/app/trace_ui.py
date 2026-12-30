"""Local production records. Only the explicit run or save commits the confirmed codes."""

from hashlib import sha256

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import inspection_history, manual_store, trace_lookup, visual_store
from factoryvision.inference import traceability as trace


def clear(scope):
    for key in list(st.session_state):
        if key.startswith("production_" + scope + "_"):
            st.session_state.pop(key, None)


def _token(*values):
    return sha256(repr(values).encode()).hexdigest()


def describe(value):
    def entry(title, code):
        return f"{language.label(title)} {code}"

    st.text(
        language.Literal(
            "  ·  ".join(
                [
                    entry("Product", value.product),
                    entry("Lot", value.lot),
                    entry("Serial", value.serial),
                ]
            )
            + "\n"
            + "  ·  ".join(
                [
                    entry("View", value.view),
                    entry("Line", value.line),
                    entry("Shift", value.shift),
                    entry("Station", value.station),
                ]
            )
        )
    )


def saved(link):
    if link:
        st.markdown("**Production identity**")
        describe(link.trace)
        st.caption(
            language.message(
                "{} input · Saved by {}",
                language.label(link.trace.method),
                link.operator or language.label("local owner"),
            )
        )


def _field(where, label, key, default=""):
    return where.text_input(label, key=key, value=default)


def _product(prefix, suffix=""):
    a, b = st.columns(2)
    return _field(a, "Product code" + suffix, prefix + "product"), _field(
        b, "Production lot" + suffix, prefix + "lot"
    )


def inputs(images, method, prefix, *, batch, context=""):
    full = method == "QR" or (
        method == "Barcode"
        and st.checkbox("Full label with all fields" + context, key=prefix + "full")
    )
    if full:
        st.caption("Use a keyboard scanner or paste the decoded label in this order.")
        st.code(trace.FORMAT, language=None, wrap_lines=True)
        st.caption("Example · FV1|P42|LOT9|0007|L2|AM|S1|TOP")
    else:
        if method == "Barcode":
            st.caption("Scan the serial with a keyboard scanner. Enter the other fields below.")
        shared = len(images) == 1 or st.checkbox(
            "Shared product and lot", True, key=prefix + "shared"
        )
        if shared:
            product, lot = _product(prefix, context)
        a, b, c = st.columns(3)
        line = _field(a, "Line" + context, prefix + "line")
        shift = _field(b, "Shift" + context, prefix + "shift")
        station = _field(c, "Station" + context, prefix + "station")
    links = {}
    invalid = []
    for image in images:
        item = prefix + image + "_"
        suffix = " · " + image if batch else context
        if batch:
            st.markdown("**" + image + "**")
        if full:
            raw = _field(st, method + " label" + suffix, item + "label")
        else:
            if not shared:
                product, lot = _product(item, suffix)
            a, b = st.columns(2)
            serial = _field(
                a,
                ("Serial number" if method == "Manual" else "Barcode serial") + suffix,
                item + "serial",
            )
            view = _field(b, "View code" + suffix, item + "view", "MAIN")
        try:
            if full:
                value = trace.scan(raw, method)
            elif method == "Barcode":
                value = trace.scan(
                    serial, method, context=(product, lot, line, shift, station, view)
                )
            else:
                value = trace.Trace(product, lot, serial, line, shift, station, view)
        except trace.InvalidTrace:
            invalid.append(image)
        else:
            links[image] = value
    if invalid:
        st.info(
            "Complete the post-repair codes."
            if context
            else "Complete or correct the codes for " + ", ".join(invalid) + "."
        )
        return None
    return links


def capture(scope, images=(trace.SINGLE,), *, saving=False):
    """Empty map means off. None means incomplete and blocks the action."""
    prefix = "production_" + scope + "_"
    if not images or not st.toggle("Product traceability", key=prefix + "enabled"):
        return {}
    with st.container(border=True, gap="small"):
        st.caption(
            "Use permitted product codes only. No personal data. Codes are case-sensitive, "
            "1–32 letters (A–Z, a–z), digits, dots, hyphens or underscores. "
            "Start with a letter or digit."
        )
        method = st.selectbox("Entry method", trace.METHODS, key=prefix + "method")
        links = inputs(images, method, prefix + method + "_", batch=scope == "batch")
        if not links:
            return None
        if len(links) == 1:
            if scope == "batch":
                st.caption("Link to " + images[0])
            describe(next(iter(links.values())))
        else:
            st.table(
                [
                    {
                        "Input": image,
                        "Product": v.product,
                        "Lot": v.lot,
                        "Serial": v.serial,
                        "View": v.view,
                        "Line": v.line,
                        "Shift": v.shift,
                        "Station": v.station,
                    }
                    for image, v in links.items()
                ]
            )
            count = len({v.item for v in links.values()})
            if count < len(links):
                noun = "item" if count == 1 else "items"
                st.info(f"{len(links)} views · {count} distinct {noun}. Check repeated serials.")
        if scope == "manual":
            notice = "The codes follow the manual case for 90 days."
        elif saving:
            notice = "The next run saves codes with scored inputs until you delete that history."
        else:
            notice = (
                "History saving is off. Codes stay in this session unless you save a visual case."
            )
        st.caption(
            notice + " The first traced save upgrades that store. Older apps cannot read it."
        )
        if scope != "manual":
            st.caption("Changes apply to the next run. Existing results keep their original codes.")
        token = _token(images, links, saving)
        if st.checkbox(
            "I checked these codes and may link them to the inspection.",
            key=prefix + "confirm_" + token,
        ):
            return links
        return None


def _open_manual(key):
    st.session_state["manual_jump"] = key
    st.session_state["manual_open"] = True


def _open_visual(key):
    st.session_state.update(
        fv_visual_open=True,
        fv_library_filters=False,
        fv_work_queue="All cases",
        fv_follow_selection=key,
    )


def _search(root):
    a, b, c = st.columns(3)
    values = (
        _field(a, "Product code", "production_search_product"),
        _field(b, "Production lot", "production_search_lot"),
        _field(c, "Serial number", "production_search_serial"),
    )
    if not any(values):
        st.caption("Enter one or more exact codes. Case and leading zeros matter.")
        return
    query = trace.Query(*values)
    if st.button("Find records", key="production_search_find", icon=":material/search:"):
        st.session_state["production_search_active"] = _token(values)
    if st.session_state.get("production_search_active") != _token(values):
        return
    records, more = trace_lookup.find(root, query)
    if not records:
        st.info("No retained records match these codes.")
        return
    if more:
        st.warning(
            f"Showing the latest {trace.PAGE} matches only. Narrow the search for earlier records."
        )
    items = list(dict.fromkeys(r.production.trace.item for r in records))
    st.caption(
        f"Distinct items · {len(items)}. Linked records shown · {len(records)}. "
        "A visual case and a run can describe the same capture."
    )
    item = st.selectbox(
        "Product / lot / serial",
        items,
        format_func=lambda x: " / ".join(x),
        key="production_search_item_" + _token(items),
    )
    selected = [r for r in records if r.production.trace.item == item]
    st.table(
        [
            {
                "Saved (UTC)": r.saved[:19].replace("T", " "),
                "Source": r.source,
                "Input": r.image,
                "View": r.production.trace.view,
                "Line": r.production.trace.line,
                "Shift": r.production.trace.shift,
                "Station": r.production.trace.station,
                "Reference": r.reference[:12],
            }
            for r in selected
        ]
    )
    identities = tuple((r.source, r.reference, r.image) for r in selected)
    idx = st.selectbox(
        "Linked record",
        range(len(selected)),
        format_func=lambda n: language.message(
            "{} · {} · {} · {}",
            language.label(selected[n].source),
            selected[n].reference[:12],
            language.label(selected[n].image),
            selected[n].production.trace.view,
        ),
        key="production_search_record_" + _token(identities),
    )
    record = selected[idx]
    describe(record.production.trace)
    st.text(record.detail)
    st.caption(
        language.message(
            "Entry via {} · Saved by {}",
            language.label(record.production.trace.method),
            record.production.operator or language.label("local owner"),
        )
    )
    st.code(record.reference, language=None, wrap_lines=True)
    jump_key = "production_jump_" + _token(identities[idx])
    if record.source == "Manual":
        st.button(
            "Show in Manual cases", key=jump_key, on_click=_open_manual, args=(record.reference,)
        )
    elif record.source == "Visual case":
        st.button(
            "Show in Visual memory", key=jump_key, on_click=_open_visual, args=(record.reference,)
        )


def reports(root):
    with st.container(border=True, key="fv-card-trace", gap="small"):
        st.subheader("Product traceability")
        st.caption(
            "Find saved runs, manual inspections and visual cases by product, lot or serial."
        )
        if not st.toggle("Open product search", key="production_open"):
            st.session_state.pop("production_search_active", None)
            return
        try:
            _search(root)
        except trace.InvalidTrace as exc:
            st.warning(str(exc))
        except (
            manual_store.ManualError,
            visual_store.StorageError,
            inspection_history.HistoryError,
        ):
            st.warning("Production search unavailable. Check the local stores before retrying.")
