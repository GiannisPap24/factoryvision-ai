"""Scalar-only setup comparison. Pasted recipes never select or load a model."""

import json

from factoryvision.inference.reporting import model_info

MAX_LENGTH = 512


def current_setup(values, category, source, model_id):
    info = model_info(category, model_id) if model_id is not None else None
    return {
        "recipe": 1,
        "category": category,
        "source": source,
        "model": model_id,
        "artifact": info.registered_artifact_sha256 if info else None,
        "catalog": info.catalog_sha256 if info else None,
        "width": values["width"],
        "height": values["height"],
        "brightness": values["luma_mean"],
        "contrast": values["edge_contrast_rms"],
    }


def encode(setup):
    return json.dumps(setup, separators=(",", ":"), allow_nan=False)


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _decode(current, text):
    try:
        if type(text) is not str or len(text) > MAX_LENGTH:
            raise ValueError
        saved = json.loads(text, object_pairs_hook=_unique)
        if not isinstance(saved, dict) or saved.keys() != current.keys():
            raise ValueError
        for key in ("recipe", "width", "height"):
            if type(saved[key]) is not int:
                raise ValueError
        if min(saved["width"], saved["height"]) < 1:
            raise ValueError
        for key in ("category", "source", "model", "artifact", "catalog"):
            if saved[key] is not None and type(saved[key]) is not str:
                raise ValueError
        for key in ("brightness", "contrast"):
            if key == "contrast" and saved[key] is None and saved["width"] == saved["height"] == 1:
                continue
            if type(saved[key]) not in (int, float) or not 0 <= saved[key] <= 255:
                raise ValueError
        if (saved["contrast"] is None) != (saved["width"] == saved["height"] == 1):
            raise ValueError
    except (ValueError, RecursionError):
        raise ValueError("Invalid recipe. Paste the complete setup code.") from None
    return saved


def compare(current, text):
    """Return differences only for a compatible setup. Never echo pasted values."""
    saved = _decode(current, text)
    if saved["recipe"] != current["recipe"]:
        raise ValueError("Recipe version is unsupported.")
    reasons = []
    for fields, reason in (
        (("category", "source"), "Category or image source differs."),
        (("model", "artifact", "catalog"), "Model differs, is unavailable or has changed version."),
        (("width", "height"), "Image dimensions differ."),
    ):
        if any(saved[key] != current[key] for key in fields):
            reasons.append(reason)
    if reasons:
        raise ValueError(" ".join(reasons))
    return (
        current["brightness"] - saved["brightness"],
        None if current["contrast"] is None else current["contrast"] - saved["contrast"],
    )
