/**
 * Bottom dock with four tabs: the live terminal, command output, the change
 * history and the preview frame.
 */

import { ChevronDown } from 'lucide-react';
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
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div className="flex items-center gap-0.5 border-b border-line">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={bottomTab === tab.id}
            className={`flex h-8 items-center gap-1.5 rounded-none px-3 text-xs font-medium outline-none transition-colors duration-150 ${
              bottomTab === tab.id ? 'bg-app text-fg shadow-[inset_0_2px_0_0_var(--accent)]' : 'text-muted hover:text-fg'
            }`}
            onClick={() => setBottomTab(tab.id)}
          >
            {tab.label}
            {tab.id === 'changes' && changeCount > 0 && <span className="pill bg-raised text-muted">{changeCount}</span>}
          </button>
        ))}
        <button className="icon-btn ml-auto mr-2" onClick={() => setBottomVisible(false)} title="Hide this panel">
          <ChevronDown size={16} strokeWidth={1.5} />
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
