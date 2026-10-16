/**
 * Right dock: switches between the chat transcript and the artifacts browser,
 * with a thin task-progress strip when the agent has a plan.
 */

import { useStore } from '../store/useStore';
import ChatPanel from './ChatPanel';
import ArtifactsPanel from './ArtifactsPanel';

function TaskStrip() {
  const tasks = useStore((s) => s.tasks);
  const setRightTab = useStore((s) => s.setRightTab);
  if (tasks.length === 0) return null;
  const done = tasks.filter((t) => t.status === 'done').length;
  const current = tasks.find((t) => t.status === 'in_progress');
  return (
    <button
      className="flex items-center gap-2 border-b border-ink-700 bg-ink-800 px-2.5 py-1 text-left text-[11px] hover:bg-ink-750"
      onClick={() => setRightTab('artifacts')}
      title="Open the task list artifact"
    >
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-ink-700">
        <div className="h-full rounded-full bg-ok transition-all" style={{ width: `${(done / tasks.length) * 100}%` }} />
      </div>
      <span className="text-ink-300">
        {done}/{tasks.length} tasks
      </span>
      {current && <span className="min-w-0 flex-1 truncate text-ink-400">{current.title}</span>}
    </button>
  );
}

export default function RightPanel() {
  const rightTab = useStore((s) => s.rightTab);
  const setRightTab = useStore((s) => s.setRightTab);
  const tasks = useStore((s) => s.tasks);

  return (
    <div className="flex h-full min-h-0 flex-col border-l border-ink-700 bg-ink-850">
      <div className="flex items-center border-b border-ink-700">
        <button className={`tab ${rightTab === 'chat' ? 'tab-active' : ''}`} onClick={() => setRightTab('chat')}>
          Chat
        </button>
        <button className={`tab ${rightTab === 'artifacts' ? 'tab-active' : ''}`} onClick={() => setRightTab('artifacts')}>
          Plan &amp; artifacts
        </button>
        {tasks.length > 0 && <span className="ml-auto mr-2 chip">{tasks.filter((t) => t.status === 'done').length}/{tasks.length}</span>}
      </div>
      <TaskStrip />
      <div className="min-h-0 flex-1">{rightTab === 'chat' ? <ChatPanel /> : <ArtifactsPanel />}</div>
    </div>
  );
}
