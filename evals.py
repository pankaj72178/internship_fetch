"""evals.py - measure the agent against a hand-labelled gold set."""
import json
import re

FIELDS = ["company", "role_title", "location", "work_mode", "duration",
          "last_date", "deadline_type", "apply_url"]


def norm(x) -> str:
    return re.sub(r"\s+", " ", str(x if x is not None else "")).strip().lower()


def field_accuracy(preds: list[dict], golds: list[dict]) -> dict:
    """Exact-match accuracy per field, plus stipend (status+amounts+currency+period)."""
    hits = {f: 0 for f in FIELDS + ["stipend"]}
    for p, g in zip(preds, golds):
        for f in FIELDS:
            hits[f] += norm(p.get(f)) == norm(g.get(f))
        sk = ("status", "amount_min", "amount_max", "currency", "period")
        hits["stipend"] += all(norm(p["stipend"].get(k)) == norm(g["stipend"].get(k)) for k in sk)
    n = max(len(golds), 1)
    return {f: round(v / n, 3) for f, v in hits.items()}


def grounding_failure_rate(preds: list[dict], pages: list[str]) -> float:
    """Share of records with at least one quote that is not in the page (hallucination proxy)."""
    bad = 0
    for p, page in zip(preds, pages):
        if any(norm(e["quote"]) not in norm(page) for e in p.get("evidence", [])):
            bad += 1
    return round(bad / max(len(preds), 1), 3)


def load_jsonl(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
