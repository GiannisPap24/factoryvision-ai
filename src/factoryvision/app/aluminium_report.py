"""One localized view of the public checklist, shared by the workbench and PDF."""

from dataclasses import dataclass
from io import BytesIO
from math import ceil

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from factoryvision.app import language, report_fonts

ROLES = {
    "custodian": "Collection custodian",
    "rights_holder": "Rights holder",
    "data_owner": "Data owner",
    "quality_lead": "Quality lead",
    "acquisition_lead": "Acquisition lead",
    "study_owner": "Study owner",
    "independent_reviewer": "Independent reviewer",
    "annotation_lead": "Annotation lead",
}
TITLES = {
    "release_inventory": "Release and inventory",
    "use_rights": "Permitted use",
    "custody": "Custody and retention",
    "part_and_face": "Part and inspected face",
    "acquisition": "Capture conditions",
    "physical_plates": "Distinct plates and views",
    "sessions_and_lots": "Sessions and lots",
    "prior_exposure": "Prior exposure",
    "group_separation": "Group independence",
    "duplicate_review": "Duplicate review",
    "label_protocol": "Labelling instructions",
    "reference_cases": "Reference cases",
    "adjudication": "Resolving disagreements",
}
ALL = "All roles"
NOTICE = "No data access or model evaluation is authorized."
POINTERS = "A document reference does not verify a check."
SCOPE = "Human reinspection only. No automatic decision or pixel localization."


@dataclass(frozen=True)
class Check:
    number: int
    title: str
    owner: str
    known: str
    needed: str
    source: str
    supplied: bool


def rows(report, owner, *, greek):
    """Retain the original numbering when filtering. Only the domain report enters here."""
    tr = language.GREEK.__getitem__ if greek else str
    return tuple(
        Check(
            number,
            tr(TITLES[key]),
            tr(ROLES[row["owner"]]),
            tr(row["known"]),
            tr(row["needed"]),
            row["source"],
            row["reference_supplied"],
        )
        for number, (key, row) in enumerate(report["checks"].items(), 1)
        if owner == ALL or row["owner"] == owner
    )


def render(report, owner, *, greek):
    """A4, filtered by role. Regenerate from sanitized metadata, without session access."""
    tr = language.GREEK.__getitem__ if greek else str
    selected = rows(report, owner, greek=greek)
    if not selected:
        raise ValueError("Unknown evidence role.")
    total = len(report["checks"])
    role = tr(ALL if owner == ALL else ROLES[owner])
    pages = ceil(len(selected) / 4)
    per_page = ceil(len(selected) / pages)
    ink, muted, accent = "#142F48", "#41586C", "#2437B8"
    target = BytesIO()

    def line(x, y, value, size=10, color=ink, bold=False):
        pdf.setFillColor(color)
        pdf.setFont(report_fonts.BOLD if bold else report_fonts.REGULAR, size)
        pdf.drawString(x, A4[1] - y, value)

    with report_fonts.rendering():
        pdf = Canvas(target, pagesize=A4, pageCompression=1, invariant=1)
        pdf.setAuthor("FactoryVision AI")
        pdf.setCreator("FactoryVision AI")
        pdf.setTitle(tr("Aluminium Evidence Register"))
        counts = report["declared_images"]
        metrics = tr("{} declared images  /  {} scratch labels  /  Distinct plates unknown")
        for page in range(pages):
            line(36, 44, "FactoryVision AI     /     5F-A.2   +   5K", 11, accent, True)
            line(391, 44, tr("Not cleared for evaluation"), 10, "#87430A", True)
            line(36, 78, tr("Aluminium Evidence Register"), 21, ink, True)
            line(36, 99, f"Chukyo University   /   {report['collection']}   /   aluminum", 9, muted)
            line(36, 119, tr("Text review · {}").format(report["dossier_date"]), 10, muted)
            line(236, 119, tr("Release unverified"), 10, muted)
            pdf.setFillColor("#EFF3FA")
            pdf.rect(36, A4[1] - 156, 523, 26, stroke=0, fill=1)
            line(46, 147, metrics.format(sum(counts.values()), counts["scratch"]), 10, ink, True)
            count = tr("Showing {} of {} open checks").format(len(selected), total)
            line(36, 178, f"{role}    /    {count}", 11, accent, True)
            y = 201
            start = page * per_page
            for check in selected[start : start + per_page]:
                pdf.setStrokeColor("#C8D6DE")
                pdf.line(36, A4[1] - y, 559, A4[1] - y)
                line(36, y + 18, f"{check.number:02d}   {check.title}", 12, ink, True)
                line(352, y + 18, check.owner, 10, accent, True)
                y += 36
                for label, value in (("Known", check.known), ("Needed", check.needed)):
                    line(36, y, tr(label), 9, muted, True)
                    for part in simpleSplit(value, report_fonts.REGULAR, 10, 422):
                        line(132, y, part)
                        y += 13
                    y += 3
                line(36, y, tr("Source"), 9, muted, True)
                line(132, y, check.source, 9, muted)
                if check.supplied:
                    line(132, y + 14, tr("Reference supplied"), 9, accent, True)
                    y += 14
                y += 17
            if y > 753:
                raise ValueError("Report exceeds page bounds.")
            line(36, 762, tr(NOTICE), 10, "#87430A", True)
            line(36, 779, tr(SCOPE), 9, muted)
            line(36, 795, tr(POINTERS), 9, muted)
            line(514, 795, f"{page + 1} / {pages}", 10, muted, True)
            pdf.showPage()
        pdf.save()
    return target.getvalue()
