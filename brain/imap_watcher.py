import asyncio
from datetime import datetime, timedelta
import email
from email.header import decode_header
import imaplib
import logging
import os
from typing import Callable, Coroutine
from db import get_db

logger = logging.getLogger("immobot-imap")
VIP_KEYWORDS = ("besichtigung", "besichtigungstermin", "terminvorschlag", "unterlagen", "selbstauskunft", "mietinteressent", "wohnungsangebot", "einladung", "hausverwaltung", "immobilien", "mietvertrag")


def _decode_mime(val: str) -> str:
    if not val:
        return ""
    return " ".join(c.decode(e or "utf-8", errors="replace") if isinstance(c, bytes) else str(c) for c, e in decode_header(val))


def _extract_plain(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                p = part.get_payload(decode=True)
                if p:
                    return p.decode(part.get_content_charset() or "utf-8", errors="replace")
    else:
        p = msg.get_payload(decode=True)
        if p:
            return p.decode(msg.get_content_charset() or "utf-8", errors="replace")
    return ""


def check_imap_sync() -> list[dict]:
    host = os.environ.get("IMAP_HOST", "").strip()
    port = int(os.environ.get("IMAP_PORT", "993").strip() or "993")
    user = os.environ.get("IMAP_USER", "").strip()
    password = os.environ.get("IMAP_PASSWORD", "").strip().replace(" ", "")
    if not host or not user or not password:
        return []
    alerts = []
    try:
        mail = imaplib.IMAP4_SSL(host, port)
        mail.login(user, password)
        mail.select("INBOX", readonly=True)
        since_date = (datetime.utcnow() - timedelta(days=2)).strftime("%d-%b-%Y")
        status, data = mail.search(None, f'(SINCE "{since_date}")')
        if status != "OK" or not data or not data[0]:
            mail.logout()
            return []
        for mid in reversed(data[0].split()[-25:]):
            res, mdata = mail.fetch(mid, "(BODY.PEEK[])")
            if res != "OK" or not mdata or not mdata[0]:
                continue
            parsed = email.message_from_bytes(mdata[0][1])
            mid_hdr = str(parsed.get("Message-ID", "")).strip() or str(mid)
            sender = _decode_mime(parsed.get("From", ""))
            subject = _decode_mime(parsed.get("Subject", ""))
            with get_db() as conn:
                if conn.execute("SELECT 1 FROM processed_emails WHERE message_id = ?;", (mid_hdr,)).fetchone():
                    continue
                conn.execute("INSERT INTO processed_emails (message_id, sender, subject) VALUES (?, ?, ?);", (mid_hdr, sender, subject))
            combo = f"{sender} {subject}".lower()
            if any(ig in combo for ig in ("newsletter", "no-reply", "noreply", "suchagent", user.lower())):
                continue
            body_text = _extract_plain(parsed)
            with get_db() as conn:
                sent_match = conn.execute("SELECT recipient_email FROM sent_inquiries WHERE ? LIKE '%' || recipient_email || '%';", (sender.lower(),)).fetchone()
            if (bool(sent_match) or any(k in f"{subject}\n{body_text}".lower() for k in VIP_KEYWORDS)) and len(body_text.strip()) > 20:
                alerts.append({"sender": sender, "subject": subject, "body": body_text[:2500]})
        mail.logout()
    except Exception as exc:
        logger.warning("IMAP Hinweis: %s", exc)
    return alerts


async def imap_watcher_loop(notify_callback: Callable[[dict], Coroutine]):
    await asyncio.sleep(20)
    while True:
        try:
            for alert in await asyncio.to_thread(check_imap_sync):
                await notify_callback(alert)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("IMAP Loop Fehler: %s", exc)
        await asyncio.sleep(120)
