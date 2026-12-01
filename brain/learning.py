from db import get_db


def record_invitation(listing_id: int) -> tuple[bool, str]:
    with get_db() as conn:
        inq = conn.execute("SELECT id, recipient_email, subject, body, source_url FROM sent_inquiries WHERE listing_id = ? ORDER BY id DESC LIMIT 1;", (listing_id,)).fetchone()
        if inq:
            conn.execute("UPDATE sent_inquiries SET invited = 1, invited_at = CURRENT_TIMESTAMP WHERE id = ?;", (inq["id"],))
            conn.execute("UPDATE source_stats SET invitations_received = invitations_received + 1 WHERE source_key = ?;", (inq["source_url"],))
            conn.execute("INSERT INTO winning_inquiries (listing_id, source_domain, body, subject) VALUES (?, ?, ?, ?);", (listing_id, inq["source_url"], inq["body"], inq["subject"]))
        lst = conn.execute("SELECT id, title, url FROM seen_listings WHERE id = ?;", (listing_id,)).fetchone()
        if lst:
            conn.execute("UPDATE seen_listings SET feedback = 'invite' WHERE id = ?;", (listing_id,))
            if not inq:
                conn.execute("UPDATE source_stats SET invitations_received = invitations_received + 1 WHERE source_key = ?;", (lst["url"],))
            return True, f"Einladung erfasst für {lst['title']}!"
        if inq:
            return True, f"Einladung erfasst für Anfrage an {inq['recipient_email']}!"
    return False, "Objekt nicht gefunden."


def get_winning_inquiry_samples(limit: int = 3) -> str:
    with get_db() as conn:
        rows = conn.execute("SELECT subject, body FROM winning_inquiries ORDER BY id DESC LIMIT ?;", (limit,)).fetchall()
        if not rows:
            return ""
        out = ["STIL-VORBILDER (diese Anschreiben führten in München direkt zu Besichtigungen):\n"]
        for idx, r in enumerate(rows, 1):
            out.append(f"Beispiel {idx} Betreff: {r['subject']}\nText:\n{r['body']}\n---")
        return "\n".join(out)
