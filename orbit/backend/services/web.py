"""Free web access: DuckDuckGo search and readability-style page fetching.

No API keys, no accounts. Uses the ``ddgs`` (formerly ``duckduckgo-search``)
package, ``trafilatura`` when available, and falls back to BeautifulSoup.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 Orbit/1.0"
)


def _load_ddgs():
    try:
        from ddgs import DDGS  # type: ignore

        return DDGS, "ddgs"
    except Exception:
        pass
    try:
        from duckduckgo_search import DDGS  # type: ignore

        return DDGS, "duckduckgo_search"
    except Exception:
        return None, ""


_WS_RE = re.compile(r"[ \t\r\f\v]+")
_NL_RE = re.compile(r"\n{3,}")


def _clean(text: str) -> str:
    text = _WS_RE.sub(" ", text)
    text = _NL_RE.sub("\n\n", text)
    return text.strip()


def _search_sync(query: str, max_results: int, region: str) -> list[dict[str, Any]]:
    DDGS, _ = _load_ddgs()
    if DDGS is None:
        raise RuntimeError(
            "Web search needs the 'ddgs' package. Install it with:  pip install ddgs"
        )
    results: list[dict[str, Any]] = []
    with DDGS() as ddgs:
        try:
            raw = ddgs.text(query, region=region, max_results=max_results)
        except TypeError:
            raw = ddgs.text(keywords=query, max_results=max_results)
        for item in raw or []:
            results.append(
                {
                    "title": item.get("title", ""),
                    "url": item.get("href") or item.get("url") or "",
                    "snippet": item.get("body") or item.get("snippet") or "",
                }
            )
            if len(results) >= max_results:
                break
    return results


async def web_search(query: str, max_results: int = 5, region: str = "wt-wt") -> list[dict[str, Any]]:
    return await asyncio.to_thread(_search_sync, query, max_results, region)


def _extract_readable(html: str, url: str, max_chars: int) -> tuple[str, str]:
    """Return ``(text, method)``."""
    # 1. trafilatura gives the best readability extraction when installed.
    try:
        import trafilatura  # type: ignore

        extracted = trafilatura.extract(
            html,
            url=url,
            include_comments=False,
            include_tables=True,
            favor_recall=True,
        )
        if extracted and len(extracted.strip()) > 80:
            return _clean(extracted)[:max_chars], "trafilatura"
    except Exception:
        pass
    # 2. BeautifulSoup fallback: drop chrome, keep paragraphs/headings/lists.
    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "form", "svg", "aside"]):
            tag.decompose()
        text = soup.get_text("\n")
        text = _clean(text)
        if text:
            return text[:max_chars], "beautifulsoup"
    except Exception:
        pass
    # 3. Regex strip.
    stripped = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    stripped = re.sub(r"(?s)<[^>]+>", " ", stripped)
    return _clean(stripped)[:max_chars], "regex"


async def fetch_url(url: str, max_chars: int = 12000, timeout: float = 25.0) -> dict[str, Any]:
    """Fetch a URL and return clean readable text."""
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(connect=8.0, read=timeout, write=15.0, pool=5.0),
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
    ) as client:
        resp = await client.get(url)
        status = resp.status_code
        content_type = resp.headers.get("content-type", "")
        if "text" not in content_type and "html" not in content_type and "json" not in content_type:
            return {
                "url": str(resp.url),
                "status": status,
                "content_type": content_type,
                "text": f"[non-text content: {content_type}, {len(resp.content)} bytes]",
                "truncated": False,
                "method": "raw",
            }
        body = resp.text
    text, method = _extract_readable(body, str(url), max_chars)
    return {
        "url": url,
        "status": status,
        "content_type": content_type,
        "text": text,
        "truncated": len(body) > max_chars,
        "method": method,
    }


def search_available() -> bool:
    DDGS, _ = _load_ddgs()
    return DDGS is not None
