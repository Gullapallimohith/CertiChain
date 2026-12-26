from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
import html
import logging
import smtplib
import socket
import uuid
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.i18n.translator import get_email_localized_chrome
from app.models.security_ops import EmailDeliveryLog

logger = logging.getLogger("certichain.email")


def check_smtp_connectivity() -> dict:
    if not settings.EMAIL_ENABLED:
        return {
            "enabled": False,
            "reachable": False,
            "status": "DISABLED",
            "host": settings.SMTP_HOST,
            "port": settings.SMTP_PORT,
        }
    try:
        with socket.create_connection((settings.SMTP_HOST, settings.SMTP_PORT), timeout=3):
            return {
                "enabled": True,
                "reachable": True,
                "status": "READY",
                "host": settings.SMTP_HOST,
                "port": settings.SMTP_PORT,
                "tls": settings.SMTP_USE_TLS,
                "ssl": settings.SMTP_USE_SSL,
            }
    except Exception as exc:
        return {
            "enabled": True,
            "reachable": False,
            "status": f"UNAVAILABLE:{exc.__class__.__name__}",
            "host": settings.SMTP_HOST,
            "port": settings.SMTP_PORT,
        }


def _render_html_email(
    *,
    title: str,
    greeting: str,
    body_lines: list[str],
    cta_label: str | None = None,
    cta_url: str | None = None,
    lang: str = "en",
    brand: str = "CertiChain Trust Platform",
    footer: str = "Automated notification from CertiChain. Never share passwords, tokens, or recovery codes with anyone.",
    direction: str = "ltr",
) -> str:
    safe_title = html.escape(title)
    safe_greeting = html.escape(greeting)
    safe_brand = html.escape(brand)
    safe_footer = html.escape(footer)
    safe_lang = html.escape(lang)
    safe_dir = "rtl" if direction == "rtl" else "ltr"
    align = "right" if safe_dir == "rtl" else "left"
    paragraphs = "".join(
        f"<p style='margin:0 0 12px 0;color:#334155;font-size:14px;line-height:1.6'>{html.escape(line)}</p>"
        for line in body_lines
    )
    cta_block = ""
    if cta_label and cta_url:
        safe_url = html.escape(cta_url, quote=True)
        safe_cta = html.escape(cta_label)
        cta_block = (
            f"<p style='margin:20px 0'>"
            f"<a href='{safe_url}' style='background:#4f46e5;color:#ffffff;padding:10px 18px;"
            f"border-radius:8px;text-decoration:none;font-weight:600;font-size:14px'>{safe_cta}</a></p>"
        )
    return (
        f"<!doctype html><html lang='{safe_lang}' dir='{safe_dir}'><body style='font-family:\"Noto Sans\",\"Noto Sans Arabic\",Inter,Arial,sans-serif;background:#f8fafc;padding:24px;direction:{safe_dir};text-align:{align}'>"
        "<div style='max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;padding:24px'>"
        f"<div style='font-size:13px;font-weight:700;color:#4f46e5;margin-bottom:8px'>{safe_brand}</div>"
        f"<h2 style='margin:0 0 14px 0;color:#0f172a;font-size:18px'>{safe_title}</h2>"
        f"<p style='margin:0 0 12px 0;color:#0f172a;font-size:14px'><strong>{safe_greeting}</strong></p>"
        f"{paragraphs}{cta_block}"
        "<hr style='border:none;border-top:1px solid #e2e8f0;margin:20px 0'/>"
        f"<p style='margin:0;color:#64748b;font-size:11px'>{safe_footer}</p>"
        "</div></body></html>"
    )


def queue_email(
    db: Session,
    *,
    recipient_email: str,
    subject: str,
    template_name: str,
    greeting: str,
    body_lines: list[str],
    cta_label: str | None = None,
    cta_url: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: uuid.UUID | None = None,
    dispatch_now: bool = True,
    lang: str = "en",
    redact_strings: list[str] | None = None,
) -> EmailDeliveryLog:
    chrome = get_email_localized_chrome(lang, recipient_name="", action_title=subject)
    text_body = f"{greeting}\n\n" + "\n".join(body_lines)
    if cta_label and cta_url:
        text_body += f"\n\n{cta_label}: {cta_url}"
    html_body = _render_html_email(
        title=subject,
        greeting=greeting,
        body_lines=body_lines,
        cta_label=cta_label,
        cta_url=cta_url,
        lang=chrome["lang"],
        brand=chrome["brand"],
        footer=chrome["footer"],
        direction=chrome["dir"],
    )
    entry = EmailDeliveryLog(
        recipient_email=recipient_email.strip().lower(),
        subject=subject[:255],
        template_name=template_name[:64],
        text_body=text_body,
        html_body=html_body,
        status="QUEUED" if settings.EMAIL_ENABLED else "SKIPPED_DISABLED",
        attempts=0,
        max_attempts=max(1, settings.EMAIL_MAX_ATTEMPTS),
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )
    db.add(entry)
    db.flush()

    if dispatch_now and settings.EMAIL_ENABLED:
        deliver_email_entry(db, entry)

    if redact_strings:
        for raw_secret in redact_strings:
            if raw_secret:
                entry.text_body = entry.text_body.replace(raw_secret, "[REDACTED]")
                if entry.html_body:
                    entry.html_body = entry.html_body.replace(raw_secret, "[REDACTED]")
    return entry


def _send_via_smtp(entry: EmailDeliveryLog) -> str:
    msg = EmailMessage()
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_FROM_EMAIL))
    msg["To"] = entry.recipient_email
    msg["Subject"] = entry.subject
    message_id = make_msgid(domain=settings.SMTP_FROM_EMAIL.split("@")[-1] or "certichain.local")
    msg["Message-ID"] = message_id
    msg.set_content(entry.text_body)
    if entry.html_body:
        msg.add_alternative(entry.html_body, subtype="html")

    if settings.SMTP_USE_SSL:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as smtp:
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
    return message_id


def deliver_email_entry(db: Session, entry: EmailDeliveryLog) -> EmailDeliveryLog:
    if not settings.EMAIL_ENABLED:
        entry.status = "SKIPPED_DISABLED"
        return entry

    entry.attempts += 1
    try:
        message_id = _send_via_smtp(entry)
        entry.status = "SENT"
        entry.provider_message_id = message_id
        entry.last_error = None
        entry.sent_at = datetime.now(timezone.utc)
        entry.next_retry_at = None
    except Exception as exc:
        err_msg = f"{exc.__class__.__name__}: {str(exc)[:220]}"
        entry.last_error = err_msg
        if entry.attempts >= entry.max_attempts:
            entry.status = "FAILED"
            entry.next_retry_at = None
        else:
            backoff_seconds = 15 * (2 ** max(0, entry.attempts - 1))
            entry.status = "QUEUED"
            entry.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=backoff_seconds)
        logger.warning("Email delivery failed for %s (%s)", entry.template_name, err_msg)
    return entry


def process_email_queue(db: Session, limit: int = 10) -> int:
    if not settings.EMAIL_ENABLED:
        return 0
    now = datetime.now(timezone.utc)
    stmt = (
        select(EmailDeliveryLog)
        .where(
            EmailDeliveryLog.status == "QUEUED",
            or_(EmailDeliveryLog.next_retry_at.is_(None), EmailDeliveryLog.next_retry_at <= now),
        )
        .order_by(EmailDeliveryLog.created_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    entries = list(db.scalars(stmt))
    processed = 0
    for entry in entries:
        deliver_email_entry(db, entry)
        processed += 1
    if processed:
        db.commit()
    return processed
