"""fetcher.py - safe download + HTML cleaning. Treat every page as hostile."""
import ipaddress
import os
import re
import socket
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Comment

MAX_BYTES = 2_000_000  # refuse bigger responses
MAX_CHARS = 20_000  # cap text sent to the model
# Set AGENT_CONTACT in your environment (see .env.example) so site owners can
# reach you. Kept out of the code so no personal address is committed.
UA = f"InternshipAgent/1.0 (contact: {os.getenv('AGENT_CONTACT', 'you@example.com')})"
HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|opacity\s*:\s*0", re.I
)


def assert_safe_url(url: str, allowed_hosts: set[str]) -> None:
    """Block non-https, non-allowlisted hosts and any non-public IP (SSRF guard)."""
    p = urlparse(url)
    host = p.hostname or ""
    if p.scheme != "https":
        raise ValueError("only https is allowed")
    if not any(host == h or host.endswith("." + h) for h in allowed_hosts):
        raise ValueError(f"host not allowlisted: {host}")
    for info in socket.getaddrinfo(host, p.port or 443, proto=socket.IPPROTO_TCP):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("host resolves to a non-public address")


def safe_get(url: str, allowed_hosts: set[str], timeout: int = 10,
             max_bytes: int = MAX_BYTES) -> tuple[str, str]:
    """GET with timeout, size cap and re-checked redirects. Returns (final_url, text)."""
    for _ in range(4):
        assert_safe_url(url, allowed_hosts)
        r = requests.get(url, timeout=timeout, stream=True, allow_redirects=False,
                         headers={"User-Agent": UA})
        if r.is_redirect:
            url = urljoin(url, r.headers["Location"])
            continue
        r.raise_for_status()
        body = b""
        for chunk in r.iter_content(65536):
            body += chunk
            if len(body) > max_bytes:
                raise ValueError("response too large")
        return url, body.decode(r.encoding or "utf-8", errors="replace")
    raise ValueError("too many redirects")


def html_to_text(html: str) -> str:
    """Drop scripts, comments and hidden elements, then return plain text."""
    soup = BeautifulSoup(html, "html.parser")
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for tag in soup.find_all(["script", "style", "noscript", "template", "iframe"]):
        tag.decompose()
    for tag in soup.find_all(True):
        if tag.decomposed:
            continue
        hidden = (
            tag.has_attr("hidden")
            or tag.get("aria-hidden") == "true"
            or HIDDEN_STYLE.search(tag.get("style", "") or "")
        )
        if hidden:
            tag.decompose()
    text = soup.get_text("\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:MAX_CHARS]
