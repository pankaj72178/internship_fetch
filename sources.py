"""sources.py - pull postings from official public ATS feeds (no HTML scraping)."""
import html
import json
import re

from fetcher import html_to_text, safe_get

ALLOWED_HOSTS = {"boards-api.greenhouse.io", "api.lever.co", "api.eu.lever.co"}
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
LEVER = "https://api.lever.co/v0/postings/{site}?mode=json"
LEVER_EU = "https://api.eu.lever.co/v0/postings/{site}?mode=json"
BIG = 15_000_000

# Replace with the companies you care about. The token is the slug in the
# company's careers URL (boards.greenhouse.io/<token> or jobs.lever.co/<site>).
# These are public board names, not secrets.
COMPANIES = [
    {"name": "Stripe", "ats": "greenhouse", "token": "stripe"},
    {"name": "Palantir", "ats": "lever", "token": "palantir"},
    # EU Lever account example: {"name": "...", "ats": "lever", "token": "...", "region": "eu"},
]

INTERN = re.compile(r"\bintern(ship)?s?\b", re.I)


def is_internship(title: str, commitment: str = "") -> bool:
    return bool(INTERN.search(title) or INTERN.search(commitment or ""))


def fetch_greenhouse(token: str) -> list[dict]:
    _, body = safe_get(GREENHOUSE.format(token=token), ALLOWED_HOSTS, max_bytes=BIG)
    jobs = []
    for j in json.loads(body).get("jobs", []):
        if not is_internship(j["title"]):
            continue
        location = (j.get("location") or {}).get("name") or ""  # may be null in the feed
        text = f'{j["title"]}\n{location}\n'
        text += html_to_text(html.unescape(j.get("content") or ""))
        jobs.append({"source_url": j["absolute_url"], "text": text})
    return jobs


def fetch_lever(site: str, region: str = "") -> list[dict]:
    url = (LEVER_EU if region == "eu" else LEVER).format(site=site)
    _, body = safe_get(url, ALLOWED_HOSTS, max_bytes=BIG)
    jobs = []
    for j in json.loads(body):
        cats = j.get("categories") or {}
        if not is_internship(j["text"], cats.get("commitment", "")):
            continue
        parts = [j["text"], cats.get("location") or "", j.get("descriptionPlain") or ""]
        parts += [html_to_text(x.get("content") or "") for x in j.get("lists") or []]
        parts.append(j.get("additionalPlain") or "")
        jobs.append({"source_url": j["hostedUrl"], "text": "\n".join(p for p in parts if p)})
    return jobs


def fetch_jobs(company: dict) -> list[dict]:
    if company["ats"] == "greenhouse":
        return fetch_greenhouse(company["token"])
    if company["ats"] == "lever":
        return fetch_lever(company["token"], company.get("region", ""))
    raise ValueError(f"unknown ats: {company['ats']}")
