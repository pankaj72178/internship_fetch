"""make_sft.py - turn labelled pages into chat-format JSONL for fine-tuning."""
import json
import random
from datetime import date

from prompts import SYSTEM, user_message


def to_example(page_text: str, source_url: str, gold: dict, day: str) -> dict:
    return {"messages": [
        {"role": "system", "content": SYSTEM.format(today=day)},
        {"role": "user", "content": user_message(page_text, source_url)},
        {"role": "assistant", "content": json.dumps(gold, ensure_ascii=False)},
    ]}


def build(labelled: list[dict], out_prefix: str = "sft", seed: int = 7) -> None:
    """labelled = [{'page_text':..., 'source_url':..., 'gold': {...}}, ...]
    Splits BY COMPANY so the test set holds companies the model never saw."""
    companies = sorted({r["gold"]["company"] for r in labelled})
    random.Random(seed).shuffle(companies)
    n = len(companies)
    cut_val, cut_test = int(n * 0.8), int(n * 0.9)
    bucket = {c: ("train" if i < cut_val else "val" if i < cut_test else "test")
              for i, c in enumerate(companies)}
    day = date.today().isoformat()
    files = {k: open(f"{out_prefix}_{k}.jsonl", "w", encoding="utf-8")
             for k in ("train", "val", "test")}
    for r in labelled:
        ex = to_example(r["page_text"], r["source_url"], r["gold"], day)
        files[bucket[r["gold"]["company"]]].write(json.dumps(ex, ensure_ascii=False) + "\n")
    for fh in files.values():
        fh.close()
