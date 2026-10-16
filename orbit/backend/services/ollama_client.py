"""Thin async client for the local Ollama HTTP API (no SDK dependency).

Only the endpoints Orbit needs:
  GET  /api/tags     -> installed models
  GET  /api/version  -> liveness
  POST /api/chat     -> streaming chat + tool calling
  POST /api/show     -> model metadata / context length (best effort)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, AsyncIterator, Callable

import httpx

from ..config import get_config


class OllamaError(RuntimeError):
    """Any error talking to Ollama."""


class ModelNotFound(OllamaError):
    pass


class ToolsUnsupported(OllamaError):
    """The model rejects the ``tools`` parameter (400 'does not support tools')."""


@dataclass
class ChatChunk:
    kind: str  # "content" | "thinking" | "tool_calls" | "done"
    text: str = ""
    tool_calls: list[dict[str, Any]] | None = None
    stats: dict[str, Any] | None = None


class OllamaClient:
    def __init__(self, host: str | None = None, timeout: float | None = None) -> None:
        cfg = get_config()
        self.host = (host or cfg.ollama_host).rstrip("/")
        self._timeout = timeout if timeout is not None else cfg.settings.request_timeout
        self._client: httpx.AsyncClient | None = None

    # -- lifecycle ----------------------------------------------------------
    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.host,
                timeout=httpx.Timeout(connect=5.0, read=self._timeout, write=60.0, pool=5.0),
                headers={"Content-Type": "application/json"},
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    # -- discovery ----------------------------------------------------------
    async def is_online(self) -> bool:
        try:
            resp = await self._get_client().get("/api/version", timeout=3.0)
            return resp.status_code == 200
        except Exception:
            return False

    async def version(self) -> str:
        try:
            resp = await self._get_client().get("/api/version", timeout=3.0)
            resp.raise_for_status()
            return str(resp.json().get("version", ""))
        except Exception:
            return ""

    async def list_models(self) -> list[dict[str, Any]]:
        try:
            resp = await self._get_client().get("/api/tags")
            resp.raise_for_status()
        except httpx.ConnectError as exc:
            raise OllamaError(
                "Cannot reach Ollama at "
                f"{self.host}. Is it running? Start it with `ollama serve`."
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc
        data = resp.json()
        models = []
        for entry in data.get("models", []):
            details = entry.get("details") or {}
            models.append(
                {
                    "name": entry.get("name") or entry.get("model") or "",
                    "size": entry.get("size"),
                    "modified_at": entry.get("modified_at"),
                    "parameter_size": details.get("parameter_size"),
                    "quantization": details.get("quantization_level"),
                    "family": details.get("family"),
                }
            )
        models.sort(key=lambda m: m["name"].lower())
        return models

    async def resolve_default_model(self, preferred: str | None = None) -> tuple[str, str]:
        """Return ``(model, notice)``.

        Tries the preferred/default tag first; if it is not installed it falls
        back to the first model reported by ``/api/tags``.
        """
        cfg = get_config()
        want = (preferred or cfg.default_model or "").strip()
        models = await self.list_models()
        names = [m["name"] for m in models]
        if not names:
            raise OllamaError(
                "Ollama is running but has no models installed. "
                "Run:  ollama pull qwen3.5:4b   (or any small model)"
            )
        if want and want in names:
            return want, ""
        if want:
            fallback = names[0]
            return fallback, (
                f"Model '{want}' is not installed; falling back to '{fallback}'. "
                f"Install it with:  ollama pull {want}"
            )
        return names[0], ""

    async def show(self, model: str) -> dict[str, Any]:
        try:
            resp = await self._get_client().post("/api/show", json={"model": model})
            if resp.status_code == 200:
                return resp.json()
        except Exception:
            pass
        return {}

    async def context_length(self, model: str) -> int | None:
        info = await self.show(model)
        details = (info.get("model_info") or {})
        for key, value in details.items():
            if key.endswith(".context_length") and isinstance(value, int):
                return value
        return None

    # -- chat ---------------------------------------------------------------
    async def chat_stream(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        options: dict[str, Any] | None = None,
        keep_alive: str = "5m",
    ) -> AsyncIterator[ChatChunk]:
        """Yield :class:`ChatChunk` objects from a streaming /api/chat call."""
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": True,
            "keep_alive": keep_alive,
        }
        if tools:
            payload["tools"] = tools
        if options:
            payload["options"] = options

        client = self._get_client()
        try:
            async with client.stream("POST", "/api/chat", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", "replace")
                    low = body.lower()
                    if "does not support tools" in low or "tools" in low and resp.status_code == 400:
                        raise ToolsUnsupported(body.strip() or "model does not support tools")
                    if resp.status_code == 404:
                        raise ModelNotFound(
                            f"Model '{model}' not found in Ollama. Run:  ollama pull {model}"
                        )
                    raise OllamaError(f"Ollama /api/chat failed ({resp.status_code}): {body[:400]}")

                async for line in resp.aiter_lines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if obj.get("error"):
                        raise OllamaError(str(obj["error"]))
                    message = obj.get("message") or {}
                    thinking = message.get("thinking")
                    if thinking:
                        yield ChatChunk(kind="thinking", text=str(thinking))
                    content = message.get("content")
                    if content:
                        yield ChatChunk(kind="content", text=str(content))
                    calls = message.get("tool_calls")
                    if calls:
                        normalized = []
                        for call in calls:
                            fn = call.get("function") or {}
                            args = fn.get("arguments")
                            if isinstance(args, str):
                                try:
                                    args = json.loads(args)
                                except json.JSONDecodeError:
                                    args = {"__raw__": args}
                            normalized.append(
                                {"name": fn.get("name", ""), "arguments": args or {}}
                            )
                        yield ChatChunk(kind="tool_calls", tool_calls=normalized)
                    if obj.get("done"):
                        stats = {
                            "eval_count": obj.get("eval_count"),
                            "eval_duration": obj.get("eval_duration"),
                            "prompt_eval_count": obj.get("prompt_eval_count"),
                            "prompt_eval_duration": obj.get("prompt_eval_duration"),
                            "total_duration": obj.get("total_duration"),
                            "done_reason": obj.get("done_reason"),
                        }
                        yield ChatChunk(kind="done", stats=stats)
        except httpx.ConnectError as exc:
            raise OllamaError(
                f"Cannot reach Ollama at {self.host}. Start it with `ollama serve`."
            ) from exc
        except httpx.ReadTimeout as exc:
            raise OllamaError(
                f"Ollama timed out after {self._timeout:.0f}s. "
                "Try a smaller context (num_ctx) or a smaller model."
            ) from exc

    async def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Non-streaming convenience call (used for context summarisation)."""
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
        if options:
            payload["options"] = options
        try:
            resp = await self._get_client().post("/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json()
        except httpx.ConnectError as exc:
            raise OllamaError(f"Cannot reach Ollama at {self.host}.") from exc
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:300] if exc.response is not None else ""
            raise OllamaError(f"Ollama /api/chat failed: {body}") from exc

    async def generate(self, model: str, prompt: str, *, options: dict[str, Any] | None = None) -> str:
        try:
            resp = await self._get_client().post(
                "/api/generate",
                json={"model": model, "prompt": prompt, "stream": False, "options": options or {}},
            )
            resp.raise_for_status()
            return str(resp.json().get("response", ""))
        except Exception:
            return ""


_client: OllamaClient | None = None


def get_client() -> OllamaClient:
    global _client
    if _client is None:
        _client = OllamaClient()
    return _client


def retarget_client(host: str) -> OllamaClient:
    """Used when config/host changes at runtime."""
    global _client
    _client = OllamaClient(host=host)
    return _client


def tokens_per_second(stats: dict[str, Any] | None) -> float | None:
    if not stats:
        return None
    count = stats.get("eval_count")
    dur = stats.get("eval_duration")
    if not count or not dur:
        return None
    try:
        return round(float(count) / (float(dur) / 1e9), 2)
    except (TypeError, ZeroDivisionError):
        return None
