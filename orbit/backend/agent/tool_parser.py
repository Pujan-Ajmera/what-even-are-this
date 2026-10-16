"""Forgiving parser for tool calls emitted as text.

Small models without native tool calling are asked to reply with a fenced
``json`` block. In practice they emit all sorts of near-JSON: prose around it,
single quotes, trailing commas, Python literals, nested fences, several blocks.
This module extracts the first *valid* tool call object from that mess.
"""

from __future__ import annotations

import ast
import json
import re
from typing import Any

__all__ = ["parse_tool_calls", "extract_json_objects", "loose_json_loads", "strip_tool_calls", "looks_like_tool_call"]

_FENCE_RE = re.compile(r"```(?:json|JSON|jsonc|tool|tool_call)?\s*(.*?)```", re.DOTALL)
_NAME_KEYS = ("tool", "name", "tool_name", "function", "action")
_ARGS_KEYS = ("args", "arguments", "parameters", "input", "params", "args_json")


def loose_json_loads(text: str) -> Any:
    """Best-effort JSON parse: repairs the usual small-model mistakes."""
    if text is None:
        return None
    raw = text.strip()
    if not raw:
        return None

    # 1. Straight attempt.
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        pass

    candidate = raw
    # 2. Repair passes.
    #    - trailing commas
    candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
    #    - Python literals
    candidate = re.sub(r"\bTrue\b", "true", candidate)
    candidate = re.sub(r"\bFalse\b", "false", candidate)
    candidate = re.sub(r"\bNone\b", "null", candidate)
    candidate = re.sub(r"\bNaN\b", "null", candidate)
    #    - smart quotes
    candidate = candidate.replace("\u201c", '"').replace("\u201d", '"')
    candidate = candidate.replace("\u2018", "'").replace("\u2019", "'")
    #    - unquoted keys
    candidate = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*:)", r'\1"\2"\3', candidate)
    #    - escaped single quote inside single-quoted strings is a mess; leave it
    try:
        return json.loads(candidate)
    except (json.JSONDecodeError, ValueError):
        pass

    # 3. Single-quoted JSON: convert only when there are no double quotes to break.
    if '"' not in candidate and "'" in candidate:
        try:
            return json.loads(candidate.replace("'", '"'))
        except (json.JSONDecodeError, ValueError):
            pass

    # 4. Python dict literal (handles trailing commas, single quotes, True/False).
    try:
        value = ast.literal_eval(raw)
        if isinstance(value, (dict, list)):
            return value
    except (ValueError, SyntaxError):
        pass
    try:
        value = ast.literal_eval(candidate)
        if isinstance(value, (dict, list)):
            return value
    except (ValueError, SyntaxError):
        pass

    # 5. Last resort: shave trailing junk from the right until it parses.
    for end in range(len(candidate), max(len(candidate) - 200, 1), -1):
        chunk = candidate[:end]
        try:
            return json.loads(chunk)
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def _iter_balanced_objects(text: str):
    """Yield top-level ``{...}`` substrings, respecting strings and escapes."""
    stack: list[int] = []
    in_string = False
    quote = ""
    escape = False
    for idx, ch in enumerate(text):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == quote:
                in_string = False
            continue
        if ch in ("'", '"'):
            in_string = True
            quote = ch
        elif ch == "{":
            stack.append(idx)
        elif ch == "}":
            if stack:
                start = stack.pop()
                if not stack:
                    yield text[start : idx + 1]


def extract_json_objects(text: str) -> list[str]:
    """Return every plausibly-JSON object found in the text, fenced ones first."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()

    def add(blob: str) -> None:
        blob = blob.strip()
        if blob and blob not in seen and "{" in blob:
            seen.add(blob)
            found.append(blob)

    # Fenced blocks first: they are the instructed format.
    for match in _FENCE_RE.finditer(text):
        add(match.group(1))
    # Then anything brace-balanced in the raw text.
    for blob in _iter_balanced_objects(text):
        add(blob)
    return found


def _normalise_call(obj: Any) -> dict[str, Any] | None:
    """Turn a loose object into ``{"name": str, "arguments": dict}``."""
    if not isinstance(obj, dict):
        return None

    # OpenAI/Ollama style nesting: {"function": {"name": ..., "arguments": {...}}}
    fn = obj.get("function")
    if isinstance(fn, dict) and fn.get("name"):
        obj = {"tool": fn.get("name"), "args": fn.get("arguments", {})}

    name = None
    for key in _NAME_KEYS:
        value = obj.get(key)
        if isinstance(value, str) and value.strip():
            name = value.strip()
            break
    if not name:
        return None
    if name.startswith("functions."):
        name = name.split(".", 1)[1]

    args: Any = None
    for key in _ARGS_KEYS:
        if key in obj:
            args = obj[key]
            break
    if args is None:
        # Some models inline the arguments, e.g. {"tool":"read_file","path":"a.py"}
        inline = {
            k: v
            for k, v in obj.items()
            if k not in _NAME_KEYS and k not in _ARGS_KEYS and not k.startswith("__")
        }
        args = inline
    if isinstance(args, str):
        parsed = loose_json_loads(args)
        args = parsed if isinstance(parsed, dict) else {"__raw__": args}
    if not isinstance(args, dict):
        args = {}
    args = {k: v for k, v in args.items() if not k.startswith("__")}
    return {"name": name, "arguments": args}


def looks_like_tool_call(text: str) -> bool:
    if not text:
        return False
    if "```" in text and any(f'"{key}"' in text or f"{key}" in text for key in _NAME_KEYS):
        return True
    return any(f'"{key}"' in text for key in _NAME_KEYS) and "{" in text


def parse_tool_calls(text: str, known_tools: set[str] | None = None) -> list[dict[str, Any]]:
    """Extract tool calls from ``text``. Returns ``[{"name", "arguments"}, ...]``."""
    calls: list[dict[str, Any]] = []
    seen: set[str] = set()
    for blob in extract_json_objects(text):
        obj = loose_json_loads(blob)
        if obj is None:
            continue
        candidates = obj if isinstance(obj, list) else [obj]
        for candidate in candidates:
            call = _normalise_call(candidate)
            if call is None:
                continue
            if known_tools is not None and call["name"] not in known_tools:
                # Tolerate a trailing/leading whitespace or a typo'd prefix match.
                match = next((t for t in known_tools if t.lower() == call["name"].lower()), None)
                if match is None:
                    continue
                call["name"] = match
            key = json.dumps({"n": call["name"], "a": call["arguments"]}, sort_keys=True, default=str)
            if key in seen:
                continue
            seen.add(key)
            calls.append(call)
            if len(calls) >= 3:  # at most 3 per step, keeps small models on track
                return calls
    return calls


def strip_tool_calls(text: str) -> str:
    """Remove fenced tool blocks (and any raw tool JSON) from displayable prose."""
    if not text:
        return ""
    cleaned = _FENCE_RE.sub("", text)
    for blob in extract_json_objects(cleaned):
        obj = loose_json_loads(blob)
        if isinstance(obj, dict) and any(k in obj for k in _NAME_KEYS):
            cleaned = cleaned.replace(blob, "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()
