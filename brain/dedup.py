from datetime import datetime, timedelta
import hashlib
from typing import Optional, Tuple
from urllib.parse import urlparse
from db import get_db

CANONICAL_DISTRICTS = {
    "altstadt": "Altstadt-Lehel", "lehel": "Altstadt-Lehel", "maxvorstadt": "Maxvorstadt",
    "ludwigsvorstadt": "Ludwigsvorstadt-Isarvorstadt", "isarvorstadt": "Ludwigsvorstadt-Isarvorstadt",
    "glockenbach": "Ludwigsvorstadt-Isarvorstadt", "schlachthof": "Ludwigsvorstadt-Isarvorstadt",
    "haidhausen": "Au-Haidhausen", "au": "Au-Haidhausen",
    "sendling": "Sendling", "westpark": "Sendling-Westpark", "westend": "Schwanthalerhöhe",
    "schwanthalerhöhe": "Schwanthalerhöhe", "neuhausen": "Neuhausen-Nymphenburg",
    "nymphenburg": "Neuhausen-Nymphenburg", "schwabing": "Schwabing-West", "freimann": "Schwabing-Freimann",
    "giesing": "Obergiesing", "obergiesing": "Obergiesing", "untergiesing": "Untergiesing",
    "laim": "Laim", "bogenhausen": "Bogenhausen", "moosach": "Moosach",
}

DISTRICT_COORDS = {
    "Altstadt-Lehel": (48.1391, 11.5802), "Maxvorstadt": (48.1510, 11.5680),
    "Ludwigsvorstadt-Isarvorstadt": (48.1310, 11.5620), "Au-Haidhausen": (48.1305, 11.5940),
    "Sendling": (48.1165, 11.5410), "Sendling-Westpark": (48.1150, 11.5150),
    "Schwanthalerhöhe": (48.1380, 11.5390), "Neuhausen-Nymphenburg": (48.1540, 11.5300),
    "Schwabing-West": (48.1630, 11.5700), "Schwabing-Freimann": (48.1760, 11.5950),
    "Obergiesing": (48.1120, 11.5830), "Untergiesing": (48.1160, 11.5700),
    "Laim": (48.1400, 11.5030), "Bogenhausen": (48.1500, 11.6130),
    "Moosach": (48.1800, 11.5130), "München Zentrum": (48.1402, 11.5583),
}


def normalize_district(raw_district: str) -> str:
    if not raw_district:
        return "München Zentrum"
    clean = raw_district.strip().lower()
    for key, can in CANONICAL_DISTRICTS.items():
        if key in clean:
            return can
    return raw_district.strip().title()


def get_district_coords(district_raw: str, seed_text: str = "") -> Tuple[float, float]:
    norm = normalize_district(district_raw)
    base_lat, base_lon = DISTRICT_COORDS.get(norm, (48.1402, 11.5583))
    h = int(hashlib.md5((seed_text or norm).encode("utf-8")).hexdigest()[:6], 16)
    j_lat = ((h % 100) - 50) * 0.00011
    j_lon = (((h // 100) % 100) - 50) * 0.00016
    return round(base_lat + j_lat, 5), round(base_lon + j_lon, 5)


def check_and_register_property(district_raw: str, area_sqm: Optional[float], cold_rent_eur: Optional[float], warm_rent_eur: Optional[float], rooms: Optional[float], source_url: str, title: str) -> Tuple[bool, Optional[int], Optional[str]]:
    district = normalize_district(district_raw)
    since_date = (datetime.utcnow() - timedelta(days=14)).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        candidates = conn.execute("SELECT id, area_sqm, cold_rent_eur, warm_rent_eur, primary_url FROM seen_properties WHERE district_normalized = ? AND created_at >= ?;", (district, since_date)).fetchall()
        for cand in candidates:
            area_match = area_sqm is not None and cand["area_sqm"] is not None and abs(area_sqm - cand["area_sqm"]) <= 2.0
            rent_match = (cold_rent_eur is not None and cand["cold_rent_eur"] is not None and abs(cold_rent_eur - cand["cold_rent_eur"]) <= 15.0) or \
                         (warm_rent_eur is not None and cand["warm_rent_eur"] is not None and abs(warm_rent_eur - cand["warm_rent_eur"]) <= 20.0)
            if area_match and rent_match:
                dom = urlparse(source_url).netloc.lower().replace("www.", "")
                conn.execute("INSERT INTO duplicate_urls (property_id, duplicate_url, source_name) VALUES (?, ?, ?) ON CONFLICT(duplicate_url) DO NOTHING;", (cand["id"], source_url, dom))
                return True, cand["id"], cand["primary_url"]
        prop_hash = hashlib.sha256(f"{district.lower()}|{round(area_sqm or 0.0, 1)}|{round(cold_rent_eur or 0.0, -1)}".encode()).hexdigest()
        cur = conn.execute("INSERT INTO seen_properties (property_hash, district_normalized, area_sqm, cold_rent_eur, warm_rent_eur, rooms, primary_url, primary_title) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(property_hash) DO UPDATE SET created_at = CURRENT_TIMESTAMP;", (prop_hash, district, area_sqm, cold_rent_eur, warm_rent_eur, rooms, source_url, title))
        return False, cur.lastrowid, source_url
