import hashlib
import html
import io
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape, portrait
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Paragraph
from reportlab.pdfgen import canvas

from app.schemas.certificate import CertificateTemplateInfo

CERTIFICATE_TEMPLATES: dict[str, CertificateTemplateInfo] = {
    "classic_university": CertificateTemplateInfo(
        id="classic_university",
        name="Classic University Certificate",
        version="v1.0",
        description="Ceremonial double-ruled border with traditional serif academic typography.",
        default_accent_color="#1E3A8A",
        recommended_orientation="landscape",
    ),
    "modern_academic": CertificateTemplateInfo(
        id="modern_academic",
        name="Modern Academic Certificate",
        version="v1.0",
        description="Contemporary clean academic layout with side accent bar and structured grid.",
        default_accent_color="#4F46E5",
        recommended_orientation="landscape",
    ),
    "premium_gold_border": CertificateTemplateInfo(
        id="premium_gold_border",
        name="Premium Gold Border Certificate",
        version="v1.0",
        description="Formal gold-framed honorific certificate with corner ornaments.",
        default_accent_color="#B45309",
        recommended_orientation="landscape",
    ),
    "minimal_professional": CertificateTemplateInfo(
        id="minimal_professional",
        name="Minimal Professional Certificate",
        version="v1.0",
        description="Crisp Swiss-grid credential layout with hairline dividers and monospace IDs.",
        default_accent_color="#0F172A",
        recommended_orientation="landscape",
    ),
    "achievement_participation": CertificateTemplateInfo(
        id="achievement_participation",
        name="Achievement & Participation Certificate",
        version="v1.0",
        description="Bold banner header with merit emphasis for competitions, internships, and workshops.",
        default_accent_color="#047857",
        recommended_orientation="landscape",
    ),
}


def _safe_hex_color(hex_color: str, fallback: str = "#312E81") -> colors.Color:
    try:
        return colors.HexColor(hex_color)
    except Exception:
        return colors.HexColor(fallback)


def _draw_wrapped_text(
    c: canvas.Canvas,
    text: str,
    *,
    x: float,
    y: float,
    max_width: float,
    font_name: str,
    font_size: int,
    leading: int,
    color: colors.Color,
    alignment: int = 1,  # 1 = center, 0 = left
    is_markup: bool = False,
) -> float:
    style = ParagraphStyle(
        "cert_para",
        fontName=font_name,
        fontSize=font_size,
        leading=leading,
        textColor=color,
        alignment=alignment,
    )
    safe_text = text or "" if is_markup else html.escape(text or "")
    para = Paragraph(safe_text, style)
    _, h = para.wrap(max_width, 200 * mm)
    para.drawOn(c, x, y - h)
    return y - h


def _draw_optional_image(c: canvas.Canvas, image_path: Path | None, x: float, y: float, w: float, h: float) -> bool:
    if not image_path or not image_path.is_file():
        return False
    try:
        reader = ImageReader(str(image_path))
        c.drawImage(reader, x, y, width=w, height=h, preserveAspectRatio=True, mask="auto")
        return True
    except Exception:
        return False


