/**
 * Artifacts browser: task_list.md, implementation_plan.md and walkthrough.md
 * live here. They can be read and edited; the task list also drives the
 * progress strip elsewhere in the UI.
 */

import { useEffect, useState } from 'react';
import { Pencil, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import { useStore } from '../store/useStore';
import Markdown from './Markdown';
import { TaskList } from './PlanPanel';

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

export default function ArtifactsPanel() {
  const activeSessionId = useStore((s) => s.activeSessionId);
  const artifacts = useStore((s) => s.artifacts);
  const tasks = useStore((s) => s.tasks);
  const loadArtifacts = useStore((s) => s.loadArtifacts);
  const toast = useStore((s) => s.toast);

  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);

  const current = artifacts.find((a) => a.name === selected) || artifacts[0] || null;

  useEffect(() => {
    if (selected && artifacts.some((a) => a.name === selected)) return;
    setSelected(artifacts[0]?.name ?? null);
  }, [artifacts, selected]);

  useEffect(() => {
    if (current && !editing) setDraft(current.content);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.name, current?.content, editing]);

  if (!activeSessionId) {
    return <div className="grid h-full place-items-center text-xs text-muted">Select a session to see its plan and artifacts.</div>;
  }

  const save = async () => {
    if (!current) return;
    setBusy(true);
    try {
      await api.saveArtifact(activeSessionId, current.name, draft);
      await loadArtifacts();
      setEditing(false);
      toast(`Saved ${current.name}`, 'ok');
    } catch (err) {
      toast(`Could not save artifact: ${(err as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div className="flex flex-wrap items-center gap-1.5 border-b border-line px-3 py-2">
        {artifacts.length === 0 && <span className="text-2xs text-muted">No artifacts yet. Start a run to generate them.</span>}
        {artifacts.map((artifact) => (
          <button
            key={artifact.name}
            className={`pill outline-none transition-colors ${
              current?.name === artifact.name ? 'bg-accent/18 text-fg' : 'bg-raised text-muted hover:text-fg'
            }`}
            onClick={() => {
              setEditing(false);
              setSelected(artifact.name);
            }}
            title={`${formatBytes(artifact.size)} - updated ${new Date(artifact.updated_at).toLocaleTimeString()}`}
          >
            {artifact.name.replace(/\.md$/, '')}
          </button>
        ))}
        <div className="ml-auto flex items-center gap-0.5">
          <button className="icon-btn" onClick={() => void loadArtifacts()} title="Reload artifacts">
            <RefreshCw size={16} strokeWidth={1.5} />
          </button>
          {current && !editing && (
            <>
              <button className="icon-btn" onClick={() => setEditing(true)} title="Edit this artifact">
                <Pencil size={16} strokeWidth={1.5} />
              </button>
            </>
          )}
          {editing && (
            <>
              <button className="btn btn-primary" disabled={busy} onClick={() => void save()}>
                Save
              </button>
              <button
                className="btn btn-ghost"
                onClick={() => {
                  setEditing(false);
                  setDraft(current?.content ?? '');
                }}
              >
                Cancel
              </button>
            </>
          )}
        </div>
      </div>

      {tasks.length > 0 && (
        <div className="border-b border-line px-3 py-3">
          <div className="mb-1.5 text-2xs font-medium text-muted">Progress</div>
          <TaskList tasks={tasks} />
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-auto px-3 py-3">
        {!current && <p className="text-xs text-muted">Nothing selected.</p>}
        {current && editing ? (
          <textarea
            className="h-full min-h-[300px] w-full resize-none rounded-md bg-raised p-3 font-mono text-xs leading-[1.55] text-fg outline-none focus:ring-1 focus:ring-accent"
            value={draft}
            spellCheck={false}
            onChange={(e) => setDraft(e.target.value)}
          />
        ) : current ? (
          <div className="max-w-[80ch]">
            <Markdown text={current.content} />
          </div>
        ) : null}
      </div>
    </div>
  );
}
