from collections.abc import Mapping
from html import escape, unescape
from pathlib import Path
import os
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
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


def _contains_telugu(value: object) -> bool:
    """Return whether any value that may be printed contains Telugu code points."""
    if isinstance(value, str):
        return any("\u0c00" <= character <= "\u0c7f" for character in value)
    if isinstance(value, Mapping):
        return any(_contains_telugu(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(_contains_telugu(item) for item in value)
    if hasattr(value, "model_dump"):
        return _contains_telugu(value.model_dump(mode="python"))
    return False


def _contains_indic(value: object) -> bool:
    if isinstance(value, str):
        return any(
            "\u0900" <= character <= "\u0bff"
            or "\u0c80" <= character <= "\u0d7f"
            for character in value
        )
    if isinstance(value, Mapping):
        return any(_contains_indic(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(_contains_indic(item) for item in value)
    if hasattr(value, "model_dump"):
        return _contains_indic(value.model_dump(mode="python"))
    return False


def _iter_strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _iter_strings(item)
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            yield from _iter_strings(item)
    elif hasattr(value, "model_dump"):
        yield from _iter_strings(value.model_dump(mode="python"))


def _indic_fallback_font() -> Path:
    candidates = (
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "Nirmala.ttc",
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansDevanagari-Regular.ttf"),
        Path("/System/Library/Fonts/Supplemental/Nirmala.ttc"),
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "An Indic fallback font (Nirmala UI or Noto Sans Devanagari) is required."
    )


def _script_markup(value: str, default_font: str, bold: bool | None = None) -> str:
    chunks: list[str] = []
    chunk = ""
    chunk_font = ""
    bold = default_font.endswith("Bold") if bold is None else bold

    def append_chunk() -> None:
        if not chunk:
            return
        escaped = escape(chunk, quote=False).replace("\n", "<br/>")
        if chunk_font == default_font:
            chunks.append(escaped)
        else:
            chunks.append(f'<font name="{chunk_font}">{escaped}</font>')

    for character in value:
        codepoint = ord(character)
        font = (
            "NirmalaIndicBold"
            if bold and "NirmalaIndicBold" in pdfmetrics.getRegisteredFontNames()
            and 0x0c00 <= codepoint <= 0x0c7f
            else "NotoTelugu"
            if 0x0c00 <= codepoint <= 0x0c7f
            else "NirmalaIndicBold"
            if bold and "NirmalaIndicBold" in pdfmetrics.getRegisteredFontNames()
            and 0x0900 <= codepoint <= 0x0d7f
            else "NirmalaIndic"
            if 0x0900 <= codepoint <= 0x0d7f
            else default_font
        )
        if chunk and font != chunk_font:
            append_chunk()
            chunk = ""
        chunk_font = font
        chunk += character
    append_chunk()
    return "".join(chunks)


def _fallback_markup(markup: str, default_font: str) -> str:
    parts = re.split(r"(<[^>]+>)", markup)
    output = []
    bold_depth = 0
    for part in parts:
        if part.startswith("<"):
            output.append(part)
            if part == "<b>":
                bold_depth += 1
            elif part == "</b>" and bold_depth:
                bold_depth -= 1
        else:
            output.append(
                _script_markup(unescape(part), default_font, bold=bool(bold_depth))
            )
    return "".join(output)


class AccessibleParagraph(Paragraph):
    def __init__(self, text: str, style: ParagraphStyle, actual_text: str) -> None:
        super().__init__(text, style)
        self.actual_text = actual_text

    def draw(self) -> None:
        if self.style.shaping:
            encoded = self.actual_text.encode("utf-16-be").hex().upper()
            self.canv._code.append(
                f"/Span << /ActualText <FEFF{encoded}> >> BDC"
            )
            super().draw()
            self.canv._code.append("EMC")
            text = self.canv.beginText(0, self.height - self.style.leading)
            text.setFont(self.style.fontName, self.style.fontSize)
            text.setTextRenderMode(3)
            text.setLeading(self.style.leading)
            for line in self.actual_text.splitlines() or [""]:
                text.textLine(line)
            self.canv.drawText(text)
            return
        encoded = self.actual_text.encode("utf-16-be").hex().upper()
        self.canv._code.append(f"/Span << /ActualText <FEFF{encoded}> >> BDC")
        super().draw()
        self.canv._code.append("EMC")


def _formatted_paragraph(
    markup: str, actual_text: str, style: ParagraphStyle
) -> AccessibleParagraph:
    if style.shaping:
        markup = _fallback_markup(markup, style.fontName)
    return AccessibleParagraph(markup, style, actual_text)


def _paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    markup = (
        _script_markup(value, style.fontName)
        if style.shaping
        else _text(value)
    )
    return AccessibleParagraph(markup, style, value)


def _section(
    story: list,
    title: str,
    values: list[str],
    heading: ParagraphStyle,
    body: ParagraphStyle,
    empty_label: str,
) -> None:
    story.append(_paragraph(title, heading))
    if values:
        for value in values:
            story.append(_paragraph(value, body))
    else:
        story.append(_paragraph(empty_label, body))
    story.append(Spacer(1, 3 * mm))


def _page_number(canvas, document, labels: dict[str, str], font_name: str, shaping: bool) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D7E1E8"))
    canvas.line(18 * mm, 16 * mm, 192 * mm, 16 * mm)
    canvas.setFont(font_name, 8)
    canvas.setFillColor(MUTED)
    encoded_footer = labels["footer"].encode("utf-16-be").hex().upper()
    canvas._code.append(f"/Span << /ActualText <FEFF{encoded_footer}> >> BDC")
    canvas.drawString(
        18 * mm,
        11 * mm,
        labels["footer"],
        shaping=shaping,
    )
    canvas._code.append("EMC")
    page_label = f"{labels['page']} {document.page}"
    encoded_page = page_label.encode("utf-16-be").hex().upper()
    canvas._code.append(f"/Span << /ActualText <FEFF{encoded_page}> >> BDC")
    canvas.drawRightString(
        192 * mm,
        11 * mm,
        page_label,
        shaping=shaping,
    )
    canvas._code.append("EMC")
    canvas.restoreState()


def build_pdf(
    summary: ClinicalSummary,
    output_path: Path,
    consultation_id: str,
    generated_at: str,
    is_edited: bool,
    language: str = "en",
    approved: bool = False,
    doctor_name: str | None = None,
    doctor_specialty: str = "",
    doctor_clinic: str = "",
    consultation_transcript: str = "",
    doctor_recommendations: dict[str, str] | None = None,
    approved_by: str | None = None,
    approved_at: str | None = None,
    patient_recommendations: dict | None = None,
    doctor_signature_path: Path | None = None,
    doctor_designation: str = "",
    test_signature: bool = False,
) -> None:
    styles = getSampleStyleSheet()
    labels = {
        "en": {
            "title": "Clinical Summary", "draft": "DRAFT",
            "patient": "Patient Information", "name": "Name", "age": "Age",
            "gender": "Gender", "contact": "Contact", "date": "Consultation date",
            "complaints": "Chief Complaints", "history": "History of Present Illness",
            "symptoms": "Associated Symptoms", "medical": "Relevant Medical History",
            "medications": "Current Medications", "allergies": "Known Allergies",
            "reports": "AI Observations from Uploaded Reports",
            "laboratory_findings": "Extracted Laboratory Findings",
            "test_name": "Test name", "value_unit": "Value / unit",
            "reference_range": "Reference range", "abnormal": "Abnormal",
            "automatic_extraction": "Automatic", "corrected_extraction": "Corrected",
            "ai": "AI-Generated Clinical Summary",
            "missing": "Missing or Unavailable Information", "doctor": "Doctor's Review",
            "footer": (
                "Reviewed and approved by physician"
                if approved
                else "AI-generated draft — pending doctor review"
            ),
            "page": "Page", "not_provided": "Not provided", "none": "None provided",
            "source": "Source document", "findings": "Findings",
            "test_values": "Test values / units", "consultation": "Consultation",
            "generated": "Generated", "manual_edit": "Manually edited after AI generation",
            "ai_generated": "AI-generated",
            "draft_notice": "PHYSICIAN-APPROVED" if approved else "DRAFT",
            "review_required": (
                "Reviewed and approved by physician."
                if approved
                else "Physician review required."
            ),
            "doctor_disclaimer": (
                (
                    "This summary was reviewed and approved by a qualified physician. "
                    if approved
                    else "This draft is for review and correction by a qualified physician. "
                )
                + "It is not a confirmed diagnosis or prescription."
            ),
            "physician_name": "Physician name", "signature": "Signature",
            "date": "Date", "consultation_id": "Consultation ID",
            "remarks": "Doctor's Remarks",
            "doctor_info": "Doctor Information",
            "specialty": "Specialty",
            "clinic": "Clinic",
            "transcript": "Doctor-Reviewed Consultation Transcript",
            "patient_reported": "Patient-Reported Information",
            "doctor_observations": "Doctor Observations",
            "ai_suggestions": "AI-Generated Suggestions for Doctor Review — Not Diagnoses",
            "assessment": "Doctor-Approved Assessment",
            "precautions": "Doctor's Precautions",
            "lifestyle": "Lifestyle Recommendations",
            "dietary": "Dietary Instructions",
            "follow_up": "Follow-Up Instructions",
            "additional": "Additional Doctor Observations",
            "approval_info": "Approval Information",
            "approved_by": "Approved by",
            "approved_at": "Approval timestamp",
            "doctor_approval": "Doctor's Approval",
            "designation": "Designation",
            "signature_date": "Signature date",
            "no_signature": "No registered doctor signature is available.",
            "test_signature": "TEST SIGNATURE — NOT A DOCTOR'S LEGAL SIGNATURE",
        },
        "te": {
            "title": "వైద్య సారాంశం", "draft": "ముసాయిదా",
            "patient": "రోగి సమాచారం", "name": "పేరు", "age": "వయస్సు",
            "gender": "లింగం", "contact": "సంప్రదింపు సమాచారం", "date": "సంప్రదింపు తేదీ",
            "complaints": "ప్రధాన ఫిర్యాదులు", "history": "ప్రస్తుత అనారోగ్య చరిత్ర",
            "symptoms": "సంబంధిత లక్షణాలు", "medical": "సంబంధిత వైద్య చరిత్ర",
            "medications": "ప్రస్తుత మందులు", "allergies": "తెలిసిన అలర్జీలు",
            "reports": "అప్‌లోడ్ చేసిన నివేదికలపై AI పరిశీలనలు",
            "laboratory_findings": "ప్రయోగశాల ఫలితాలు",
            "test_name": "పరీక్ష పేరు", "value_unit": "విలువ / యూనిట్",
            "reference_range": "సూచన పరిధి", "abnormal": "అసాధారణం",
            "automatic_extraction": "స్వయంచాలక",
            "corrected_extraction": "సరిచేసిన",
            "ai": "AI-సృష్టించిన వైద్య సారాంశం",
            "missing": "లేని లేదా అందుబాటులో లేని సమాచారం", "doctor": "వైద్యుడి సమీక్ష",
            "footer": (
                "వైద్యుడు సమీక్షించి ఆమోదించారు"
                if approved
                else "AI సృష్టించిన ముసాయిదా — వైద్యుడి సమీక్ష కోసం"
            ),
            "page": "పేజీ", "not_provided": "అందించలేదు", "none": "ఏవీ అందించలేదు",
            "source": "మూల పత్రం", "findings": "నివేదికలోని ఫలితాలు",
            "test_values": "పరీక్ష విలువలు / యూనిట్లు", "consultation": "సంప్రదింపు",
            "generated": "రూపొందించిన సమయం", "manual_edit": "AI రూపొందించిన తర్వాత సవరించబడింది",
            "ai_generated": "AI రూపొందించినది",
            "draft_notice": "వైద్యుడు ఆమోదించారు" if approved else "ముసాయిదా",
            "review_required": (
                "వైద్యుడు సమీక్షించి ఆమోదించారు."
                if approved
                else "వైద్యుడి సమీక్ష అవసరం."
            ),
            "doctor_disclaimer": (
                (
                    "ఈ సారాంశాన్ని అర్హత కలిగిన వైద్యుడు సమీక్షించి ఆమోదించారు. "
                    if approved
                    else "ఈ ముసాయిదాను అర్హత కలిగిన వైద్యుడు సమీక్షించి సరిచేయాలి. "
                )
                + "ఇది నిర్ధారిత రోగనిర్ధారణ లేదా మందుల చీటీ కాదు."
            ),
            "physician_name": "వైద్యుడి పేరు", "signature": "సంతకం",
            "date": "తేదీ", "consultation_id": "సంప్రదింపు గుర్తింపు సంఖ్య",
            "remarks": "వైద్యుడి వ్యాఖ్యలు",
            "doctor_info": "వైద్యుడి సమాచారం",
            "specialty": "వైద్య ప్రత్యేకత",
            "clinic": "క్లినిక్",
            "transcript": "వైద్యుడు సమీక్షించిన సంప్రదింపు లిప్యంతరీకరణ",
            "patient_reported": "రోగి తెలిపిన సమాచారం",
            "doctor_observations": "వైద్యుడి పరిశీలనలు",
            "ai_suggestions": "వైద్యుడి సమీక్ష కోసం AI సూచనలు — నిర్ధారణలు కావు",
            "assessment": "వైద్యుడు ఆమోదించిన అంచనా",
            "precautions": "వైద్యుడి జాగ్రత్తలు",
            "lifestyle": "జీవనశైలి సూచనలు",
            "dietary": "ఆహార సూచనలు",
            "follow_up": "తదుపరి సంప్రదింపు సూచనలు",
            "additional": "వైద్యుడి అదనపు పరిశీలనలు",
            "approval_info": "ఆమోద సమాచారం",
            "approved_by": "ఆమోదించినవారు",
            "approved_at": "ఆమోద సమయం",
            "doctor_approval": "వైద్యుని ఆమోదం",
            "designation": "హోదా",
            "signature_date": "సంతకం తేదీ",
            "no_signature": "నమోదైన వైద్యుని సంతకం అందుబాటులో లేదు.",
            "test_signature": "పరీక్షా సంతకం — వైద్యుని చట్టబద్ధ సంతకం కాదు",
        },
    }[language if language == "te" else "en"]
    rendered_content = (
        summary,
        consultation_transcript,
        doctor_name,
        doctor_specialty,
        doctor_clinic,
        doctor_recommendations,
        patient_recommendations,
        approved_by,
        doctor_designation,
        generated_at,
        consultation_id,
        labels,
    )
    has_telugu = _contains_telugu(rendered_content)
    has_indic = _contains_indic(rendered_content)
    script_text = tuple(_iter_strings(rendered_content))
    has_shaped_scripts = has_telugu or has_indic
    font_regular = "Helvetica"
    font_bold = "Helvetica-Bold"
    shaping = has_shaped_scripts
    if has_shaped_scripts:
        telugu_font = Path(__file__).resolve().parents[1] / "fonts" / "NotoSansTelugu.ttf"
        if has_telugu and not telugu_font.is_file():
            raise FileNotFoundError("The embedded Noto Sans Telugu font is required.")
        if has_telugu and "NotoTelugu" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("NotoTelugu", str(telugu_font)))
        if has_telugu and not pdfmetrics.getFont("NotoTelugu").shapable:
            raise RuntimeError("Telugu PDF shaping requires the uharfbuzz dependency.")
        if has_telugu:
            missing_telugu = {
                ord(character)
                for text in script_text
                for character in text
                if "\u0c00" <= character <= "\u0c7f"
                and ord(character) not in pdfmetrics.getFont("NotoTelugu").face.charWidths
            }
            if missing_telugu:
                missing = ", ".join(f"U+{codepoint:04X}" for codepoint in sorted(missing_telugu))
                raise RuntimeError(f"Noto Sans Telugu does not cover: {missing}.")
        if has_indic:
            if "NirmalaIndic" not in pdfmetrics.getRegisteredFontNames():
                fallback_path = _indic_fallback_font()
                is_collection = fallback_path.suffix.lower() == ".ttc"
                pdfmetrics.registerFont(TTFont(
                    "NirmalaIndic", str(fallback_path), subfontIndex=0
                ) if is_collection else TTFont("NirmalaIndic", str(fallback_path)))
                if is_collection:
                    pdfmetrics.registerFont(
                        TTFont("NirmalaIndicBold", str(fallback_path), subfontIndex=1)
                    )
            if not pdfmetrics.getFont("NirmalaIndic").shapable:
                raise RuntimeError("Indic PDF shaping requires the uharfbuzz dependency.")
            missing_indic = {
                ord(character)
                for text in script_text
                for character in text
                if ("\u0900" <= character <= "\u0bff"
                    or "\u0c80" <= character <= "\u0d7f")
                and ord(character) not in pdfmetrics.getFont("NirmalaIndic").face.charWidths
            }
            if missing_indic:
                missing = ", ".join(f"U+{codepoint:04X}" for codepoint in sorted(missing_indic))
                raise RuntimeError(f"The Indic fallback font does not cover: {missing}.")
        elif has_telugu and "NirmalaIndic" not in pdfmetrics.getRegisteredFontNames():
            try:
                fallback_path = _indic_fallback_font()
            except FileNotFoundError:
                fallback_path = None
            if fallback_path is not None:
                is_collection = fallback_path.suffix.lower() == ".ttc"
                pdfmetrics.registerFont(TTFont(
                    "NirmalaIndic", str(fallback_path), subfontIndex=0
                ) if is_collection else TTFont("NirmalaIndic", str(fallback_path)))
                if is_collection:
                    pdfmetrics.registerFont(
                        TTFont("NirmalaIndicBold", str(fallback_path), subfontIndex=1)
                    )
        if "NotoTelugu" in pdfmetrics.getRegisteredFontNames():
            bold_fallback = (
                "NirmalaIndicBold"
                if "NirmalaIndicBold" in pdfmetrics.getRegisteredFontNames()
                else "NotoTelugu"
            )
            pdfmetrics.registerFontFamily(
                "NotoTelugu", normal="NotoTelugu", bold=bold_fallback,
                italic="NotoTelugu", boldItalic=bold_fallback,
            )
        if "NirmalaIndic" in pdfmetrics.getRegisteredFontNames():
            bold_fallback = (
                "NirmalaIndicBold"
                if "NirmalaIndicBold" in pdfmetrics.getRegisteredFontNames()
                else "NirmalaIndic"
            )
            pdfmetrics.registerFontFamily(
                "NirmalaIndic", normal="NirmalaIndic", bold=bold_fallback,
                italic="NirmalaIndic", boldItalic=bold_fallback,
            )
        # Noto Sans Telugu contains printable Latin characters as well. Script
        # runs for other bundled/available Indic glyphs use their own fallback.
        font_regular = "NotoTelugu" if has_telugu else "NirmalaIndic"
        font_bold = (
            "NirmalaIndicBold"
            if "NirmalaIndicBold" in pdfmetrics.getRegisteredFontNames()
            else font_regular
        )
    title = ParagraphStyle(
        "ClinicalTitle",
        parent=styles["Title"],
        fontName=font_bold,
        fontSize=19,
        leading=23,
        textColor=NAVY,
        alignment=TA_CENTER,
        spaceAfter=5 * mm,
        shaping=shaping,
    )
    subtitle = ParagraphStyle(
        "ClinicalSubtitle",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=9,
        leading=13,
        textColor=MUTED,
        alignment=TA_CENTER,
        shaping=shaping,
    )
    heading = ParagraphStyle(
        "ClinicalHeading",
        parent=styles["Heading2"],
        fontName=font_bold,
        fontSize=11,
        leading=14,
        textColor=NAVY,
        spaceBefore=3 * mm,
        spaceAfter=2 * mm,
        keepWithNext=True,
        shaping=shaping,
    )
    body = ParagraphStyle(
        "ClinicalBody",
        parent=styles["BodyText"],
        fontName=font_regular,
        fontSize=9.5,
        leading=14,
        spaceAfter=2 * mm,
        shaping=shaping,
    )
    compact_heading = ParagraphStyle(
        "CompactClinicalHeading",
        parent=heading,
        fontSize=9,
        leading=12,
    )
    small = ParagraphStyle(
        "ClinicalSmall",
        parent=body,
        fontSize=8,
        leading=11,
        textColor=MUTED,
    )
    patient = summary.patient_information
    generated_label = labels["manual_edit"] if is_edited else labels["ai_generated"]
    story = [
        _paragraph(labels["title"], title),
        _formatted_paragraph(
            f"<b>{_text(patient.name)}</b> &nbsp; | &nbsp; "
            f"{labels['consultation']}: {_text(patient.consultation_date.isoformat())} "
            f"&nbsp; | &nbsp; {labels['generated']}: {_text(generated_at)}",
            (
                f"{patient.name} | {labels['consultation']}: "
                f"{patient.consultation_date.isoformat()} | "
                f"{labels['generated']}: {generated_at}"
            ),
            subtitle,
        ),
        Spacer(1, 5 * mm),
        _formatted_paragraph(
            f"<b>{escape(labels['draft_notice'])} — {escape(generated_label)}. "
            f"{escape(labels['review_required'])}</b>",
            f"{labels['draft_notice']} — {generated_label}. {labels['review_required']}",
            _paragraph_style(body, TA_CENTER),
        ),
        Spacer(1, 3 * mm),
    ]
    if doctor_name:
        story.append(_paragraph(labels["doctor_info"], heading))
        doctor_rows = [
            [labels["physician_name"], doctor_name],
            [labels["specialty"], doctor_specialty or labels["not_provided"]],
            [labels["clinic"], doctor_clinic or labels["not_provided"]],
        ]
        doctor_table = Table(
            [
                [_paragraph(label, body), _paragraph(value, body)]
                for label, value in doctor_rows
            ],
            colWidths=[38 * mm, 137 * mm],
            hAlign="LEFT",
        )
        doctor_table.setStyle(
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
        story.extend([doctor_table, Spacer(1, 3 * mm)])
    story.append(_paragraph(labels["patient"], heading))

    demographics = [
        [_formatted_paragraph(f"<b>{labels['name']}</b>", labels["name"], body), _paragraph(patient.name, body)],
        [
            _formatted_paragraph(f"<b>{labels['age']}</b>", labels["age"], body),
            _paragraph(str(patient.age) if patient.age is not None else labels["not_provided"], body),
        ],
        [
            _formatted_paragraph(f"<b>{labels['gender']}</b>", labels["gender"], body),
            _paragraph(patient.gender or labels["not_provided"], body),
        ],
        [
            _formatted_paragraph(f"<b>{labels['contact']}</b>", labels["contact"], body),
            _paragraph(patient.contact_information or labels["not_provided"], body),
        ],
        [
            _formatted_paragraph(f"<b>{labels['date']}</b>", labels["date"], body),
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

    if summary.patient_reported_information:
        _section(
            story,
            labels["patient_reported"],
            summary.patient_reported_information,
            heading,
            body,
            labels["not_provided"],
        )
    if summary.doctor_observations:
        _section(
            story,
            labels["doctor_observations"],
            summary.doctor_observations,
            heading,
            body,
            labels["not_provided"],
        )
    if summary.ai_generated_suggestions:
        _section(
            story,
            labels["ai_suggestions"],
            summary.ai_generated_suggestions,
            heading,
            body,
            labels["not_provided"],
        )

    if consultation_transcript:
        _section(
            story,
            labels["transcript"],
            [consultation_transcript],
            heading,
            body,
            labels["not_provided"],
        )

    _section(
        story, labels["complaints"], summary.chief_complaints, heading, body,
        labels["not_provided"],
    )
    _section(
        story,
        labels["history"],
        [summary.history_of_present_illness] if summary.history_of_present_illness else [],
        heading,
        body,
        labels["not_provided"],
    )
    _section(
        story, labels["symptoms"], summary.associated_symptoms, heading, body,
        labels["not_provided"],
    )
    _section(
        story,
        labels["medical"],
        summary.relevant_medical_history,
        heading,
        body,
        labels["not_provided"],
    )
    _section(
        story, labels["medications"], summary.current_medications, heading, body,
        labels["not_provided"],
    )
    _section(
        story, labels["allergies"], summary.known_allergies, heading, body,
        labels["not_provided"],
    )

    story.append(_paragraph(labels["laboratory_findings"], compact_heading))
    if summary.laboratory_findings:
        rows = [[
            _formatted_paragraph(f"<b>{escape(labels['source'])}</b>", labels["source"], small),
            _formatted_paragraph(f"<b>{escape(labels['test_name'])}</b>", labels["test_name"], small),
            _formatted_paragraph(
                f"<b>{escape(labels['value_unit'])}</b>",
                labels["value_unit"],
                small,
            ),
            _formatted_paragraph(
                f"<b>{escape(labels['reference_range'])}</b>",
                labels["reference_range"],
                small,
            ),
            _formatted_paragraph(
                f"<b>{escape(labels['abnormal'])}</b>",
                labels["abnormal"],
                small,
            ),
        ]]
        for finding in summary.laboratory_findings:
            rows.append([
                _paragraph(
                    "\n".join(
                        [
                            finding.source_document,
                            labels[
                                "corrected_extraction"
                                if finding.extraction_source == "corrected"
                                else "automatic_extraction"
                            ],
                        ]
                    ),
                    small,
                ),
                _paragraph(finding.test_name, small),
                _paragraph(
                    f"{finding.value} {finding.unit}".strip(),
                    small,
                ),
                _paragraph(finding.reference_range or labels["not_provided"], small),
                _paragraph(labels["abnormal"] if finding.abnormal else "—", small),
            ])
        laboratory_table = Table(
            rows,
            colWidths=[30 * mm, 70 * mm, 22 * mm, 28 * mm, 24 * mm],
            repeatRows=1,
            splitByRow=1,
            hAlign="LEFT",
        )
        laboratory_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), PALE_BLUE),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D7E1E8")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D7E1E8")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(laboratory_table)
    else:
        story.append(_paragraph(labels["none"], body))

    story.append(_paragraph(labels["reports"], heading))
    if summary.previous_investigation_reports:
        rows = [
            [
                _formatted_paragraph(f"<b>{escape(labels['source'])}</b>", labels["source"], body),
                _formatted_paragraph(f"<b>{escape(labels['findings'])}</b>", labels["findings"], body),
                _formatted_paragraph(f"<b>{escape(labels['test_values'])}</b>", labels["test_values"], body),
            ]
        ]
        for report in summary.previous_investigation_reports:
            rows.append(
                [
                    _paragraph(report.source_document, small),
                    _paragraph(report.findings or labels["not_provided"], small),
                    _paragraph("\n".join(report.test_values) or labels["not_provided"], small),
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
        story.append(_paragraph(labels["none"], body))

    _section(
        story,
        labels["ai"],
        [summary.ai_generated_clinical_summary]
        if summary.ai_generated_clinical_summary
        else [],
        heading,
        body,
        labels["not_provided"],
    )
    _section(
        story,
        labels["remarks"],
        [summary.doctor_remarks] if summary.doctor_remarks else [],
        heading,
        body,
        labels["not_provided"],
    )
    if doctor_recommendations is not None:
        for field_name, label in (
            ("doctor_assessment", "assessment"),
            ("precautions", "precautions"),
            ("lifestyle_recommendations", "lifestyle"),
            ("dietary_instructions", "dietary"),
            ("follow_up_instructions", "follow_up"),
            ("additional_observations", "additional"),
        ):
            _section(
                story,
                labels[label],
                [doctor_recommendations.get(field_name, "")]
                if doctor_recommendations.get(field_name)
                else [],
                heading,
                body,
                labels["not_provided"],
            )
    if patient_recommendations is not None:
        for key, title in (
            ("lifestyle", "Patient Recommendations — Lifestyle (doctor-approved)"),
            ("home_care", "Patient Recommendations — Home Care (doctor-approved)"),
            ("medical", "Patient Recommendations — Medical (doctor-approved)"),
        ):
            items = [
                item["text"]
                for item in patient_recommendations.get(key, {}).get("items", [])
                if item.get("status") == "approved"
            ]
            if items:
                _section(story, title, items, heading, body, labels["not_provided"])
    if approved_by or approved_at:
        _section(
            story,
            labels["approval_info"],
            [
                f"{labels['approved_by']}: {approved_by or labels['not_provided']}",
                f"{labels['approved_at']}: {approved_at or labels['not_provided']}",
            ],
            heading,
            body,
            labels["not_provided"],
        )
    _section(
        story,
        labels["missing"],
        summary.missing_or_unavailable_information,
        heading,
        body,
        labels["not_provided"],
    )
    if approved:
        approval_details = ParagraphStyle(
            "ApprovalDetails",
            parent=body,
            alignment=TA_LEFT,
            leftIndent=0,
            rightIndent=0,
        )
        approval_story = [
            _paragraph(labels["doctor_approval"], heading),
            _paragraph(labels["doctor_disclaimer"], approval_details),
            Spacer(1, 3 * mm),
        ]
        if doctor_signature_path and doctor_signature_path.is_file():
            signature_image = Image(
                str(doctor_signature_path),
                width=55 * mm,
                height=20 * mm,
                kind="proportional",
            )
            signature_image.hAlign = "LEFT"
            approval_story.append(signature_image)
            if test_signature:
                approval_story.append(_paragraph(labels["test_signature"], approval_details))
        else:
            approval_story.append(_paragraph(labels["no_signature"], approval_details))
        approval_story.extend([
            _paragraph(f'{labels["physician_name"]}: {_text(doctor_name or "Not provided")}', approval_details),
            _paragraph(f'{labels["designation"]}: {_text(doctor_designation or doctor_specialty or "Not provided")}', approval_details),
            _paragraph(f'{labels["signature_date"]}: {_text((approved_at or "")[:10] or "Not provided")}', approval_details),
            Spacer(1, 3 * mm),
            _paragraph(labels["consultation_id"] + ": " + consultation_id, approval_details),
        ])
        story.append(KeepTogether(approval_story))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=17 * mm,
        bottomMargin=21 * mm,
        title=labels["title"],
        author=doctor_name or "Patient Interaction System",
    )
    page_callback = lambda canvas, doc: _page_number(
        canvas, doc, labels, font_regular, shaping
    )
    document.build(story, onFirstPage=page_callback, onLaterPages=page_callback)


def _paragraph_style(body: ParagraphStyle, alignment: int) -> ParagraphStyle:
    return ParagraphStyle(
        "ClinicalDisclaimer",
        parent=body,
        alignment=alignment,
        textColor=TEAL,
        fontName=body.fontName,
    )
