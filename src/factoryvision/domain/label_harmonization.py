"""Source-specific vocabulary for 5K.1.3. Never infer absence or part disposition."""

from dataclasses import dataclass

VERSION = "1.0.0"
SCRATCH = "scratch"
OTHER = "other_defect"
IMPURITY = "impurity"
MIXED = "mixed"
UNKNOWN = "unknown"
CLEAR = "reported_clear"
CATEGORIES = (SCRATCH, OTHER, IMPURITY, MIXED, UNKNOWN, CLEAR)


@dataclass(frozen=True)
class Rule:
    text: str
    term: str | None
    family: str


# Only fictional taxonomies. Match exact text as well as code to catch drift.
# Keep source revisions independent of the version of these mapping rules.
_RULES = {
    (101, "A1"): {
        "SC": Rule("Surface scratch", SCRATCH, SCRATCH),
        "DT": Rule("Dent", "dent", OTHER),
        "WS": Rule("Water stain", "water_stain", IMPURITY),
        "OK": Rule("No visible defect", CLEAR, CLEAR),
    },
    (102, "B1"): {
        "SC": Rule("Surface contamination", "contamination", IMPURITY),
        "LN": Rule("Scratch line", SCRATCH, SCRATCH),
        "D1": Rule("Impact dent", "dent", OTHER),
        "B2": Rule("Raised bump", "bump", OTHER),
        "DF": Rule("Defect", None, UNKNOWN),
        "MK": Rule("Possible mark", None, UNKNOWN),
    },
}


def _match(rules, code, text):
    if rules is None:
        return None, "unknown_vocabulary"
    rule = rules.get(code)
    if rule is None:
        return None, "unknown_code"
    if rule.text != text:
        return None, "text_mismatch"
    return rule, "ambiguous" if rule.term is None else None


def harmonize(source, revision, labels):
    """Preserve each original (code, text) in order, even when mapping is incomplete."""
    if (
        type(source) is not int
        or type(revision) is not str
        or type(labels) is not tuple
        or any(
            type(pair) is not tuple or len(pair) != 2 or any(type(v) is not str for v in pair)
            for pair in labels
        )
    ):
        raise ValueError("Invalid source label record.")
    rules = _RULES.get((source, revision))
    issues = []
    terms = {}
    mapped = []
    if not labels:
        issues.append("missing")
    for code, text in labels:
        rule, issue = _match(rules, code, text)
        term = rule.term if rule else None
        if issue:
            issues.append(issue)
        elif term in terms:
            issues.append("repeated")
        else:
            terms[term] = rule.family
        mapped.append(
            {
                "original_code": code,
                "original_text": text,
                "term": term,
                "family": rule.family if rule else UNKNOWN,
                "issue": issue,
            }
        )

    if CLEAR in terms and len(terms) > 1:
        issues.append("conflict")
    if issues:
        category = UNKNOWN
    elif len(terms) > 1:
        category = MIXED
        issues.append("multiple")
    else:
        category = next(iter(terms.values()))
        if category == CLEAR:
            issues.append("clear_claim")

    return {
        "source": source,
        "source_revision": revision,
        "mapping_version": VERSION,
        "labels": mapped,
        "category": category,
        "issues": list(dict.fromkeys(issues)),
        "label_review_required": bool(issues),
        "scratch_evidence": "mentioned" if SCRATCH in terms else "not_established",
        "scratch_negative": None,
        "part_decision": None,
    }
