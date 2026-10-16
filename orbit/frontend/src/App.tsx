import { useEffect } from 'react';
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels';
import { useStore } from './store/useStore';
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

export default function App() {
  const view = useStore((s) => s.view);
  const bottomVisible = useStore((s) => s.bottomVisible);
  const settingsOpen = useStore((s) => s.settingsOpen);
  const commandPaletteOpen = useStore((s) => s.commandPaletteOpen);
  const theme = useStore((s) => s.theme);
  const init = useStore((s) => s.init);
  const stopRun = useStore((s) => s.stopRun);
  const setCommandPalette = useStore((s) => s.setCommandPalette);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, [theme]);

  useEffect(() => {
    void init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
    <div className="flex h-full flex-col overflow-hidden">
      <TopBar />
      <div className="min-h-0 flex-1">
        {view === 'manager' ? (
          <ManagerView />
        ) : (
          <PanelGroup direction="horizontal" autoSaveId="orbit.h">
            <Panel defaultSize={19} minSize={12} className="min-w-0">
              <PanelGroup direction="vertical" autoSaveId="orbit.left">
                <Panel defaultSize={38} minSize={15} className="min-h-0">
                  <SessionsSidebar />
                </Panel>
                <PanelResizeHandle className="h-px" />
                <Panel minSize={20} className="min-h-0">
                  <FileTree />
                </Panel>
              </PanelGroup>
            </Panel>
            <PanelResizeHandle className="w-px" />
            <Panel defaultSize={52} minSize={25} className="min-w-0">
              <PanelGroup direction="vertical" autoSaveId="orbit.center">
                <Panel minSize={20} className="min-h-0">
                  <EditorArea />
                </Panel>
                {bottomVisible && (
                  <>
                    <PanelResizeHandle className="h-px" />
                    <Panel defaultSize={32} minSize={10} className="min-h-0">
                      <BottomPanel />
                    </Panel>
                  </>
                )}
              </PanelGroup>
            </Panel>
            <PanelResizeHandle className="w-px" />
            <Panel defaultSize={29} minSize={20} className="min-w-0">
              <RightPanel />
            </Panel>
          </PanelGroup>
        )}
      </div>
      {settingsOpen && <SettingsPanel />}
      {commandPaletteOpen && <CommandPalette />}
      <Toasts />
    </div>
  );
}
