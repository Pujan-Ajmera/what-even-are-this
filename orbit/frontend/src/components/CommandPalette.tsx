/**
 * Ctrl+K command palette. A quick keyboard-first way to drive the app without
 * hunting for buttons.
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import { Search } from 'lucide-react';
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

  const commands = useMemo<Command[]>(() => {
    const state = () => useStore.getState();
    return [
      { id: 'agent', label: 'Go to Agent view', run: () => state().setView('agent') },
      { id: 'manager', label: 'Go to Manager view', run: () => state().setView('manager') },
      { id: 'new-session', label: 'New session in current workspace', run: () => void state().createSession() },
      { id: 'export-session', label: 'Export session as Markdown', run: () => void state().exportSession() },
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
      { id: 'chat-tab', label: 'Right panel: chat', run: () => state().setRightTab('chat') },
      { id: 'artifacts-tab', label: 'Right panel: plan and artifacts', run: () => state().setRightTab('artifacts') },
      { id: 'clear-output', label: 'Clear agent output', run: () => state().clearOutput() },
      { id: 'revert', label: 'Revert every change in this session', hint: 'destructive', run: () => void state().revertChange() },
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
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/40 pt-[12vh] backdrop-blur-[2px]"
      onClick={() => useStore.getState().setCommandPalette(false)}
    >
      <div
        className="animate-pop-in w-[560px] max-w-[calc(100vw-2rem)] overflow-hidden rounded-panel bg-raised shadow-popover"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="Command palette"
      >
        <div className="flex items-center gap-2 px-3">
          <Search size={16} strokeWidth={1.5} className="shrink-0 text-faint" />
          <input
            ref={inputRef}
            className="h-11 w-full bg-transparent text-sm text-fg outline-none placeholder:text-faint"
            placeholder="Type a command"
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
        </div>
        <ul className="max-h-80 overflow-auto border-t border-line py-1">
          {filtered.length === 0 && <li className="px-3 py-2 text-xs text-muted">No matching command.</li>}
          {filtered.map((command, i) => (
            <li key={command.id}>
              <button
                className={`flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs outline-none ${
                  i === index ? 'bg-accent/15 text-fg' : 'text-muted hover:bg-panel/60 hover:text-fg'
                }`}
                onMouseEnter={() => setIndex(i)}
                onClick={() => run(command)}
              >
                <span className="min-w-0 flex-1 truncate">{command.label}</span>
                {command.hint && <span className="pill bg-del/15 text-del">{command.hint}</span>}
              </button>
            </li>
          ))}
        </ul>
        <div className="flex gap-3 border-t border-line px-3 py-1.5 text-2xs text-muted">
          <span>Enter to run</span>
          <span>Up and down to move</span>
          <span>Esc to close</span>
        </div>
      </div>
    </div>
  );
}
