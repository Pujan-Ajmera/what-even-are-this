/**
 * Bottom dock with four tabs: the live terminal, command output, the change
 * history and the preview frame.
 */

import { useStore } from '../store/useStore';
import type { BottomTab } from '../types';
import TerminalPanel from './TerminalPanel';
import AgentOutput from './AgentOutput';
import ChangesPanel from './ChangesPanel';
import PreviewPanel from './PreviewPanel';

const TABS: { id: BottomTab; label: string }[] = [
  { id: 'terminal', label: 'Terminal' },
  { id: 'output', label: 'Agent output' },
  { id: 'changes', label: 'Changes' },
  { id: 'preview', label: 'Preview' },
];

export default function BottomPanel() {
  const bottomTab = useStore((s) => s.bottomTab);
  const setBottomTab = useStore((s) => s.setBottomTab);
  const setBottomVisible = useStore((s) => s.setBottomVisible);
  const changes = useStore((s) => s.changes);

  const changeCount = changes?.files?.length ?? 0;

  return (
    <div className="flex h-full min-h-0 flex-col border-t border-ink-700 bg-ink-850">
      <div className="flex items-center border-b border-ink-700">
        {TABS.map((tab) => (
          <button key={tab.id} className={`tab ${bottomTab === tab.id ? 'tab-active' : ''}`} onClick={() => setBottomTab(tab.id)}>
            {tab.label}
            {tab.id === 'changes' && changeCount > 0 && <span className="chip px-1.5 py-0">{changeCount}</span>}
          </button>
        ))}
        <button
          className="ml-auto px-2 py-1 text-[11px] text-ink-400 hover:text-ink-100"
          onClick={() => setBottomVisible(false)}
          title="Hide this panel"
        >
          hide
        </button>
      </div>
      <div className="min-h-0 flex-1">
        {bottomTab === 'terminal' && <TerminalPanel />}
        {bottomTab === 'output' && <AgentOutput />}
        {bottomTab === 'changes' && <ChangesPanel />}
        {bottomTab === 'preview' && <PreviewPanel />}
      </div>
    </div>
  );
}
