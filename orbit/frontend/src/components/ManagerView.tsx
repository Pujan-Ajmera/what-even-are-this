/**
 * Manager view: a live board of every session - what is running right now and
 * what is idle. Handy when several agents are working at once.
 */

import { useEffect } from 'react';
import { useStore } from '../store/useStore';
import type { ManagerCard } from '../types';

const STATUS_COLOR: Record<string, string> = {
  running: 'bg-accent',
  waiting: 'bg-warn',
  planning: 'bg-accent',
  done: 'bg-ok',
  failed: 'bg-bad',
  stopped: 'bg-ink-400',
  idle: 'bg-ink-500',
};

function Card({ card, onOpen }: { card: ManagerCard; onOpen: () => void }) {
  const tasks = useStore((s) => s.tasks);
  return (
    <button
      className="card flex w-full flex-col items-stretch gap-1.5 p-3 text-left transition-colors hover:border-accent-dim"
      onClick={onOpen}
    >
      <div className="flex items-center gap-2">
        <span className={`h-2 w-2 shrink-0 rounded-full ${STATUS_COLOR[card.status] || 'bg-ink-500'} ${card.running ? 'animate-pulse' : ''}`} />
        <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-ink-100">{card.title}</span>
        <span className="chip">{card.status}</span>
      </div>
      <div className="mono truncate text-[11px] text-ink-400" title={card.workspace}>
        {card.workspace}
      </div>
      <div className="flex flex-wrap gap-1.5 text-[10px] text-ink-400">
        {card.model && <span className="chip px-1.5 py-0">{card.model}</span>}
        {card.mode && <span className="chip px-1.5 py-0">{card.mode}</span>}
        {card.approval_mode && <span className="chip px-1.5 py-0">{card.approval_mode}</span>}
        {card.step ? <span className="chip px-1.5 py-0">step {card.step}</span> : null}
      </div>
      {card.current_task && <div className="truncate text-[11px] text-ink-200">Task: {card.current_task}</div>}
      {card.last_action && <div className="truncate text-[11px] text-ink-300">{card.last_action}</div>}
      {card.running && tasks.length > 0 && (
        <div className="h-1 overflow-hidden rounded-full bg-ink-700">
          <div className="h-full rounded-full bg-ok" style={{ width: `${(tasks.filter((t) => t.status === 'done').length / tasks.length) * 100}%` }} />
        </div>
      )}
      <div className="text-[10px] text-ink-500">click to open session</div>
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
    <div className="h-full overflow-auto px-4 py-4">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2 className="text-sm font-semibold text-ink-100">Manager</h2>
        <span className="chip">{stats.running} running</span>
        <span className="chip">{stats.active} active</span>
        <span className="chip">{idle.length} idle</span>
        <div className="ml-auto flex gap-2">
          <button className="btn" onClick={() => void loadManager()}>
            Refresh
          </button>
          <button className="btn btn-primary" disabled={!workspace} onClick={() => void createSession()}>
            New session
          </button>
        </div>
      </div>

      {active.length === 0 && (
        <p className="mb-4 text-xs text-ink-400">No sessions are running. Start one from the Agent view.</p>
      )}

      {active.length > 0 && (
        <>
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-300">Active</div>
          <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {active.map((card) => (
              <Card key={card.session_id} card={card} onOpen={() => void open(card.session_id)} />
            ))}
          </div>
        </>
      )}

      <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-300">All sessions</div>
      {idle.length === 0 ? (
        <p className="text-xs text-ink-400">No idle sessions.</p>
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
