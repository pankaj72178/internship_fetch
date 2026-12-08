"""store.py - SQLite storage, dedupe and expiry. Always parameterised SQL."""
import hashlib
import json
import logging
import os
import re
import sqlite3
from datetime import date, datetime, timezone

log = logging.getLogger("store")

# One setting for both the collector and the web app. In Docker the web app
# gets DB_PATH=/data/internships.db from a read-only volume.
DB_PATH = os.getenv("DB_PATH", "internships.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS internships (
  id TEXT PRIMARY KEY,
  company TEXT, role_title TEXT, location TEXT, work_mode TEXT, duration TEXT,
  stipend_json TEXT, eligibility TEXT, last_date TEXT, deadline_type TEXT,
  apply_url TEXT, source_url TEXT UNIQUE, status TEXT, reasons TEXT,
  content_hash TEXT, fetched_at TEXT
)"""

# Columns refreshed when a record is seen again (everything except the key).
_UPDATE = ", ".join(
    f"{c}=excluded.{c}" for c in (
        "company", "role_title", "location", "work_mode", "duration", "stipend_json",
        "eligibility", "last_date", "deadline_type", "apply_url", "source_url",
        "status", "reasons", "content_hash", "fetched_at"))


def connect(path: str | None = None) -> sqlite3.Connection:
    """Read-write connection for the collector (creates the table if needed)."""
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    return conn


def connect_readonly(path: str | None = None) -> sqlite3.Connection:
    """Read-only connection for the web app: cannot write, cannot create the file."""
    path = os.path.abspath(path or DB_PATH)
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def dedupe_key(company: str, title: str, location: str) -> str:
    raw = "|".join(re.sub(r"\W+", " ", x.lower()).strip() for x in (company, title, location))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def unchanged(conn, source_url: str, content_hash: str) -> bool:
    """True when the page is the same as last time AND its record needs no retry.
    Incomplete records are always re-extracted, so they get another chance."""
    row = conn.execute("SELECT content_hash, status FROM internships WHERE source_url=?",
                       (source_url,)).fetchone()
    return bool(row and row["content_hash"] == content_hash and row["status"] != "incomplete")


def upsert(conn, rec, source_url: str, result, content_hash: str) -> bool:
    """Insert or refresh a record. Returns False if it was skipped as a duplicate.

    - Same source_url seen again (even if the model now words the title differently):
      the row is updated in place, including its id.
    - Same company/title/location under a new source_url (job re-posted): the row
      moves to the new URL.
    - If the two rules point at two different rows, the posting is a duplicate of
      one already stored; it is skipped instead of crashing the run.
    """
    key = dedupe_key(rec.company, rec.role_title, rec.location)
    try:
        conn.execute(
            f"""INSERT INTO internships VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(source_url) DO UPDATE SET id=excluded.id, {_UPDATE}
               ON CONFLICT(id) DO UPDATE SET {_UPDATE}""",
            (key, rec.company, rec.role_title, rec.location, rec.work_mode, rec.duration,
             json.dumps(rec.stipend.model_dump()), rec.eligibility, rec.last_date,
             rec.deadline_type, rec.apply_url, source_url, result.status,
             json.dumps(result.reasons), content_hash,
             datetime.now(timezone.utc).isoformat()))
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        log.warning("skipped duplicate posting %s: %s", source_url, exc)
        return False
    conn.commit()
    return True


def expire_old(conn, today: date | None = None) -> int:
    today = (today or date.today()).isoformat()
    cur = conn.execute(
        "UPDATE internships SET status='expired' "
        "WHERE last_date IS NOT NULL AND last_date < ? AND status!='expired'", (today,))
    conn.commit()
    return cur.rowcount


def search(conn, q: str = "", status: str = "ok", limit: int = 50) -> list[dict]:
    # Escape LIKE wildcards so a search for "100%" means the literal text.
    like = "%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"
    rows = conn.execute(
        "SELECT * FROM internships WHERE status=? AND "
        "(company LIKE ? ESCAPE '\\' OR role_title LIKE ? ESCAPE '\\' "
        "OR location LIKE ? ESCAPE '\\') "
        "ORDER BY last_date IS NULL, last_date LIMIT ?",
        (status, like, like, like, limit)).fetchall()
    return [dict(r) for r in rows]
