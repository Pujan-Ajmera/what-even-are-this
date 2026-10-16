"""System prompts and few-shot examples.

The prompt is deliberately short and strict: the default model is a 4B class
model with a small context window, so every token has to earn its place.
"""

from __future__ import annotations

import os
from typing import Any

BASE_RULES = """You are Orbit, an autonomous coding agent. You work ONLY inside this workspace:
  {workspace}
{platform}

HOW TO WORK
1. Explore first: list_dir, read_file, search_files, find_files.
2. Then act in small steps, one tool call at a time.
3. To change an existing file use edit_file with a unique old_text. Use write_file only for new files
   or full rewrites you have read first.
4. After changing code, VERIFY it: run_command (tests, build, or run the program) and read the output.
5. Paths are always relative to the workspace root (e.g. "src/app.py"). Never use absolute paths or "..".
6. Never run destructive or system-wide commands. Never touch files outside the workspace.
7. If you are truly blocked by a choice you cannot make, call ask_user. Otherwise decide and continue.
8. Reply with short plain text. No emojis. No filler. Do not paste whole files back to the user.
9. When the goal is complete, stop calling tools and write a brief summary: what changed, how to verify.
"""

FALLBACK_PROTOCOL = """
TOOL CALL FORMAT (this model has no native tool API)
To call a tool, reply with ONE fenced json block and nothing else:

```json
{{"tool": "read_file", "args": {{"path": "main.py"}}}}
```

After the tool result is returned to you, continue. Call at most one tool per reply.
Use the exact tool names and argument names from the tool list above.
"""

NATIVE_PROTOCOL = """
TOOLS
Use the tool-calling interface. Call one tool per step, wait for the result, then continue.
"""

WORKFLOW_EXAMPLE = """
WORKED EXAMPLE
Goal: "create hello.py that prints hi and run it"
Step 1: list_dir {"path": "."}                      -> see the workspace is empty
Step 2: write_file {"path": "hello.py", "content": "print('hi')\\n"}
Step 3: run_command {"command": "python hello.py"}  -> stdout "hi", exit code 0
Step 4: no more tools. Reply: "Created hello.py and ran it; it printed hi."
"""

PLAN_ADDENDUM = """
PLAN MODE - produce a plan, do not execute it yet
- Do NOT modify source files in this phase. Only use read-only tools plus
  update_plan (task list) and write_artifact (name: "implementation_plan").
- The plan must list: the files you will change, the approach, and the risks.
- Keep every task short and concrete so it can be marked off individually.
- When the plan is ready, stop calling tools and reply with a 2-3 line summary.
  The user will then approve or comment on it.
"""

EXECUTE_ADDENDUM = """
The user has APPROVED the plan. Execute it now, step by step.
- Mark each task in_progress with mark_task before you start it.
- Mark it done with mark_task as soon as it is verified.
- When everything is done, write_artifact name "walkthrough" with: what changed,
  how to run/verify, and any known limitation. Then reply with the summary.
"""

FAST_ADDENDUM = """
FAST MODE - skip planning artifacts. Act directly and verify, then summarise briefly.
"""

PLAN_PHASE_BLOCKED = (
    "Plan mode is active: source files cannot be modified yet. "
    "Finish the plan with update_plan and write_artifact('implementation_plan'), then stop."
)


def platform_note() -> str:
    if os.name == "nt":
        return "  Platform: Windows. run_command uses cmd.exe-compatible syntax (use && and %VAR%, not POSIX)."
    return "  Platform: POSIX. run_command uses sh syntax (use && and $VAR)."


def build_system_prompt(
    workspace: str,
    *,
    native_tools: bool,
    mode: str = "normal",
    phase: str = "execute",
    tool_legend: str = "",
    rules_text: str = "",
    memory_text: str = "",
    workspace_summary: str = "",
    settings_extra: str = "",
) -> str:
    parts = [BASE_RULES.format(workspace=workspace, platform=platform_note().strip())]

    if tool_legend:
        parts.append(tool_legend)
    parts.append(NATIVE_PROTOCOL if native_tools else FALLBACK_PROTOCOL.format())
    parts.append(WORKFLOW_EXAMPLE)

    if mode == "fast":
        parts.append(FAST_ADDENDUM)
    elif mode == "plan":
        if phase == "plan":
            parts.append(PLAN_ADDENDUM)
        else:
            parts.append(EXECUTE_ADDENDUM)

    if workspace_summary:
        parts.append("WORKSPACE SNAPSHOT\n" + workspace_summary)

    if rules_text:
        parts.append("PROJECT RULES (from the workspace, follow them strictly)\n" + rules_text.strip()[:4000])

    if memory_text:
        parts.append("MEMORY (notes saved in earlier sessions)\n" + memory_text.strip()[:2000])

    if settings_extra:
        parts.append("ADDITIONAL INSTRUCTIONS\n" + settings_extra.strip()[:2000])

    return "\n\n".join(p.strip() for p in parts if p.strip())


def tool_legend(tool_names: list[str], schemas: list[dict[str, Any]]) -> str:
    """Compact one-line-per-tool legend used by the fallback protocol."""
    lines = ["TOOLS"]
    by_name = {s["function"]["name"]: s["function"] for s in schemas}
    for name in tool_names:
        fn = by_name.get(name)
        if not fn:
            continue
        props = (fn.get("parameters") or {}).get("properties", {}) or {}
        required = set((fn.get("parameters") or {}).get("required", []) or [])
        args = ", ".join(
            f"{key}{'' if key in required else '?'}" for key in props
        )
        lines.append(f"- {name}({args}): {fn.get('description', '').strip()}")
    return "\n".join(lines)


def summarize_prompt(model: str) -> str:
    return (
        "Summarise the conversation above into a compact progress note. Keep it under 200 words. "
        "Include: the goal, what has been done, files changed, commands run and their outcome, "
        "and what remains. Write it as plain text, no markdown headings."
    )
