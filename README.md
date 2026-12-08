# Internship Search Agent

An agent that finds internship listings on trusted job-board feeds and returns **complete, checked** details for each one: company, role, location, stipend, duration, eligibility, last date to apply and the apply link.

A record is only shown when every required field is present and every value is backed by a quote that really exists on the source page.

## How it works

```
1 Sources ──▶ 2 Fetch ──▶ 3 Extract ──▶ 4 Validate ──▶ 5 Store + show
official      sandboxed   LLM + schema   plain code      SQLite + read-only API
feeds
  │              │             │              │                │
allowlist     no private    page = data    evidence check   escaped output
only          IPs / SSRF    (no tools)
```

The language model is used in **step 3 only**. Every other step is ordinary, deterministic Python.

### Three promises

1. **Complete** – every required field is present, or explicitly marked `not_disclosed`. Incomplete records are held back.
2. **Grounded** – each value comes with an exact quote, and code checks that the quote is on the page. This is the main guard against made-up details.
3. **Safe** – web pages are treated as hostile data. The model that reads them has no tools, no secrets and no way to send anything anywhere.

## Project layout

| File | Purpose |
|------|---------|
| `schema.py` | The record format (Pydantic) – what "full details" means |
| `sources.py` | Reads internship postings from official Greenhouse / Lever feeds |
| `fetcher.py` | Safe download (SSRF guard, size/time caps) and HTML cleaning |
| `prompts.py` | The extraction prompt |
| `extractor.py` | The only file that calls a model (structured output) |
| `validator.py` | Plain-code checks: quotes, link domain, dates, stipend, scam words |
| `store.py` | SQLite storage, dedupe, change detection, expiry, search |
| `pipeline.py` | Main loop: fetch → extract → validate → store |
| `app.py` | Read-only FastAPI endpoint |
| `make_sft.py` | Turns labelled pages into fine-tuning JSONL (split by company) |
| `train_lora.py` | Optional LoRA fine-tune of a small open model (GPU needed) |
| `scam_clf.py` | TF-IDF + logistic regression scam classifier |
| `evals.py` | Field accuracy and grounding-failure metrics against a gold set |

## Quick start

Requires **Python 3.11+** and an Anthropic API key.

```bash
git clone <your-repo-url>
cd internship_agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Configure secrets (never commit the real `.env`):

```bash
cp .env.example .env
# edit .env and fill in ANTHROPIC_API_KEY and AGENT_CONTACT
set -a; source .env; set +a
```

Check the schema:

```bash
python -c "from schema import Internship; print(Internship.model_json_schema()['required'])"
```

Run the pipeline (collects, extracts, validates and stores records in `internships.db`):

```bash
python pipeline.py
```

Start the read-only API:

```bash
uvicorn app:app --reload
curl "http://127.0.0.1:8000/internships?q=software&limit=20"
```

The API only ever returns `ok` records. Both the pipeline and the API use the database at `DB_PATH` (default `internships.db`).

```bash
# optional: keep the database in data/ (git-ignored), handy for Docker
export DB_PATH=data/internships.db && mkdir -p data
```

### Choosing companies

Edit `COMPANIES` in `sources.py`. The token is the slug in the company's careers URL:

- Greenhouse: `boards.greenhouse.io/<token>`
- Lever: `jobs.lever.co/<site>` (case-sensitive). For an EU Lever account add `"region": "eu"` to the entry so `api.eu.lever.co` is used.

Only add sources whose terms of service allow automated access.

## Record statuses

| Status | Meaning |
|--------|---------|
| `ok` | Complete and checked – shown to users |
| `incomplete` | Missing details – hidden, re-extracted on every run |
| `needs_review` | Scam signals found – hidden until a person approves it |
| `rejected` | Failed a hard check (invented quote, bad link, passed deadline) – never shown |
| `expired` | Deadline passed – hidden |

## Running on a schedule

Example crontab entry (every 6 hours):

```
0 */6 * * *  cd /app && .venv/bin/python pipeline.py >> pipeline.log 2>&1
```

If you use GitHub Actions instead, store the key in **repository secrets**, never in the workflow file.

## Optional: training your own model

Not needed for version 1. Only fine-tune when your evaluation numbers justify it.

```bash
pip install -r requirements-train.txt
```

1. Build a hand-reviewed labelled set and run `make_sft.build(...)` to create `sft_train/val/test.jsonl`.
2. Set `BASE` in `train_lora.py` to a 3B–8B instruct model whose licence fits your use, then run it on a GPU.
3. Compare against the hosted baseline with `evals.py` before switching. Keep the validator in front either way.

## Evaluation

Build a gold set of at least 50 hand-labelled pages and measure with `evals.field_accuracy` and `evals.grounding_failure_rate`. Suggested starting targets:

| Measure | Target |
|---------|--------|
| company, role_title, apply_url | ≥ 95% |
| stipend, last_date | ≥ 90% |
| Grounding failure rate | ≤ 2% |
| False accept rate on red-team pages | 0 |

## Security

This project is designed so that a successful attack does little damage:

- **No secrets in code.** The API key is read from the `ANTHROPIC_API_KEY` environment variable. `.env` is git-ignored; only `.env.example` (placeholders) is committed.
- **Prompt injection.** Page text is wrapped as untrusted data, hidden HTML is stripped, the model has no tools, output is schema-limited, and every quote is verified in code.
- **SSRF.** HTTPS only, host allowlist, public-IP check, redirects re-checked, size and time caps.
- **Phishing / scams.** Apply links must match the source domain or a known job-board host; scam keywords route records to human review.
- **SQL injection.** All queries are parameterised.
- **XSS.** Treat all stored text as untrusted; escape it in any UI (use `textContent`, not `innerHTML`).
- **Least privilege in deployment.** Run two containers: a collector that has the API key and no inbound traffic, and a web container that has **no** API key and opens the database read-only.

```bash
# the collector writes data/internships.db (export DB_PATH=data/internships.db before running pipeline.py)
docker build -t internship-web .
docker run --read-only --cap-drop ALL -p 8000:8000 \
  -v "$PWD/data:/data:ro" internship-web
```

Before exposing the API publicly, add authentication and rate limiting.

### Security checklist before pushing

- [ ] `git status` shows no `.env`, `*.db`, `*.log` or `*.jsonl` files staged
- [ ] No API keys, tokens or personal emails in any committed file
- [ ] Set a monthly spend limit on your API key; use separate dev and prod keys
- [ ] If a key is ever exposed, **rotate it immediately**
- [ ] Pin dependencies and run `pip-audit`

### Known limits

- DNS rebinding could slip past the IP check; in production also restrict the collector's egress with a firewall.
- Hidden-text removal catches common tricks only (not text hidden via CSS classes).
- The apply-domain check is coarse; use `tldextract` and match board tokens for stronger checks.
- No filter stops every prompt injection – the protection comes from the layers together.

## Responsible use

Use only official feeds or sources whose terms allow automated access, respect `robots.txt` and rate limits, and stop on HTTP 429. Do not scrape job sites that forbid it.

## License

Add a license of your choice (e.g. MIT) before publishing.
