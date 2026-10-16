/**
 * Right dock: the agent panel (chat transcript) and the artifacts browser,
 * with a thin task-progress strip and the aurora run indicator.
 */

import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { useStore } from '../store/useStore';
import ChatPanel from './ChatPanel';
import ArtifactsPanel from './ArtifactsPanel';

function Tab({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      role="tab"
      aria-selected={active}
      className={`h-8 rounded-none px-3 text-xs font-medium outline-none transition-colors duration-150 ${
        active ? 'bg-app text-fg shadow-[inset_0_2px_0_0_var(--accent)]' : 'text-muted hover:text-fg'
      }`}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

function TaskStrip() {
  const tasks = useStore((s) => s.tasks);
  const setRightTab = useStore((s) => s.setRightTab);
  if (tasks.length === 0) return null;
  const done = tasks.filter((t) => t.status === 'done').length;
  const current = tasks.find((t) => t.status === 'in_progress');
  return (
    <button
      className="flex items-center gap-2 border-b border-line px-3 py-1.5 text-left outline-none transition-colors hover:bg-raised"
      onClick={() => setRightTab('artifacts')}
      title="Open the task list"
    >
      <div className="h-1 w-16 shrink-0 overflow-hidden rounded-pill bg-raised">
        <div className="h-full rounded-pill bg-accent transition-all duration-150" style={{ width: `${(done / tasks.length) * 100}%` }} />
      </div>
      <span className="shrink-0 text-2xs tabular-nums text-muted">
        {done}/{tasks.length} tasks
      </span>
      {current && <span className="min-w-0 flex-1 truncate text-2xs text-muted">{current.title}</span>}
    </button>
  );
}

function StatusStrip() {
  const running = useStore((s) => s.running);
  const runStatus = useStore((s) => s.runStatus);
  const step = useStore((s) => s.step);
  const maxSteps = useStore((s) => s.maxSteps);
  const usage = useStore((s) => s.usage);

  return (
    <div className="flex items-center gap-2 border-b border-line px-3 py-1 text-2xs text-muted">
      <span className={`h-1.5 w-1.5 rounded-full ${running ? 'bg-warn' : runStatus === 'failed' ? 'bg-del' : 'bg-add'}`} />
      <span>{runStatus}</span>
      <span className="tabular-nums text-muted">
        step {step}/{maxSteps}
      </span>
      {usage.tokensPerSecond ? (
        <span className="tabular-nums text-muted">{usage.tokensPerSecond.toFixed(1)} tok/s</span>
      ) : null}
      {usage.contextTokens ? (
        <span className="ml-auto tabular-nums text-muted" title="Approximate context size">
          context ~{usage.contextTokens}
          {usage.numCtx ? `/${usage.numCtx}` : ''}
        </span>
      ) : null}
    </div>
  );
}

export default function RightPanel() {
  const rightTab = useStore((s) => s.rightTab);
  const setRightTab = useStore((s) => s.setRightTab);
  const running = useStore((s) => s.running);

  // Keep the aurora edge mounted for 300ms after the run ends so it can fade.
  const [aurora, setAurora] = useState(running);
  useEffect(() => {
    if (running) {
      setAurora(true);
      return;
    }
    const timer = window.setTimeout(() => setAurora(false), 300);
    return () => window.clearTimeout(timer);
  }, [running]);

  return (
    <div className="relative flex h-full min-h-0 flex-col bg-panel">
      <div
        className="aurora-line pointer-events-none absolute inset-x-0 top-0 z-20 h-[2px] transition-opacity duration-300"
        style={{ opacity: aurora ? 1 : 0 }}
        aria-hidden
      />

      <div className="flex items-center gap-0.5 border-b border-line">
        <Tab active={rightTab === 'chat'} onClick={() => setRightTab('chat')}>
          Chat
        </Tab>
        <Tab active={rightTab === 'artifacts'} onClick={() => setRightTab('artifacts')}>
          Plan and artifacts
        </Tab>
      </div>

      <StatusStrip />
      <TaskStrip />

      <div className="min-h-0 flex-1">{rightTab === 'chat' ? <ChatPanel /> : <ArtifactsPanel />}</div>
    </div>
  );
}
