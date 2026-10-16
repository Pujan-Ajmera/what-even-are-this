import { useSyncExternalStore } from 'react';
import { DiffEditor } from '@monaco-editor/react';
import { X } from 'lucide-react';
import { api } from '../api/client';
import { useStore } from '../store/useStore';
import { monacoTheme } from '../monaco/themes';
import type { DiffResponse } from '../types';

// Tiny module-scoped store for the diff modal (avoids threading props everywhere).
let diffValue: DiffResponse | null = null;
const listeners = new Set<() => void>();
function setDiff(next: DiffResponse | null) {
  diffValue = next;
  listeners.forEach((l) => l());
}
function subscribeDiff(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function DiffModal() {
  const theme = useStore((s) => s.theme);
  const diff = useSyncExternalStore(subscribeDiff, () => diffValue);
  if (!diff) return null;
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-6 backdrop-blur-[2px]" onClick={() => setDiff(null)}>
      <div
        className="animate-pop-in flex h-full max-h-[85vh] w-full max-w-5xl flex-col overflow-hidden rounded-panel bg-raised shadow-popover"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-line px-3 py-2 text-xs">
          <span className="font-mono text-fg">{diff.path}</span>
          <span className="chip">{diff.kind}</span>
          <span className="text-add">+{diff.added}</span>
          <span className="text-del">-{diff.removed}</span>
          <button className="icon-btn ml-auto" onClick={() => setDiff(null)} title="Close">
            <X size={16} strokeWidth={1.5} />
          </button>
        </div>
        <div className="min-h-0 flex-1">
          <DiffEditor
            height="100%"
            theme={monacoTheme(theme)}
            original={diff.before}
            modified={diff.after}
            language="plaintext"
            options={{
              readOnly: true,
              renderSideBySide: true,
              minimap: { enabled: false },
              automaticLayout: true,
              fontSize: 13,
              lineHeight: 20,
              fontLigatures: true,
              scrollBeyondLastLine: false,
            }}
          />
        </div>
      </div>
    </div>
  );
}

export default function ChangesPanel() {
  const changes = useStore((s) => s.changes);
  const revertChange = useStore((s) => s.revertChange);
  const activeSessionId = useStore((s) => s.activeSessionId);

  if (!activeSessionId) {
    return <div className="grid h-full place-items-center text-xs text-muted">Select a session to see its changes.</div>;
  }

  const files = changes?.files ?? [];
  const entries = changes?.changes ?? [];

  return (
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div className="flex h-8 shrink-0 items-center gap-2 border-b border-line px-3 text-2xs text-muted">
        <span>
          {files.length} {files.length === 1 ? 'file' : 'files'} touched{' '}
          <span className="text-add">+{changes?.total_added ?? 0}</span> <span className="text-del">-{changes?.total_removed ?? 0}</span>
        </span>
        <button
          className="btn btn-danger ml-auto"
          disabled={entries.every((e) => e.reverted)}
          onClick={() => {
            if (window.confirm('Revert every change this session made? Files return to their state before the agent ran.')) {
              void revertChange();
            }
          }}
        >
          Revert whole session
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {files.length === 0 && <p className="px-3 py-3 text-xs text-muted">No changes yet.</p>}
        <table className="w-full text-left text-xs">
          <tbody>
            {files.map((file) => (
              <tr key={file.path} className="border-b border-line last:border-none">
                <td className="px-3 py-1.5">
                  <span className={file.reverted ? 'font-mono text-muted line-through' : 'font-mono text-fg'}>{file.path}</span>
                  {file.reverted && <span className="ml-1.5 text-2xs text-muted">reverted</span>}
                </td>
                <td className="w-16 px-2 py-1.5 text-add">+{file.added}</td>
                <td className="w-16 px-2 py-1.5 text-del">-{file.removed}</td>
                <td className="w-24 px-3 py-1.5 text-muted">
                  {file.changes} {file.changes === 1 ? 'change' : 'changes'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {entries.length > 0 && (
          <div className="mt-2 border-t border-line">
            <div className="px-3 py-1.5 text-2xs font-medium text-muted">History</div>
            <ul className="divide-y divide-line">
              {entries
                .slice()
                .reverse()
                .map((entry) => (
                  <li key={entry.id} className="flex items-center gap-2 px-3 py-1.5 text-2xs">
                    <span className="w-10 tabular-nums text-muted">#{entry.step}</span>
                    <span className={`min-w-0 flex-1 truncate font-mono ${entry.reverted ? 'text-muted line-through' : 'text-fg'}`}>{entry.path}</span>
                    <span className="chip">{entry.kind}</span>
                    <span className="text-add">+{entry.added}</span>
                    <span className="text-del">-{entry.removed}</span>
                    <button
                      className="btn btn-ghost h-6 px-2"
                      onClick={async () => {
                        try {
                          setDiff(await api.diff(entry.session_id, entry.id));
                        } catch (err) {
                          useStore.getState().toast(`Could not load diff: ${(err as Error).message}`, 'error');
                        }
                      }}
                    >
                      Diff
                    </button>
                    <button className="btn btn-ghost h-6 px-2" disabled={!!entry.reverted} onClick={() => void revertChange(entry.id)}>
                      Revert
                    </button>
                  </li>
                ))}
            </ul>
          </div>
        )}
      </div>
      <DiffModal />
    </div>
  );
}
