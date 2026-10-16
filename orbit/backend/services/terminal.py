"""Integrated terminal.

Three backends, chosen at runtime, best first:

1. POSIX pseudo-terminal (stdlib ``pty``) - a real TTY.
2. ``pywinpty`` on Windows - a real TTY (ConPTY).
3. Plain ``asyncio`` subprocess with pipes - always works, output is line
   buffered and there is no job control.

All three expose the same tiny interface: write / resize / close plus an
``on_output`` callback.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from pathlib import Path
from typing import Awaitable, Callable

OutputCallback = Callable[[str], Awaitable[None] | None]


def default_shell() -> str:
    if os.name == "nt":
        return os.environ.get("COMSPEC") or (shutil.which("powershell.exe") or "cmd.exe")
    return os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"


class BaseTerminal:
    def __init__(self, workspace: str, on_output: OutputCallback, cols: int = 100, rows: int = 30) -> None:
        self.workspace = str(Path(workspace).resolve())
        self.on_output = on_output
        self.cols = cols
        self.rows = rows
        self.backend = "subprocess"
        self._closed = False

    async def start(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError

    async def write(self, data: str) -> None:  # pragma: no cover - overridden
        raise NotImplementedError

    async def resize(self, cols: int, rows: int) -> None:
        self.cols, self.rows = cols, rows

    async def close(self) -> None:
        self._closed = True

    async def _emit(self, data: str) -> None:
        if self._closed or not data:
            return
        result = self.on_output(data)
        if asyncio.iscoroutine(result):
            await result


class PosixPtyTerminal(BaseTerminal):
    """Real pseudo-terminal via the stdlib ``pty`` module (Linux / macOS)."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.backend = "pty"
        self._fd: int | None = None
        self._pid: int | None = None

    async def start(self) -> None:
        import pty  # local import: not available on Windows

        shell = default_shell()
        pid, fd = pty.fork()
        if pid == 0:  # child
            try:
                os.chdir(self.workspace)
            except OSError:
                pass
            env = dict(os.environ)
            env["TERM"] = "xterm-256color"
            env["ORBIT_TERMINAL"] = "1"
            try:
                os.execvpe(shell, [shell], env)
            except OSError:
                os._exit(1)
        self._pid = pid
        self._fd = fd
        self.resize_sync(self.cols, self.rows)
        loop = asyncio.get_running_loop()
        loop.add_reader(fd, self._on_readable)

    def _on_readable(self) -> None:
        assert self._fd is not None
        try:
            data = os.read(self._fd, 65536)
        except OSError:
            data = b""
        if not data:
            self._teardown()
            return
        text = data.decode("utf-8", "replace")
        asyncio.ensure_future(self._emit(text))

    def _teardown(self) -> None:
        if self._fd is not None:
            try:
                asyncio.get_running_loop().remove_reader(self._fd)
            except Exception:
                pass
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        asyncio.ensure_future(self._emit("\r\n[process exited]\r\n"))

    def resize_sync(self, cols: int, rows: int) -> None:
        import fcntl
        import struct
        import termios

        if self._fd is None:
            return
        try:
            fcntl.ioctl(self._fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except OSError:
            pass

    async def write(self, data: str) -> None:
        if self._fd is None:
            return
        try:
            os.write(self._fd, data.encode("utf-8", "replace"))
        except OSError:
            self._teardown()

    async def resize(self, cols: int, rows: int) -> None:
        await super().resize(cols, rows)
        self.resize_sync(cols, rows)

    async def close(self) -> None:
        self._closed = True
        if self._pid:
            try:
                os.kill(self._pid, 15)
            except OSError:
                pass
        self._teardown()


class WinPtyTerminal(BaseTerminal):
    """Real pseudo-terminal on Windows via pywinpty/ConPTY."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.backend = "winpty"
        self._proc = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        import winpty  # provided by pywinpty

        shell = default_shell()
        # pywinpty 2.x/3.x both expose PtyProcess.spawn argv + dimensions.
        self._proc = winpty.PtyProcess.spawn([shell], dimensions=(self.rows, self.cols), cwd=self.workspace)
        self._task = asyncio.create_task(self._reader())

    async def _reader(self) -> None:
        loop = asyncio.get_running_loop()
        while not self._closed and self._proc is not None:
            try:
                chunk = await loop.run_in_executor(None, self._proc.read, 4096)
            except EOFError:
                break
            except Exception:
                break
            if chunk:
                text = chunk.decode("utf-8", "replace") if isinstance(chunk, bytes) else str(chunk)
                await self._emit(text)
            else:
                await asyncio.sleep(0.01)
        await self._emit("\r\n[process exited]\r\n")

    async def write(self, data: str) -> None:
        if self._proc is None:
            return
        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._proc.write, data)
        except Exception:
            pass

    async def resize(self, cols: int, rows: int) -> None:
        await super().resize(cols, rows)
        if self._proc is None:
            return
        try:
            self._proc.setwinsize(rows, cols)
        except Exception:
            try:
                self._proc.setwinsize(cols, rows)
            except Exception:
                pass

    async def close(self) -> None:
        self._closed = True
        if self._task:
            self._task.cancel()
        if self._proc is not None:
            try:
                self._proc.terminate(force=True)
            except Exception:
                pass


class PipeTerminal(BaseTerminal):
    """Last-resort terminal: a shell with piped stdio. Works everywhere."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.backend = "pipe"
        self._proc: asyncio.subprocess.Process | None = None
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        shell = default_shell()
        self._proc = await asyncio.create_subprocess_exec(
            shell,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=self.workspace,
        )
        self._tasks = [asyncio.create_task(self._pump())]

    async def _pump(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        while True:
            chunk = await self._proc.stdout.read(2048)
            if not chunk:
                break
            await self._emit(chunk.decode("utf-8", "replace"))
        await self._emit("\r\n[process exited]\r\n")

    async def write(self, data: str) -> None:
        if self._proc is None or self._proc.stdin is None:
            return
        try:
            self._proc.stdin.write(data.encode("utf-8", "replace"))
            await self._proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass

    async def close(self) -> None:
        self._closed = True
        for task in self._tasks:
            task.cancel()
        if self._proc is not None and self._proc.returncode is None:
            try:
                self._proc.kill()
            except ProcessLookupError:
                pass


def create_terminal(workspace: str, on_output: OutputCallback, cols: int = 100, rows: int = 30) -> BaseTerminal:
    """Pick the best terminal backend available on this machine."""
    if os.name != "nt":
        try:
            import pty  # noqa: F401

            return PosixPtyTerminal(workspace, on_output, cols, rows)
        except Exception:
            return PipeTerminal(workspace, on_output, cols, rows)
    try:
        import winpty  # noqa: F401

        return WinPtyTerminal(workspace, on_output, cols, rows)
    except Exception:
        return PipeTerminal(workspace, on_output, cols, rows)


def terminal_backend_name() -> str:
    if os.name != "nt":
        try:
            import pty  # noqa: F401

            return "pty"
        except Exception:
            return "pipe"
    try:
        import winpty  # noqa: F401

        return "winpty"
    except Exception:
        return "pipe"


__all__ = ["create_terminal", "terminal_backend_name", "BaseTerminal", "default_shell", "sys"]
