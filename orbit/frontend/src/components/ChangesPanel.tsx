import { useState } from 'react';
import { DiffEditor } from '@monaco-editor/react';
import { api } from '../api/client';
import { useStore } from '../store/useStore';
import { monacoTheme } from '../monaco/themes';
import type { DiffResponse } from '../types';

function DiffModal() {
  const theme = useStore((s) => s.theme);
  const diff = useDiffState();
  if (!diff) return null;
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/60 p-6" onClick={() => setDiff(null)}>
      <div className="card flex h-full max-h-[85vh] w-full max-w-5xl flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 border-b border-ink-600 px-3 py-2 text-xs">
          <span className="font-medium">{diff.path}</span>
          <span className="chip">{diff.kind}</span>
          <span className="text-ok">+{diff.added}</span>
          <span className="text-bad">-{diff.removed}</span>
          <button className="btn btn-ghost ml-auto" onClick={() => setDiff(null)}>
            Close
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
              fontSize: 12,
              scrollBeyondLastLine: false,
            }}
          />
        </div>
      </div>
    </div>
  );
}

// Tiny module-scoped store for the modal (avoids threading props everywhere).
let diffValue: DiffResponse | null = null;
const listeners = new Set<() => void>();
function setDiff(next: DiffResponse | null) {
  diffValue = next;
  listeners.forEach((l) => l());
}
function useDiffState(): DiffResponse | null {
  const [, force] = useState(0);
  useSubscribe(() => force((n) => n + 1));
  return diffValue;
}
function useSubscribe(fn: () => void) {
  const [unsub] = useState<() => void>(() => {
    listeners.add(fn);
    return () => listeners.delete(fn);
  });
  return unsub;
}

export default function ChangesPanel() {
  const changes = useStore((s) => s.changes);
  const revertChange = useStore((s) => s.revertChange);
  const activeSessionId = useStore((s) => s.activeSessionId);

  if (!activeSessionId) {
    return <div className="grid h-full place-items-center text-xs text-ink-400">Select a session to see its changes.</div>;
  }

  const files = changes?.files ?? [];
  const entries = changes?.changes ?? [];

  return (
    <div className="flex h-full min-h-0 flex-col bg-ink-850">
      <div className="flex items-center gap-2 border-b border-ink-700 px-2 py-1 text-[11px] text-ink-300">
        <span>
          {files.length} file(s) touched - <span className="text-ok">+{changes?.total_added ?? 0}</span>{' '}
          <span className="text-bad">-{changes?.total_removed ?? 0}</span>
        </span>
        <button
          className="btn btn-danger ml-auto px-2 py-0.5 text-[11px]"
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
        {files.length === 0 && <p className="px-3 py-3 text-xs text-ink-400">No changes yet.</p>}
        <table className="w-full text-left text-[11px]">
          <tbody>
            {files.map((file) => (
              <tr key={file.path} className="border-b border-ink-800">
                <td className="px-2 py-1">
                  <span className={file.reverted ? 'text-ink-500 line-through' : 'text-ink-100'}>{file.path}</span>
                  {file.reverted && <span className="ml-1 text-[10px] text-ink-500">reverted</span>}
                </td>
                <td className="w-16 px-2 py-1 text-ok">+{file.added}</td>
                <td className="w-16 px-2 py-1 text-bad">-{file.removed}</td>
                <td className="w-24 px-2 py-1 text-ink-400">{file.changes} change(s)</td>
              </tr>
            ))}
          </tbody>
        </table>

        {entries.length > 0 && (
          <div className="mt-2 border-t border-ink-700">
            <div className="px-2 py-1 text-[10px] uppercase tracking-wider text-ink-400">History</div>
            <ul className="divide-y divide-ink-800">
              {entries
                .slice()
                .reverse()
                .map((entry) => (
                  <li key={entry.id} className="flex items-center gap-2 px-2 py-1 text-[11px]">
                    <span className="w-12 text-ink-400">#{entry.step}</span>
                    <span className={`min-w-0 flex-1 truncate ${entry.reverted ? 'text-ink-500 line-through' : ''}`}>{entry.path}</span>
                    <span className="chip">{entry.kind}</span>
                    <span className="text-ok">+{entry.added}</span>
                    <span className="text-bad">-{entry.removed}</span>
                    <button
                      className="btn btn-ghost px-1.5 py-0.5 text-[10px]"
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
                    <button
                      className="btn btn-ghost px-1.5 py-0.5 text-[10px]"
                      disabled={!!entry.reverted}
                      onClick={() => void revertChange(entry.id)}
                    >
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
