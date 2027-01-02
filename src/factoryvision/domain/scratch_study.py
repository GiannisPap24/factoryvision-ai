"""First steel development study. A draft and a review of declarations, never a run."""

from collections import Counter, defaultdict

from factoryvision.domain import leakage, training_labels
from factoryvision.domain import training_sources as sources

PROVENANCE = ("plate", "session", "lot", "evidence")
VERDICTS = ("confirmed", "uncertain", "reject")
FRAMES = 16


def plan():
    """Version the proposal separately from every local inventory and reviewer decision."""
    vocabulary = training_labels.vocabulary(sources.CR7)
    protocol = {
        "schema": "fv-scratch-feasibility-v1",
        "scope": "steel_development_only",
        "source": vocabulary["source"],
        "release": vocabulary["release"],
        "labels": vocabulary,
        "original_target": "5",
        "background": 0,
        "detector_ids": {code: int(code) + 1 for code in vocabulary["classes"]},
        "strict_original_boxes_only": True,
        "group_by": ["component", "plate", "session", "lot"],
        "inputs": {
            "development_frames": FRAMES,
            "validation_frames": 0,
            "size_px": [400, 400],
            "channels": "RGB",
            "crop": False,
            "resize": False,
            "augment": False,
        },
        "proposal": {
            "detector": "fasterrcnn_mobilenet_v3_large_fpn",
            "anchor_scales_px": [32, 64, 128, 256, 512],
            "anchor_height_over_width": ["0.5", "1", "2"],
            "classes_including_background": 8,
            "weights": None,
            "weights_backbone": None,
            "seed": 42,
            "optimizer": "SGD",
            "learning_rate": "0.001",
            "momentum": "0.9",
            "weight_decay": "0.0005",
            "batch": 2,
            "loader_workers": 0,
            "device": "cpu",
            "max_threads": 4,
            "max_updates": 8,
            "max_seconds": 600,
            "max_private_bytes": 4 * 1024**3,
            "external_stop_required": True,
            "network_allowed": False,
            "save_weights": False,
        },
        "record_only": ["stop_reason", "elapsed_seconds", "peak_private_bytes", "updates"],
        "stop_on": [
            "expired_or_invalid_evidence",
            "input_or_split_change",
            "invalid_box",
            "nonfinite_loss",
            "unapproved_access",
            "resource_limit",
            "operator_stop",
        ],
        "requires_separate_review": [
            "custody_and_purpose",
            "lineage_and_labels",
            "prior_exposure",
            "frozen_group_split_and_order",
            "environment_and_external_stop",
            "experiment_authorization",
        ],
    }
    return {
        "protocol": protocol,
        "protocol_sha256": sources.fingerprint(protocol),
        "status": "DRAFT",
        "training_allowed": False,
        "evaluation_allowed": False,
        "deployment_allowed": False,
        "5f_b_allowed": False,
    }


def _components(screen, lineage):
    # Build edges before exclusions. An excluded frame can still connect two candidates.
    first, edges = {}, []
    lots = defaultdict(set)
    for token, row in screen.items():
        origin = lineage[token]
        if origin["plate"] and origin["lot"]:
            lots[origin["plate"]].add(origin["lot"])
        for field in ("component", "plate", "session", "lot"):
            value = row[field] if field == "component" else origin[field]
            if value is not None:
                other = first.setdefault((field, value), token)
                if token != other:
                    edges.append((token, other))
    return leakage.connected_groups(screen, edges), {
        p for p, values in lots.items() if len(values) > 1
    }


def _outcome(opinions):
    if not opinions:
        return "missing"
    votes = [opinion["verdict"] for opinion in opinions]
    if len(votes) == 2 and votes[0] != votes[1]:
        return "disagreement"
    return votes[-1]


def summarize(screen, lineage, reviews):
    """Report overlapping reasons and the distinct candidate union. Never assign roles."""
    groups, conflicts = _components(screen, lineage)
    missing = Counter()
    labels = Counter()
    affected = Counter()
    flagged = Counter()
    candidates = withheld = 0
    for group in groups:
        reasons = set()
        count = 0
        sides = set()
        for token in group:
            row, origin = screen[token], lineage[token]
            for field in PROVENANCE:
                if origin[field] is None:
                    reasons.add("missing_lineage")
                    missing[field] += 1
            if origin["plate"] in conflicts:
                reasons.add("conflicting_lots")
            if row["prior"] != "held":
                sides.add(row["prior"])
            if row["held"]:
                reasons.add("technical_hold")
                continue
            count += 1
            outcome = _outcome(reviews.get(token))
            labels[outcome] += 1
            if outcome != "confirmed":
                reasons.add("label_review")
        if len(sides) > 1:
            reasons.add("previous_sides_connected")
        flagged.update(reasons)
        candidates += count
        if reasons:
            withheld += count
            for key in reasons:
                affected[key] += count
    return {
        "frames": len(screen),
        "groups_using_known_links": len(groups),
        "technical_holds": len(screen) - candidates,
        "technical_candidates": candidates,
        "minimum_frames_for_proposal": FRAMES,
        "missing_lineage_fields": {key: missing[key] for key in PROVENANCE},
        "candidate_reviews": {k: labels[k] for k in ("missing", "disagreement", *VERDICTS)},
        "groups_by_issue": dict(flagged),
        "affected_candidates_by_issue": {k: affected[k] for k in flagged},
        "withheld_candidates": withheld,
        "withheld_total": len(screen) - candidates + withheld,
        "pending_external_review": candidates - withheld,
        "roles_assigned": 0,
        "independence_verified": False,
        "labels_verified": False,
    }
