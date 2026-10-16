"""Web tools: web_search (DuckDuckGo), fetch_url (readability extraction) and
browser_task (optional Playwright/Chromium).
"""

from __future__ import annotations

from typing import Any

from ..services import browser as browser_svc
from ..services import web as web_svc
from ..services.events import EventType
from .registry import ToolContext, ToolSpec, registry

MAX_TOOL_TEXT = 12000


async def web_search(ctx: ToolContext, query: str, max_results: int = 5) -> dict[str, Any]:
    if not web_svc.search_available():
        return {
            "ok": False,
            "error": "Web search is unavailable: the 'ddgs' package is not installed. Run: pip install ddgs",
        }
    try:
        max_results = max(1, min(int(max_results or 5), 10))
    except (TypeError, ValueError):
        max_results = 5
    try:
        results = await web_svc.web_search(query, max_results=max_results)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"Search failed: {type(exc).__name__}: {exc}"}
    lines = [f"{i + 1}. {r['title']}\n   {r['url']}\n   {r['snippet']}" for i, r in enumerate(results)]
    return {
        "ok": True,
        "query": query,
        "count": len(results),
        "results": results,
        "text": "\n\n".join(lines) or "(no results)",
    }


async def fetch_url(ctx: ToolContext, url: str, max_chars: int = MAX_TOOL_TEXT) -> dict[str, Any]:
    try:
        max_chars = max(500, min(int(max_chars or MAX_TOOL_TEXT), 40000))
    except (TypeError, ValueError):
        max_chars = MAX_TOOL_TEXT
    try:
        result = await web_svc.fetch_url(url, max_chars=max_chars)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"Could not fetch {url}: {type(exc).__name__}: {exc}"}
    return {
        "ok": True,
        "url": result["url"],
        "status": result["status"],
        "method": result["method"],
        "truncated": result["truncated"],
        "text": result["text"],
    }


async def browser_task(ctx: ToolContext, url: str, action: str = "text") -> dict[str, Any]:
    status = browser_svc.browser_status()
    if not status["available"]:
        return {
            "ok": False,
            "error": (
                "The browser tool is not available. "
                + status["reason"]
                + "  You can still use fetch_url for static pages."
            ),
        }
    try:
        result = await browser_svc.browser_task(url, action=action, max_chars=MAX_TOOL_TEXT)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"Browser task failed: {type(exc).__name__}: {exc}"}
    payload: dict[str, Any] = {
        "ok": True,
        "url": result.get("final_url") or url,
        "title": result.get("title", ""),
        "action": result.get("action"),
        "text": result.get("text", ""),
    }
    if result.get("screenshot_base64"):
        payload["screenshot"] = result["screenshot_base64"]
        payload["screenshot_mime"] = result.get("screenshot_mime", "image/png")
        ctx.emit_event(
            EventType.TOOL_RESULT,
            tool="browser_screenshot",
            image=f"data:{result.get('screenshot_mime', 'image/png')};base64,{result['screenshot_base64']}",
            caption=result.get("title") or url,
        )
    return payload


def register() -> None:
    registry.register(
        ToolSpec(
            name="web_search",
            description="Search the web (DuckDuckGo, no API key). Returns titles, URLs and snippets.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query."},
                    "max_results": {"type": "integer", "description": "How many results (1-10, default 5)."},
                },
                "required": ["query"],
            },
            handler=web_search,
        )
    )
    registry.register(
        ToolSpec(
            name="fetch_url",
            description="Download a web page and return clean readable text (docs, error messages, changelogs).",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Absolute http(s) URL."},
                    "max_chars": {"type": "integer", "description": "Maximum characters to return (default 12000)."},
                },
                "required": ["url"],
            },
            handler=fetch_url,
        )
    )
    registry.register(
        ToolSpec(
            name="browser_task",
            description=(
                "Drive headless Chromium: open a page, read its rendered text and/or take a screenshot "
                "(shown to the user). Requires the optional playwright install; degrades gracefully."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Page to open, e.g. http://localhost:3000"},
                    "action": {
                        "type": "string",
                        "enum": ["text", "screenshot", "both", "html"],
                        "description": "What to do on the page (default 'text').",
                    },
                },
                "required": ["url"],
            },
            handler=browser_task,
        )
    )


register()
