"""Fixed synthetic acquisition checks, using the same lossless input path as Inspect."""

import io

import numpy as np
from PIL import Image, ImageFilter

from factoryvision.inference.input_quality import describe_input

MAX_FRAME_BYTES = 2048
CONDITIONS = ("reference", "dim", "bright", "defocus", "horizontal_motion")


def pattern_png(condition: str) -> bytes:
    """Generate the same fixed input for a preview or an isolated measurement."""
    if condition not in CONDITIONS:
        raise ValueError("Unknown capture condition.")
    y, x = np.indices((256, 256))
    target = np.where((x // 8 + y // 8) % 2, 192, 64).astype(np.uint8)
    if condition == "horizontal_motion":
        # A seven-position line exposure on a periodic target, including at the edges.
        target = np.rint(
            np.mean([np.roll(target, n, axis=1) for n in range(-3, 4)], axis=0)
        ).astype(np.uint8)
    image = Image.fromarray(target)
    if condition == "defocus":
        image = image.filter(ImageFilter.GaussianBlur(2))
    elif condition in ("dim", "bright"):
        offset = -32 if condition == "dim" else 32
        image = image.point(lambda level: level + offset)
    with io.BytesIO() as data:
        image.save(data, format="PNG")
        return data.getvalue()


def require_pattern(condition: str, payload: bytes) -> None:
    """Compare exact bytes before decoding. No caller-supplied PNG features are accepted."""
    if (
        type(payload) is not bytes
        or not 0 < len(payload) <= MAX_FRAME_BYTES
        or payload != pattern_png(condition)
    ):
        raise ValueError("Expected the selected built-in pattern.")


def measure_frame(condition: str, payload: bytes) -> tuple[float, float]:
    require_pattern(condition, payload)
    values = describe_input(payload, sharpness=True)
    return values["luma_mean"], values["edge_contrast_rms"]


def measure_condition(condition: str) -> tuple[float, float]:
    return measure_frame(condition, pattern_png(condition))
