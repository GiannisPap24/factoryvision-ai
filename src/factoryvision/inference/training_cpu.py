"""Bounded CPU preprocessing check. Never load a model or initialize an accelerator."""

import hashlib
from importlib import metadata

from factoryvision import station_check
from factoryvision.inference import dataset_builder, training_dataset, training_examples

PACKAGES = ("torch", "torchvision", "pillow", "numpy")


def tensor(source, rows):
    """Build one CPU chunk and preserve canonical RGB channel order."""
    import torch
    from torchvision.transforms import functional as transforms

    tensors = []
    for row in rows:
        image = training_examples.render(source, row["id"])
        if dataset_builder._features(image)[0] != row["pixels"]:
            raise ValueError("Generated input mismatch.")
        tensors.append(transforms.pil_to_tensor(image))
    batch = (
        torch.stack(tensors)
        .to(device="cpu", dtype=torch.float32, memory_format=torch.contiguous_format)
        .div_(255)
    )
    if (
        batch.shape != (len(rows), 3, 256, 256)
        or not 0 <= batch.min().item() <= batch.max().item() <= 1
    ):
        raise ValueError("Unexpected CPU batch.")
    return batch


def _batch(source, rows):
    if len(rows) != 8:
        raise ValueError("Incomplete CPU batch.")
    batch = tensor(source, rows)
    return hashlib.sha256(batch.numpy()).hexdigest(), batch.numel() * batch.element_size()


def check(source, expected):
    """Bind the smoke check to a complete regenerated baseline, never a caller-supplied tensor."""
    data = training_dataset.reproduce(source, "baseline", expected)
    report = {
        "scope": "generated_cpu_preprocessing_only",
        "training_allowed": False,
        "gpu_checked": False,
        "model_loaded": False,
        "manifest_sha256": data["manifest_sha256"],
        "status": "UNAVAILABLE",
    }
    manifest = data["manifest"]
    if manifest["status"] != "REVIEW_REQUIRED" or expected != data["manifest_sha256"]:
        return report
    try:
        if any(metadata.version(name) != station_check.PROFILE[name] for name in PACKAGES):
            return report
        rows = [row for row in manifest["rows"] if row["assignment"] == "train"]
        first = _batch(source, rows)
        if _batch(source, rows) != first:
            return report
    except (ImportError, RuntimeError, ValueError, OSError, MemoryError, AttributeError):
        return report
    return {
        **report,
        "status": "REPRODUCED",
        "batch_sha256": first[0],
        "tensor_bytes": first[1],
        "shape": [len(rows), 3, 256, 256],
        "runs": 2,
        "versions": {key: station_check.PROFILE[key] for key in PACKAGES},
    }
