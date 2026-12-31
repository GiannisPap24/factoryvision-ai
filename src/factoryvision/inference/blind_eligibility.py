"""Filter known participation under the station lock used for blind offer and commit."""

import sqlite3

from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import reinspection, root_cause, surface_workflow
from factoryvision.inference import traceability as trace


def _check(ok):
    if not ok:
        raise ValueError("Cannot verify previous participation.")


def _manual(db, items, actor, roster):
    _check(db.execute("PRAGMA application_id").fetchone() == (manual._APP,))
    _check(root_cause.schema_matches(db, "manual", [manual._SCHEMA]))
    if trace.case_version(db) < 10:
        return set()
    # Read attribution only. Never fetch pixels, answers, cause text or model evidence.
    involved = set()
    links = trace.for_cases(db, manual.LIMIT)
    parents = {}
    sql = "SELECT id,author,reviewed,reviewer FROM manual_cases LIMIT ?"
    rows = db.execute(sql, (manual.LIMIT + 1,)).fetchall()
    _check(len(rows) <= manual.LIMIT)
    for key, author, stamp, reviewer in rows:
        link = links.pop((key, trace.SINGLE), None)
        if not link or link.trace.item not in items:
            continue
        _check(link.operator == author and author in roster)
        _check((stamp is None and reviewer is None) or (stamp is not None and reviewer in roster))
        parents[key] = link.trace.item
        if actor in (author, reviewer):
            involved.add(key)
    _check(not links)
    sources = []
    if reinspection.enabled(db):
        sources.append(("SELECT parent,author FROM fv_reinspection", manual.LIMIT))
    version = trace.version(db)
    if version % 1000 >= 100:
        sources.append(
            ("SELECT parent,actor FROM fv_causes", manual.LIMIT * root_cause.MAX_REVISIONS)
        )
    if version >= 5000:
        sources.append(
            ("SELECT parent,actor FROM fv_quality_steps", manual.LIMIT * surface_workflow.MAX_STEPS)
        )
    for sql, limit in sources:
        for index, (key, alias) in enumerate(db.execute(sql + " LIMIT ?", (limit + 1,))):
            _check(index < limit)
            if key in parents:
                _check(alias in roster)
                if alias == actor:
                    involved.add(key)
    return {parents[key] for key in involved}


def _history(db, items, actor, roster):
    _check(db.execute("PRAGMA application_id").fetchone() == (history._APP_ID,))
    _check(trace.version(db) in (1, 11))
    _check(trace.check_schema(db, "history", [history._SCHEMA, history._BY_DATE]))
    if trace.case_version(db) < 10:
        return set()
    # Index lookups are bounded by the visual inventory. Keep disabled identities.
    excluded = set()
    for item in items:
        rows = db.execute(
            "SELECT DISTINCT operator FROM fv_trace WHERE product=? AND lot=? AND serial=? LIMIT ?",
            (*item, len(roster) + 1),
        )
        for (alias,) in rows:
            _check(alias in roster)
            if alias == actor:
                excluded.add(item)
    return excluded


class BlindRegions(vault.VisualRepairRegions):
    """Only granted to a verified blind session for selection and commitment."""

    def exclusions(self, items):
        actor = access.actor()
        roster = self._state["accounts"].keys()
        vault.check(access.blind_session() and actor in roster)
        excluded = set()
        for kind, select in (("manual", _manual), ("history", _history)):
            with vault.payload(self._db, self._state, kind, False) as (index, _):
                if index is None:
                    continue
                index.execute("PRAGMA foreign_keys=ON")
                index.execute("PRAGMA query_only=ON")
                index.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 262144)
                excluded.update(select(index, items, actor, roster))
        return excluded
