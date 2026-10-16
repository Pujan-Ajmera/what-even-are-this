"""Command screening: a hard blocklist plus policy allow/deny lists.

The hard blocklist is *never* auto-approved - not even in "full auto" mode. It
targets destructive, system-wide and irreversible operations, plus commands that
write to paths outside the workspace.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from .path_guard import PathGuard, is_inside

# ---------------------------------------------------------------------------
# Hard blocklist (regex, case-insensitive). If any of these match the command is
# refused outright and cannot be approved.
# ---------------------------------------------------------------------------
HARD_BLOCK_PATTERNS: list[str] = [
    # --- fork bombs ------------------------------------------------------
    r":\s*\(\s*\)\s*\{.*\};\s*:",
    r"\.\s*\(\s*\)\s*\{.*\|.*&.*\}\s*;?\s*\.",
    # --- rm -rf of root / home / a whole drive ---------------------------
    r"\brm\s+(-[A-Za-z-]+\s+)*/(\s|$|\*)",
    r"\brm\s+(-[A-Za-z-]+\s+)*/\*",
    r"\brm\s+(-[A-Za-z-]+\s+)*~(\s|$)",
    r"\brm\s+(-[A-Za-z-]+\s+)*[A-Za-z]:[\\/]?(\s|$|\*)",
    r"\brm\s+(-[A-Za-z-]+\s+)*\$\{?HOME\}?(\s|$)",
    # --- windows mass deletion -------------------------------------------
    r"\b(del|erase)\s+(?:/[a-z]+\s+)*[A-Za-z]:[\\/]?(\s|$|\*)",
    r"\b(rd|rmdir)\s+(?:/[a-z]+\s+)*[A-Za-z]:[\\/]?(\s|$)",
    r"remove-item\s+.*-recurse.*-force\s+[A-Za-z]:[\\/]?(\s|$)",
    r"\bformat\s+[A-Za-z]:",
    r"\bmkfs(\.\w+)?\b",
    r"\bdiskpart\b",
    r"\bbcdedit\b",
    r"\bcipher\s+/w",
    r"\btakeown\s+/f\s+[A-Za-z]:[\\/]?\s",
    r"\bicacls\s+[A-Za-z]:[\\/]\s*/(reset|grant)\b",
    # --- system control ---------------------------------------------------
    r"\b(shutdown|poweroff|halt\s+-p|reboot)\b",
    r"\bstop-computer\b",
    r"\brestart-computer\b",
    r"\bwininit\b",
    r"\breg\s+delete\s+hklm",
    r"\bnet\s+stop\s+",
    # --- raw disk / device writes ----------------------------------------
    r">\s*/dev/(sd|nvme|hd|disk)",
    r"\bdd\b.*\bof=/dev/",
    r"\b(mkfs|wipefs|fdisk|parted)\b",
    r"chmod\s+(-[A-Za-z]+\s+)*777\s+/(\s|$)",
    r"chown\s+(-[A-Za-z]+\s+)*[^\s]+\s+/(\s|$)",
    # --- remote code execution -------------------------------------------
    r"(curl|wget|invoke-webrequest|iwr)\b[^|]*\|\s*(sudo\s+)?(ba|z|k|da|d)?sh\b",
    r"(curl|wget|iwr)\b[^|]*\|\s*powershell\b",
    r"\bbase64\s+(-d|--decode)\s*\|\s*(ba|z|k)?sh\b",
    r"\biex\s*\(",
    r"\bpython\s+-c\s*[\"'].*socket.*connect",
]

SAFE_WRITE_TARGETS = {
    os.devnull.lower(),
    "/dev/null",
    "/dev/stdout",
    "/dev/stderr",
    "/dev/random",
    "/dev/urandom",
    "nul",
    "con",
    "prn",
}

# Verbs/redirections after which a path argument is treated as a *write target*.
WRITE_VERBS = {
    "rm", "del", "erase", "rd", "rmdir", "remove-item", "mv", "move", "cp", "copy",
    "copy-item", "new-item", "ni", "set-content", "sc", "out-file", "add-content",
    "touch", "truncate", "mkdir", "md", "chmod", "chown", "shred", "tee", "sed",
    "dd", "install", "robocopy", "xcopy", "rename", "ren", "expand-archive",
}

_REDIRECT_RE = re.compile(r"(?:^|\s)(>>?|\d>>?)\s*([^\s;&|]+)")


@dataclass
class CommandVerdict:
    command: str
    hard_blocked: bool = False
    reason: str = ""
    risk: str = "safe"  # safe | dangerous
    outside_paths: list[str] = field(default_factory=list)
    denied_by_policy: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def allowed_without_approval(self) -> bool:
        return (
            not self.hard_blocked
            and not self.denied_by_policy
            and not self.outside_paths
            and self.risk == "safe"
        )


def _tokenize(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=os.name != "nt")
    except ValueError:
        # Unbalanced quotes: fall back to a whitespace split.
        return re.findall(r"[^\s]+", command)


def _normalise_command(command: str) -> str:
    # Collapse whitespace and strip a trailing newline so patterns match reliably
    # even when the model emits multi-line/semicolon chains.
    return re.sub(r"[ \t\r\n]+", " ", command).strip()


def _looks_like_path(token: str) -> bool:
    token = token.strip()
    if token.lower() in SAFE_WRITE_TARGETS:
        return False
    if token in (".", "..", "-"):
        return False
    if token.startswith("~"):
        return True
    if re.match(r"^[A-Za-z]:[\\/]", token):
        return True
    if token.startswith("\\\\"):
        return True
    if token.startswith("/") and len(token) > 1:
        return True
    # Relative paths that climb out of the workspace (`../x`, `a/../../b`).
    if ".." in re.split(r"[\\/]", token):
        return True
    return False


def find_outside_paths(command: str, guard: PathGuard) -> list[str]:
    """Absolute paths written to by the command that live outside the workspace."""
    outside: list[str] = []
    norm = _normalise_command(command)

    candidates: list[str] = []
    # 1. redirection targets
    for _op, target in _REDIRECT_RE.findall(norm):
        candidates.append(target)
    # 2. arguments to write-like verbs (all of them: `cp src dst` writes dst,
    #    `rm a b c` writes/removes three things)
    tokens = _tokenize(norm)
    lowered = [t.lower().strip("\"'") for t in tokens]
    separators = {"&&", "||", ";", "|", "&", ">", ">>", "2>", "2>&1"}
    for idx, tok in enumerate(lowered):
        base = os.path.basename(tok).lower()
        base = base[:-4] if base.endswith(".exe") else base
        if base in WRITE_VERBS or tok in WRITE_VERBS:
            j = idx + 1
            while j < len(tokens):
                nxt = tokens[j].strip("\"'")
                if nxt in separators or any(s in nxt for s in ("&&", "||", ";", "|")):
                    break
                if not nxt.startswith("-"):
                    candidates.append(nxt)
                j += 1
    # 3. powershell -Path / -Destination arguments
    for m in re.finditer(r"-(?:Path|Destination|LiteralPath|OutFile)\s+([^\s;|]+)", norm, re.I):
        candidates.append(m.group(1).strip("\"'"))

    for cand in candidates:
        if not cand or cand.lower() in SAFE_WRITE_TARGETS:
            continue
        if not _looks_like_path(cand):
            continue
        try:
            resolved = Path(cand).expanduser()
            # Relative write targets (e.g. `> ../escape.txt`) are resolved
            # against the workspace root, so traversal is caught too.
            if not resolved.is_absolute():
                resolved = guard.root / resolved
            resolved = resolved.resolve(strict=False)
        except (OSError, RuntimeError):
            continue
        if is_inside(guard.root, resolved):
            continue
        outside.append(cand)

    # De-duplicate, preserve order.
    seen: set[str] = set()
    result: list[str] = []
    for p in outside:
        key = os.path.normcase(p)
        if key not in seen:
            seen.add(key)
            result.append(p)
    return result


def screen_command(
    command: str,
    guard: PathGuard,
    *,
    allow_commands: list[str] | None = None,
    deny_commands: list[str] | None = None,
    blocked_patterns: list[str] | None = None,
) -> CommandVerdict:
    """Screen a shell command. Never raises; returns a verdict."""
    verdict = CommandVerdict(command=command)
    if not command or not command.strip():
        verdict.hard_blocked = True
        verdict.reason = "Empty command"
        return verdict
    if "\x00" in command:
        verdict.hard_blocked = True
        verdict.reason = "Command contains a NUL byte"
        return verdict

    norm = _normalise_command(command)
    low = norm.lower()

    for pattern in HARD_BLOCK_PATTERNS + list(blocked_patterns or []):
        try:
            if re.search(pattern, low, re.IGNORECASE):
                verdict.hard_blocked = True
                verdict.risk = "dangerous"
                verdict.reason = f"Blocked by hard safety rule: /{pattern}/"
                return verdict
        except re.error:
            continue

    outside = find_outside_paths(norm, guard)
    if outside:
        verdict.hard_blocked = True
        verdict.risk = "dangerous"
        verdict.outside_paths = outside
        verdict.reason = (
            "Blocked: command writes to a path outside the workspace -> "
            + ", ".join(outside[:3])
        )
        return verdict

    # Deny list (prefix match on the *whole* command).
    for entry in deny_commands or []:
        if entry and low.startswith(entry.strip().lower()):
            verdict.denied_by_policy = True
            verdict.risk = "dangerous"
            verdict.reason = f"Matches deny list entry: {entry!r}"
            return verdict

    # Allow list, when configured, restricts what may run at all.
    if allow_commands:
        if not any(low.startswith(a.strip().lower()) for a in allow_commands if a.strip()):
            verdict.denied_by_policy = True
            verdict.reason = "Not present in the configured allow_commands list"
            return verdict

    # Soft-risk heuristics: still allowed, but flagged so the UI can warn.
    soft = [
        (r"\bsudo\b", "uses sudo"),
        (r"\brm\b", "deletes files"),
        (r"\bgit\s+(reset|clean)\b", "rewrites git state"),
        (r"\b(pip|npm|yarn|pnpm|cargo|go|uv)\s+install\b", "installs packages"),
        (r"\bkill\b", "kills processes"),
        (r"\b(curl|wget)\b", "network request"),
        (r"\bgit\s+push\b", "pushes to a remote"),
    ]
    for pattern, note in soft:
        if re.search(pattern, low) and note not in verdict.notes:
            verdict.notes.append(note)
            verdict.risk = "dangerous"
    return verdict
