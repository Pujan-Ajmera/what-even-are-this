import { useEffect, useRef } from 'react';
import { useStore } from '../store/useStore';

export default function AgentOutput() {
  const lines = useStore((s) => s.agentOutput);
  const clearOutput = useStore((s) => s.clearOutput);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [lines.length]);

  return (
    <div className="flex h-full min-h-0 flex-col bg-ink-850">
      <div className="flex items-center gap-2 border-b border-ink-700 px-2 py-1 text-[11px] text-ink-300">
        <span>Output of commands the agent ran (run_command)</span>
        <button className="btn btn-ghost ml-auto px-1.5 py-0.5 text-[11px]" onClick={clearOutput}>
          Clear
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-auto px-2 py-1 font-mono text-[12px] leading-[1.45] text-ink-200">
        {lines.length === 0 && <p className="text-ink-400">Nothing yet. Agent commands stream here.</p>}
        {lines.map((line, idx) => (
          <pre
            key={idx}
            className={`whitespace-pre-wrap break-words ${line.startsWith('$ ') ? 'text-accent' : line.startsWith('[exit') && !line.includes('exit 0') ? 'text-bad' : ''}`}
          >
            {line}
          </pre>
        ))}
        <div ref={endRef} />
      </div>
    </div>
  );
}
