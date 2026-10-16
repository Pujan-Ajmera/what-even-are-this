/**
 * Ctrl+K command palette. A quick keyboard-first way to drive the app without
 * hunting for buttons.
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import { useStore } from '../store/useStore';

interface Command {
  id: string;
  label: string;
  hint?: string;
  run: () => void;
}

export default function CommandPalette() {
  const [query, setQuery] = useState('');
  const [index, setIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const s = useStore;

  const commands = useMemo<Command[]>(() => {
    const state = () => useStore.getState();
    return [
      { id: 'agent', label: 'Go to Agent view', run: () => state().setView('agent') },
      { id: 'manager', label: 'Go to Manager view', run: () => state().setView('manager') },
      { id: 'new-session', label: 'New session in current workspace', run: () => void state().createSession() },
      { id: 'open-settings', label: 'Open settings', run: () => state().setSettingsOpen(true) },
      { id: 'toggle-theme', label: 'Toggle dark / light theme', run: () => state().setTheme(state().theme === 'dark' ? 'light' : 'dark') },
      { id: 'refresh-models', label: 'Refresh model list from Ollama', run: () => void state().refreshModels() },
      { id: 'refresh-files', label: 'Refresh file tree', run: () => void state().loadTree('.', true) },
      { id: 'refresh-changes', label: 'Refresh change history', run: () => void state().loadChanges() },
      { id: 'terminal', label: 'Show terminal', run: () => state().setBottomTab('terminal') },
      { id: 'output', label: 'Show agent command output', run: () => state().setBottomTab('output') },
      { id: 'changes', label: 'Show changes panel', run: () => state().setBottomTab('changes') },
      { id: 'preview', label: 'Show preview panel', run: () => state().setBottomTab('preview') },
      { id: 'hide-bottom', label: 'Hide the bottom panel', run: () => state().setBottomVisible(false) },
      { id: 'chat-tab', label: 'Right panel: Chat', run: () => state().setRightTab('chat') },
      { id: 'artifacts-tab', label: 'Right panel: Plan & artifacts', run: () => state().setRightTab('artifacts') },
      { id: 'clear-output', label: 'Clear agent output', run: () => state().clearOutput() },
      { id: 'revert', label: 'Revert all changes in this session', hint: 'destructive', run: () => void state().revertChange() },
      { id: 'stop', label: 'Stop the running agent', run: () => state().stopRun() },
    ];
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((c) => c.label.toLowerCase().includes(q) || c.id.includes(q));
  }, [commands, query]);

  useEffect(() => setIndex(0), [query]);
  useEffect(() => inputRef.current?.focus(), []);

  const run = (command?: Command) => {
    const chosen = command || filtered[index];
    useStore.getState().setCommandPalette(false);
    if (chosen) chosen.run();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 pt-[12vh]" onClick={() => s.getState().setCommandPalette(false)}>
      <div className="card w-full max-w-lg overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <input
          ref={inputRef}
          className="w-full border-b border-ink-600 bg-transparent px-3 py-2.5 text-sm text-ink-100 outline-none placeholder:text-ink-400"
          placeholder="Type a command..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
              e.preventDefault();
              setIndex((i) => Math.min(i + 1, filtered.length - 1));
            } else if (e.key === 'ArrowUp') {
              e.preventDefault();
              setIndex((i) => Math.max(i - 1, 0));
            } else if (e.key === 'Enter') {
              e.preventDefault();
              run();
            }
          }}
        />
        <ul className="max-h-80 overflow-auto py-1">
          {filtered.length === 0 && <li className="px-3 py-2 text-xs text-ink-400">No matching command.</li>}
          {filtered.map((command, i) => (
            <li key={command.id}>
              <button
                className={`flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] ${i === index ? 'bg-ink-700 text-ink-100' : 'text-ink-200 hover:bg-ink-800'}`}
                onMouseEnter={() => setIndex(i)}
                onClick={() => run(command)}
              >
                <span className="min-w-0 flex-1 truncate">{command.label}</span>
                {command.hint && <span className="chip border-red-900 text-red-200">{command.hint}</span>}
              </button>
            </li>
          ))}
        </ul>
        <div className="border-t border-ink-600 px-3 py-1 text-[10px] text-ink-400">Enter to run - Up/Down to move - Esc to close</div>
      </div>
    </div>
  );
}
