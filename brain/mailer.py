import asyncio
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate
import logging
import os
import smtplib
from typing import Dict, Tuple
from db import get_db, get_state, set_state

logger = logging.getLogger("immobot-mailer")
_PENDING_TASKS: Dict[int, asyncio.Task] = {}


def get_autopilot_mode() -> str:
    db_mode = get_state("autopilot_mode", "").strip().lower()
    if db_mode in ("auto", "countdown", "off"):
        return db_mode
    env_mode = os.environ.get("AUTOPILOT_MODE", "countdown").strip().lower()
    return env_mode if env_mode in ("auto", "countdown", "off") else "countdown"


def set_autopilot_mode(mode: str) -> bool:
    m = mode.strip().lower()
    if m in ("auto", "countdown", "off"):
        set_state("autopilot_mode", m)
        return True
    return False


def is_already_sent(source_url: str, recipient_email: str, prop_fingerprint: str = "") -> bool:
    with get_db() as conn:
        if conn.execute("SELECT 1 FROM sent_inquiries WHERE source_url = ? AND status = 'sent';", (source_url,)).fetchone():
            return True
        if prop_fingerprint and conn.execute("SELECT 1 FROM sent_inquiries WHERE recipient_email = ? AND property_fingerprint = ? AND status = 'sent';", (recipient_email.lower().strip(), prop_fingerprint)).fetchone():
            return True
    return False


def send_smtp_sync(recipient_email: str, subject: str, body_text: str) -> Tuple[bool, str]:
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587").strip() or "587")
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASSWORD", "").strip().replace(" ", "")
    sender_name = os.environ.get("SMTP_SENDER_NAME", "Lukas Schweins").strip()
    if not smtp_host or not smtp_user or not smtp_pass:
        return False, "SMTP-Zugangsdaten in .env fehlen"
    try:
        msg = MIMEText(body_text, "plain", "utf-8")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = formataddr((str(Header(sender_name, "utf-8")), smtp_user))
        msg["To"] = recipient_email.strip()
        msg["Date"] = formatdate(localtime=True)
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as s:
                s.login(smtp_user, smtp_pass)
                s.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as s:
                s.starttls()
                s.login(smtp_user, smtp_pass)
                s.send_message(msg)
        return True, "E-Mail gesendet"
    except Exception as exc:
        logger.exception("SMTP Fehler:")
        return False, f"SMTP-Fehler: {str(exc)[:150]}"


async def execute_send(listing_id: int, recipient_email: str, subject: str, body: str, source_url: str, prop_fp: str = "") -> Tuple[bool, str]:
    rec = recipient_email.lower().strip()
    if not rec:
        return False, "Keine E-Mail-Adresse vorhanden"
    if is_already_sent(source_url, rec, prop_fp):
        return False, "Bereits kontaktiert (Spam-Schutz)"
    ok, msg = await asyncio.to_thread(send_smtp_sync, rec, subject, body)
    if ok:
        with get_db() as conn:
            conn.execute("INSERT INTO sent_inquiries (listing_id, recipient_email, subject, body, source_url, property_fingerprint, status) VALUES (?, ?, ?, ?, ?, ?, 'sent');", (listing_id, rec, subject, body, source_url, prop_fp))
            conn.execute("UPDATE seen_listings SET inquiry_status = 'sent' WHERE id = ?;", (listing_id,))
            conn.execute("UPDATE source_stats SET inquiries_sent = inquiries_sent + 1 WHERE source_key = ?;", (source_url,))
    return ok, msg


def cancel_countdown(listing_id: int) -> bool:
    task = _PENDING_TASKS.pop(listing_id, None)
    if task and not task.done():
        task.cancel()
        with get_db() as conn:
            conn.execute("UPDATE seen_listings SET inquiry_status = 'cancelled' WHERE id = ?;", (listing_id,))
        return True
    return False


def register_countdown(listing_id: int, task: asyncio.Task):
    _PENDING_TASKS[listing_id] = task


def get_recent_inquiries(limit: int = 10) -> list[dict]:
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT id, listing_id, recipient_email, subject, source_url, sent_at, invited, status FROM sent_inquiries ORDER BY id DESC LIMIT ?;", (limit,)).fetchall()]
