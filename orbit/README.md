# Orbit

**A fully local, free, Antigravity-style agentic coding harness.**

Orbit pairs a local [Ollama](https://ollama.com) model with a VS Code-like
workspace UI: you describe a goal in plain English, and the agent reads and
edits files, runs commands (with your approval), keeps a plan, and reports back.

No API keys. No cloud. No telemetry. Nothing leaves your machine.

```
 ┌─────────────────────────────┐        ┌──────────────────────────────┐
 │  React + Vite + TS UI       │  REST  │  FastAPI backend             │
 │  Monaco · xterm · Tailwind  │◄──────►│  agent loop · tools · safety │
 │  http://localhost:5173      │   WS   │  http://localhost:8000       │
 └─────────────────────────────┘        └───────────────┬──────────────┘
                                                        │ HTTP
                                                ┌───────▼────────┐
                                                │  Ollama daemon │
                                                │ localhost:11434│
                                                └────────────────┘
```

---

## 1. Requirements

| Component | Version | Notes |
|---|---|---|
| **Ollama** | any recent | The "brain". Install from <https://ollama.com>, then `ollama serve`. |
| **A model** | any tool-capable, ~4B+ recommended | e.g. `qwen2.5-coder:7b`, `qwen3.5:4b`, `llama3.1:8b` |
| **Python** | 3.10+ | backend |
| **Node.js** | 18+ (npm) | frontend |

Orbit is designed to work with **small models** and a small context window, but
it works with any model your machine can run.

---

## 2. Quick start

### One command (recommended)

Windows:

```bat
start.bat
```

macOS / Linux:

```bash
chmod +x start.sh
./start.sh
```

The script creates a virtual environment, installs dependencies, then opens the
backend and frontend. When the frontend prints `ready`, open
**<http://localhost:5173>**.

> Set `ORBIT_OPTIONAL=1` before running the script to also install the optional
> extras (Playwright browser, `trafilatura`, `pywinpty` PTY, pytest).

### Two commands (manual)

```bash
# terminal 1 - backend
python -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt      # Windows: .venv\Scripts\python.exe
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# terminal 2 - frontend
cd frontend
npm install
npm run dev
```

Then open <http://localhost:5173>.

### First run

1. Make sure Ollama is running: `ollama serve` (or just open the Ollama app).
2. In Orbit's top bar, paste the path to the folder you want to work in and click
   **Open folder**. This creates a session.
3. Type a goal in the chat box on the right, e.g.
   *"list the files here and summarise what this project does"*.
4. Approve any commands the agent wants to run. Watch changes land in the
   **Changes** tab and use **Revert** if you don't like them.

---

## 3. Adding models

Orbit reads the installed list straight from Ollama (`GET /api/tags`), so
anything you pull shows up in the model dropdown after **Refresh models**.

```bash
ollama pull qwen2.5-coder:7b     # great general coding model
ollama pull qwen2.5-coder:1.5b   # tiny, fast, for weak machines
ollama pull llama3.1:8b
```

To change the model Orbit *prefers* by default, edit `config.yaml`:

```yaml
ollama:
  default_model: qwen2.5-coder:7b
```

or set `DEFAULT_MODEL` in `.env`. If that exact tag is not installed, Orbit
falls back to the **first** model Ollama reports and shows a notice in the UI
telling you which one it used and how to pull the preferred one.

---

## 4. How it works

### The agent loop

Each session runs an `AgentRun` (`backend/agent/loop.py`) that repeats:

1. Build a bounded context (system prompt + recent messages + plan + memory).
2. Ask Ollama to stream a response, exposing the tool schema via Ollama's native
   tool calling. If the model emits a tool call as *text* instead, a tolerant
   fallback parser recovers it.
3. Execute the tool, stream the result back, and continue.
4. Stop on a final answer, `max_steps`, an error, or when you press **Stop**.

Every event (`token`, `thinking`, `tool_call`, `tool_result`, `approval_request`,
`plan_update`, `file_changed`, `command_output`, `usage`, `done`, …) is broadcast
over one WebSocket (`/ws/agent`) that the UI folds into its state.

### Approval modes (per session)

| Mode | File edits | Commands | Plans |
|---|---|---|---|
| **Ask every time** | ask | ask | ask |
| **Auto-approve edits** *(default)* | auto | ask | ask |
| **Full auto** | auto | auto | auto |

"Always allow" remembers a decision per session (commands are remembered by
their first word). The **hard blocklist** is *never* auto-approved in any mode,
and writes outside the workspace can't be approved at all.

### Agent modes (per session)

- **Normal** – plans for non-trivial goals, otherwise acts directly.
- **Plan** – always writes a plan and task list first, then waits for your
  approval before touching anything.
- **Fast** – skips planning artifacts and acts immediately.

### Plan, tasks & artifacts

Planning lives in `<workspace>/.orbit/artifacts/<session>/`:

- `task_list.md` – the live checklist (drives the progress bars)
- `implementation_plan.md` – approach, files, risks
- `walkthrough.md` – final summary written when the run finishes

You can read and edit all of them in the **Plan & artifacts** tab.

### Changes, checkpoints & revert

Every file the agent (or you) changes is snapshotted and recorded with added /
removed line counts. The **Changes** tab lists them, opens a side-by-side diff,
and can revert a single change or the whole session.

### Terminal, preview & manager

- **Terminal** – a real interactive shell in your workspace (`pywinpty` on
  Windows, `pty` elsewhere; a plain pipe shell if neither is available).
- **Preview** – an iframe for a dev server URL, or a static HTML file served
  from the workspace.
- **Manager** – a live board of all sessions (running / idle), useful when you
  run several at once.

---

## 5. Feature list

- Local chat with streaming tokens + collapsible model "thinking"
- 17 tools (see below) with a visual tool-call card for each
- Approval cards with unified diffs, risk notes, and "always allow"
- Hard command blocklist + path guard (writes only inside the workspace)
- Per-session checkpoints, diff viewer and one-click revert
- Plan mode, task lists, and auto-written walkthroughs
- Monaco editor with save, plus a workspace file tree (create / rename / delete)
- Integrated terminal (xterm.js) and a preview pane
- Multi-session manager view
- Global settings (temperature, `num_ctx`, `max_steps`, extra system prompt,
  per-tool toggles) and a read-only safety view
- Ctrl+K command palette, light/dark themes, session export to Markdown
- Graceful degradation: missing optional deps disable features, never crash
- 166 unit tests + a real-Ollama end-to-end smoke test

### Tools

| Tool | Writes? | Purpose |
|---|---|---|
| `read_file` | | read a file |
| `write_file` | ● | create / overwrite a file |
| `edit_file` | ● | targeted string replace in a file |
| `delete_file` | ● | delete a file |
| `list_dir` | | list a directory |
| `find_files` | | glob files by name |
| `search_files` | | grep file contents |
| `run_command` | | run a shell command (streams output) |
| `fetch_url` | | download a URL as readable text |
| `web_search` | | DuckDuckGo search (no key) |
| `browser_task` | | headless Chromium (optional Playwright) |
| `update_plan` | | rewrite the task list |
| `mark_task` | | tick a task done / blocked |
| `write_artifact` | | write a planning artifact |
| `read_artifact` | | read a planning artifact |
| `save_memory` | | append a note to `.orbit/memory.md` |
| `ask_user` | | pause and ask you a question |

Toggle any of them in **Settings → Tools**.

---

## 6. Configuration reference

Orbit is configured by `config.yaml` (nice-to-edit lists) and `.env`
(environment overrides). Copy `.env.example` to `.env` to get started.

### `config.yaml`

```yaml
ollama:
  host: http://localhost:11434
  default_model: glm3.5:4b       # falls back to the first installed model

tools:
  enabled: []                    # empty = all tools
  disabled: []                   # e.g. [browser_task, web_search]

safety:
  blocked_commands: [...]        # HARD blocklist; never auto-approved
  blocked_patterns: []           # extra regexes
  allow_commands: []             # if non-empty, acts as an allow-list
  deny_commands: [git push, npm publish]

agent:
  default_mode: normal           # normal | plan | fast
  default_approval: auto_edits   # ask | auto_edits | full_auto
  max_steps: 25
  num_ctx: 8192
  temperature: 0.2
  tool_result_char_limit: 6000
  summarize_at_ratio: 0.75       # summarise history as context fills

workspace:
  default_root: ""               # or a fixed folder
  ignored_dirs: [node_modules, .venv, .git, dist, ...]
```

### `.env`

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama address |
| `DEFAULT_MODEL` | `glm3.5:4b` | preferred model tag |
| `BACKEND_HOST` / `BACKEND_PORT` | `127.0.0.1` / `8000` | backend bind |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | CORS origin |
| `TEMPERATURE` / `NUM_CTX` / `MAX_STEPS` | `0.2` / `8192` / `25` | agent defaults |
| `SYSTEM_PROMPT_EXTRA` | *(empty)* | extra system-prompt text |
| `DATABASE_URL` | *(empty → `orbit.db`)* | SQLite location |
| `LOG_LEVEL` | `info` | log verbosity |

Frontend: set `VITE_API_BASE` (e.g. `http://localhost:8000`) if the API lives
somewhere other than the defaults.

---

## 7. Tests

Unit tests (no network, no model needed):

```bash
# from the orbit/ folder, with the venv active
.venv/bin/python -m pytest -q
```

End-to-end smoke test against your **real** Ollama (creates a throwaway
workspace, asks the agent to create and run `hello.py`, prints PASS/FAIL):

```bash
.venv/bin/python tests/smoke_e2e.py
.venv/bin/python tests/smoke_e2e.py --model qwen2.5-coder:7b --timeout 600
```

---

## 8. Troubleshooting

**"Ollama unavailable" banner / model list is empty**
Ollama isn't reachable. Run `ollama serve` (or open the Ollama desktop app),
then click **Refresh models**. Check `OLLAMA_HOST` if you changed the port.

**Models list loads but runs are slow**
You're likely on CPU. Try a smaller model (`qwen2.5-coder:1.5b`), lower
`num_ctx` to `4096`, and keep `max_steps` modest. Small models also do better
with **Fast** mode and a focused goal.

**"Model 'x' is not installed; falling back to 'y'"**
Expected — your preferred `default_model` isn't pulled. Either
`ollama pull x` or change `default_model` to `y`.

**The agent keeps asking for approval**
Use **Auto-approve edits** or click **Always allow** on a command. Commands in
the hard blocklist can never be approved — that's deliberate.

**Terminal tab says "no workspace" / won't start**
Open a workspace first. On Windows, install `pywinpty` for a full PTY:
`pip install -r backend/requirements-optional.txt` (Orbit still works with a
plain pipe shell without it).

**`browser_task` / `web_search` are disabled**
Install the optional extras and the browser:
```bash
pip install -r backend/requirements-optional.txt
playwright install chromium
```

**Frontend can't reach the backend**
The dev server proxies `/api` and `/ws` to `http://localhost:8000`. If you run
the frontend on a different port or host, set `VITE_API_BASE`.

**Port already in use**
Change `BACKEND_PORT` in `.env` (and the Vite `server.port` in
`frontend/vite.config.ts`), or run the manual commands on other ports.

---

## 9. Safety model

- **Path guard** – every file tool resolves paths through `PathGuard`; anything
  that escapes the session workspace is refused, and such writes cannot be
  approved.
- **Hard blocklist** – destructive system commands (`rm -rf /`, `mkfs`,
  `diskpart`, `shutdown`, …) are matched case-insensitively and refused in every
  approval mode, even full-auto.
- **Policy lists** – `deny_commands` (e.g. `git push`, `npm publish`) and an
  optional `allow_commands` allow-list.
- **Nothing is sent anywhere** except your local Ollama and, if *you* enable and
  the agent uses them, `fetch_url` / `web_search` / `browser_task`.

---

## 10. Project layout

```
orbit/
├─ start.bat / start.sh        one-command launcher
├─ config.yaml                 tool toggles, safety lists, agent defaults
├─ .env.example                environment template (copy to .env)
├─ pytest.ini
├─ backend/
│  ├─ main.py                  FastAPI app: REST + /ws/agent + /ws/terminal
│  ├─ config.py db.py models.py
│  ├─ agent/                   loop, manager, prompts, context, tool_parser
│  ├─ tools/                   registry + files/exec/web/planning/misc
│  ├─ safety/                  path_guard, blocklist, approvals
│  └─ services/                ollama_client, checkpoints, artifacts,
│                              terminal, runner, web, browser, workspace,
│                              events, revert
├─ frontend/                   React + Vite + TS + Tailwind
│  └─ src/{components,store,api,monaco}
└─ tests/                      pytest suite + smoke_e2e.py
```

---

## 11. Design decisions & limitations

- **HTTP, not the SDK** – Orbit talks to Ollama over raw HTTP (`httpx`), so
  there's no extra dependency and the streaming format is explicit.
- **SQLite via stdlib** – sessions, messages, changes and checkpoints use the
  built-in `sqlite3` module; no ORM.
- **Small-context first** – history is trimmed/summarised as `num_ctx` fills;
  tool results are truncated; the task list is kept as a compact artifact rather
  than in the conversation.
- **Monaco is bundled locally** – no CDN fetch at runtime.
- **Optional features degrade** – Playwright (`browser_task`), `trafilatura`
  (better `fetch_url`), `pywinpty` (real PTY) and `ddgs` (`web_search`) are all
  optional. Health output tells you what's active.
- **Ambiguities resolved by choice** – where the spec was open, Orbit chose:
  auto-approve **edits** (not commands) by default; treat `delete_file` as an
  edit; keep the browser and web-search tools on by default but allow disabling
  them; store plans as Markdown files you can edit; use Ollama's *native* tool
  calling with a text-parsing fallback for models that don't support it well.
- **Known limitations** – very small models (< 3B) can still hallucinate tool
  arguments; the preview pane can't always embed sites that block iframing; the
  integrated terminal needs a PTY for full interactivity; concurrent sessions
  are serialised per file by a lock registry, not a full transaction system.
```
