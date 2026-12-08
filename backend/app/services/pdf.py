from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..schemas import ClinicalSummary

NAVY = colors.HexColor("#183B56")
TEAL = colors.HexColor("#148A8A")
PALE_BLUE = colors.HexColor("#EAF2F7")
MUTED = colors.HexColor("#526477")


def _text(value: str) -> str:
    return escape(value).replace("\n", "<br/>")


def _paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_text(value), style)


def _section(
    story: list, title: str, values: list[str], heading: ParagraphStyle, body: ParagraphStyle
) -> None:
    story.append(Paragraph(escape(title), heading))
    if values:
        for value in values:
            story.append(_paragraph(value, body))
    else:
        story.append(_paragraph("Not provided", body))
    story.append(Spacer(1, 3 * mm))


def _page_number(canvas, document) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D7E1E8"))
    canvas.line(18 * mm, 16 * mm, 192 * mm, 16 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 11 * mm, "AI-generated draft — pending doctor review")
    canvas.drawRightString(192 * mm, 11 * mm, f"Page {document.page}")
    canvas.restoreState()


def build_pdf(
    summary: ClinicalSummary,
    output_path: Path,
    consultation_id: str,
    generated_at: str,
    is_edited: bool,
) -> None:
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "ClinicalTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=NAVY,
        alignment=TA_CENTER,
        spaceAfter=5 * mm,
    )
    subtitle = ParagraphStyle(
        "ClinicalSubtitle",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=MUTED,
        alignment=TA_CENTER,
    )
    heading = ParagraphStyle(
        "ClinicalHeading",
        parent=styles["Heading2"],
        fontSize=11,
        leading=14,
        textColor=NAVY,
        spaceBefore=3 * mm,
        spaceAfter=2 * mm,
        keepWithNext=True,
    )
    body = ParagraphStyle(
        "ClinicalBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=14,
        spaceAfter=2 * mm,
    )
    small = ParagraphStyle(
        "ClinicalSmall",
        parent=body,
        fontSize=8,
        leading=11,
        textColor=MUTED,
    )
    patient = summary.patient_information
    generated_label = "Manually edited after AI generation" if is_edited else "AI-generated"
    story = [
        Paragraph("Clinical Summary", title),
        Paragraph(
            f"<b>{_text(patient.name)}</b> &nbsp; | &nbsp; "
            f"Consultation: {_text(patient.consultation_date.isoformat())} "
            f"&nbsp; | &nbsp; Generated: {_text(generated_at)}",
            subtitle,
        ),
        Spacer(1, 5 * mm),
        Paragraph(
            f"<b>DRAFT — {escape(generated_label)}. Physician review required.</b>",
            _paragraph_style(body, TA_CENTER),
        ),
        Spacer(1, 3 * mm),
        Paragraph("Patient Information", heading),
    ]

    demographics = [
        [Paragraph("<b>Name</b>", body), _paragraph(patient.name, body)],
        [
            Paragraph("<b>Age</b>", body),
            _paragraph(str(patient.age) if patient.age is not None else "Not provided", body),
        ],
        [
            Paragraph("<b>Gender</b>", body),
            _paragraph(patient.gender or "Not provided", body),
        ],
        [
            Paragraph("<b>Contact</b>", body),
            _paragraph(patient.contact_information or "Not provided", body),
        ],
        [
            Paragraph("<b>Consultation date</b>", body),
            _paragraph(patient.consultation_date.isoformat(), body),
        ],
    ]
    identity = Table(demographics, colWidths=[38 * mm, 137 * mm], hAlign="LEFT")
    identity.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), PALE_BLUE),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D7E1E8")),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D7E1E8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([identity, Spacer(1, 3 * mm)])

    _section(story, "Chief Complaints", summary.chief_complaints, heading, body)
    _section(
        story,
        "History of Present Illness",
        [summary.history_of_present_illness] if summary.history_of_present_illness else [],
        heading,
        body,
    )
    _section(story, "Associated Symptoms", summary.associated_symptoms, heading, body)
    _section(
        story,
        "Relevant Medical History",
        summary.relevant_medical_history,
        heading,
        body,
    )
    _section(story, "Current Medications", summary.current_medications, heading, body)
    _section(story, "Known Allergies", summary.known_allergies, heading, body)

    story.append(Paragraph("Previous Investigation Reports", heading))
    if summary.previous_investigation_reports:
        rows = [
            [
                Paragraph("<b>Source document</b>", body),
                Paragraph("<b>Findings</b>", body),
                Paragraph("<b>Test values / units</b>", body),
            ]
        ]
        for report in summary.previous_investigation_reports:
            rows.append(
                [
                    _paragraph(report.source_document, small),
                    _paragraph(report.findings or "Not provided", small),
                    _paragraph("\n".join(report.test_values) or "Not provided", small),
                ]
            )
        reports = Table(
            rows,
            colWidths=[42 * mm, 78 * mm, 55 * mm],
            repeatRows=1,
            splitByRow=1,
            hAlign="LEFT",
        )
        reports.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), PALE_BLUE),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D7E1E8")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D7E1E8")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(reports)
    else:
        story.append(_paragraph("None provided", body))

    _section(
        story,
        "AI-Generated Clinical Summary",
        [summary.ai_generated_clinical_summary]
        if summary.ai_generated_clinical_summary
        else [],
        heading,
        body,
    )
    _section(
        story,
        "Missing or Unavailable Information",
        summary.missing_or_unavailable_information,
        heading,
        body,
    )
    story.append(
        KeepTogether(
            [
                Paragraph("Doctor's Review", heading),
                _paragraph(
                    "This draft is for review and correction by a qualified physician. "
                    "It is not a confirmed diagnosis or prescription.",
                    body,
                ),
                Spacer(1, 5 * mm),
                _paragraph("Physician name: __________________________________________", body),
                _paragraph("Signature: _________________________________    Date: ______________", body),
                Spacer(1, 3 * mm),
                _paragraph("Consultation ID: " + consultation_id, small),
            ]
        )
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=17 * mm,
        bottomMargin=21 * mm,
        title="AI-generated clinical summary",
        author="Patient Interaction System",
    )
    document.build(story, onFirstPage=_page_number, onLaterPages=_page_number)


def _paragraph_style(body: ParagraphStyle, alignment: int) -> ParagraphStyle:
    return ParagraphStyle(
        "ClinicalDisclaimer",
        parent=body,
        alignment=alignment,
        textColor=TEAL,
        fontName="Helvetica-Bold",
    )
