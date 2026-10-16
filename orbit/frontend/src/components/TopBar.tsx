import { useEffect, useState } from 'react';
import { useStore } from '../store/useStore';
import { api } from '../api/client';
import type { AgentMode, ApprovalMode } from '../types';

const MODE_LABEL: Record<AgentMode, string> = { normal: 'Normal', plan: 'Plan', fast: 'Fast' };
const APPROVAL_LABEL: Record<ApprovalMode, string> = {
  ask: 'Ask every time',
  auto_edits: 'Auto-approve edits',
  full_auto: 'Full auto',
};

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

  const setView = useStore((s) => s.setView);
  const setTheme = useStore((s) => s.setTheme);
  const setSettingsOpen = useStore((s) => s.setSettingsOpen);
  const setModel = useStore((s) => s.setModel);
  const setMode = useStore((s) => s.setMode);
  const setApprovalMode = useStore((s) => s.setApprovalMode);
  const refreshModels = useStore((s) => s.refreshModels);
  const createSession = useStore((s) => s.createSession);
  const updateSession = useStore((s) => s.updateSession);
  const stopRun = useStore((s) => s.stopRun);
  const setWorkspace = useStore((s) => s.setWorkspace);
  const setCommandPalette = useStore((s) => s.setCommandPalette);
  const toast = useStore((s) => s.toast);

  const session = sessions.find((s) => s.id === activeSessionId) || null;
  const [pathDraft, setPathDraft] = useState(workspace);
  const [titleDraft, setTitleDraft] = useState(session?.title ?? '');

  useEffect(() => setPathDraft(workspace), [workspace]);
  useEffect(() => setTitleDraft(session?.title ?? ''), [session?.id, session?.title]);

  const openWorkspace = async () => {
    const res = await api.validateWorkspace(pathDraft);
    if (!res.ok) {
      toast(res.error || 'Invalid workspace', 'error');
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

  const exportSession = async () => {
    if (!session) return;
    try {
      const md = await api.exportSession(session.id);
      const blob = new Blob([md], { type: 'text/markdown' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `orbit-${session.title.replace(/[^\w.-]+/g, '_')}-${session.id}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast(`Export failed: ${(err as Error).message}`, 'error');
    }
  };

  return (
    <div className="flex flex-col border-b border-ink-700 bg-ink-850">
      <div className="flex flex-wrap items-center gap-2 px-3 py-2">
        <div className="flex items-center gap-2 pr-2">
          <span className="grid h-6 w-6 place-items-center rounded-md bg-accent-soft text-[13px] font-bold text-white">O</span>
          <span className="text-sm font-semibold tracking-wide">Orbit</span>
          <span
            className={`h-1.5 w-1.5 rounded-full ${connected ? 'bg-ok' : 'bg-bad'}`}
            title={connected ? 'Connected to the backend' : 'Backend websocket disconnected - retrying'}
          />
        </div>

        <div className="flex min-w-[280px] flex-1 items-center gap-1.5">
          <input
            className="input min-w-0 flex-1"
            value={pathDraft}
            spellCheck={false}
            placeholder="Workspace folder, e.g. D:\projects\my-app"
            onChange={(e) => setPathDraft(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && void openWorkspace()}
          />
          <button className="btn" onClick={() => void openWorkspace()} title="Validate and open this folder">
            Open folder
          </button>
          {session && (
            <button className="btn" onClick={() => void createSession({ workspace: session.workspace })} title="Start another session in this workspace">
              New session
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button className="btn" onClick={() => setCommandPalette(true)} title="Command palette (Ctrl+K)">
            Ctrl+K
          </button>
          <button className={`btn ${view === 'agent' ? 'btn-primary' : ''}`} onClick={() => setView('agent')}>
            Agent
          </button>
          <button className={`btn ${view === 'manager' ? 'btn-primary' : ''}`} onClick={() => setView('manager')}>
            Manager
          </button>
          <button className="btn btn-ghost" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} title="Toggle theme">
            {theme === 'dark' ? 'Light' : 'Dark'}
          </button>
          <button className="btn btn-ghost" onClick={() => setSettingsOpen(true)} title="Settings">
            Settings
          </button>
          {running && (
            <button className="btn btn-danger" onClick={stopRun} title="Stop the agent (Esc)">
              Stop
            </button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 px-3 pb-2 text-xs">
        {session ? (
          <>
            <input
              className="input w-48 font-medium"
              value={titleDraft}
              onChange={(e) => setTitleDraft(e.target.value)}
              onBlur={() => titleDraft.trim() && titleDraft !== session.title && void updateSession(session.id, { title: titleDraft.trim() })}
              title="Session title"
            />
            <select className="input" value={session.model} onChange={(e) => void setModel(e.target.value)} title="Model">
              {!models.some((m) => m.name === session.model) && <option value={session.model}>{session.model}</option>}
              {models.map((m) => (
                <option key={m.name} value={m.name}>
                  {m.name}
                  {m.parameter_size ? ` (${m.parameter_size})` : ''}
                </option>
              ))}
            </select>
            <button className="btn" onClick={() => void refreshModels()} title="Re-read the model list from Ollama">
              Refresh models
            </button>
            <div className="flex overflow-hidden rounded-md border border-ink-500">
              {(['normal', 'plan', 'fast'] as AgentMode[]).map((mode) => (
                <button
                  key={mode}
                  className={`px-2.5 py-1.5 text-[11px] ${session.mode === mode ? 'bg-accent-soft text-white' : 'bg-ink-700 text-ink-300 hover:bg-ink-600'}`}
                  onClick={() => void setMode(mode)}
                  title={
                    mode === 'plan'
                      ? 'Plan first and wait for your approval before editing files'
                      : mode === 'fast'
                        ? 'Skip planning artifacts and act immediately'
                        : 'Plan for non-trivial goals, execute directly otherwise'
                  }
                >
                  {MODE_LABEL[mode]}
                </button>
              ))}
            </div>
            <select
              className="input"
              value={session.approval_mode}
              onChange={(e) => void setApprovalMode(e.target.value as ApprovalMode)}
              title="How much the agent may do without asking"
            >
              {(Object.keys(APPROVAL_LABEL) as ApprovalMode[]).map((mode) => (
                <option key={mode} value={mode}>
                  {APPROVAL_LABEL[mode]}
                </option>
              ))}
            </select>
            <button className="btn" onClick={() => void exportSession()} title="Export this session as Markdown">
              Export
            </button>
          </>
        ) : (
          <span className="text-ink-300">
            {workspace ? 'No session yet - click "Open folder" to start one.' : 'Enter a workspace folder to begin.'}
          </span>
        )}
      </div>

      {modelsError && (
        <div className="border-t border-amber-900/60 bg-amber-950/40 px-3 py-1.5 text-[11px] text-amber-200">
          <strong>Ollama unavailable.</strong> {modelsError}
          <span className="ml-2 text-amber-300/80">
            Fix: run <code className="mono">ollama serve</code> (or open the Ollama app), then click Refresh models.
          </span>
        </div>
      )}
      {!modelsError && modelNotice && (
        <div className="border-t border-ink-700 bg-ink-800 px-3 py-1.5 text-[11px] text-ink-200">{modelNotice}</div>
      )}
    </div>
  );
}
