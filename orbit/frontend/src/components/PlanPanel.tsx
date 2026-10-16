/**
 * Renders a plan (Markdown) plus its task checklist. Used for the `plan` chat
 * item, the proposed-plan review card and the Artifacts tab.
 */

import { Check, Minus } from 'lucide-react';
import Markdown from './Markdown';
import type { Task } from '../types';

/** A small square checkbox: filled when done, accented while in progress. */
function TaskBox({ status }: { status: Task['status'] }) {
  const base = 'mt-[1px] grid h-3.5 w-3.5 shrink-0 place-items-center rounded-[4px] border';
  if (status === 'done') {
    return (
      <span className={`${base} border-add bg-add text-white`}>
        <Check size={10} strokeWidth={3} />
      </span>
    );
  }
  if (status === 'in_progress') {
    return (
      <span className={`${base} border-accent`}>
        <span className="h-1.5 w-1.5 rounded-[2px] bg-accent" />
      </span>
    );
  }
  if (status === 'blocked') {
    return (
      <span className={`${base} border-del text-del`}>
        <Minus size={10} strokeWidth={3} />
      </span>
    );
  }
  return <span className={`${base} border-line`} />;
}

const TASK_TEXT: Record<string, string> = {
  todo: 'text-muted',
  in_progress: 'text-fg',
  done: 'text-faint line-through',
  blocked: 'text-del',
};

export function TaskList({ tasks }: { tasks: Task[] }) {
  if (!tasks || tasks.length === 0) {
    return <p className="text-xs text-muted">No tasks yet.</p>;
  }
  const done = tasks.filter((t) => t.status === 'done').length;
  return (
    <div>
      <div className="mb-2 flex items-center gap-2 text-2xs text-muted">
        <div className="h-1 flex-1 overflow-hidden rounded-pill bg-raised">
          <div className="h-full rounded-pill bg-accent transition-all duration-150" style={{ width: `${(done / tasks.length) * 100}%` }} />
        </div>
        <span className="tabular-nums">
          {done}/{tasks.length}
        </span>
      </div>
      <ul className="space-y-1">
        {tasks.map((task) => (
          <li key={String(task.id)} className="flex items-start gap-2 text-xs">
            <TaskBox status={task.status} />
            <span className="w-4 shrink-0 tabular-nums text-faint">{task.id}</span>
            <span className={`min-w-0 flex-1 ${TASK_TEXT[task.status] || TASK_TEXT.todo}`}>{task.title}</span>
          </li>
        ))}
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
    <div className="rounded-panel bg-raised p-3">
      <div className="mb-2 flex items-center gap-2">
        <span className="text-xs font-medium text-fg">{title}</span>
        {tasks.length > 0 && <span className="chip">{tasks.length} tasks</span>}
      </div>
      <div className={`min-h-0 overflow-auto ${compact ? 'max-h-72' : ''}`}>
        {content ? <Markdown text={content} /> : <p className="text-xs text-muted">No plan written yet.</p>}
        {tasks.length > 0 && (
          <div className="mt-3 border-t border-line pt-3">
            <TaskList tasks={tasks} />
          </div>
        )}
      </div>
    </div>
  );
}
