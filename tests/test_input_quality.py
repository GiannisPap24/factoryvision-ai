"""Offline input measurements and the public CLI with fabricated pixels."""

import io
import json
import math
import sys
from itertools import pairwise
from types import SimpleNamespace

import pytest
from PIL import Image, ImageFilter

from factoryvision.cli import main
from factoryvision.inference import uploads
from factoryvision.inference.input_quality import edge_contrast_rms


def read_input(stream, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=stream))
    code = main(["check-input", "--stdin"])
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_uniform_input(fmt, monkeypatch, capsys):
    content = io.BytesIO()
    Image.new("RGB", (4, 3), (64, 64, 64)).save(content, format=fmt)
    content.seek(0)
    code, report = read_input(content, monkeypatch, capsys)
    assert code == 0
    assert report == {
        "schema": "input-quality-v1",
        "source": "stdin",
        "accepted": True,
        "inference_executed": False,
        "width": 4,
        "height": 3,
        "pixels": 12,
        "luma_min": 64,
        "luma_max": 64,
        "luma_mean": 64,
        "black_luma_pixels": 0,
        "white_luma_pixels": 0,
    }


def test_luma_endpoints(monkeypatch, capsys):
    content = io.BytesIO()
    Image.frombytes("L", (2, 1), bytes((0, 255))).save(content, format="PNG")
    content.seek(0)
    code, row = read_input(content, monkeypatch, capsys)
    assert code == 0 and row["luma_mean"] == 127.5
    assert (row["luma_min"], row["luma_max"]) == (0, 255)
    assert row["black_luma_pixels"] == row["white_luma_pixels"] == 1


def test_input_limits_and_invalid_image(monkeypatch, capsys):
    stream = io.BytesIO(b"x" * (uploads.MAX_BYTES + 10))
    for content in (stream, io.BytesIO(b"invalid"), io.BytesIO()):
        code, result = read_input(content, monkeypatch, capsys)
        assert code == 2 and result["accepted"] is False and result["error"]
        assert result["inference_executed"] is False and "luma_min" not in result
    assert stream.tell() == uploads.MAX_BYTES + 1


def test_unreadable_input(monkeypatch, capsys):
    class ClosedInput:
        def read(self, size):
            raise OSError("private detail")

    code, row = read_input(ClosedInput(), monkeypatch, capsys)
    assert code == 2 and row["error"] == "Cannot read the input stream."


def test_builtin_input(capsys):
    assert main(["check-input", "--demo"]) == 0
    row = json.loads(capsys.readouterr().out)
    assert row["source"] == "synthetic_demo" and row["inference_executed"] is False
    assert row["pixels"] == 384 * 320 and row["luma_min"] < row["luma_max"]


@pytest.mark.parametrize("size", [(1, 1), (1, 517), (517, 1), (7, 517)])
def test_edge_contrast_matches_neighbor_pairs_across_strip_boundaries(size):
    width, height = size
    data = bytes((x * 37 + y * 43) % 256 for y in range(height) for x in range(width))
    image = Image.frombytes("L", size, data)
    differences = [
        (data[y * width + x] - data[(y + dy) * width + x + dx]) ** 2
        for dx, dy in ((1, 0), (0, 1))
        for y in range(height - dy)
        for x in range(width - dx)
    ]
    expected = math.sqrt(sum(differences) / len(differences)) if differences else None
    assert edge_contrast_rms(image) == expected


def test_progressive_blur_reduces_edge_contrast():
    size = (128, 128)
    pattern = bytes(255 * ((x // 8 + y // 8) % 2) for y in range(128) for x in range(128))
    target = Image.frombytes("L", size, pattern)
    scores = [edge_contrast_rms(target.filter(ImageFilter.GaussianBlur(r))) for r in (0, 1, 2, 4)]
    assert all(a > b > 0 for a, b in pairwise(scores))
    assert edge_contrast_rms(Image.new("L", size, 90)) == 0


def test_sharpness_cli_is_opt_in(capsys):
    assert main(["check-input", "--demo", "--sharpness"]) == 0
    row = json.loads(capsys.readouterr().out)
    assert row["schema"] == "input-quality-v2" and 0 < row["edge_contrast_rms"] < 255
