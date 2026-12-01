import re
from typing import Optional


def normalize_german_phone(raw_phone: Optional[str]) -> Optional[str]:
    if not raw_phone:
        return None
    cleaned = str(raw_phone).strip()
    cleaned = re.sub(r"(?i)(tel|telefon|fon|mobil|phone|rufnummer)[:\.\s]*", "", cleaned)
    cleaned = re.sub(r"\(\s*0\s*\)", "", cleaned)
    has_plus = cleaned.startswith("+")
    digits = re.sub(r"[^\d]", "", cleaned)
    if not digits:
        return None
    if has_plus:
        intl = digits
    elif digits.startswith("0049"):
        intl = digits[4:]
    elif digits.startswith("49"):
        intl = digits[2:]
    elif digits.startswith("0"):
        intl = digits[1:]
    elif len(digits) >= 6:
        intl = "89" + digits
    else:
        return None
    if len(intl) < 6 or len(intl) > 13:
        return None
    if re.match(r"^1[567]\d", intl):
        return f"+49 {intl[:4]} {intl[4:]}"
    if intl.startswith("89"):
        return f"+49 89 {intl[2:]}"
    return f"+49 {intl[:3]} {intl[3:]}"


def format_phone_line(phone: Optional[str]) -> str:
    norm = normalize_german_phone(phone)
    return f"📞 <b>Direkt anrufen:</b> {norm}\n" if norm else ""
