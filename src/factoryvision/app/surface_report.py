"""Two A4 sheets for the same retained manual inspection. Never a disposition."""

from hashlib import sha256
from importlib.resources import files
from io import BytesIO
from threading import Lock

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from factoryvision.app.language import GREEK
from factoryvision.inference import (
    metal_surface,
    surface_map,
    surface_measurement,
    surface_workflow,
)
from factoryvision.inference.visual_store import utc

# ReportLab's dynamic TrueType subsets have per-document state.
_RENDER = Lock()
_REGULAR = "FactoryVisionPlex"
_BOLD = "FactoryVisionPlexSemiBold"
_INK = "#142F48"
_MUTED = "#41586C"
_TEAL = "#00665E"
_RULE = "#C8D6DE"
_AMBER = "#884609"
_WIDTH, _HEIGHT = A4


def reference(case):
    """Opaque local lookup hint. No production fields or user identity."""
    text = f"fv-metal-v1.9/{case.key}/{case.version}"
    code = sha256(text.encode("ascii")).hexdigest()[:20].upper()
    return "FV-" + "-".join(code[i : i + 5] for i in range(0, 20, 5))


def _fonts():
    for name, weight in ((_REGULAR, "Regular"), (_BOLD, "SemiBold")):
        if name not in pdfmetrics.getRegisteredFontNames():
            resource = files("factoryvision.app").joinpath("fonts", f"IBMPlexSans-{weight}.ttf")
            pdfmetrics.registerFont(TTFont(name, BytesIO(resource.read_bytes())))


