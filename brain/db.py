from contextlib import contextmanager
import os
import sqlite3
from typing import Generator

DB_DIR = "/app/data" if os.path.isdir("/app") else os.path.join(os.getcwd(), "brain-data")
DB_PATH = os.path.join(DB_DIR, "immobot.db")
os.makedirs(DB_DIR, exist_ok=True)


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(DB_PATH, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_col(conn: sqlite3.Connection, table: str, col: str, ctype: str):
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table});").fetchall()]
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ctype};")


def init_and_migrate_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS seen_listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT UNIQUE, title TEXT, url TEXT,
                lage TEXT DEFAULT '', preis TEXT DEFAULT '', feedback TEXT DEFAULT '',
                contact_email TEXT DEFAULT '', contact_phone TEXT DEFAULT '',
                email_subject TEXT DEFAULT '', inquiry_body TEXT DEFAULT '',
                area_sqm REAL, rooms REAL, cold_rent_eur REAL, warm_rent_eur REAL,
                lat REAL, lon REAL, inquiry_status TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        for col, ctype in [
            ("lage", "TEXT DEFAULT ''"), ("preis", "TEXT DEFAULT ''"), ("feedback", "TEXT DEFAULT ''"),
            ("contact_email", "TEXT DEFAULT ''"), ("contact_phone", "TEXT DEFAULT ''"),
            ("email_subject", "TEXT DEFAULT ''"), ("inquiry_body", "TEXT DEFAULT ''"),
            ("area_sqm", "REAL"), ("rooms", "REAL"), ("cold_rent_eur", "REAL"),
            ("warm_rent_eur", "REAL"), ("lat", "REAL"), ("lon", "REAL"), ("inquiry_status", "TEXT DEFAULT ''"),
        ]:
            _ensure_col(conn, "seen_listings", col, ctype)

        conn.execute("CREATE TABLE IF NOT EXISTS checked_urls (url_hash TEXT PRIMARY KEY, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS bot_state (key TEXT PRIMARY KEY, value TEXT);")
        conn.execute("CREATE TABLE IF NOT EXISTS learned_rules (id INTEGER PRIMARY KEY AUTOINCREMENT, rule TEXT UNIQUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS negative_keywords (keyword TEXT PRIMARY KEY, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS blacklist_urls (pattern TEXT PRIMARY KEY, reason TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS learned_noise (text_hash TEXT PRIMARY KEY, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS domain_rules (domain TEXT PRIMARY KEY, mode TEXT, strikes INTEGER DEFAULT 0, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS stealth_watches (url TEXT PRIMARY KEY, title TEXT, last_text TEXT DEFAULT '', fail_count INTEGER DEFAULT 0, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS discovered_sites (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, url TEXT UNIQUE, status TEXT DEFAULT 'pending', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS ignored_samples (id INTEGER PRIMARY KEY AUTOINCREMENT, source_url TEXT, title TEXT, reason TEXT, snippet TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sent_inquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER DEFAULT 0,
                recipient_email TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
                source_url TEXT NOT NULL, property_fingerprint TEXT DEFAULT '',
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, invited INTEGER DEFAULT 0,
                invited_at TIMESTAMP, status TEXT DEFAULT 'sent'
            );
        """)
        conn.execute("CREATE TABLE IF NOT EXISTS processed_emails (message_id TEXT PRIMARY KEY, sender TEXT, subject TEXT, processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS vip_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT, subject TEXT, summary TEXT, body TEXT, received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS app_notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT DEFAULT 'info', title TEXT, body TEXT, url TEXT DEFAULT '', listing_id INTEGER DEFAULT 0, is_read INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS seen_properties (id INTEGER PRIMARY KEY AUTOINCREMENT, property_hash TEXT UNIQUE, district_normalized TEXT NOT NULL, area_sqm REAL, cold_rent_eur REAL, warm_rent_eur REAL, rooms REAL, primary_url TEXT NOT NULL, primary_title TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS duplicate_urls (id INTEGER PRIMARY KEY AUTOINCREMENT, property_id INTEGER, duplicate_url TEXT UNIQUE, source_name TEXT, detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("CREATE TABLE IF NOT EXISTS winning_inquiries (id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER, source_domain TEXT, body TEXT NOT NULL, subject TEXT NOT NULL, invited_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS source_stats (
                source_key TEXT PRIMARY KEY, title TEXT DEFAULT '', triggers_total INTEGER DEFAULT 0,
                true_positives INTEGER DEFAULT 0, ignored_noise INTEGER DEFAULT 0,
                inquiries_sent INTEGER DEFAULT 0, invitations_received INTEGER DEFAULT 0,
                errors_count INTEGER DEFAULT 0, last_error TEXT DEFAULT '', updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        _ensure_col(conn, "source_stats", "inquiries_sent", "INTEGER DEFAULT 0")
        _ensure_col(conn, "source_stats", "invitations_received", "INTEGER DEFAULT 0")


def get_state(key: str, default: str = "") -> str:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM bot_state WHERE key = ?;", (key,)).fetchone()
        return str(row["value"]) if row and row["value"] is not None else default


def set_state(key: str, value: str):
    with get_db() as conn:
        conn.execute("INSERT INTO bot_state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value;", (key, str(value)))


def inc_counter(key: str) -> int:
    cur = int(get_state(key, "0") or "0") + 1
    set_state(key, str(cur))
    return cur
