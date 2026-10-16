import Editor from '@monaco-editor/react';
import { useStore } from '../store/useStore';
import { monacoTheme } from '../monaco/themes';

export default function EditorArea() {
  const tabs = useStore((s) => s.tabs);
  const activeTab = useStore((s) => s.activeTab);
  const theme = useStore((s) => s.theme);
  const closeTab = useStore((s) => s.closeTab);
  const setTabContent = useStore((s) => s.setTabContent);
  const saveTab = useStore((s) => s.saveTab);
  const createSession = useStore((s) => s.createSession);
  const workspace = useStore((s) => s.workspace);
  const activeSessionId = useStore((s) => s.activeSessionId);

  const tab = tabs.find((t) => t.path === activeTab) || null;

  return (
    <div className="flex h-full min-h-0 flex-col bg-ink-800">
      <div className="flex items-stretch overflow-x-auto border-b border-ink-700 bg-ink-850">
        {tabs.map((t) => (
          <div
            key={t.path}
            className={`flex cursor-pointer items-center gap-1.5 border-r border-ink-700 px-3 py-1.5 text-xs ${t.path === activeTab ? 'bg-ink-800 text-ink-100' : 'text-ink-300 hover:bg-ink-750'}`}
            onClick={() => useStore.setState({ activeTab: t.path })}
            title={t.path}
          >
            <span className="max-w-[180px] truncate">{t.path.split('/').pop()}</span>
            {t.dirty && <span className="text-accent">*</span>}
            <button
              className="rounded px-1 text-ink-400 hover:text-bad"
              onClick={(e) => {
                e.stopPropagation();
                if (t.dirty && !window.confirm(`${t.path} has unsaved changes. Close it?`)) return;
                closeTab(t.path);
              }}
            >
              x
            </button>
          </div>
        ))}
        {tabs.length > 0 && (
          <button
            className="ml-auto px-3 py-1.5 text-[11px] text-ink-400 hover:text-ink-100"
            onClick={() => tab && void saveTab(tab.path)}
            disabled={!tab?.dirty}
            title="Save (Ctrl+S)"
          >
            Save
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1">
        {tab ? (
          tab.binary ? (
            <div className="grid h-full place-items-center text-xs text-ink-300">
              <div className="text-center">
                <p className="mb-2">{tab.path} looks like a binary file.</p>
                <p className="text-ink-400">Binary previews are not supported in the editor.</p>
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
                minimap: { enabled: false },
                scrollBeyondLastLine: false,
                automaticLayout: true,
                renderWhitespace: 'selection',
                tabSize: 2,
                wordWrap: 'off',
              }}
            />
          )
        ) : (
          <div className="grid h-full place-items-center px-6 text-center">
            <div>
              <p className="text-sm text-ink-200">No file open</p>
              <p className="mt-1 max-w-md text-xs text-ink-400">
                Pick a file in the Explorer to view and edit it. The agent can change files while you work - open tabs
                refresh automatically as long as you have no unsaved edits.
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
