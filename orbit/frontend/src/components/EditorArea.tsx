import { useEffect, useState } from 'react';
import Editor from '@monaco-editor/react';
import { X } from 'lucide-react';
import { useStore } from '../store/useStore';
import { monacoTheme } from '../monaco/themes';

const MONO = '"JetBrains Mono Variable", "JetBrains Mono", ui-monospace, monospace';

export default function EditorArea() {
  const tabs = useStore((s) => s.tabs);
  const activeTab = useStore((s) => s.activeTab);
  const theme = useStore((s) => s.theme);
  const changes = useStore((s) => s.changes);
  const closeTab = useStore((s) => s.closeTab);
  const setTabContent = useStore((s) => s.setTabContent);
  const saveTab = useStore((s) => s.saveTab);
  const createSession = useStore((s) => s.createSession);
  const workspace = useStore((s) => s.workspace);
  const activeSessionId = useStore((s) => s.activeSessionId);

  const [seen, setSeen] = useState<Set<string>>(new Set());

  const modified = new Set((changes?.files ?? []).filter((f) => !f.reverted).map((f) => f.path));

  useEffect(() => {
    if (!activeTab) return;
    setSeen((prev) => (prev.has(activeTab) ? prev : new Set(prev).add(activeTab)));
  }, [activeTab]);

  const tab = tabs.find((t) => t.path === activeTab) || null;

  return (
    <div className="flex h-full min-h-0 flex-col bg-app">
      <div className="flex items-stretch overflow-x-auto border-b border-line bg-panel">
        {tabs.map((t) => {
          const isActive = t.path === activeTab;
          const touched = modified.has(t.path) && !seen.has(t.path);
          return (
            <div
              key={t.path}
              className={`group flex h-[34px] shrink-0 cursor-pointer items-center gap-1.5 border-r border-line px-3 text-xs ${
                isActive ? 'bg-app text-fg shadow-[inset_0_2px_0_0_var(--accent)]' : 'text-muted hover:text-fg'
              }`}
              onClick={() => useStore.setState({ activeTab: t.path })}
              title={t.path}
            >
              {touched && <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ backgroundImage: 'var(--agent-grad)' }} />}
              <span className="max-w-[180px] truncate">{t.path.split('/').pop()}</span>
              {t.dirty && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-warn" title="Unsaved changes" />}
              <button
                className="shrink-0 rounded-[4px] p-0.5 text-faint opacity-0 outline-none transition-opacity hover:text-fg group-hover:opacity-100 focus-visible:opacity-100"
                onClick={(e) => {
                  e.stopPropagation();
                  if (t.dirty && !window.confirm(`${t.path} has unsaved changes. Close it?`)) return;
                  closeTab(t.path);
                }}
                title="Close"
              >
                <X size={13} strokeWidth={1.5} />
              </button>
            </div>
          );
        })}
        {tab && (
          <button
            className="btn btn-ghost ml-auto shrink-0 self-center"
            onClick={() => void saveTab(tab.path)}
            disabled={!tab.dirty}
            title="Save (Ctrl+S)"
          >
            Save
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1">
        {tab ? (
          tab.binary ? (
            <div className="grid h-full place-items-center text-xs text-muted">
              <div className="text-center">
                <p className="mb-1 text-fg">{tab.path} looks like a binary file.</p>
                <p className="text-muted">Binary previews are not supported in the editor.</p>
              </div>
            </div>
          ) : (
            <Editor
              key={tab.path}
              path={tab.path}
              language={tab.language}
              theme={monacoTheme(theme)}
              value={tab.content}
              onChange={(value) => setTabContent(tab.path, value ?? '')}
              onMount={(editor, monaco) => {
                editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
                  void saveTab(tab.path);
                });
              }}
              options={{
                fontSize: 13,
                lineHeight: 20,
                fontFamily: MONO,
                fontLigatures: true,
                minimap: { enabled: false },
                scrollBeyondLastLine: false,
                automaticLayout: true,
                renderWhitespace: 'selection',
                padding: { top: 10, bottom: 10 },
                tabSize: 2,
                wordWrap: 'off',
              }}
            />
          )
        ) : (
          <div className="grid h-full place-items-center px-6 text-center">
            <div className="max-w-md">
              <p className="text-sm font-medium text-fg">No file open</p>
              <p className="mt-1 text-xs text-muted">
                Pick a file in the explorer to view and edit it. Open tabs refresh automatically while the agent works, as long as you
                have no unsaved edits.
              </p>
              {!activeSessionId && (
                <button className="btn btn-primary mt-4" disabled={!workspace} onClick={() => void createSession()}>
                  Start a session in {workspace || '(choose a folder)'}
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
