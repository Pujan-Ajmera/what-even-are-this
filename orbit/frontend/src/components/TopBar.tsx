import { useEffect, useState } from 'react';
import { ChevronDown, Menu, Moon, RefreshCw, Search, Settings, Square, Sun } from 'lucide-react';
import { useStore } from '../store/useStore';
import { api } from '../api/client';
import { useMediaQuery } from '../hooks/useMediaQuery';
import type { AgentMode, ApprovalMode } from '../types';

const MODE_LABEL: Record<AgentMode, string> = { normal: 'Normal', plan: 'Plan', fast: 'Fast' };
const MODE_HINT: Record<AgentMode, string> = {
  normal: 'Plan for non-trivial goals, execute directly otherwise',
  plan: 'Plan first and wait for your approval before editing files',
  fast: 'Skip planning artifacts and act immediately',
};
const APPROVAL_LABEL: Record<ApprovalMode, string> = {
  ask: 'Ask every time',
  auto_edits: 'Auto-approve edits',
  full_auto: 'Full auto',
};

function Segmented<T extends string>({
  value,
  options,
  onChange,
  hints,
}: {
  value: T;
  options: { id: T; label: string }[];
  onChange: (next: T) => void;
  hints?: Record<string, string>;
}) {
  return (
    <div className="flex h-7 shrink-0 items-center gap-0.5 rounded-md bg-raised p-0.5" role="tablist">
      {options.map((option) => (
        <button
          key={option.id}
          role="tab"
          aria-selected={value === option.id}
          className={`h-6 rounded-[5px] px-2 text-2xs font-medium outline-none transition-colors duration-150 ${
            value === option.id ? 'bg-panel text-fg' : 'text-muted hover:text-fg'
          }`}
          onClick={() => onChange(option.id)}
          title={hints?.[option.id]}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

function ChipSelect({
  value,
  onChange,
  options,
  title,
}: {
  value: string;
  onChange: (next: string) => void;
  options: { value: string; label: string }[];
  title: string;
}) {
  return (
    <div className="relative shrink-0">
      <select
        className="h-7 max-w-[150px] appearance-none truncate rounded-pill bg-raised pl-2.5 pr-6 text-2xs font-medium text-fg outline-none transition-shadow focus:ring-1 focus:ring-accent focus-visible:outline-none"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        title={title}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown size={13} strokeWidth={1.5} className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 text-faint" />
    </div>
  );
}

export default function TopBar() {
  const sessions = useStore((s) => s.sessions);
  const activeSessionId = useStore((s) => s.activeSessionId);
  const workspace = useStore((s) => s.workspace);
  const models = useStore((s) => s.models);
  const modelsError = useStore((s) => s.modelsError);
  const modelNotice = useStore((s) => s.modelNotice);
  const running = useStore((s) => s.running);
  const view = useStore((s) => s.view);
  const theme = useStore((s) => s.theme);
  const connected = useStore((s) => s.connected);
  const health = useStore((s) => s.health);

  const setView = useStore((s) => s.setView);
  const setTheme = useStore((s) => s.setTheme);
  const setSettingsOpen = useStore((s) => s.setSettingsOpen);
  const setSidebarOpen = useStore((s) => s.setSidebarOpen);
  const setModel = useStore((s) => s.setModel);
  const setMode = useStore((s) => s.setMode);
  const setApprovalMode = useStore((s) => s.setApprovalMode);
  const refreshModels = useStore((s) => s.refreshModels);
  const createSession = useStore((s) => s.createSession);
  const stopRun = useStore((s) => s.stopRun);
  const setWorkspace = useStore((s) => s.setWorkspace);
  const setCommandPalette = useStore((s) => s.setCommandPalette);
  const toast = useStore((s) => s.toast);

  const wide = useMediaQuery('(min-width: 900px)');
  const session = sessions.find((s) => s.id === activeSessionId) || null;
  const [pathDraft, setPathDraft] = useState(workspace);

  useEffect(() => setPathDraft(workspace), [workspace]);

  const openWorkspace = async () => {
    const res = await api.validateWorkspace(pathDraft);
    if (!res.ok) {
      toast(res.error || 'That folder could not be opened', 'error');
      return;
    }
    setWorkspace(res.resolved);
    const existing = sessions.find((s) => s.workspace === res.resolved);
    if (existing) {
      await useStore.getState().selectSession(existing.id);
    } else {
      await createSession({ workspace: res.resolved, title: res.name });
    }
  };

  return (
    <div className="shrink-0 bg-app">
      <div className="flex h-10 items-center gap-2 border-b border-line bg-panel px-3">
        {!wide && (
          <button className="icon-btn" onClick={() => setSidebarOpen(true)} title="Sessions and files">
            <Menu size={16} strokeWidth={1.5} />
          </button>
        )}

        <div className="flex shrink-0 items-center gap-2">
          <span className="font-display text-[16px] font-semibold tracking-[-0.01em] text-fg">Orbit</span>
          <span
            className={`h-1.5 w-1.5 rounded-full ${connected ? 'bg-add' : 'bg-del'}`}
            title={connected ? 'Connected to the backend' : 'Backend socket disconnected - retrying'}
          />
        </div>

        <div className="flex min-w-0 flex-1 items-center gap-1.5">
          {wide && (
            <Segmented
              value={view}
              onChange={(next) => setView(next)}
              options={[
                { id: 'agent', label: 'Agent' },
                { id: 'manager', label: 'Manager' },
              ]}
            />
          )}
          <input
            className="input min-w-[100px] flex-1"
            value={pathDraft}
            spellCheck={false}
            placeholder="Workspace folder, e.g. D:\projects\my-app"
            onChange={(e) => setPathDraft(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && void openWorkspace()}
            title="Path of the folder the agent works in"
          />
          <button className="btn btn-secondary" onClick={() => void openWorkspace()} title="Validate and open this folder">
            Open
          </button>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {session ? (
            <>
              {wide && (
                <>
                  <ChipSelect
                    value={session.model}
                    onChange={(next) => void setModel(next)}
                    title="Model that answers for this session"
                    options={[
                      ...(!models.some((m) => m.name === session.model) ? [{ value: session.model, label: session.model }] : []),
                      ...models.map((m) => ({ value: m.name, label: m.parameter_size ? `${m.name} (${m.parameter_size})` : m.name })),
                    ]}
                  />
                  <Segmented
                    value={session.mode}
                    onChange={(next) => void setMode(next)}
                    hints={MODE_HINT}
                    options={(['normal', 'plan', 'fast'] as AgentMode[]).map((mode) => ({ id: mode, label: MODE_LABEL[mode] }))}
                  />
                  <ChipSelect
                    value={session.approval_mode}
                    onChange={(next) => void setApprovalMode(next as ApprovalMode)}
                    title="How much the agent may do without asking"
                    options={(Object.keys(APPROVAL_LABEL) as ApprovalMode[]).map((mode) => ({ value: mode, label: APPROVAL_LABEL[mode] }))}
                  />
                </>
              )}
              <button className="icon-btn" onClick={() => void refreshModels()} title="Re-read the model list from Ollama">
                <RefreshCw size={16} strokeWidth={1.5} />
              </button>
            </>
          ) : null}

          <button className="icon-btn" onClick={() => setCommandPalette(true)} title="Command palette (Ctrl+K)">
            <Search size={16} strokeWidth={1.5} />
          </button>
          <button
            className="icon-btn"
            onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          >
            {theme === 'dark' ? <Sun size={16} strokeWidth={1.5} /> : <Moon size={16} strokeWidth={1.5} />}
          </button>
          <button className="icon-btn" onClick={() => setSettingsOpen(true)} title="Settings">
            <Settings size={16} strokeWidth={1.5} />
          </button>

          {running && (
            <button className="btn btn-danger gap-1.5 pl-2" onClick={stopRun} title="Stop the agent (Esc)">
              <span className="rounded-[3px] p-[3px] [background-image:var(--agent-grad)]">
                <Square size={9} strokeWidth={3} className="fill-current text-white" />
              </span>
              Stop
            </button>
          )}
        </div>
      </div>

      {modelsError && (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 border-b border-line bg-warn/10 px-3 py-1 text-2xs text-warn">
          <span>
            Can&apos;t reach Ollama at {health?.ollama_host || 'localhost:11434'}. Start it with{' '}
            <code className="rounded bg-raised px-1 font-mono">ollama serve</code>, then refresh models.
          </span>
          <span className="text-muted">{modelsError}</span>
        </div>
      )}
      {!modelsError && modelNotice && (
        <div className="border-b border-line bg-panel px-3 py-1 text-2xs text-muted">{modelNotice}</div>
      )}
    </div>
  );
}
