"""extractor.py - LLM turns page text into a typed Internship record."""
from datetime import date

import anthropic

from prompts import SYSTEM, user_message
from schema import Internship

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
MODEL = "claude-haiku-5-5"  # cheap and fast; escalate hard pages to claude-sonnet-5-5


def extract(page_text: str, source_url: str, model: str = MODEL) -> Internship:
    resp = client.messages.parse(
        model=model,
        max_tokens=4000,  # room for the evidence quotes, so output is not cut off
        system=SYSTEM.format(today=date.today().isoformat()),
        messages=[{"role": "user", "content": user_message(page_text, source_url)}],
        output_format=Internship,  # SDK sends it as output_config.format
    )
    if resp.parsed_output is None:  # refusal, or cut off by max_tokens
        raise ValueError(f"no structured output (stop_reason={resp.stop_reason})")
    return resp.parsed_output
