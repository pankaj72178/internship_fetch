"""pipeline.py - the whole loop: fetch -> extract -> validate -> store."""
import hashlib
import logging
import os
import sys
from pathlib import Path


def load_env(path: Path = Path(__file__).with_name(".env")) -> None:
    """Read KEY=value lines from .env into the environment (no extra package needed).
    Values already set in the shell win. Must run before the imports below,
    because fetcher.py reads AGENT_CONTACT when it is imported."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key and value:
            os.environ.setdefault(key, value)


load_env()

import anthropic  # noqa: E402

import extractor  # noqa: E402
import sources  # noqa: E402
import store  # noqa: E402
import validator  # noqa: E402

log = logging.getLogger("pipeline")


def run(companies=None, db_path: str | None = None) -> None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Put it in .env (see .env.example).")
    conn = store.connect(db_path)
    for company in companies or sources.COMPANIES:
        try:
            jobs = sources.fetch_jobs(company)
        except Exception as exc:  # one bad source must not stop the run
            log.warning("fetch failed for %s: %s", company["name"], exc)
            continue
        log.info("%s: %d internship postings", company["name"], len(jobs))
        for job in jobs:
            h = hashlib.sha256(job["text"].encode()).hexdigest()
            if store.unchanged(conn, job["source_url"], h):
                continue  # page did not change: skip the LLM call
            try:  # one bad page must not stop the run either
                rec = extractor.extract(job["text"], job["source_url"])
                res = validator.validate(rec, job["text"], job["source_url"])
                store.upsert(conn, rec, job["source_url"], res, h)
            except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
                # A bad key fails every page the same way: stop instead of repeating it.
                sys.exit(f"API key rejected: {exc}. Check ANTHROPIC_API_KEY in .env.")
            except Exception as exc:
                log.warning("failed for %s: %s", job["source_url"], exc)
                continue
            log.info("%s -> %s %s", job["source_url"], res.status, res.reasons)
    store.expire_old(conn)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
