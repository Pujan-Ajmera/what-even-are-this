import { useEffect } from 'react';
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels';
import { useStore } from './store/useStore';
import { applyTheme } from './theme';
import { useMediaQuery } from './hooks/useMediaQuery';
import TopBar from './components/TopBar';
import SessionsSidebar from './components/SessionsSidebar';
import FileTree from './components/FileTree';
import EditorArea from './components/EditorArea';
import RightPanel from './components/RightPanel';
import BottomPanel from './components/BottomPanel';
import ManagerView from './components/ManagerView';
import SettingsPanel from './components/SettingsPanel';
import CommandPalette from './components/CommandPalette';
import Toasts from './components/Toasts';

/** Sessions + explorer. Shared by the docked column and the narrow-screen drawer. */
function SidebarStack() {
  return (
    <PanelGroup direction="vertical" autoSaveId="orbit.left">
      <Panel defaultSize={38} minSize={15} className="min-h-0">
        <SessionsSidebar />
      </Panel>
      <PanelResizeHandle className="h-[2px]" />
      <Panel minSize={20} className="min-h-0">
        <FileTree />
      </Panel>
    </PanelGroup>
  );
}

export default function App() {
  const view = useStore((s) => s.view);
  const bottomVisible = useStore((s) => s.bottomVisible);
  const settingsOpen = useStore((s) => s.settingsOpen);
  const commandPaletteOpen = useStore((s) => s.commandPaletteOpen);
  const theme = useStore((s) => s.theme);
  const sidebarOpen = useStore((s) => s.sidebarOpen);
  const activeTab = useStore((s) => s.activeTab);
  const activeSessionId = useStore((s) => s.activeSessionId);
  const init = useStore((s) => s.init);
  const stopRun = useStore((s) => s.stopRun);
  const setCommandPalette = useStore((s) => s.setCommandPalette);
  const setSidebarOpen = useStore((s) => s.setSidebarOpen);

  const wide = useMediaQuery('(min-width: 900px)');

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    void init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // On narrow screens the explorer lives in a drawer; close it once the user
  // picks something.
  useEffect(() => {
    if (!wide) setSidebarOpen(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, activeSessionId, wide]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPalette(!useStore.getState().commandPaletteOpen);
      } else if (e.key === 'Escape') {
        const state = useStore.getState();
        if (state.commandPaletteOpen) setCommandPalette(false);
        else if (state.settingsOpen) state.setSettingsOpen(false);
        else if (state.running) stopRun();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [setCommandPalette, stopRun]);

  return (
    <div className="flex h-full flex-col overflow-hidden bg-app">
      <TopBar />
      <div className="min-h-0 flex-1">
        {view === 'manager' ? (
          <ManagerView />
        ) : (
          <PanelGroup direction="horizontal" autoSaveId="orbit.h">
            {wide && (
              <>
                <Panel defaultSize={17} minSize={12} className="min-w-0">
                  <SidebarStack />
                </Panel>
                <PanelResizeHandle className="w-[2px]" />
              </>
            )}
            <Panel defaultSize={46} minSize={25} className="min-w-0">
              <PanelGroup direction="vertical" autoSaveId="orbit.center">
                <Panel minSize={20} className="min-h-0">
                  <EditorArea />
                </Panel>
                {bottomVisible && (
                  <>
                    <PanelResizeHandle className="h-[2px]" />
                    <Panel defaultSize={32} minSize={10} className="min-h-0">
                      <BottomPanel />
                    </Panel>
                  </>
                )}
              </PanelGroup>
            </Panel>
            <PanelResizeHandle className="w-[2px]" />
            <Panel defaultSize={37} minSize={20} className="min-w-0">
              <RightPanel />
            </Panel>
          </PanelGroup>
        )}
      </div>

      {!wide && view === 'agent' && sidebarOpen && (
        <div className="fixed inset-0 z-30 bg-black/40" onClick={() => setSidebarOpen(false)}>
          <div
            className="absolute inset-y-0 left-0 w-72 border-r border-line bg-panel"
            onClick={(e) => e.stopPropagation()}
          >
            <SidebarStack />
          </div>
        </div>
      )}

      {settingsOpen && <SettingsPanel />}
      {commandPaletteOpen && <CommandPalette />}
      <Toasts />
    </div>
  );
}
