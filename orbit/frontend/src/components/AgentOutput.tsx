import { useEffect, useRef } from 'react';
import { Trash2 } from 'lucide-react';
import { useStore } from '../store/useStore';

export default function AgentOutput() {
  const lines = useStore((s) => s.agentOutput);
  const clearOutput = useStore((s) => s.clearOutput);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [lines.length]);

  return (
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div className="flex h-8 shrink-0 items-center gap-2 border-b border-line px-3 text-2xs text-muted">
        <span>Output of commands the agent ran</span>
        <button className="icon-btn ml-auto" onClick={clearOutput} title="Clear output">
          <Trash2 size={16} strokeWidth={1.5} />
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-auto bg-stage px-3 py-2 font-mono text-xs leading-[1.55] text-fg">
        {lines.length === 0 && <p className="text-muted">Nothing yet. Agent commands stream here.</p>}
        {lines.map((line, idx) => (
          <pre
            key={idx}
            className={`whitespace-pre-wrap break-words ${
              line.startsWith('$ ') ? 'text-accent' : line.startsWith('[exit') && !line.includes('exit 0') ? 'text-del' : ''
            }`}
          >
            {line}
          </pre>
        ))}
        <div ref={endRef} />
      </div>
    </div>
  );
}