def render_certificate_pdf_bytes(
    *,
    template_id: str,
    orientation: str,
    accent_color_hex: str,
    institution_name: str,
    institution_location: str,
    certificate_title: str,
    certificate_type_label: str,
    student_name: str,
    registration_number: str,
    degree_or_course: str,
    department: str,
    graduation_year: int,
    issue_date_str: str,
    certificate_code: str,
    signatory_name: str,
    signatory_designation: str,
    achievement_details: str | None,
    qr_png_bytes: bytes,
    logo_path: Path | None = None,
    seal_path: Path | None = None,
    signature_path: Path | None = None,
    is_draft_watermark: bool = False,
) -> bytes:
    if template_id not in CERTIFICATE_TEMPLATES:
        template_id = "classic_university"

    pagesize = landscape(A4) if orientation == "landscape" else portrait(A4)
    width, height = pagesize
    accent = _safe_hex_color(accent_color_hex)
    gold = colors.HexColor("#B45309")
    slate_dark = colors.HexColor("#0F172A")
    slate_muted = colors.HexColor("#475569")

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=pagesize)
    c.setTitle(f"{certificate_title} - {certificate_code}")
    c.setAuthor(institution_name)

    # 1. Background & Template Framing
    c.setFillColor(colors.white)
    c.rect(0, 0, width, height, fill=1, stroke=0)

    is_serif = template_id in ("classic_university", "premium_gold_border")
    font_bold = "Times-Bold" if is_serif else "Helvetica-Bold"
    font_regular = "Times-Roman" if is_serif else "Helvetica"
    font_italic = "Times-Italic" if is_serif else "Helvetica-Oblique"

    margin = 14 * mm
    if template_id == "classic_university":
        c.setStrokeColor(accent)
        c.setLineWidth(3)
        c.rect(margin, margin, width - 2 * margin, height - 2 * margin, fill=0, stroke=1)
        c.setLineWidth(1)
        c.rect(margin + 3 * mm, margin + 3 * mm, width - 2 * (margin + 3 * mm), height - 2 * (margin + 3 * mm), fill=0, stroke=1)
    elif template_id == "modern_academic":
        c.setFillColor(accent)
        c.rect(0, 0, 12 * mm, height, fill=1, stroke=0)
        c.rect(12 * mm, height - 6 * mm, width - 12 * mm, 6 * mm, fill=1, stroke=0)
        c.setStrokeColor(colors.HexColor("#CBD5E1"))
        c.setLineWidth(1)
        c.rect(18 * mm, margin, width - 30 * mm, height - 2 * margin, fill=0, stroke=1)
    elif template_id == "premium_gold_border":
        c.setFillColor(colors.HexColor("#FFFBEB"))
        c.rect(margin, height - 48 * mm, width - 2 * margin, 34 * mm, fill=1, stroke=0)
        c.setStrokeColor(gold)
        c.setLineWidth(4)
        c.rect(margin, margin, width - 2 * margin, height - 2 * margin, fill=0, stroke=1)
        c.setStrokeColor(accent)
        c.setLineWidth(1.2)
        c.rect(margin + 4 * mm, margin + 4 * mm, width - 2 * (margin + 4 * mm), height - 2 * (margin + 4 * mm), fill=0, stroke=1)
    elif template_id == "minimal_professional":
        c.setStrokeColor(colors.HexColor("#E2E8F0"))
        c.setLineWidth(1)
        c.rect(margin, margin, width - 2 * margin, height - 2 * margin, fill=0, stroke=1)
        c.setStrokeColor(accent)
        c.setLineWidth(2.5)
        c.line(margin, height - margin, width - margin, height - margin)
    else:  # achievement_participation
        c.setFillColor(accent)
        c.rect(margin, height - 40 * mm, width - 2 * margin, 26 * mm, fill=1, stroke=0)
        c.setStrokeColor(accent)
        c.setLineWidth(2)
        c.rect(margin, margin, width - 2 * margin, height - 2 * margin, fill=0, stroke=1)

    if is_draft_watermark:
        c.saveState()
        c.setFillColor(colors.Color(0.85, 0.85, 0.88, alpha=0.45))
        c.setFont("Helvetica-Bold", 56)
        c.translate(width / 2, height / 2)
        c.rotate(28)
        c.drawCentredString(0, 0, "DRAFT PREVIEW")
        c.restoreState()

    content_x = margin + 12 * mm
    content_w = width - 2 * content_x
    cursor_y = height - margin - 10 * mm

    # Header Logo (optional) + Institution Name
    if logo_path:
        _draw_optional_image(c, logo_path, content_x, cursor_y - 16 * mm, 18 * mm, 18 * mm)

    inst_text_color = colors.white if template_id == "achievement_participation" else accent
    inst_sub_color = colors.HexColor("#E2E8F0") if template_id == "achievement_participation" else slate_muted

    cursor_y = _draw_wrapped_text(
        c,
        institution_name.upper(),
        x=content_x + (18 * mm if logo_path else 0),
        y=cursor_y,
        max_width=content_w - (36 * mm if logo_path else 0),
        font_name=font_bold,
        font_size=16,
        leading=20,
        color=inst_text_color,
    )
    if institution_location:
        cursor_y = _draw_wrapped_text(
            c,
            institution_location,
            x=content_x,
            y=cursor_y - 2 * mm,
            max_width=content_w,
            font_name=font_regular,
            font_size=9,
            leading=12,
            color=inst_sub_color,
        )

    cursor_y -= 10 * mm if template_id == "achievement_participation" else 7 * mm

    # Certificate Type & Title
    cursor_y = _draw_wrapped_text(
        c,
        certificate_type_label.upper(),
        x=content_x,
        y=cursor_y,
        max_width=content_w,
        font_name="Helvetica-Bold",
        font_size=10,
        leading=13,
        color=accent,
    )
    cursor_y = _draw_wrapped_text(
        c,
        certificate_title,
        x=content_x,
        y=cursor_y - 2 * mm,
        max_width=content_w,
        font_name=font_bold,
        font_size=24 if orientation == "landscape" else 21,
        leading=28,
        color=slate_dark,
    )

    cursor_y = _draw_wrapped_text(
        c,
        "This is to certify that",
        x=content_x,
        y=cursor_y - 5 * mm,
        max_width=content_w,
        font_name=font_italic,
        font_size=11,
        leading=15,
        color=slate_muted,
    )

    # Student Name (supports long names via wrapping)
    cursor_y = _draw_wrapped_text(
        c,
        student_name,
        x=content_x,
        y=cursor_y - 3 * mm,
        max_width=content_w,
        font_name=font_bold,
        font_size=22 if orientation == "landscape" else 19,
        leading=26,
        color=accent,
    )

    cursor_y = _draw_wrapped_text(
        c,
        f"Registration Number: {registration_number}",
        x=content_x,
        y=cursor_y - 2 * mm,
        max_width=content_w,
        font_name="Courier-Bold",
        font_size=10,
        leading=14,
        color=slate_muted,
    )

    # Program / Degree / Department body
    body_text = (
        f"has successfully fulfilled the academic requirements for <b>{html.escape(degree_or_course)}</b> "
        f"in the Department of <b>{html.escape(department)}</b> (Class of {graduation_year})."
    )
    cursor_y = _draw_wrapped_text(
        c,
        body_text,
        x=content_x + 6 * mm,
        y=cursor_y - 5 * mm,
        max_width=content_w - 12 * mm,
        font_name=font_regular,
        font_size=12,
        leading=17,
        color=slate_dark,
        is_markup=True,
    )

    if achievement_details:
        cursor_y = _draw_wrapped_text(
            c,
            achievement_details,
            x=content_x + 10 * mm,
            y=cursor_y - 3 * mm,
            max_width=content_w - 20 * mm,
            font_name=font_italic,
            font_size=10,
            leading=14,
            color=slate_muted,
        )

    # Footer Zone: Left QR Code + Verification ID, Center Seal, Right Signatory
    footer_y = margin + 12 * mm
    qr_size = 24 * mm
    qr_reader = ImageReader(io.BytesIO(qr_png_bytes))
    c.drawImage(qr_reader, content_x, footer_y + 4 * mm, width=qr_size, height=qr_size, mask="auto")

    c.setFillColor(slate_dark)
    c.setFont("Courier-Bold", 8)
    c.drawString(content_x + qr_size + 4 * mm, footer_y + 21 * mm, f"ID: {certificate_code}")
    c.setFont("Helvetica", 8)
    c.setFillColor(slate_muted)
    c.drawString(content_x + qr_size + 4 * mm, footer_y + 16 * mm, f"Issued: {issue_date_str}")
    c.drawString(content_x + qr_size + 4 * mm, footer_y + 11 * mm, "Scan QR to verify status on CertiChain")

    if seal_path:
        _draw_optional_image(c, seal_path, (width / 2) - 11 * mm, footer_y + 6 * mm, 22 * mm, 22 * mm)

    sig_x = width - content_x - 62 * mm
    if signature_path:
        _draw_optional_image(c, signature_path, sig_x + 8 * mm, footer_y + 17 * mm, 44 * mm, 14 * mm)
    c.setStrokeColor(slate_muted)
    c.setLineWidth(0.8)
    c.line(sig_x, footer_y + 16 * mm, sig_x + 62 * mm, footer_y + 16 * mm)

    c.setFillColor(slate_dark)
    c.setFont(font_bold, 10)
    c.drawCentredString(sig_x + 31 * mm, footer_y + 11 * mm, signatory_name[:42])
    c.setFillColor(slate_muted)
    c.setFont(font_regular, 8.5)
    c.drawCentredString(sig_x + 31 * mm, footer_y + 6.5 * mm, signatory_designation[:46])
    c.setFont("Helvetica", 6.5)
    c.drawCentredString(
        sig_x + 31 * mm,
        footer_y + 2.5 * mm,
        "Visual Signatory (On-chain cryptographic registration pending)",
    )

    c.showPage()
    c.save()
    return buf.getvalue()


def compute_sha256_hex(pdf_bytes: bytes) -> str:
    return hashlib.sha256(pdf_bytes).hexdigest()


def verify_pdf_bytes_integrity(expected_hash_sha256: str, candidate_bytes: bytes) -> dict:
    computed = compute_sha256_hex(candidate_bytes)
    matches = computed.lower() == expected_hash_sha256.lower()
    return {
        "expected_hash_sha256": expected_hash_sha256,
        "computed_hash_sha256": computed,
        "integrity_valid": matches,
        "message": (
            "PDF byte integrity verified: SHA-256 hash matches the finalized record."
            if matches
            else "PDF integrity mismatch: uploaded document bytes differ from the finalized record."
        ),
    }
