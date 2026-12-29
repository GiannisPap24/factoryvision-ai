"""Descriptive measurements on the bounded RGB input accepted by the workbench."""

from math import sqrt

from PIL import Image, ImageChops

from factoryvision.inference.uploads import decode_upload


def describe_input(payload: bytes, *, sharpness=False) -> dict:
    with decode_upload(payload) as image:
        return measure_input(image, sharpness=sharpness)


def edge_contrast_rms(luma: Image.Image) -> float | None:
    """RMS difference over horizontal and vertical neighbours, without padded edges."""
    w, h = luma.size
    pairs = (w - 1) * h + (h - 1) * w
    if not pairs:
        return None
    squared_sum = 0
    for dx, dy in ((1, 0), (0, 1)):
        if w <= dx or h <= dy:
            continue
        # Bound temporary images even for a full-resolution upload.
        for top in range(0, h - dy, 256):
            bottom = min(top + 256, h - dy)
            with (
                luma.crop((0, top, w - dx, bottom)) as first,
                luma.crop((dx, top + dy, w, bottom + dy)) as second,
                ImageChops.difference(first, second) as difference,
            ):
                squared_sum += sum(i * i * n for i, n in enumerate(difference.histogram()))
    return sqrt(squared_sum / pairs)


def measure_input(image: Image.Image, *, sharpness=False, include_distribution=False) -> dict:
    """Measure the full validated image before preview resizing."""
    with image.convert("L") as luma:
        histogram = luma.histogram()
        low, high = luma.getextrema()
        extra = {"edge_contrast_rms": edge_contrast_rms(luma)} if sharpness else {}
    if include_distribution:
        # Reuse the full-resolution measurement. Keep exports and saved readings unchanged.
        extra["luma_bins"] = tuple(sum(histogram[i : i + 16]) for i in range(0, 256, 16))
    pixels = image.width * image.height
    return {
        "width": image.width,
        "height": image.height,
        "pixels": pixels,
        "luma_min": low,
        "luma_max": high,
        "luma_mean": sum(level * count for level, count in enumerate(histogram)) / pixels,
        "black_luma_pixels": histogram[0],
        "white_luma_pixels": histogram[255],
        **extra,
    }
