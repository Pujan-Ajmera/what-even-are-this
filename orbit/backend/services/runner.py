"""Live-streaming subprocess runner used by the ``run_command`` tool and by
verification steps. Supports a timeout and external cancellation (Stop button).
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

OutputCallback = Callable[[str, str], Awaitable[None] | None]  # (text, stream)

MAX_CAPTURE = 200_000  # characters kept per stream


@dataclass
class CommandResult:
    command: str
    cwd: str
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    timed_out: bool = False
    cancelled: bool = False
    duration: float = 0.0
    truncated: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and not self.cancelled

    def to_tool_payload(self) -> dict:
        return {
            "command": self.command,
            "exit_code": self.exit_code,
            "ok": self.ok,
            "timed_out": self.timed_out,
            "cancelled": self.cancelled,
            "duration_seconds": round(self.duration, 3),
            "stdout": self.stdout,
            "stderr": self.stderr,
            "truncated": self.truncated,
            "notes": self.notes,
        }


async def _kill_tree(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    try:
        if os.name == "nt":
            killer = await asyncio.create_subprocess_exec(
                "taskkill", "/F", "/T", "/PID", str(proc.pid),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await killer.wait()
        else:
            import signal

            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                proc.terminate()
    except Exception:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
    try:
        await asyncio.wait_for(proc.wait(), timeout=5)
    except (asyncio.TimeoutError, ProcessLookupError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass


async def run_command(
    command: str,
    cwd: str | Path,
    *,
    on_output: OutputCallback | None = None,
    timeout: float = 60.0,
    cancel_event: asyncio.Event | None = None,
    env_extra: dict[str, str] | None = None,
) -> CommandResult:
    cwd_path = Path(cwd).resolve()
    result = CommandResult(command=command, cwd=str(cwd_path))

    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["ORBIT"] = "1"
    # Make sure the same interpreter/venv is used by the agent's python calls.
    if sys.executable:
        env.setdefault("VIRTUAL_ENV", os.path.dirname(os.path.dirname(sys.executable)))
    if env_extra:
        env.update(env_extra)

    started = time.perf_counter()
    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            cwd=str(cwd_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            stdin=asyncio.subprocess.DEVNULL,
            env=env,
            start_new_session=(os.name != "nt"),
        )
    except (FileNotFoundError, NotADirectoryError, OSError) as exc:
        result.exit_code = -1
        result.stderr = f"Could not start command: {exc}"
        result.duration = time.perf_counter() - started
        return result

    stdout_buf: list[str] = []
    stderr_buf: list[str] = []
    captured = {"out": 0, "err": 0}

    async def pump(stream: asyncio.StreamReader | None, tag: str, buf: list[str]) -> None:
        if stream is None:
            return
        while True:
            try:
                line = await stream.readline()
            except (asyncio.LimitOverrunError, ValueError):
                line = await stream.read(4096)
            if not line:
                break
            text = line.decode("utf-8", "replace")
            captured[tag] += len(text)
            if captured[tag] <= MAX_CAPTURE:
                buf.append(text)
            else:
                result.truncated = True
            if on_output is not None:
                try:
                    outcome = on_output(text, tag)
                    if asyncio.iscoroutine(outcome):
                        await outcome
                except Exception:
                    pass

    pumps = [
        asyncio.create_task(pump(proc.stdout, "out", stdout_buf)),
        asyncio.create_task(pump(proc.stderr, "err", stderr_buf)),
    ]

    cancel_wait: asyncio.Task | None = None
    try:
        if cancel_event is not None:
            async def _watch_cancel() -> None:
                await cancel_event.wait()
                result.cancelled = True
                await _kill_tree(proc)

            cancel_wait = asyncio.create_task(_watch_cancel())
            await asyncio.wait_for(proc.wait(), timeout=timeout)
        else:
            await asyncio.wait_for(proc.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        result.timed_out = True
        result.notes.append(f"Command exceeded the {timeout:.0f}s timeout and was killed.")
        await _kill_tree(proc)
    except asyncio.CancelledError:
        result.cancelled = True
        await _kill_tree(proc)
        raise
    finally:
        if cancel_wait is not None:
            cancel_wait.cancel()
        await asyncio.gather(*pumps, return_exceptions=True)

    result.exit_code = proc.returncode
    result.stdout = "".join(stdout_buf)
    result.stderr = "".join(stderr_buf)
    result.duration = time.perf_counter() - started
    if result.truncated:
        result.notes.append(
            f"Output was truncated at {MAX_CAPTURE} characters per stream."
        )
    return result
