"""End-to-end smoke test against a REAL Ollama daemon.

This is not a unit test - it drives the actual agent loop in a throwaway
workspace and checks the outcome. The filename does not start with ``test_`` so
pytest ignores it. Run it directly:

    python tests/smoke_e2e.py
    python tests/smoke_e2e.py --model qwen3.5:4b --timeout 600
    python tests/smoke_e2e.py --goal "create a file fizzbuzz.py and run it"

It exits 0 on PASS and 1 on FAIL, printing a short report either way.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import db  # noqa: E402
from backend.agent.manager import manager  # noqa: E402
from backend.services.events import bus  # noqa: E402
from backend.services.ollama_client import OllamaError, get_client  # noqa: E402
from backend.tools import registry  # noqa: E402,F401  (registers tools)

DEFAULT_GOAL = "Create a file named hello.py that prints the word hi when run, then run it to confirm it works."


def make_observer(verbose: bool):
    seen: list[str] = []

    def observer(event: dict) -> None:
        etype = event.get("type")
        data = event.get("data") or {}
        if etype == "tool_call":
            line = f"  -> {data.get('tool')} {str(data.get('args'))[:120]}"
        elif etype == "tool_result":
            line = f"  <- {data.get('tool')} ok={data.get('ok')} ({data.get('duration_ms')} ms)"
        elif etype == "command_output" and data.get("phase") == "chunk":
            line = None
        elif etype == "error":
            line = f"  !! {data.get('message')}"
        elif etype == "info":
            line = f"  i  {data.get('message')}"
        elif etype == "step":
            line = f"  [step {data.get('step')}/{data.get('max_steps')}]"
        elif etype == "status":
            line = f"  status: {data.get('status')}"
        else:
            line = None
        if line:
            seen.append(line)
            if verbose:
                print(line, flush=True)

    return observer, seen


async def run(args: argparse.Namespace) -> int:
    client = get_client()
    print(f"Ollama: {client.host}")
    if not await client.is_online():
        print("FAIL: Ollama is not reachable. Start it with `ollama serve`.")
        return 1

    try:
        model, notice = await client.resolve_default_model(args.model or None)
    except OllamaError as exc:
        print(f"FAIL: could not resolve a model: {exc}")
        return 1
    print(f"Model:  {model}")
    if notice:
        print(f"Notice: {notice}")

    tmp = Path(tempfile.mkdtemp(prefix="orbit-smoke-"))
    workspace = tmp / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    print(f"Workspace: {workspace}")

    db.reset_for_tests(tmp / "smoke.db")
    db.init_db()

    session = db.create_session(
        title="smoke",
        workspace=str(workspace.resolve()),
        model=model,
        mode="fast",
        approval_mode="full_auto",
        meta={"num_ctx": 8192, "temperature": 0.2, "max_steps": 20},
    )

    observer, _ = make_observer(args.verbose)
    bus.observers.append(observer)
    print(f"Goal: {args.goal}\n")

    handle = await manager.start(session, args.goal)
    status = "unknown"
    failure = ""
    try:
        await asyncio.wait_for(asyncio.shield(handle.task), timeout=args.timeout)
        status = handle.status
    except asyncio.TimeoutError:
        failure = f"timed out after {args.timeout}s"
        manager.cancel(session["id"])
    except Exception as exc:  # noqa: BLE001
        failure = f"{type(exc).__name__}: {exc}"
    finally:
        if observer in bus.observers:
            bus.observers.remove(observer)

    # ---------------------------------------------------------------- checks
    hello = workspace / "hello.py"
    created = hello.is_file()
    content = hello.read_text(encoding="utf-8", errors="replace") if created else ""

    messages = db.get_messages(session["id"])
    tool_calls = [call.get("name") for m in messages for call in (m.get("tool_calls") or [])]
    tool_results = [m.get("tool_name") for m in messages if m.get("role") == "tool"]
    wrote = "write_file" in tool_calls or "edit_file" in tool_calls
    ran = "run_command" in tool_calls
    ran_ok = False
    for m in messages:
        if m.get("role") != "tool" or m.get("tool_name") != "run_command":
            continue
        try:
            import json

            payload = json.loads(m.get("content") or "{}")
            if payload.get("exit_code") == 0:
                ran_ok = True
        except Exception:  # noqa: BLE001
            pass

    print("\n---- result ----------------------------------------------------")
    print(f"status:        {status}")
    if failure:
        print(f"failure:       {failure}")
    print(f"hello.py:      {'created' if created else 'MISSING'}")
    print(f"content:       {content.strip()[:120]!r}")
    print(f"tool calls:    {tool_calls}")
    print(f"tool results:  {tool_results}")
    print("---------------------------------------------------------------")

    problems: list[str] = []
    if failure:
        problems.append(failure)
    if not created:
        problems.append("hello.py was not created")
    if created and "print" not in content.lower():
        problems.append("hello.py does not contain a print statement")
    if not wrote:
        problems.append("the agent never called write_file/edit_file")
    if not ran:
        problems.append("the agent never called run_command")
    if ran and not ran_ok:
        problems.append("run_command never exited 0")

    if problems:
        print("FAIL")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Orbit end-to-end smoke test (real Ollama)")
    parser.add_argument("--model", default="", help="Model tag to use (default: config / first installed)")
    parser.add_argument("--goal", default=DEFAULT_GOAL, help="Goal to give the agent")
    parser.add_argument("--timeout", type=float, default=480.0, help="Max seconds for the run")
    parser.add_argument("--quiet", dest="verbose", action="store_false", help="Only print the final report")
    parser.set_defaults(verbose=True)
    args = parser.parse_args()
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("\ninterrupted")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
