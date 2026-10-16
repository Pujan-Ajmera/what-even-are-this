/**
 * Renders a plan (Markdown) plus its task checklist. Used for the `plan` chat
 * item, the proposed-plan review card and the Artifacts tab.
 */

import Markdown from './Markdown';
import type { Task } from '../types';

const STATUS_STYLE: Record<string, { dot: string; text: string }> = {
  todo: { dot: 'bg-ink-500', text: 'text-ink-200' },
  in_progress: { dot: 'bg-accent', text: 'text-accent' },
  done: { dot: 'bg-ok', text: 'text-ink-400 line-through' },
  blocked: { dot: 'bg-bad', text: 'text-bad' },
};

export function TaskList({ tasks }: { tasks: Task[] }) {
  if (!tasks || tasks.length === 0) {
    return <p className="text-[12px] text-ink-400">No tasks yet.</p>;
  }
  const done = tasks.filter((t) => t.status === 'done').length;
  return (
    <div>
      <div className="mb-1.5 flex items-center gap-2 text-[11px] text-ink-300">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-ink-700">
          <div className="h-full rounded-full bg-ok transition-all" style={{ width: `${(done / tasks.length) * 100}%` }} />
        </div>
        <span>
          {done}/{tasks.length}
        </span>
      </div>
      <ul className="space-y-0.5">
        {tasks.map((task) => {
          const style = STATUS_STYLE[task.status] || STATUS_STYLE.todo;
          return (
            <li key={String(task.id)} className="flex items-start gap-2 text-[12px]">
              <span className={`mt-[5px] h-1.5 w-1.5 shrink-0 rounded-full ${style.dot}`} />
              <span className="w-5 shrink-0 tabular-nums text-ink-400">{task.id}</span>
              <span className={`min-w-0 flex-1 ${style.text}`}>{task.title}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default function PlanPanel({
  content,
  tasks = [],
  title = 'Plan',
  compact = false,
}: {
  content: string;
  tasks?: Task[];
  title?: string;
  compact?: boolean;
}) {
  return (
    <div className="card overflow-hidden">
      <div className="flex items-center gap-2 border-b border-ink-600 bg-ink-750 px-2.5 py-1.5">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-accent">{title}</span>
        {tasks.length > 0 && <span className="chip">{tasks.length} tasks</span>}
      </div>
      <div className={`min-h-0 overflow-auto ${compact ? 'max-h-72' : ''} px-3 py-2`}>
        {content ? <Markdown text={content} /> : <p className="text-[12px] text-ink-400">No plan written yet.</p>}
        {tasks.length > 0 && (
          <div className="mt-3 border-t border-ink-700 pt-2">
            <TaskList tasks={tasks} />
          </div>
        )}
      </div>
    </div>
  );
}
