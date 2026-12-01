import asyncio
from contextlib import asynccontextmanager
import hashlib
import html
import json
import logging
import os
import re
import sys
import time
from typing import Optional
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bs4 import BeautifulSoup
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field
import httpx
from google import genai
from google.genai import types

from db import init_and_migrate_db, get_db, get_state, set_state
from phone_utils import format_phone_line, normalize_german_phone
from dedup import check_and_register_property, get_district_coords
from mailer import get_autopilot_mode, set_autopilot_mode, execute_send, cancel_countdown, register_countdown, get_recent_inquiries
from imap_watcher import imap_watcher_loop
from learning import record_invitation, get_winning_inquiry_samples
from notifier import TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, is_real_key, is_telegram_enabled, set_telegram_enabled, send_telegram, notify_all
from ui import APP_HTML, render_dashboard
import scout

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("immobot-brain")

ENV_GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
DEFAULT_PROFIL = "Berufstätig in unbefristeter Festanstellung, Nichtraucher, keine Haustiere, ruhiger Mieter, alle Unterlagen liegen komplett vor."
CD_API_BASE = "http://changedetection:5000/api/v1"

IMMOBILIEN_SIGNAL_RE = re.compile(r"(wohnung|whg|zimmer|zi\.|raum|m²|qm|quadratmeter|€|eur|miete|kalt|warm|nebenkosten|kaution|etage|balkon|altbau|neubau|vermietung|expos[eé]|objekt|angebot|apartment|studio|frei\s+ab|bezugsfrei|einbauküche)", re.IGNORECASE)
COOKIE_NOISE = ("essenzielle cookies", "alle cookies akzeptieren", "mit diesem button wird der dialog geschlossen", "cookie-einstellungen", "datenschutzeinstellungen")
MODELS_FALLBACK = ["gemini-4-hydrogen", "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]

init_and_migrate_db()


class DetailedListingAnalysis(BaseModel):
    ist_neues_mietangebot: bool = Field(description="True nur bei echtem neuem Wohnungsangebot.")
    passt_zu_suche: bool = Field(description="True wenn Budget, kriterien.txt und gelernte Regeln passen und KEINE Tauschwohnung.")
    ablehnungsgrund: str = Field(default="")
    objekt_titel: str = Field(description="Kurzer Titel, z. B. 2-Zi.-Altbau Maxvorstadt")
    preis: str = Field(description="z. B. 850 € kalt")
    groesse_zimmer: str = Field(description="z. B. 1,5 Zi. / 38 m²")
    lage: str = Field(description="z. B. Maxvorstadt")
    deal_check: str = Field(description="Schnäppchen / Fair / Knapp")
    warnungen: list[str] = Field(default_factory=list)
    district_normalized: str = Field(description="Kanonischer Münchner Stadtteil")
    area_sqm: Optional[float] = Field(default=None)
    cold_rent_eur: Optional[float] = Field(default=None)
    warm_rent_eur: Optional[float] = Field(default=None)
    rooms: Optional[float] = Field(default=None)
    contact_email: Optional[str] = Field(default=None, description="Nur echte Vermieter-Mail, keine noreply")
    contact_phone: Optional[str] = Field(default=None)
    email_subject: str = Field(description="Präziser Betreff für Besichtigungsanfrage inkl. Codewort")
    inquiry_body: str = Field(description="Höfliche Besichtigungsanfrage mit persönlicher Anrede (falls Name bekannt) OHNE Anhänge-Erwähnung")


def get_gemini_key() -> str:
    ov = get_state("gemini_api_key_override", "").strip()
    return ov if is_real_key(ov) else ENV_GEMINI_API_KEY


def get_cd_api_key() -> str:
    return get_state("cd_api_key", "").strip() or os.environ.get("CD_API_KEY", "").strip()


def get_budget() -> int:
    try:
        return int(get_state("max_budget", "1000") or "1000")
    except ValueError:
        return 1000


def _read_first(paths: tuple[str, ...], fallback: str = "") -> str:
    for p in paths:
        if os.path.exists(p) and os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                t = f.read().strip()
                if t:
                    return t
    return fallback


def get_learned_rules() -> list[tuple[int, str]]:
    with get_db() as conn:
        return [(r["id"], r["rule"]) for r in conn.execute("SELECT id, rule FROM learned_rules ORDER BY id DESC LIMIT 15;").fetchall()]


def add_learned_rule(rule: str):
    if rule.strip():
        with get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO learned_rules (rule) VALUES (?);", (rule.strip(),))


def add_blacklist(pattern: str, reason: str = ""):
    if pattern.strip():
        with get_db() as conn:
            conn.execute("INSERT OR IGNORE INTO blacklist_urls (pattern, reason) VALUES (?, ?);", (pattern.strip().lower(), reason[:200]))


def is_blacklisted(url: str) -> bool:
    u = url.lower().strip()
    dom = urlparse(u).netloc.lower().replace("www.", "")
    with get_db() as conn:
        rows = conn.execute("SELECT pattern FROM blacklist_urls;").fetchall()
    return any(r["pattern"] == u or (dom and (r["pattern"] == dom or r["pattern"] in u)) for r in rows)


def record_source_stat(source_key: str, title: str = "", trigger: int = 0, tp: int = 0, ignore: int = 0, err: int = 0, last_error: str = ""):
    if not source_key:
        return
    with get_db() as conn:
        conn.execute("""
            INSERT INTO source_stats (source_key, title, triggers_total, true_positives, ignored_noise, errors_count, last_error)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_key) DO UPDATE SET
                title = COALESCE(NULLIF(excluded.title, ''), source_stats.title),
                triggers_total = source_stats.triggers_total + excluded.triggers_total,
                true_positives = source_stats.true_positives + excluded.true_positives,
                ignored_noise = source_stats.ignored_noise + excluded.ignored_noise,
                errors_count = source_stats.errors_count + excluded.errors_count,
                last_error = CASE WHEN excluded.last_error != '' THEN excluded.last_error ELSE source_stats.last_error END,
                updated_at = CURRENT_TIMESTAMP;
        """, (source_key.strip(), title[:120], trigger, tp, ignore, err, last_error[:200]))


def clean_html_text(raw: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", text).strip()


def strip_cookie_lines(text: str) -> str:
    return "\n".join(l.strip() for l in text.splitlines() if l.strip() and not any(m in l.lower() for m in COOKIE_NOISE))


def is_obvious_tausch(text: str) -> bool:
    low = text.lower()
    if any(w in low for w in ("tauschwohnung.com", "immoswap", "wohnungsswap")):
        return True
    markers = ("tauschwohnung", "wohnungstausch", "tauschangebot", "tauschbörse", "tauschpartner", "nur im tausch", "nur zum tausch")
    return any(m in low for m in markers) and not any(n in low for n in ("keine tausch", "kein tausch", "kein wohnungstausch", "nicht zum tausch"))


def analyze_with_gemini(title: str, watch_url: str, diff_text: str) -> DetailedListingAnalysis:
    client = genai.Client(api_key=get_gemini_key(), http_options=types.HttpOptions(api_version="v1beta"))
    profil = _read_first(("/app/profil.txt", "profil.txt"), DEFAULT_PROFIL)
    kriterien = _read_first(("/app/kriterien.txt", "kriterien.txt"), "")
    winning = get_winning_inquiry_samples(limit=2)
    rules_block = "\n".join(f"- {r}" for _, r in get_learned_rules()) or "(keine)"
    prompt = f"""
Du bist der KI-Analysator für Wohnungsangebote in München (Zentrum, 5 km um Hbf, Budget max. {get_budget()} €).
Analysiere dieses Angebot von "{title}" ({watch_url}).

PROFIL DES BEWERBERS:
{profil}

PERSÖNLICHE WUNSCHKRITERIEN & NO-GOS:
{kriterien or "(Standard: München Zentrum <= Budget, keine Tauschwohnungen)"}

GELERNTE REGELN:
{rules_block}

{winning}

REGELN:
1. 0 Toleranz bei Tauschwohnungen, Stellplätzen, Gewerbe, Seniorenheimen.
2. Prüfe alle No-Gos aus den Wunschkriterien streng.
3. PERSÖNLICHE ANREDE IN INQUIRY_BODY:
   - Konkreter Ansprechpartner (z.B. Frau Berger, Herr Koch): zwingend persönlich ("Sehr geehrte Frau Berger,").
   - Kein Name: "Sehr geehrte Damen und Herren,". Niemals Namen erfinden. Max. 6 Sätze OHNE Anhänge.
4. contact_email: Nur echte Kontaktadressen (keine @immobilienscout24, @immowelt oder noreply).

TEXT:
{diff_text[:12000]}
"""
    for m in MODELS_FALLBACK:
        try:
            cfg = {"response_mime_type": "application/json", "response_schema": DetailedListingAnalysis}
            if m == "gemini-4-hydrogen":
                cfg["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")
            resp = client.models.generate_content(model=m, contents=prompt, config=types.GenerateContentConfig(**cfg))
            set_state("last_model", m)
            set_state("last_error", "")
            return DetailedListingAnalysis.model_validate_json(resp.text)
        except Exception as exc:
            if any(c in str(exc) for c in ["429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "500", "404"]):
                continue
            set_state("last_error", str(exc)[:200])
            raise
    raise RuntimeError("Alle Gemini-Modelle blockiert.")


async def fetch_immoscout_contact_details(expose_url: str) -> tuple[Optional[str], Optional[str]]:
    try:
        status, _, raw_html = await scout.fetch_page(expose_url)
        if status != 200 or len(raw_html) < 500:
            return None, None
        soup = BeautifulSoup(raw_html, "html.parser")
        legal = soup.find(class_=re.compile(r"(legal|imprint|anbieter|realtor|contact)", re.I))
        txt = legal.get_text(" ", strip=True) if legal else raw_html
        email_found = next((em.strip() for em in re.findall(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", txt)
                            if not any(i in em.lower() for i in ("immobilienscout24", "is24", "noreply", "no-reply", "datenschutz"))), None)
        phones = re.findall(r"(?:(?:\+49|0049|0)\s*(?:\(?\d+\)?\s*[\d\s/-]{5,}))", txt)
        return email_found, (phones[0].strip() if phones else None)
    except Exception:
        return None, None


async def handle_autopilot_flow(listing_id: int, result: DetailedListingAnalysis, source_url: str):
    if not result.contact_email:
        return
    mode = get_autopilot_mode()
    rec = result.contact_email.strip()
    if mode == "auto":
        ok, _ = await execute_send(listing_id, rec, result.email_subject, result.inquiry_body, source_url)
        if ok:
            await notify_all("autopilot", f"Mail gesendet an {rec}", f"⚡ <b>Autopilot:</b> Anfrage sofort gesendet an <code>{html.escape(rec)}</code>!", f"Anfrage an {rec} gesendet", url=source_url, listing_id=listing_id)
    elif mode == "countdown":
        with get_db() as conn:
            conn.execute("UPDATE seen_listings SET inquiry_status = 'countdown' WHERE id = ?;", (listing_id,))
        async def _cd():
            try:
                await asyncio.sleep(120)
                ok, _ = await execute_send(listing_id, rec, result.email_subject, result.inquiry_body, source_url)
                if ok:
                    await notify_all("autopilot", f"Mail gesendet an {rec}", f"✅ <b>Autopilot (nach 2 Min):</b> Anfrage gesendet an <code>{html.escape(rec)}</code>.", f"Anfrage an {rec} gesendet", url=source_url, listing_id=listing_id)
            except asyncio.CancelledError:
                pass
        register_countdown(listing_id, asyncio.create_task(_cd()))


async def send_full_alert(title: str, watch_url: str, result: DetailedListingAnalysis, listing_id: int):
    phone_line = format_phone_line(result.contact_phone)
    email_line = f"📧 <b>E-Mail:</b> <code>{html.escape(result.contact_email)}</code>\n" if result.contact_email else ""
    warn_line = f"\n⚠️ <b>Hinweise:</b> {' | '.join(html.escape(w) for w in result.warnungen)}" if result.warnungen else ""
    text = (
        f"💎 <b>NEUER TREFFER – {html.escape(title)}</b>\n\n"
        f"🏠 <b>{html.escape(result.objekt_titel)}</b>\n💶 <b>Miete:</b> {html.escape(result.preis)}\n"
        f"📐 <b>Größe:</b> {html.escape(result.groesse_zimmer)}\n📍 <b>Lage:</b> {html.escape(result.district_normalized or result.lage)}\n"
        f"📊 <b>Check:</b> {html.escape(result.deal_check)}\n{phone_line}{email_line}{warn_line}\n"
        f"🔗 {html.escape(watch_url)}\n\n✉️ <b>Anschreiben ({html.escape(result.email_subject)}):</b>\n<pre>{html.escape(result.inquiry_body)}</pre>"
    )
    mode = get_autopilot_mode()
    buttons = [[{"text": "🎉 Einladung erhalten", "callback_data": f"fb:invite:{listing_id}"}, {"text": "👍 Top", "callback_data": f"fb:ok:{listing_id}"}, {"text": "👎 Müll", "callback_data": f"fb:trash:{listing_id}"}]]
    if result.contact_email:
        if mode == "countdown":
            buttons.insert(0, [{"text": "❌ E-Mail stoppen (2 Min)", "callback_data": f"ap:stop:{listing_id}"}])
        elif mode == "off":
            buttons.insert(0, [{"text": "✉️ Jetzt Besichtigung anfragen", "callback_data": f"ap:send:{listing_id}"}])
    await notify_all("listing", result.objekt_titel, text, f"{result.objekt_titel} | {result.preis} | {result.district_normalized or result.lage}", url=watch_url, listing_id=listing_id, reply_markup={"inline_keyboard": buttons})
    if result.contact_email:
        await handle_autopilot_flow(listing_id, result, watch_url)


async def on_imap_alert(alert_data: dict):
    sender, subject, body = alert_data.get("sender", "Vermieter"), alert_data.get("subject", "Antwort"), alert_data.get("body", "")
    summary = body[:300]
    if is_real_key(get_gemini_key()):
        try:
            client = genai.Client(api_key=get_gemini_key(), http_options=types.HttpOptions(api_version="v1beta"))
            res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=f"Fasse Terminvorschläge/Uhrzeiten dieser Vermieter-Mail in 2 prägnanten Sätzen zusammen:\n\n{body[:2000]}")
            if res.text:
                summary = res.text.strip()
        except Exception:
            pass
    with get_db() as conn:
        conn.execute("INSERT INTO vip_messages (sender, subject, summary, body) VALUES (?, ?, ?, ?);", (sender[:200], subject[:200], summary[:800], body[:3000]))
    await notify_all("vip", f"VIP: {subject}", f"🚨 <b>VIP-ALARM: Antwort vom Vermieter!</b>\n\n👤 <b>Von:</b> {html.escape(sender)}\n📋 <b>Betreff:</b> {html.escape(subject)}\n\n💡 <b>Termin-Auszug:</b>\n{html.escape(summary)}", f"Von {sender}: {summary}", vip=True)
