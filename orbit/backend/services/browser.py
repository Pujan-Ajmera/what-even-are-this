"""Optional Playwright browser tool.

Degrades gracefully: if Playwright (or its Chromium browser) is not installed,
:func:`browser_available` returns False and the agent is told exactly how to
enable it. The browser is kept alive between calls for speed.
"""

from __future__ import annotations

import asyncio
import base64
from typing import Any

from ..config import get_config

_playwright = None
_browser = None
_lock = asyncio.Lock()
_launch_error: str = ""


def _import_playwright():
    try:
        from playwright.async_api import async_playwright  # type: ignore

        return async_playwright
    except Exception:
        return None


def browser_available() -> bool:
    return _import_playwright() is not None


def browser_status() -> dict[str, Any]:
    if not browser_available():
        return {
            "available": False,
            "reason": "playwright is not installed. Run:  pip install playwright  &&  playwright install chromium",
        }
    if _launch_error:
        return {"available": False, "reason": _launch_error}
    return {"available": True, "reason": ""}


async def _get_browser():
    global _playwright, _browser, _launch_error
    if _browser is not None and _browser.is_connected():
        return _browser
    async with _lock:
        if _browser is not None and _browser.is_connected():
            return _browser
        api = _import_playwright()
        if api is None:
            raise RuntimeError("playwright is not installed")
        if _playwright is None:
            _playwright = await api().start()
        try:
            _browser = await _playwright.chromium.launch(headless=True)
            _launch_error = ""
        except Exception as exc:  # noqa: BLE001
            _launch_error = (
                "Chromium is not installed for Playwright. Run:  playwright install chromium "
                f"({exc})"
            )
            raise RuntimeError(_launch_error) from exc
    return _browser


def _normalise_url(url: str) -> str:
    if not url:
        return ""
    if url.startswith("localhost") or url.startswith("127.0.0.1"):
        return "http://" + url
    if not url.startswith(("http://", "https://", "file://", "about:")):
        return "https://" + url
    return url


async def browser_task(url: str, action: str = "text", max_chars: int = 8000) -> dict[str, Any]:
    """Drive headless Chromium.

    ``action`` is one of ``text``, ``screenshot``, ``both`` (default: text).
    Returns page title, visible text, and an optional base64 PNG screenshot.
    """
    if not browser_available():
        raise RuntimeError(
            "The browser tool is not available. Install it with:\n"
            "  pip install playwright\n  playwright install chromium"
        )
    action = (action or "text").lower().strip()
    if action not in ("text", "screenshot", "both", "html"):
        raise ValueError(f"Unknown browser action {action!r}; use text, screenshot, both or html")

    browser = await _get_browser()
    cfg = get_config()
    context = await browser.new_context(
        viewport={"width": 1280, "height": 800}, user_agent=None
    )
    page = await context.new_page()
    result: dict[str, Any] = {"url": url, "action": action}
    try:
        await page.goto(_normalise_url(url), wait_until="domcontentloaded", timeout=30000)
        try:
            await page.wait_for_load_state("networkidle", timeout=4000)
        except Exception:
            pass
        result["title"] = await page.title()
        result["final_url"] = page.url
        if action in ("text", "both"):
            text = await page.inner_text("body")
            text = text[:max_chars]
            result["text"] = text
            result["truncated"] = len(text) >= max_chars
        if action == "html":
            result["html"] = (await page.content())[:max_chars]
        if action in ("screenshot", "both"):
            shot = await page.screenshot(full_page=False, type="png")
            result["screenshot_base64"] = base64.b64encode(shot).decode("ascii")
            result["screenshot_mime"] = "image/png"
            result["screenshot_width"] = 1280
            result["screenshot_height"] = 800
        if cfg.yaml.agent.default_mode == "fast":  # pragma: no cover - never true by default
            result["mode"] = "fast"
    finally:
        await context.close()
    return result


async def shutdown() -> None:
    global _playwright, _browser
    try:
        if _browser is not None:
            await _browser.close()
    except Exception:
        pass
    try:
        if _playwright is not None:
            await _playwright.stop()
    except Exception:
        pass
    _browser = None
    _playwright = None
