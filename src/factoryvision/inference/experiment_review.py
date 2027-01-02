"""Rebuild the session's completed geometry versions. No path, model or job dispatch."""

from factoryvision.domain import experiment_lab as shapes
from factoryvision.domain import experiment_review as metrics
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import experiment_lab as lab
from factoryvision.inference import training_intake

SCHEMA = "fv-shape-review-v1"
LIMIT = 128 * 1024
_MAX = len(lab.CHOICES) * len(shapes.BUDGETS)


def _entry(selection, budget, digest):
    if (
        type(selection) is not str
        or selection not in lab.CHOICES
        or type(budget) is not int
        or budget not in shapes.BUDGETS
        or not training_intake._digest(digest)
    ):
        raise ValueError("Invalid completed experiment.")
    return selection, budget


def build(book, *, complete=False):
    """Build atomically. An existing version must match even when filling all nine slots."""
    if type(book) is not dict or len(book) > _MAX or (not complete and not book):
        raise ValueError("Expected completed experiments.")
    sources = []
    runs = {}
    requested = dict(book)
    for (selection, budget), digest in book.items():
        _entry(selection, budget, digest)
    if complete:
        for budget in shapes.BUDGETS:
            requested.setdefault((lab.ALL, budget), None)
    for (selection, budget), expected in requested.items():
        report = lab.run(selection, budget)
        digest = report["report_sha256"]
        if expected is not None and digest != expected:
            raise ValueError("Session version did not reproduce.")
        sources.append({"selection": selection, "budget": budget, "report_sha256": digest})
        for run in report["runs"]:
            key = budget, shapes.STRATEGIES.index(run["recipe"]["strategy"])
            if runs.setdefault(key, run) != run:
                raise ValueError("Conflicting versions.")
    body = {
        "schema": SCHEMA,
        "scope": "generated_box_geometry_only",
        "engine_version": shapes.VERSION,
        "dataset_sha256": lab.DATASET,
        "sources": sources,
        **metrics.compare([runs[key] for key in sorted(runs)]),
        "training_allowed": False,
        "deployment_allowed": False,
        "independent_evaluation": False,
        "model_loaded": False,
    }
    return {**body, "report_sha256": fingerprint(body)}


def _book(sources):
    if type(sources) is not list or not 1 <= len(sources) <= _MAX:
        raise ValueError("Invalid review size.")
    book = {}
    for entry in sources:
        if type(entry) is not dict or entry.keys() != {"selection", "budget", "report_sha256"}:
            raise ValueError("Invalid source.")
        digest = entry["report_sha256"]
        key = _entry(entry["selection"], entry["budget"], digest)
        if key in book:
            raise ValueError("Duplicate source.")
        book[key] = digest
    return book


def reproduce(stream, expected):
    """Admit only an exact reconstruction. No uploaded values are displayed as results."""
    if not training_intake._digest(expected):
        raise ValueError("Keep the digest separately.")
    supplied = training_intake.read_document(stream, LIMIT)
    if (
        type(supplied) is not dict
        or supplied.get("schema") != SCHEMA
        or supplied.get("report_sha256") != expected
    ):
        raise ValueError("Expected a shape review.")
    book = _book(supplied.get("sources"))
    rebuilt = build(book)
    if rebuilt["report_sha256"] != expected or canonical(rebuilt) != canonical(supplied):
        raise ValueError("Review did not reproduce.")
    return book, rebuilt


def verify(stream, expected):
    _, rebuilt = reproduce(stream, expected)
    return {
        "status": "REPRODUCED",
        "report_sha256": expected,
        "scope": rebuilt["scope"],
        "versions": len(rebuilt["versions"]),
        "comparisons": len(rebuilt["comparisons"]),
        "training_allowed": False,
        "deployment_allowed": False,
        "independent_evaluation": False,
    }


def markdown(report):
    """English companion for the rebuilt JSON. Only fixed labels and derived values."""
    lines = [
        "# FactoryVision AI · Synthetic shape review",
        "",
        f"Engine {report['engine_version']} · {report['development_views']} development views · "
        f"{report['validation_views']} validation views from "
        f"{report['validation_parents']} generated pairs.",
        "",
        "Centred boxes only. No detector, training, independent evaluation or deployment approval.",
        "",
        f"Dataset SHA-256 `{report['dataset_sha256']}`",
        "",
        f"Review SHA-256 `{report['report_sha256']}`",
        "",
        "## Completed configurations",
        "",
        "A match requires IoU ≥ 0.50. Mean IoU and differences use millionths. "
        "Calls count overlap calculations for one search and validation pass, excluding replay.",
        "",
        "| Strategy and limit | Used | Stop | Matches | Long marks | Compact | Mean IoU | Calls |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for row in report["versions"]:
        summary = row["validation"]
        counts = " | ".join(
            f"{summary[f]['matches']}/{summary[f]['views']}" for f in metrics.FAMILIES
        )
        calls = row["development_iou_calls"] + row["validation_iou_calls"]
        lines.append(
            f"| {row['key']} | {row['used']} | {row['stop']} | {counts} | "
            f"{summary['overall']['mean_ppm']} | {calls} |"
        )
    lines.extend(["", "## Matched comparisons", ""])
    if report["comparisons"]:
        lines.extend(
            [
                "Each row changes one setting. Gains and losses count views crossing the match "
                "threshold. Differences subtract the reference from the candidate. The range "
                "omits one complete validation parent at a time. It measures sensitivity only.",
                "",
                "| Reference | Candidate | Gained | Lost | Mean IoU change | Omit one pair |",
                "|---|---|---:|---:|---:|---:|",
            ]
        )
        for pair in report["comparisons"]:
            delta = pair["by_family"]["overall"]
            low, high = pair["omit_one_parent_delta_mean_ppm"]
            lines.append(
                f"| {pair['reference']} | {pair['candidate']} | {delta['gained']} | "
                f"{delta['lost']} | {delta['delta_mean_ppm']:+d} | {low:+d} to {high:+d} |"
            )
    else:
        lines.append("No pair changes just one setting.")
    lines.extend(["", "## Reproducibility", ""])
    lines.append(
        "Use the accompanying JSON and a separately recorded review digest to rebuild all "
        "versions. The digests identify settings and results. Repeats share the same views."
    )
    lines.append("")
    for source in report["sources"]:
        lines.append(
            f"- {source['selection']} · limit {source['budget']} · `{source['report_sha256']}`"
        )
    return ("\n".join(lines) + "\n").encode()
