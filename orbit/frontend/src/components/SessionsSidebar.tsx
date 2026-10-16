import { Plus, Trash2 } from 'lucide-react';
import { useStore } from '../store/useStore';
import type { Session } from '../types';

const STATUS_TEXT: Record<string, string> = {
  running: 'text-info',
  planning: 'text-info',
  waiting: 'text-warn',
  done: 'text-add',
  failed: 'text-del',
  stopped: 'text-muted',
  idle: 'text-muted',
};

const STATUS_DOT: Record<string, string> = {
  running: 'bg-info',
  planning: 'bg-info',
  waiting: 'bg-warn',
  done: 'bg-add',
  failed: 'bg-del',
  stopped: 'bg-faint',
  idle: 'bg-faint',
};

function Row({ session, active, running }: { session: Session; active: boolean; running: boolean }) {
  const selectSession = useStore((s) => s.selectSession);
  const deleteSession = useStore((s) => s.deleteSession);
  const updateSession = useStore((s) => s.updateSession);

  return (
    <div
      className={`group mb-0.5 cursor-pointer rounded-md px-2 py-1.5 ${active ? 'bg-raised' : 'hover:bg-raised/60'}`}
      onClick={() => void selectSession(session.id)}
    >
      <div className="flex items-center gap-1.5">
        <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${STATUS_DOT[session.status] || 'bg-faint'} ${running ? 'animate-pulse' : ''}`} />
        <span
          className={`min-w-0 flex-1 truncate text-xs ${active ? 'font-medium text-fg' : 'text-fg'}`}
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
          className="icon-btn hidden h-6 w-6 hover:text-del group-hover:inline-flex"
          title="Delete session"
          onClick={(e) => {
            e.stopPropagation();
            if (window.confirm(`Delete session "${session.title}"? This removes its history and checkpoints.`)) {
              void deleteSession(session.id);
            }
          }}
        >
          <Trash2 size={13} strokeWidth={1.5} />
        </button>
      </div>
      <div className="mt-0.5 flex items-center gap-1.5 truncate text-2xs" title={session.workspace}>
        <span className={STATUS_TEXT[session.status] || 'text-muted'}>{session.status}</span>
        <span className="truncate font-mono text-muted">{session.model}</span>
      </div>
      {session.last_action && <div className="truncate text-2xs text-muted">{session.last_action}</div>}
    </div>
  );
}

export default function SessionsSidebar() {
  const sessions = useStore((s) => s.sessions);
  const activeSessionId = useStore((s) => s.activeSessionId);
  const manager = useStore((s) => s.manager);
  const createSession = useStore((s) => s.createSession);
  const workspace = useStore((s) => s.workspace);

  const runningIds = new Set((manager?.cards || []).filter((c) => c.running).map((c) => c.session_id));

  return (
    <div className="flex h-full min-h-0 flex-col border-b border-line bg-panel">
      <div className="flex h-8 shrink-0 items-center justify-between px-2.5">
        <span className="text-xs font-medium text-fg">Sessions</span>
        <button
          className="icon-btn"
          onClick={() => void createSession()}
          disabled={!workspace}
          title={workspace ? 'New session in the current workspace' : 'Open a workspace folder first'}
        >
          <Plus size={16} strokeWidth={1.5} />
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-1.5 pb-2">
        {sessions.length === 0 && <p className="px-1 py-1 text-2xs text-muted">No sessions yet.</p>}
        {sessions.map((session) => (
          <Row key={session.id} session={session} active={session.id === activeSessionId} running={runningIds.has(session.id)} />
        ))}
      </div>
    </div>
  );
}
