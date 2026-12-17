import io
import qrcode


def generate_qr_png_bytes(verification_url: str) -> bytes:
    """
    Generate a high-contrast, print-readable QR code PNG encoding only the
    public verification URL (zero sensitive student PII embedded).
    """
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    qr.add_data(verification_url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#0F172A", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
