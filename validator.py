"""validator.py - plain code decides what is allowed to reach users. No LLM here."""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import urlparse

from schema import Internship

ATS_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io",
             "jobs.lever.co", "jobs.eu.lever.co"}
SCAM = re.compile(
    r"registration fee|security deposit|processing fee|refundable deposit|"
    # Being asked to apply/chat over WhatsApp or Telegram is a scam signal;
    # merely naming the product (e.g. an intern on the WhatsApp team) is not.
    r"\b(?:contact|message|text|reach|dm|ping|apply|send)\w*\s+(?:us\s+|me\s+|your\s+cv\s+)?"
    r"(?:on|via|through|at|over)\s+(?:whatsapp|telegram)\b|"
    r"\b(?:whatsapp|telegram)\s*(?:no\b|number|:|\+|@)|wa\.me/|t\.me/|"
    r"@(gmail|yahoo|outlook|hotmail)\.com", re.I)
RANK = {"ok": 0, "incomplete": 1, "needs_review": 2, "rejected": 3}


@dataclass
class Result:
    status: str = "ok"
    reasons: list = field(default_factory=list)

    def flag(self, status: str, reason: str) -> None:
        if RANK[status] > RANK[self.status]:
            self.status = status
        self.reasons.append(reason)


_PUNCT = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                        "\u2013": "-", "\u2014": "-", "\u00a0": " "})


def norm(s: str) -> str:
    # Same text, different typography (curly quotes, dashes, NBSP) still matches.
    s = unicodedata.normalize("NFKC", s or "").translate(_PUNCT)
    return re.sub(r"\s+", " ", s).strip().lower()


def registrable(host: str) -> str:
    # Rough: last two labels. In production use the `tldextract` package.
    return ".".join((host or "").split(".")[-2:])


def apply_link_ok(apply_url: str, source_url: str) -> bool:
    a, s = urlparse(apply_url), urlparse(source_url)
    if a.scheme != "https" or not a.hostname:
        return False
    return a.hostname in ATS_HOSTS or registrable(a.hostname) == registrable(s.hostname)


def parse_day(s: str):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def validate(rec: Internship, page_text: str, source_url: str, today: date | None = None) -> Result:
    today = today or date.today()
    r = Result()
    # The model is shown the source URL as well as the page, so a quote may come
    # from either (the apply link is usually the posting's own URL).
    page = norm(page_text + "\n" + source_url)

    # 1. Grounding: every quote must really appear in the page.
    for e in rec.evidence:
        if norm(e.quote) not in page:
            r.flag("rejected", f"quote for '{e.field}' not found in page")
    # "stipend.amount_min" counts as evidence for "stipend".
    cited = {e.field.split(".")[0].strip().lower() for e in rec.evidence}
    must_cite = ["company", "role_title"]
    if rec.stipend.status != "not_disclosed":
        must_cite.append("stipend")
    if rec.last_date:
        must_cite.append("last_date")
    for f in must_cite:
        if f not in cited:
            r.flag("rejected", f"no evidence given for '{f}'")

    # 2. Apply link must belong to the company or its ATS.
    if not apply_link_ok(rec.apply_url, source_url):
        r.flag("rejected", "apply link domain does not match the source")

    # 3. Deadline.
    if rec.last_date:
        d = parse_day(rec.last_date)
        if d is None:
            r.flag("incomplete", "last_date is not YYYY-MM-DD")
        elif d < today:
            r.flag("rejected", "deadline already passed")
    elif rec.deadline_type == "fixed":
        r.flag("incomplete", "fixed deadline but no date extracted")

    # 4. Stipend must be complete if the page says it is paid.
    s = rec.stipend
    if s.status == "paid" and not (s.amount_min and s.currency and s.period):
        r.flag("incomplete", "paid stipend missing amount, currency or period")

    # 5. Scam signals go to a human, they are not auto-rejected.
    if SCAM.search(page_text):
        r.flag("needs_review", "scam keyword found (fee, WhatsApp, free-mail contact)")
    return r
