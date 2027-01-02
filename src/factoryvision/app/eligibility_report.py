"""Bilingual A4 review sheet. Each page keeps the source, purpose and decision visible."""

from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from factoryvision.app import aluminium_report, language, report_fonts
from factoryvision.domain import dataset_eligibility as evidence

TITLES = {**aluminium_report.TITLES, "purpose": "Purpose and study design"}
ROLES = aluminium_report.ROLES
QUESTION = (
    "One matte aluminium plate at first inspection. Refer a suspected scratch for human review."
)
DECISION = "Not cleared · 5F-B blocked"
LIMITS = "No access, mixing, training or evaluation. No automatic rejection or pixel claim."
DEPTH = {"source_dossier": "Source dossier", "registry_screen": "Registry screening only"}


def render(source, purpose, *, greek):
    report = evidence.report(source, purpose)
    tr = language.GREEK.__getitem__ if greek else str
    item = report["identity"]
    checks = list(report["checks"].items())
    target = BytesIO()
    ink, muted, accent = "#142F48", "#41586C", "#2437B8"
    width, height = A4
    left, right = 36, width - 36

    def line(x, y, value, size=10, color=ink, bold=False, end=right):
        pdf.setFillColor(color)
        pdf.setFont(report_fonts.BOLD if bold else report_fonts.REGULAR, size)
        if pdf.stringWidth(value) > end - x:
            raise ValueError("Eligibility line exceeds page width.")
        pdf.drawString(x, height - y, value)

    def wrap(x, y, value, size=10, color=ink):
        for part in simpleSplit(value, report_fonts.REGULAR, size, right - x):
            line(x, y, part, size, color)
            y += size + 4
        return y

    with report_fonts.rendering():
        pdf = Canvas(target, pagesize=A4, invariant=1, pageCompression=1)
        pdf.setTitle(tr("Scientific Eligibility Report"))
        pdf.setCreator("FactoryVision AI")
        pdf.setAuthor("FactoryVision AI")
        # Three checks per page leave room for longer Greek translations and source notes.
        pages = (len(checks) + 2) // 3
        for page in range(pages):
            line(left, 40, "FactoryVision AI    /    5K.1.10", 11, accent, True)
            line(306, 40, tr(DECISION), 10, "#87430A", True)
            line(left, 74, tr("Scientific Eligibility Report"), 20, ink, True)
            line(
                left,
                99,
                f"{report['study']}    /    {tr(evidence.PURPOSES[purpose][0])}",
                11,
                accent,
                True,
            )
            line(left, 120, f"{item['provider']}   /   {item['title']}", 10, ink, True)
            line(
                left,
                138,
                f"{item['identifier']}    /    {tr(DEPTH[report['evidence_depth']])}",
                9,
                muted,
            )
            dates = tr("Registry review · {}").format(report["registry_date"])
            if report["dossier_date"]:
                dates += "    /    " + tr("Dossier review · {}").format(report["dossier_date"])
            line(left, 153, dates, 9, muted)
            y = wrap(left, 173, tr(QUESTION))
            if page == 0:
                y = wrap(left, y + 4, tr(item["next_step"]), 10, accent)
            for index in range(page * 3, min(page * 3 + 3, len(checks))):
                name, check = checks[index]
                y += 12
                pdf.setStrokeColor("#C8D6DE")
                pdf.line(left, height - y, right, height - y)
                y += 21
                line(left, y, f"{index + 1:02d}   {tr(TITLES[name])}", 11, ink, True, end=333)
                line(338, y, tr(ROLES[check["owner"]]), 10, accent, True)
                y += 19
                for field, label in (("known", "Known"), ("needed", "Needed")):
                    line(left, y, tr(label), 9, muted, end=124)
                    y = wrap(127, y, tr(check[field])) + 3
                line(left, y, tr("Source"), 9, muted)
                line(127, y, " / ".join(check["references"]), 9, muted)
                y += 12
            if page == pages - 1:
                y += 14
                line(left, y, tr("Evidence references"), 10, accent, True)
                y += 17
                for key, ref in report["references"].items():
                    line(left, y, key, 9, ink, True)
                    y = wrap(left + 25, y, ref, 7.5, muted)
            if y > 747:
                raise ValueError("Eligibility report exceeds page bounds.")
            line(
                left, 763, tr("All {} checks remain unverified.").format(len(checks)), 10, ink, True
            )
            line(left, 782, tr(LIMITS), 9, muted)
            line(left, 804, tr("Public records only"), 9, muted)
            line(517, 804, f"{page + 1} / {pages}", 9, muted)
            pdf.showPage()
        pdf.save()
    return target.getvalue()
