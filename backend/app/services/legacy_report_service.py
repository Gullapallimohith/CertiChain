import io
from datetime import datetime, timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


def render_legacy_verification_report_pdf(
    *,
    request_code: str,
    original_certificate_number: str | None,
    student_name: str,
    registration_number: str,
    institution_name: str,
    degree_or_course: str,
    department: str,
    graduation_year: int,
    certificate_type_label: str,
    original_pdf_sha256: str,
    verification_status: str,
    verified_at: datetime | None,
    verification_url: str,
    qr_png_bytes: bytes,
    blockchain_tx_hash: str | None = None,
    blockchain_block_number: int | None = None,
    blockchain_network: str | None = None,
    decision_notes: str | None = None,
) -> bytes:
    """
    Generates a SEPARATE CertiChain Digital Verification Report PDF for an institution-verified
    legacy certificate. The original student-uploaded PDF is never modified.
    """
    buf = io.BytesIO()
    width, height = A4
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"CertiChain Verification Report - {request_code}")

    # Header band
    c.setFillColor(colors.HexColor("#1E293B"))
    c.rect(0, height - 34 * mm, width, 34 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(18 * mm, height - 15 * mm, "CertiChain Digital Verification Report")
    c.setFont("Helvetica", 9.5)
    c.setFillColor(colors.HexColor("#CBD5E1"))
    c.drawString(
        18 * mm,
        height - 22 * mm,
        "Legacy Pre-CertiChain Credential • Separate Verification Attestation (Original PDF Preserved Unmodified)",
    )

    # Status pill summary box
    y = height - 48 * mm
    c.setFillColor(colors.HexColor("#F8FAFC"))
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.roundRect(18 * mm, y - 14 * mm, width - 36 * mm, 22 * mm, 4, fill=1, stroke=1)

    c.setFillColor(colors.HexColor("#0F172A"))
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(23 * mm, y + 1 * mm, f"Legacy Verification ID: {request_code}")
    c.setFont("Helvetica", 9.5)
    c.drawString(23 * mm, y - 6 * mm, f"Current Status: {verification_status}")
    c.drawString(23 * mm, y - 11.5 * mm, "Origin Classification: Institution-Verified Legacy Credential")

    # QR code placed cleanly on right side
    qr_reader = ImageReader(io.BytesIO(qr_png_bytes))
    c.drawImage(qr_reader, width - 52 * mm, y - 12 * mm, width=28 * mm, height=28 * mm, mask="auto")

    # Credential Details Section
    y = height - 76 * mm
    c.setFillColor(colors.HexColor("#312E81"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * mm, y, "1. Verified Credential Metadata")
    c.setStrokeColor(colors.HexColor("#E2E8F0"))
    c.line(18 * mm, y - 2.5 * mm, width - 18 * mm, y - 2.5 * mm)

    details = [
        ("Holder Full Name", student_name),
        ("Registration / Roll Number", registration_number),
        ("Original Certificate No.", original_certificate_number or "Not Specified"),
        ("Validating Institution", institution_name),
        ("Credential Type & Program", f"{certificate_type_label} — {degree_or_course}"),
        ("Department & Year", f"{department} (Class of {graduation_year})"),
        ("Institution Verified At", verified_at.strftime("%Y-%m-%d %H:%M UTC") if verified_at else "Pending"),
    ]
    y -= 9 * mm
    for label, val in details:
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(18 * mm, y, f"{label}:")
        c.setFont("Helvetica", 9.5)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.drawString(70 * mm, y, str(val)[:85])
        y -= 6.5 * mm

    # Cryptographic Hash & Blockchain Anchoring Section
    y -= 5 * mm
    c.setFillColor(colors.HexColor("#312E81"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * mm, y, "2. Cryptographic Integrity & Blockchain Commitment")
    c.line(18 * mm, y - 2.5 * mm, width - 18 * mm, y - 2.5 * mm)

    y -= 9 * mm
    c.setFont("Helvetica-Bold", 9)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(18 * mm, y, "Original PDF SHA-256:")
    c.setFont("Courier-Bold", 8.3)
    c.setFillColor(colors.HexColor("#0F172A"))
    c.drawString(62 * mm, y, original_pdf_sha256)

    y -= 7 * mm
    c.setFont("Helvetica-Bold", 9)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(18 * mm, y, "Public QR Verify URL:")
    c.setFont("Courier", 8.3)
    c.setFillColor(colors.HexColor("#1D4ED8"))
    c.drawString(62 * mm, y, verification_url[:82])

    y -= 7 * mm
    c.setFont("Helvetica-Bold", 9)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(18 * mm, y, "Blockchain Status:")
    c.setFont("Helvetica", 9.5)
    c.setFillColor(colors.HexColor("#0F172A"))
    if blockchain_tx_hash:
        c.drawString(
            62 * mm,
            y,
            f"Registered on {blockchain_network or 'Ethereum'} (Block #{blockchain_block_number})",
        )
        y -= 6.5 * mm
        c.setFont("Courier", 8.0)
        c.drawString(62 * mm, y, f"Tx Hash: {blockchain_tx_hash}")
    else:
        c.drawString(62 * mm, y, "Institution verified off-chain; blockchain registration pending.")

    if decision_notes:
        y -= 10 * mm
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(18 * mm, y, "Reviewer Remarks:")
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.drawString(62 * mm, y, decision_notes[:90])

    # Footer Notice
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(
        18 * mm,
        20 * mm,
        "Disclaimer: CertiChain records institutional verification of a legacy credential and anchors its unmodified SHA-256 PDF hash.",
    )
    c.drawString(
        18 * mm,
        15 * mm,
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} • Platform verification does not substitute for statutory accreditation.",
    )

    c.showPage()
    c.save()
    return buf.getvalue()
