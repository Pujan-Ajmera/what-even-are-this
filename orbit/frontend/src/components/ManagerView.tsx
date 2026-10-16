/**
 * Manager view: a live board of every session - what is running right now and
 * what is idle. Handy when several agents are working at once.
 */

import { useEffect } from 'react';
import { Plus, RefreshCw } from 'lucide-react';
import { useStore } from '../store/useStore';
import type { ManagerCard } from '../types';

const STATUS_TONE: Record<string, string> = {
  running: 'bg-info/15 text-info',
  planning: 'bg-info/15 text-info',
  waiting: 'bg-warn/15 text-warn',
  done: 'bg-add/15 text-add',
  failed: 'bg-del/15 text-del',
  stopped: 'bg-raised text-muted',
  idle: 'bg-raised text-muted',
};

function Card({ card, onOpen }: { card: ManagerCard; onOpen: () => void }) {
  const tasks = useStore((s) => s.tasks);
  const done = tasks.length > 0 ? tasks.filter((t) => t.status === 'done').length / tasks.length : 0;
  return (
    <button className="relative w-full overflow-hidden rounded-panel bg-panel p-3 text-left transition-colors hover:bg-raised" onClick={onOpen}>
      {card.running && (
        <span className="aurora-line pointer-events-none absolute inset-x-0 top-0 h-[2px]" aria-hidden />
      )}
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium text-fg">{card.title}</span>
        <span className={`pill ${STATUS_TONE[card.status] || 'bg-raised text-muted'}`}>{card.status}</span>
      </div>
      <div className="mt-1 truncate font-mono text-2xs text-muted" title={card.workspace}>
        {card.workspace}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        {card.model && <span className="chip font-mono">{card.model}</span>}
        {card.mode && <span className="chip">{card.mode}</span>}
        {card.approval_mode && <span className="chip">{card.approval_mode.replace('_', ' ')}</span>}
        {card.step ? <span className="chip tabular-nums">step {card.step}</span> : null}
      </div>
      {card.current_task && <div className="mt-2 truncate text-xs text-fg">Task: {card.current_task}</div>}
      {card.last_action && <div className="truncate text-2xs text-muted">{card.last_action}</div>}
      {card.running && tasks.length > 0 && (
        <div className="mt-2 h-1 overflow-hidden rounded-pill bg-raised">
          <div className="h-full rounded-pill bg-accent" style={{ width: `${done * 100}%` }} />
        </div>
      )}
    </button>
  );
}

export default function ManagerView() {
  const manager = useStore((s) => s.manager);
  const loadManager = useStore((s) => s.loadManager);
  const selectSession = useStore((s) => s.selectSession);
  const setView = useStore((s) => s.setView);
  const workspace = useStore((s) => s.workspace);
  const createSession = useStore((s) => s.createSession);

  useEffect(() => {
    void loadManager();
    const timer = window.setInterval(() => void loadManager(), 2500);
    return () => window.clearInterval(timer);
  }, [loadManager]);

  const open = async (id: string) => {
    await selectSession(id);
    setView('agent');
  };

  const active = manager?.cards ?? [];
  const idle = manager?.idle ?? [];
  const stats = manager?.stats ?? { active: 0, running: 0 };

  return (
    <div className="h-full overflow-auto bg-app px-5 py-5">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <h2 className="font-display text-base font-semibold tracking-[-0.01em] text-fg">Manager</h2>
        <span className="chip">{stats.running} running</span>
        <span className="chip">{stats.active} active</span>
        <span className="chip">{idle.length} idle</span>
        <div className="ml-auto flex items-center gap-1.5">
          <button className="icon-btn" onClick={() => void loadManager()} title="Refresh">
            <RefreshCw size={16} strokeWidth={1.5} />
          </button>
          <button className="btn btn-primary gap-1.5" disabled={!workspace} onClick={() => void createSession()}>
            <Plus size={14} strokeWidth={1.5} />
            New session
          </button>
        </div>
      </div>

      {active.length === 0 && <p className="mb-5 text-xs text-muted">No sessions are running. Start one from the agent view.</p>}

      {active.length > 0 && (
        <>
          <h3 className="mb-2 font-display text-xs font-semibold text-muted">Active</h3>
          <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {active.map((card) => (
              <Card key={card.session_id} card={card} onOpen={() => void open(card.session_id)} />
            ))}
          </div>
        </>
      )}

      <h3 className="mb-2 font-display text-xs font-semibold text-muted">All sessions</h3>
      {idle.length === 0 ? (
        <p className="text-xs text-muted">No idle sessions.</p>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {idle.map((card) => (
            <Card key={card.session_id} card={card} onOpen={() => void open(card.session_id)} />
          ))}
        </div>
      )}
    </div>
  );
}