class _Sheets:
    def __init__(self, pdf, case, greek):
        self.pdf = pdf
        self.case = case
        self.greek = greek

    def t(self, en, el):
        return el if self.greek else en

    def label(self, token):
        return GREEK[token] if self.greek else token

    def number(self, value, digits=2):
        result = f"{value:.{digits}f}"
        if value > 0 and float(result) == 0:
            result = f"<{10 ** (-digits):.{digits}f}"
        return result.replace(".", ",") if self.greek else result

    def text(self, x, top, value, width, size=10, color=_INK, bold=False):
        font = _BOLD if bold else _REGULAR
        length = pdfmetrics.stringWidth(value, font, size)
        if length > width:
            size *= width / length
        if size < 8:
            raise ValueError("Report field too long.")
        self.pdf.setFont(font, size)
        self.pdf.setFillColor(color)
        self.pdf.drawString(x, _HEIGHT - top, value)

    def bar(self, x, y, width, height=0.7, color=_RULE):
        self.pdf.setFillColor(color)
        self.pdf.rect(x, _HEIGHT - y - height, width, height, stroke=0, fill=1)

    def section(self, y, number, title):
        self.text(38, y, number, 18, 11, _TEAL, True)
        self.text(62, y, title, 490, 13, bold=True)
        self.bar(38, y + 8, 519)

    def heading(self, page, title):
        c, t = self.case, self.t
        self.bar(38, 34, 5, 15, _TEAL)
        self.text(50, 46, "FactoryVision AI", 119, 13, bold=True)
        self.text(
            171,
            45,
            t("METAL SURFACE  /  V1.9", "ΜΕΤΑΛΛΙΚΗ ΕΠΙΦΑΝΕΙΑ  /  V1.9"),
            201,
            9,
            _TEAL,
            True,
        )
        self.bar(386, 31, 171, 22, "#FFF1D9")
        self.text(
            397, 46, t("DRAFT  /  UNSIGNED", "ΠΡΟΣΧΕΔΙΟ  /  ΑΝΥΠΟΓΡΑΦΟ"), 149, 10, _AMBER, True
        )
        self.text(38, 89, title, 519, 24, bold=True)
        self.text(38, 112, self.label(metal_surface.PROFILE), 260, 11, _MUTED)
        self.text(310, 112, reference(c), 247, 11, _TEAL, True)
        self.bar(38, 129, 519, 58, "#EFF5F7")
        self.text(49, 148, t("Manual observation", "Χειροκίνητη παρατήρηση"), 222, 9, _MUTED)
        self.text(49, 171, self.label(c.surface.outcome), 222, 13, _INK, True)
        self.text(291, 148, t("Review status", "Κατάσταση αξιολόγησης"), 250, 9, _MUTED)
        status = (
            self.label(c.status)
            if c.requested or c.second
            else t("Second review not requested", "Δεν ζητήθηκε δεύτερος έλεγχος")
        )
        self.text(291, 171, status, 254, 12, _INK if c.second else _AMBER, True)
        self.bar(38, 768, 519)
        self.text(
            38,
            787,
            t(
                "For human review only. No product approval or certification.",
                "Μόνο για ανθρώπινο έλεγχο. Δεν αποτελεί έγκριση ή πιστοποίηση προϊόντος.",
            ),
            519,
            10,
            _AMBER,
            True,
        )
        self.text(38, 806, reference(c), 215, 9, _MUTED)
        self.text(265, 806, utc(c.saved), 200, 9, _MUTED)
        self.text(529, 806, f"{page} / 2", 28, 10, _INK, True)

    def observations(self):
        c, t = self.case, self.t
        self.section(217, "01", t("Inspection and review", "Επιθεώρηση και αξιολόγηση"))
        for y, title, stamp, item in (
            (246, t("First observation", "Πρώτη παρατήρηση"), c.saved, c.first),
            (267, t("Second observation", "Δεύτερη παρατήρηση"), c.reviewed, c.second),
        ):
            self.text(38, y, title, 120, 10, _MUTED)
            value = (
                f"{self.label(item.defect)}  /  {self.label(item.severity)}"
                if item
                else t("No entry", "Χωρίς καταχώριση")
            )
            self.text(164, y, value, 245, 10, bold=True)
            if stamp is not None:
                self.text(420, y, utc(stamp), 137, 9, _MUTED)
        source = self.label(c.source)
        a, b, d, e = c.surface.setup.roi
        self.text(38, 290, f"{source}   ·   {c.frame[0]} × {c.frame[1]} px", 205)
        self.text(
            251,
            290,
            t("Inspection area", "Περιοχή ελέγχου") + f"   X {a}–{d}%   /   Y {b}–{e}%",
            306,
        )
        self.text(
            38,
            311,
            t("Production link on station", "Σύνδεση με παραγωγή στον σταθμό"),
            215,
            10,
            _MUTED,
        )
        self.text(
            262,
            311,
            t("Present", "Υπάρχει") if c.production else t("Absent", "Απουσιάζει"),
            165,
            10,
            bold=True,
        )

    def row(self, y, index, finding):
        c, t = self.case, self.t
        line = finding.line
        size = surface_map.size(c.frame, finding.box, c.box, c.crop_size)
        m = surface_measurement.measure(
            line, size, surface_map.bounds(c.frame, finding.box), c.surface
        )
        if index % 2:
            self.bar(38, y - 15, 519, 39, "#F3F7F9")
        self.text(44, y, str(index), 13, 10, _TEAL, True)
        self.text(63, y, self.label(finding.defect), 119, 10, bold=True)
        self.text(188, y, self.number(m.pixels.length) + " px", 86)
        mm = "—"
        if m.millimetres:
            length = m.millimetres.length
            mm = ("<" + self.number(0.001, 3) if length < 0.001 else self.number(length, 3)) + " mm"
        self.text(284, y, mm, 112)
        grade = line.grade
        self.text(
            408,
            y,
            self.label(grade.level) if grade else t("Unrated", "Χωρίς διαβάθμιση"),
            141,
            10,
            bold=True,
        )
        x, v = m.position
        position = f"X {self.number(x, 1)}%   Y {self.number(v, 1)}%"
        self.text(63, y + 15, position, 119, 9, _MUTED)
        verdict = (
            self.label(line.verdict)
            if line.verdict
            else t("Location unchecked", "Θέση χωρίς επιβεβαίωση")
        )
        self.text(188, y + 15, verdict, 153, 9, _MUTED)
        if m.edge:
            self.text(344, y + 15, t("At edge", "Στο όριο"), 60, 9, _AMBER, True)
        if grade:
            self.text(408, y + 15, self.label(grade.basis), 142, 9, _MUTED)

    def report(self):
        c, t = self.case, self.t
        self.heading(1, t("Quality report", "Αναφορά ποιότητας"))
        self.observations()
        self.section(
            345, "02", t("Mapped findings", "Χαρτογραφημένα ευρήματα") + f"   /   {len(c.findings)}"
        )
        self.bar(38, 363, 519, 24, _INK)
        for x, w, label in (
            (44, 13, "#"),
            (63, 119, t("Type and position", "Τύπος και θέση")),
            (188, 86, t("Path in pixels", "Μήκος σε px")),
            (284, 112, t("Planar estimate", "Εκτίμηση σε mm")),
            (408, 141, t("Provisional severity", "Προσωρινή σοβαρότητα")),
        ):
            self.text(x, 379, label, w, 9, "#FFFFFF", True)
        for i, item in enumerate(c.findings, 1):
            self.row(402 + 39 * (i - 1), i, item)
        if not c.findings:
            self.text(
                43,
                413,
                t(
                    "No lines recorded. A missing trace does not establish a clear surface.",
                    "Δεν καταγράφηκαν γραμμές. Η απουσία χάραξης δεν αποκλείει ελάττωμα.",
                ),
                511,
                10,
                _MUTED,
            )
        bottom = 401 + 39 * max(1, len(c.findings))
        if c.findings:
            self.text(
                38,
                bottom,
                t(
                    "X / Y locate the path midpoint from the top left of the "
                    "inspection area. Edge marks may be incomplete.",
                    "X / Y από επάνω αριστερά στην περιοχή ελέγχου έως το μέσο της "
                    "γραμμής. Στο όριο, το ίχνος ίσως συνεχίζεται.",
                ),
                519,
                9,
                _MUTED,
            )
        self.section(bottom + 34, "03", t("Scale and limitations", "Κλίμακα και περιορισμοί"))
        scale = c.annotation.scale if c.annotation else None
        if scale:
            spans = (
                f"X   {scale.x_px} px = {self.number(scale.x_um / 1000, 3)} mm    /    "
                f"Y   {scale.y_px} px = {self.number(scale.y_um / 1000, 3)} mm"
            )
            self.text(38, bottom + 62, spans, 519, 11, _TEAL, True)
            note = t(
                "Operator-verified spans for this view only. Estimates are not "
                "certified dimensions.",
                "Διαστήματα επιβεβαιωμένα από τον χειριστή μόνο για αυτή τη λήψη. "
                "Οι διαστάσεις είναι εκτιμήσεις.",
            )
        else:
            self.text(
                38,
                bottom + 62,
                t("No verified scale", "Χωρίς επιβεβαιωμένη κλίμακα"),
                519,
                11,
                _MUTED,
                True,
            )
            note = t(
                "No physical length can be inferred from this report.",
                "Δεν προκύπτει φυσικό μήκος από αυτή την αναφορά.",
            )
        self.text(38, bottom + 81, note, 519, 10, _MUTED)
        self.text(
            38,
            bottom + 101,
            t(
                "The second observation concerns the primary region. Location "
                "checks do not confirm severity.",
                "Η δεύτερη παρατήρηση αφορά την κύρια περιοχή. Ο έλεγχος θέσης δεν "
                "επιβεβαιώνει τη σοβαρότητα.",
            ),
            519,
            10,
            _MUTED,
        )
        self.bar(38, 724, 519, 29, "#FFF1D9")
        self.text(
            48,
            743,
            t("Image warnings", "Προειδοποιήσεις εικόνας")
            + f"   {len(c.surface.flags)}    /    "
            + t(
                "Read the inspection record on page 2 before use.",
                "Διαβάστε το δελτίο στη σελίδα 2 πριν από τη χρήση.",
            ),
            498,
            10,
            _AMBER,
            True,
        )
        self.pdf.showPage()

    def record(self):
        c, t = self.case, self.t
        self.heading(2, t("Inspection record", "Δελτίο επιθεώρησης"))
        self.section(219, "01", t("Checks before signing", "Έλεγχοι πριν από την υπογραφή"))
        self.text(38, 249, t("Recorded at", "Καταγραφή") + "   " + utc(c.saved), 287, 10, bold=True)
        self.text(
            329,
            249,
            t("Mapped findings", "Χαρτογραφημένα ευρήματα") + f"   {len(c.findings)}",
            228,
            10,
            bold=True,
        )
        self.text(38, 273, t("Image warnings", "Προειδοποιήσεις εικόνας"), 519, 10, _MUTED, True)
        for i, warning in enumerate(c.surface.flags):
            self.text(38, 292 + 15 * i, self.label(warning), 519, 10, _AMBER)
        if not c.surface.flags:
            self.text(
                38,
                292,
                t(
                    "No warning recorded. Verify image suitability on the station.",
                    "Δεν καταγράφηκε προειδοποίηση. Ελέγξτε την καταλληλότητα της "
                    "εικόνας στον σταθμό.",
                ),
                519,
            )
        self.text(
            38,
            376,
            t("Reinspection of the primary region", "Επανεπιθεώρηση κύριας περιοχής"),
            519,
            10,
            _MUTED,
            True,
        )
        repair = c.repair
        value = t("No entry", "Χωρίς καταχώριση")
        if repair:
            value = (
                f"{self.label(repair.action)}   /   {self.label(repair.conclusion)}   ·   "
                f"{utc(repair.saved)}"
            )
        self.text(38, 395, value, 519)
        notice = t(
            "This draft contains no product decision.",
            "Το προσχέδιο δεν καταγράφει απόφαση για το τεμάχιο.",
        )
        if c.rules:
            latest = surface_workflow.current(c)
            status = (
                self.label(latest.decision.action)
                if latest
                else t("No current decision", "Χωρίς ισχύουσα απόφαση")
            )
            notice = t("Station rule", "Κανόνας σταθμού") + f" {c.rules[-1].number}   /   {status}"
        self.bar(38, 413, 519, 59, "#FFF1D9")
        self.text(
            49,
            432,
            notice,
            496,
            11,
            _AMBER,
            True,
        )
        self.text(
            49,
            448,
            t(
                "Match the reference to the current case and the physical item. "
                "Review all warnings and disagreements.",
                "Αντιστοιχίστε την αναφορά με την τρέχουσα υπόθεση και το τεμάχιο. "
                "Ελέγξτε προειδοποιήσεις και διαφωνίες.",
            ),
            496,
            9,
            _AMBER,
        )
        self.text(
            49,
            462,
            t(
                "If evidence is insufficient, request a new inspection. Agreement "
                "alone does not release a part.",
                "Αν τα στοιχεία δεν επαρκούν, ζητήστε νέα επιθεώρηση. Η συμφωνία "
                "δεν επιτρέπει αποδέσμευση.",
            ),
            496,
            9,
            _AMBER,
        )
        self.section(
            502,
            "02",
            t(
                "For an authorized reviewer to complete",
                "Συμπληρώνεται από εξουσιοδοτημένο αξιολογητή",
            ),
        )
        for y, title in (
            (534, t("Part and lot reference", "Στοιχεία τεμαχίου και παρτίδας")),
            (584, t("Applicable instruction and revision", "Ισχύουσα οδηγία και έκδοση")),
            (
                634,
                t(
                    "Decision, justification and follow-up",
                    "Απόφαση, αιτιολόγηση και επόμενες ενέργειες",
                ),
            ),
        ):
            self.text(38, y, title, 519, 10, _MUTED)
            self.bar(38, y + 28, 519)
        self.bar(38, 689, 519)
        for x, width, title in (
            (38, 192, t("Reviewer and role", "Αξιολογητής και ρόλος")),
            (250, 119, t("Date", "Ημερομηνία")),
            (389, 168, t("Signature", "Υπογραφή")),
        ):
            self.text(x, 709, title, width, 10, _MUTED)
            self.bar(x, 747, width)
        self.pdf.showPage()


def render(case, *, greek):
    """Render a validated snapshot in memory without invoking any session APIs."""
    with _RENDER:
        _fonts()
        stream = BytesIO()
        pdf = Canvas(stream, pagesize=A4, pageCompression=1)
        sheets = _Sheets(pdf, case, greek)
        pdf.setTitle(
            sheets.t(
                "Draft quality report and inspection record",
                "Προσχέδιο αναφοράς ποιότητας και δελτίου επιθεώρησης",
            )
        )
        pdf.setAuthor("FactoryVision AI")
        pdf.setCreator("FactoryVision AI")
        sheets.report()
        sheets.record()
        pdf.save()
        return stream.getvalue()
