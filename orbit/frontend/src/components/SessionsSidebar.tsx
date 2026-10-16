import { useStore } from '../store/useStore';

const STATUS_STYLE: Record<string, string> = {
  running: 'bg-accent',
  waiting: 'bg-warn',
  done: 'bg-ok',
  failed: 'bg-bad',
  stopped: 'bg-ink-400',
  idle: 'bg-ink-500',
  planning: 'bg-accent',
};

export default function SessionsSidebar() {
  const sessions = useStore((s) => s.sessions);
  const activeSessionId = useStore((s) => s.activeSessionId);
  const manager = useStore((s) => s.manager);
  const selectSession = useStore((s) => s.selectSession);
  const deleteSession = useStore((s) => s.deleteSession);
  const createSession = useStore((s) => s.createSession);
  const workspace = useStore((s) => s.workspace);
  const updateSession = useStore((s) => s.updateSession);

  const runningIds = new Set((manager?.cards || []).filter((c) => c.running).map((c) => c.session_id));

  return (
    <div className="flex h-full min-h-0 flex-col border-b border-ink-700 bg-ink-850">
      <div className="flex items-center justify-between px-3 py-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-300">Sessions</span>
        <button className="btn btn-ghost px-1.5 py-0.5 text-[11px]" onClick={() => void createSession()} disabled={!workspace} title="New session in the current workspace">
          + New
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        {sessions.length === 0 && <p className="px-1 py-2 text-[11px] text-ink-400">No sessions yet.</p>}
        {sessions.map((session) => {
          const active = session.id === activeSessionId;
          return (
            <div
              key={session.id}
              className={`group mb-1 cursor-pointer rounded-md border px-2 py-1.5 ${active ? 'border-accent-dim bg-ink-750' : 'border-transparent hover:bg-ink-800'}`}
              onClick={() => void selectSession(session.id)}
            >
              <div className="flex items-center gap-1.5">
                <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${STATUS_STYLE[session.status] || 'bg-ink-500'} ${runningIds.has(session.id) ? 'animate-pulse' : ''}`} />
                <span
                  className="min-w-0 flex-1 truncate text-xs"
                  title={session.title}
                  onDoubleClick={(e) => {
                    e.stopPropagation();
                    const next = window.prompt('Rename session', session.title);
                    if (next && next.trim()) void updateSession(session.id, { title: next.trim() });
                  }}
                >
                  {session.title}
                </span>
                <button
                  className="hidden shrink-0 rounded px-1 text-[11px] text-ink-400 hover:text-bad group-hover:block"
                  title="Delete session"
                  onClick={(e) => {
                    e.stopPropagation();
                    if (window.confirm(`Delete session "${session.title}"? This removes its history and checkpoints.`)) {
                      void deleteSession(session.id);
                    }
                  }}
                >
                  x
                </button>
              </div>
              <div className="mt-0.5 truncate text-[10px] text-ink-400" title={session.workspace}>
                {session.model} - {session.mode}/{session.approval_mode}
              </div>
              {session.last_action && <div className="truncate text-[10px] text-ink-300">{session.last_action}</div>}
            </div>
          );
        })}
      </div>
    </div>
  );
}
