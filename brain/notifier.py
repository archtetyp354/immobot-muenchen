import logging
import os
import httpx
from db import get_db, get_state, set_state

logger = logging.getLogger("immobot-notifier")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def is_real_key(val: str) -> bool:
    return bool(val) and not val.startswith("HIER_")


def is_telegram_enabled() -> bool:
    st = get_state("telegram_enabled", "").strip().lower()
    if st in ("true", "1", "on"):
        return True
    if st in ("false", "0", "off"):
        return False
    return os.environ.get("TELEGRAM_ENABLED", "true").strip().lower() != "false"


def set_telegram_enabled(enabled: bool):
    set_state("telegram_enabled", "true" if enabled else "false")


def save_app_notification(kind: str, title: str, body: str, url: str = "", listing_id: int = 0):
    with get_db() as conn:
        conn.execute("INSERT INTO app_notifications (kind, title, body, url, listing_id) VALUES (?, ?, ?, ?, ?);", (kind, title[:200], body[:2000], url[:300], listing_id))
        conn.execute("DELETE FROM app_notifications WHERE id NOT IN (SELECT id FROM app_notifications ORDER BY id DESC LIMIT 100);")


async def send_ntfy_push(title: str, body: str, click_url: str = "", priority: str = "default"):
    topic = (get_state("ntfy_topic", "") or os.environ.get("NTFY_TOPIC", "")).strip()
    if not topic:
        return
    try:
        headers = {"Title": title[:120], "Priority": priority}
        if click_url:
            headers["Click"] = click_url
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(f"https://ntfy.sh/{topic}", content=body[:1000].encode("utf-8"), headers=headers)
    except Exception as exc:
        logger.warning("ntfy Hinweis: %s", exc)


async def send_telegram(text_html: str, reply_markup: dict | None = None, disable_notification: bool = False, force: bool = False) -> tuple[bool, str]:
    if not force and not is_telegram_enabled():
        return False, "Telegram deaktiviert"
    if not is_real_key(TELEGRAM_TOKEN) or not is_real_key(TELEGRAM_CHAT_ID):
        return False, "Token/Chat-ID fehlt"
    if len(text_html) > 4000:
        text_html = text_html[:3985] + "\n..."
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text_html, "parse_mode": "HTML", "disable_web_page_preview": False, "disable_notification": disable_notification}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", json=payload)
        return (resp.status_code == 200, resp.text)


async def notify_all(kind: str, title: str, text_html: str, plain_summary: str, url: str = "", listing_id: int = 0, reply_markup: dict | None = None, vip: bool = False):
    save_app_notification(kind, title, plain_summary, url=url, listing_id=listing_id)
    await send_ntfy_push(title, plain_summary, click_url=url, priority="urgent" if vip else "default")
    return await send_telegram(text_html, reply_markup=reply_markup, disable_notification=False)
