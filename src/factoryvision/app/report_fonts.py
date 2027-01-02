"""Use the same bundled Greek and Latin fonts in all local PDF reports."""

from contextlib import contextmanager
from importlib.resources import files
from io import BytesIO
from threading import Lock

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

REGULAR = "FactoryVisionPlex"
BOLD = "FactoryVisionPlexSemiBold"
_RENDER = Lock()


@contextmanager
def rendering():
    # ReportLab's dynamic TrueType subsets have per-document state.
    with _RENDER:
        for name, weight in ((REGULAR, "Regular"), (BOLD, "SemiBold")):
            if name not in pdfmetrics.getRegisteredFontNames():
                font = files("factoryvision.app").joinpath("fonts", f"IBMPlexSans-{weight}.ttf")
                pdfmetrics.registerFont(TTFont(name, BytesIO(font.read_bytes())))
        yield
